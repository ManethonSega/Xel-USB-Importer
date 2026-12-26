"""Loopback-only packaged web process, controlled by the disposable CI supervisor.

Use only the locally verified archive identity. The browser, generated loop
fixtures, helper and restricted mount supervisor stay outside the web image.
"""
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
    c.execute("INSERT INTO root_grants VALUES(1,'root')")
    c.execute('UPDATE import_settings SET min_free_bytes=0')
subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-subj','/CN=127.0.0.1',
                '-addext','subjectAltName=IP:127.0.0.1','-days','1','-keyout',str(state/'key.pem'),
                '-out',str(state/'cert.pem')],check=True,capture_output=True)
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


def launch(image,credentials,uid,gid,params,remote,env):
    verify_image(image)
    row=json.loads(params.read_text())
    mount=Path(row['root']);state=Path(row['state'])
    assert min(uid,gid)>0 and state.is_dir() and state.stat().st_uid==uid
    assert mount.is_mount() and mount.parent.name.startswith('xel-run225-cifs-')
    runtime=DYNAMIC_SOCKET.parent.parent
    args=['run','--pull','never','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges',
          '--user',f'{uid}:{gid}','--pids-limit','128','--memory','1g','--cpus','2',
          '--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=128m,mode=1777',
          '--tmpfs',f'/run/xel-recovery:rw,noexec,nosuid,nodev,size=256m,mode=0700,uid={uid},gid={gid}',
          '--mount',f'type=bind,src={state},dst=/var/lib/xel-importer',
          '--mount',f'type=bind,src={mount},dst={mount}',
          '--mount',f'type=bind,src={runtime},dst={runtime},readonly',
          '--mount',f'type=bind,src={PROFILE.parent},dst={PROFILE.parent},readonly']
    if not row['restart']:
        docker(*args,'--rm','-i','--network','none','--entrypoint','python',image,'-c',SEED,str(mount),
               data=json.dumps(credentials))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    origin=f'https://127.0.0.1:{port}'
    name='xel-225-browser-'+uuid.uuid4().hex
    # Match the existing packaged D+ browser fixture, bound only to loopback.
    container=docker(*args,'-d','--network','host','--name',name,image,'serve','--mode','D+',
        '--origin',origin,'--bind','127.0.0.1','--cert','/var/lib/xel-importer/cert.pem',
        '--key','/var/lib/xel-importer/key.pem')
    assert re.fullmatch('[a-f0-9]{64}',container)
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
            pass_fds=(remote.fileno(),),env=env,check=True,timeout=240)
    except BaseException:
        print(docker('logs','--tail','50',container)[-4000:],flush=True)
        raise
    finally:
        docker('stop','--time','30',container)
        code=int(docker('inspect','--format','{{.State.ExitCode}}',container))
        docker('rm',container)
        assert code in (0,143),code
    print('PASS: packaged HTTPS D+ web',row['case'],image,flush=True)


if __name__=='__main__':
    import contextlib
    import sqlite3
    from lab_run225_simultaneous import exercise
    assert os.geteuid()!=0
    params=json.loads(Path(sys.argv[1]).read_text())
    uri=(Path(params['state'])/'state.sqlite').as_uri()+'?mode=ro'
    db=SimpleNamespace(connect=lambda:contextlib.closing(sqlite3.connect(uri,uri=True)))
    app=SimpleNamespace(state=SimpleNamespace(db=db))
    exercise(sys.argv[2],json.load(sys.stdin),params,app)
