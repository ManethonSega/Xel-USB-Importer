"""Loopback-only packaged web process, controlled by the disposable CI supervisor.

Use only the locally verified archive identity. The browser, generated loop
fixtures, helper and restricted mount supervisor stay outside the web image.
"""
import array
import json
from pathlib import Path
import os
import re
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
import uuid

from xel_importer.dplus_authority import DYNAMIC_SOCKET
from xel_importer.dplus_profile import PROFILE
from xel_importer.devices import SourceDenied
from xel_importer.native_process import NativeReleaseUnconfirmed

SEED=r"""
import json,os,stat,subprocess,sys
from pathlib import Path
from xel_importer.auth import password_hash
from xel_importer.db import Database
from xel_importer import storage
assert os.geteuid()>0 and not any(stat.S_ISBLK(p.lstat().st_mode) for p in Path('/dev').iterdir())
state=Path('/var/lib/xel-importer')
mount=sys.argv[1]
passwords=json.load(sys.stdin)
db=Database(state)
fd=storage.absolute_directory(mount)
try:
    storage.validate_root(fd,{'kind':'cifs','path':mount,'source':'//127.0.0.1/archive'})
    st=os.fstat(fd)
finally:os.close(fd)
with db.connect() as c:
    for uid,name in ((1,'operator'),(2,'administrator')):
        c.execute('INSERT INTO users VALUES(?,?,?)',(uid,name,password_hash(passwords[name])))
    c.execute("INSERT INTO user_roles VALUES(2,'admin')")
    c.execute("INSERT INTO roots VALUES('root','Scoped CIFS lab',?,'cifs','//127.0.0.1/archive',?,?)",(mount,st.st_dev,st.st_ino))
    if sys.argv[2]=="simultaneous":c.execute("INSERT INTO root_grants VALUES(1,'root')")
    c.execute('UPDATE import_settings SET min_free_bytes=0')
subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-subj','/CN=127.0.0.1',
                '-addext','subjectAltName=IP:127.0.0.1','-days','1','-keyout',str(state/'key.pem'),
                '-out',str(state/'cert.pem')],check=True,capture_output=True)
"""


def observed_loop(record,image):
    from lab_run225_c_browser import observed
    return observed(SimpleNamespace(**record),Path(image))


def guest_observation(record,image):
    name=record['name']
    if (not re.fullmatch('loop[0-9]+',name) or record['path']!='/sys/devices/virtual/block/'+name
            or record['dev']!=[7,int(name[4:])] or record['partitions']!=[]
            or record['read_only'] is not True or record['eligible'] is not True
            or record['reason']!='TARGET_QUALIFICATION_REQUIRED' or not observed_loop(record,image)):
        raise ValueError('Disposable read-only generated loop required')
    return record


# Only the guest inventory is simulated. The external C authority continues
# checking ownership, disk sequence, read-only status and the reviewed peer.
GUEST=r"""
import json,os,sys,stat,uvicorn
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xel_importer.c_source import BlockIdentity
from xel_importer.c_adapter import CAdapter
from xel_importer.app import create_app
assert os.geteuid()>0 and not any(stat.S_ISBLK(p.lstat().st_mode) for p in Path('/dev').iterdir())
data=json.loads(sys.argv[1])
data['dev']=tuple(data['dev'])
data['partitions']=()
record=BlockIdentity(**data)
def guest(db):
    return CAdapter(db,SimpleNamespace(policy=SimpleNamespace(ports={record.port}),scan=lambda:[record]))
state=Path('/var/lib/xel-importer')
with patch.object(CAdapter,'from_guest',side_effect=guest):
    app=create_app(state,'C',sys.argv[2])
    uvicorn.run(app,host='127.0.0.1',port=int(sys.argv[3]),ssl_keyfile=str(state/'key.pem'),
                ssl_certfile=str(state/'cert.pem'),log_level='warning')
"""


def docker(*args,data=None,timeout=60):
    return subprocess.run(['docker',*args],input=data or '',text=True,stdout=subprocess.PIPE,
                          timeout=timeout,check=True).stdout.strip()


def verify_image(image):
    if (os.geteuid()!=0 or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted'
            or os.environ.get('GITHUB_ACTIONS')!='true' or not re.fullmatch('sha256:[a-f0-9]{64}',image)):
        raise RuntimeError('Only an exact disposable hosted image is allowed')
    info,=json.loads(docker('image','inspect',image))
    revision=os.environ['GITHUB_SHA']
    assert re.fullmatch('[a-f0-9]{40}',revision) and info['Id']==image
    assert info['Config']['Labels']['org.opencontainers.image.revision']==revision


# The bootstrap receives two descriptors from the disposable root supervisor.
# It runs the unmodified queue entry point shipped inside the archive.
WORKER=r"""
import array,json,os,runpy,socket,stat,struct,sys
from xel_importer.engine_identity import checked_tool
assert os.geteuid()>0 and os.environ['XEL_REQUIRE_TOOL_MANIFEST']=='1'
assert checked_tool('rsync')=='/usr/bin/rsync'
with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as peer:
    peer.settimeout(20)
    peer.connect('/run/xel-handoff/control')
    assert struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]==0
    fds=array.array('i')
    data,control,flags,_=peer.recvmsg(65536,socket.CMSG_SPACE(2*fds.itemsize),socket.MSG_CMSG_CLOEXEC)
    assert not flags&(socket.MSG_TRUNC|socket.MSG_CTRUNC)
    for level,kind,payload in control:
        assert (level,kind)==(socket.SOL_SOCKET,socket.SCM_RIGHTS)
        fds.frombytes(payload)
    source,stop=fds
    assert stat.S_ISDIR(os.fstat(source).st_mode) and stat.S_ISSOCK(os.fstat(stop).st_mode)
    assert not os.get_inheritable(source) and not os.get_inheritable(stop)
    row=json.loads(data)
    assert row['state']=='/var/lib/xel-importer'
    sys.argv=['queue_mount',str(source),str(stop),data.decode()]
runpy.run_module('xel_importer.queue_mount',run_name='__main__')
"""


def handoff(peer,data,directory,read,authorized):
    rights=array.array('i',[directory,read])
    if authorized() is not True:
        raise SourceDenied('Review withdrawn during worker startup')
    if peer.sendmsg([data],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,rights)])!=len(data):
        raise NativeReleaseUnconfirmed('Incomplete worker handoff')


def abandon(container):
    # Unique disposable OCI ID, or the private generated name when create
    # failed before returning the ID. Logging cannot prevent cleanup.
    if not re.fullmatch(r'(?:[a-f0-9]{64}|xel-225-(?:worker|browser)-[a-f0-9]{32})',container):
        raise NativeReleaseUnconfirmed('Unidentified lab container')
    try:
        try:print(docker('logs','--tail','30',container,timeout=5)[-4000:],flush=True)
        except (OSError,subprocess.SubprocessError):pass
    finally:
        try:docker('rm','--force',container)
        except (OSError,subprocess.SubprocessError) as exc:
            raise NativeReleaseUnconfirmed('Lab container removal unconfirmed') from exc


class ContainerProcess:
    """Require independent OCI exit evidence before acknowledging release."""
    def __init__(self,container):
        self.container=container
        self.returncode=None
        self.waiter=subprocess.Popen(['docker','wait',container],stdout=subprocess.PIPE,text=True)

    def poll(self):
        if self.returncode is not None:return self.returncode
        if self.waiter.poll() is None:return None
        return self.wait(5)

    def wait(self,timeout):
        if self.returncode is not None:return self.returncode
        out,_=self.waiter.communicate(timeout=timeout)
        try:
            info,=json.loads(docker('inspect',self.container))
            status=info['State']
            ok=(self.waiter.returncode==0 and status['Status']=='exited' and status['Pid']==0
                and not status['Running'] and not status['OOMKilled'] and not status['Error']
                and out.strip()==str(status['ExitCode']))
            code=status['ExitCode'] if ok else 21
            if code not in (0,20):abandon(self.container)
            else:docker('rm',self.container)
        except BaseException as exc:
            self.returncode=21
            try:abandon(self.container)
            finally:raise NativeReleaseUnconfirmed('Worker exit evidence incomplete') from exc
        self.returncode=code
        print('Packaged network-none queue worker exit',code,flush=True)
        return code

    def kill(self):
        docker('kill',self.container)


def offline_launcher(image,state,mount,writer,group,jobs):
    import struct
    import tempfile
    verify_image(image)
    def start(args,env,uid,gid,directory,read,payload,authorized):
        if authorized() is not True:raise SourceDenied("Approval withdrawn before OCI startup")
        assert (uid,gid)==(writer,group) and min(uid,gid)>0
        assert payload['job'] in jobs and (payload['state'],payload['root_path'])==(str(state),str(mount))
        assert mount.is_mount() and mount.parent.name.startswith('xel-run225-cifs-')
        assert state.is_dir() and state.stat().st_uid==uid
        data=json.dumps(dict(payload,state='/var/lib/xel-importer')).encode()
        assert len(data)<=65536
        with tempfile.TemporaryDirectory(dir='/run',prefix='xel-handoff-') as path, \
                socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as listener:
            address=Path(path)/'control'
            os.chmod(path,0o711)
            listener.bind(str(address))
            os.chown(address,0,gid);os.chmod(address,0o660)
            listener.listen(1);listener.settimeout(20)
            container='xel-225-worker-'+uuid.uuid4().hex
            try:
                created=docker('create','--name',container,'--pull','never','--network','none','--read-only',
                    '--cap-drop','ALL','--security-opt','no-new-privileges','--user',f'{uid}:{gid}',
                    '--pids-limit','32','--memory','512m','--cpus','1',
                    '--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777',
                    '--mount',f'type=bind,src={state},dst=/var/lib/xel-importer',
                    '--mount',f'type=bind,src={mount},dst={mount}',
                    '--mount',f'type=bind,src={path},dst=/run/xel-handoff,readonly',
                    '--entrypoint','python',image,'-B','-c',WORKER)
                assert re.fullmatch('[a-f0-9]{64}',created)
                container=created
                docker('start',container)
                with listener.accept()[0] as peer:
                    peer.settimeout(5)
                    info,=json.loads(docker('inspect',container))
                    conf=info['HostConfig']
                    assert info['Image']==image and info['State']['Running'] and info['State']['Pid']>1
                    assert conf['NetworkMode']=='none' and conf['ReadonlyRootfs'] and not conf['Privileged']
                    assert conf['CapDrop']==['ALL'] and not conf['Devices'] and not conf['DeviceCgroupRules']
                    actual=struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                    assert actual==(info['State']['Pid'],uid,gid)
                    handoff(peer,data,directory,read,authorized)
                return ContainerProcess(container)
            except SourceDenied:
                abandon(container)
                raise
            except BaseException as exc:
                try:abandon(container)
                finally:raise NativeReleaseUnconfirmed('Packaged consumer startup unconfirmed') from exc
    return start


def launch(image,credentials,uid,gid,params,remote,env):
    verify_image(image)
    row=json.loads(params.read_text())
    mount=Path(row['root']);state=Path(row['state'])
    assert min(uid,gid)>0 and state.is_dir() and state.stat().st_uid==uid
    assert mount.is_mount() and mount.parent.name.startswith('xel-run225-cifs-')
    method=row.get('mode','D+')
    assert method in ('C','D+')
    runtime=DYNAMIC_SOCKET.parent.parent
    profile_root=PROFILE.parent
    if method=='C':
        from xel_importer.c_profile import PROFILE as guest_profile
        from xel_importer.c_authority import SOCKET
        assert row['case'] in ('full','selected','gpt','gpt-selected') and row['mounted'] and not row['restart']
        observation=guest_observation(row['record'],row['owned_image'])
        runtime=SOCKET.parent
        profile_root=guest_profile.parent
    args=['run','--pull','never','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
          '--user',f'{uid}:{gid}','--pids-limit','128','--memory','1g','--cpus','2',
          '--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=128m,mode=1777',
          '--tmpfs',f'/run/xel-recovery:rw,noexec,nosuid,nodev,size=256m,mode=0700,uid={uid},gid={gid}',
          '--mount',f'type=bind,src={state},dst=/var/lib/xel-importer',
          '--mount',f'type=bind,src={mount},dst={mount}',
          '--mount',f'type=bind,src={runtime},dst={runtime},readonly',
          '--mount',f'type=bind,src={profile_root},dst={profile_root},readonly']
    if not row['restart']:
        docker(*args,'--rm','-i','--network','none','--entrypoint','python',image,'-c',SEED,str(mount),
               'simultaneous' if row.get('slots') else 'request-access',
               data=json.dumps(credentials))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    origin=f'https://127.0.0.1:{port}'
    name='xel-225-browser-'+uuid.uuid4().hex
    # Match the existing packaged D+ browser fixture, bound only to loopback.
    try:
        web=[*args,'-d','--network','host','--name',name]
        if method=='C':
            container=docker(*web,'--entrypoint','python',image,'-B','-c',GUEST,json.dumps(observation),origin,str(port))
        else:
            container=docker(*web,image,'serve','--mode','D+',
                '--origin',origin,'--bind','127.0.0.1','--cert','/var/lib/xel-importer/cert.pem',
                '--key','/var/lib/xel-importer/key.pem')
        assert re.fullmatch('[a-f0-9]{64}',container)
    except BaseException:
        abandon(name)
        raise
    crashed=False
    try:
        info,=json.loads(docker('inspect',container))
        conf=info['HostConfig']
        assert info['Image']==image and conf['ReadonlyRootfs'] and not conf['Privileged']
        assert not conf['Devices'] and not conf['DeviceCgroupRules'] and conf['CapDrop']==['ALL']
        for _ in range(120):
            try:
                with socket.create_connection(('127.0.0.1',port),.2):break
            except OSError:time.sleep(.2)
        else:raise RuntimeError('Packaged HTTPS app did not start')
        subprocess.run([sys.executable,'-B',str(Path.cwd()/'lab_run225_package.py'),str(params),origin],
            input=json.dumps(credentials),text=True,user=uid,group=gid,extra_groups=[],
            pass_fds=() if remote is None else (remote.fileno(),),env=env,check=True,timeout=240)
        if row['case']=='crash':
            # Verified disposable web container only. Helpers and workers stay live.
            assert info['Name']=='/'+name and info['Id']==container
            docker('kill',container)
            crashed=True
    except BaseException:
        print(docker('logs','--tail','50',container)[-4000:],flush=True)
        raise
    finally:
        try:
            if not crashed:docker('stop','--time','30',container)
            code=int(docker('inspect','--format','{{.State.ExitCode}}',container))
            docker('rm',container)
        except BaseException:
            abandon(container)
            raise
        assert code in ((137,) if crashed else (0,143)),code
    print('PASS: packaged HTTPS',method,'web',row['case'],image,flush=True)


if __name__=='__main__':
    import contextlib
    import sqlite3
    from lab_run225_simultaneous import exercise
    assert os.geteuid()!=0
    params=json.loads(Path(sys.argv[1]).read_text())
    uri=(Path(params['state'])/'state.sqlite').as_uri()+'?mode=ro'
    db=SimpleNamespace(connect=lambda:contextlib.closing(sqlite3.connect(uri,uri=True)))
    app=SimpleNamespace(state=SimpleNamespace(db=db))
    passwords=json.load(sys.stdin)
    if params.get('trusted_install') and params['case'] in ('two','connected','pressure'):
        from lab_run23f_install import browser
        browser(sys.argv[2],passwords,params)
    elif params.get('trusted_install') and params['case'] in ('gpt-auto','gpt-auto-selected'):
        from lab_run225_c_browser import automatic_trial
        assert bool(passwords) is not params["restart"]
        automatic_trial(app,params,sys.argv[2],passwords)
    elif params.get('mode')=='C' or params['case'] in ('gpt','gpt-selected'):
        from lab_operator_browser import exercise_browser
        import threading
        exercise_browser(sys.argv[2],Path(params['state'])/'cert.pem',Path(params['root']),params['name'],
                         passwords,params,None,threading.Event(),threading.Event())
        with db.connect() as conn:
            job=params['job']
            if params['case']=='selected':
                assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]==1
                assert conn.execute("SELECT COUNT(*) FROM job_controls WHERE job_id=?",(job,)).fetchone()[0]==1
                assert conn.execute("SELECT COUNT(*) FROM events WHERE job_id=? AND kind='reviewed-plan'",(job,)).fetchone()[0]==1
            for kind in ('mounted-open','mounted-rsync','mounted-released'):
                assert conn.execute("SELECT COUNT(*) FROM events WHERE job_id=? AND kind=?",(job,kind)).fetchone()[0]==1
            assert not conn.execute('SELECT 1 FROM reservations').fetchone()
            rows=conn.execute("""SELECT status,source_sha256,staged_sha256,stage_ino,output_ino
                               FROM import_plan_entries WHERE job_id=? AND kind='file'""",(job,)).fetchall()
            assert len(rows)=={'gpt':8,'gpt-selected':4,'full':2,'selected':1}[params['case']]
            assert all(status=='published' and a and a==b and c and c==d for status,a,b,c,d in rows)
    else:
        outcome=exercise(sys.argv[2],passwords,params,app)
        if params['case']=='crash':assert outcome=='interrupt-live-app'
