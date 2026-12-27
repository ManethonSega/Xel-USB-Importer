"""Actual HTTPS browser -> ordinary C or D+ app -> root profile -> separate peer
transport -> native reader -> real CIFS. Only the USB inventory/guest guard
is replaced by an owned read-only loop fixture. Package trials run the app
and file consumer from the archive. No physical source or external share.
"""
import contextlib
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import signal
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
import uuid

from xel_importer import auth, storage
from xel_importer.c_adapter import CAdapter
from xel_importer.c_authority import Authority, AuthorityConfig, AuthorityJournal, Destination, Server, SOCKET, record_token
from xel_importer.c_profile import CDeploymentGrantBroker, PROFILE
from xel_importer.c_source import BlockIdentity, verify_fd
from xel_importer.devices import SourceDenied
from xel_importer.protected_worker import ProtectedWorker
from xel_importer.reviewed_import import ReviewedImportAdapter
from lab_run225_cifs import cifs
from lab_reviewed_loop import browser_fixture, browser_manifest
from qualify_run18_rsync import digest


def require(ok,detail):
    if not ok:raise RuntimeError(detail)


def observed(record,image):
    path=Path(record.path)
    try:
        return ((path/'loop/backing_file').read_text().strip()==str(image)
                and (path/'ro').read_text().strip()=='1'
                and int((path/'diskseq').read_text())==record.diskseq)
    except (OSError,ValueError):return False


def initialize_lab(app,root,st,passwords):
    with app.state.db.connect() as conn:
        conn.executemany("INSERT INTO users VALUES(?,?,?)",
            [(i,actor,auth.password_hash(password)) for i,(actor,password) in enumerate(passwords.items(),1)])
        conn.execute("INSERT INTO user_roles VALUES(2,'admin')")
        conn.execute("INSERT INTO roots VALUES('root','Scoped CIFS lab',?,'cifs',?,?,?)",
                     (str(root),'//127.0.0.1/archive',st.st_dev,st.st_ino))
        conn.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")


def automatic_trial(app,params,origin,passwords):
    """Only the first process logs in. A new process must finish unattended."""
    import httpx
    job=params['job']
    if not params['restart']:
        if not params.get("trusted_install"):
            with app.state.db.connect() as conn:conn.execute("INSERT INTO root_grants VALUES(1,'root')")
        verify=False
        if params.get("trusted_install"):
            import ssl
            verify=ssl.create_default_context(cafile=os.environ["NODE_EXTRA_CA_CERTS"])
        with httpx.Client(base_url=origin,verify=verify,trust_env=False,timeout=60,
                          headers={'origin':origin,'x-xel-request':'1'}) as client:
            client.post('/api/login',json=dict(username='operator',password=passwords['operator'])).raise_for_status()
            source,=client.get('/api/sources').raise_for_status().json()['sources']
            client.post('/api/sources/decision',json=dict(connection=source['id'],decision='once')).raise_for_status()
            selection=None if params['case']=='gpt-auto' else [[f'volume-{i:02}','$ALLOC_BITMAP' if i==3 else 'sample.txt'] for i in range(1,5)]
            req=dict(connection=source['id'],root='root',parts=[],name=params['name'],selection=selection)
            plan=client.post('/api/imports/preflight',json=req).raise_for_status().json()
            assert client.post('/api/imports',json=dict(req,plan_id=plan['plan_id'])).raise_for_status().json()==dict(job=job)
    deadline=time.monotonic()+120
    while True:
        with app.state.db.connect() as conn:
            row=conn.execute('SELECT state,detail FROM jobs WHERE id=?',(job,)).fetchone()
            if row and row[0] not in ('running','queued'):break
            if time.monotonic()>deadline:
                raise RuntimeError([e[0] for e in conn.execute('SELECT kind FROM events')])
        time.sleep(.2)
    assert row[0]==('completed' if params['restart'] else 'interrupted'),tuple(row)
    with app.state.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM source_events WHERE kind='once'").fetchone()[0]==1
        assert not conn.execute('SELECT 1 FROM reservations').fetchone()
        kinds=[e[0] for e in conn.execute('SELECT kind FROM events WHERE job_id=?',(job,))]
        assert 'mounted-released' in kinds,kinds
        if params['restart']:
            assert not conn.execute('SELECT 1 FROM source_grants').fetchone()
            assert 'automatic-continuation' in kinds and 'continued-from' in kinds and kinds.count('revalidated')==4,kinds
        else:assert 'mounted-content:volume-01' in kinds and 'mounted-content:volume-02' not in kinds,kinds


def browse(params):
    # Standard create_app, no reviewed_c_lab callback. The sole source
    # discovery seam models an owned loop as the guest's observation.
    import uvicorn
    from xel_importer.app import create_app
    from lab_operator_browser import exercise_browser
    from browser_smoke import openssl
    root=Path(params['root']);state=Path(params['state']);image=Path(params['owned_image'])
    row=params['record'];row['dev']=tuple(row['dev']);row['partitions']=()
    record=BlockIdentity(**row)
    passwords={actor:secrets.token_urlsafe(24) for actor in ('operator','administrator')}
    ready=threading.Event();proceed=threading.Event()
    def observe(db):
        inventory=SimpleNamespace(policy=SimpleNamespace(ports={record.port}),
                                  scan=lambda:[record] if observed(record,image) else [])
        return CAdapter(db,inventory)
    original=ReviewedImportAdapter.read_file
    def read_at_checkpoint(self,cid,lease,volume,path,offset,length):
        if params['case']=='revoked' and tuple(path)==('DOCS','études.txt') and offset==0:
            ready.set()
            if not proceed.wait(40):raise SourceDenied('Browser revocation checkpoint timed out')
        return original(self,cid,lease,volume,path,offset,length)
    with (patch.object(CAdapter,'from_guest',side_effect=observe),
          patch.object(ReviewedImportAdapter,'read_file',read_at_checkpoint),
          socket.socket() as sock):
        sock.bind(('127.0.0.1',0))
        origin='https://127.0.0.1:'+str(sock.getsockname()[1])
        app=create_app(state,params.get('mode','C'),origin)
        st=root.stat()
        if params.get('restart'):
            with app.state.db.connect() as conn:
                assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]==2
                for actor,password in passwords.items():
                    conn.execute('UPDATE users SET password_hash=? WHERE username=?',(auth.password_hash(password),actor))
        else:
            initialize_lab(app,root,st,passwords)
        if params.get('slots') and not params.get('restart'):
            with app.state.db.connect() as conn:conn.execute("INSERT INTO root_grants VALUES(1,'root')")
        key,cert=state/'key.pem',state/'cert.pem'
        openssl('req','-x509','-newkey','rsa:2048','-nodes','-subj','/CN=127.0.0.1',
                '-addext','subjectAltName=IP:127.0.0.1','-days','1','-keyout',str(key),'-out',str(cert))
        server=uvicorn.Server(uvicorn.Config(app,ssl_keyfile=str(key),ssl_certfile=str(cert),log_level='warning'))
        thread=threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True);thread.start()
        try:
            deadline=time.monotonic()+15
            while not server.started and time.monotonic()<deadline and thread.is_alive():time.sleep(.05)
            require(server.started,'Normal C HTTPS app startup failed')
            cid=None
            if params.get('mode','C')=='C':
                source,=app.state.adapter.discover()
                cid=source.id
            if params['case'] in ('gpt-auto','gpt-auto-selected'):
                return automatic_trial(app,params,origin,passwords)
            if params.get('slots'):
                from lab_run225_simultaneous import exercise
                outcome=exercise(origin,passwords,params,app)
                if params['case']=='crash':
                    require(outcome=='interrupt-live-app' and os.geteuid()>0 and os.environ.get('GITHUB_ACTIONS')=='true',
                            'Missing disposable crash checkpoint')
                    # Only this disposable web process exits without lifespan shutdown.
                    os._exit(75)
                return outcome
            monitor=contextlib.nullcontext()
            if params.get('scale'):
                from lab_run225_scale import observe_progress
                monitor=observe_progress(app.state.db,params['job'])
            with monitor:
                exercise_browser(origin,cert,root,params['name'],passwords,params,cid,ready,proceed)
            if params['mounted']:
                with app.state.db.connect() as conn:
                    job=params['job']
                    if params['case']=='selected':
                        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]==1
                        assert conn.execute("SELECT COUNT(*) FROM job_controls WHERE job_id=?",(job,)).fetchone()[0]==1
                        assert conn.execute("SELECT COUNT(*) FROM events WHERE job_id=? AND kind='reviewed-plan'",(job,)).fetchone()[0]==1
                    require(conn.execute("SELECT COUNT(*) FROM events WHERE job_id=? AND kind='mounted-rsync'",(job,)).fetchone()[0]==1,'Missing real queue transfer evidence')
                    rows=conn.execute("SELECT * FROM import_plan_entries WHERE job_id=? AND kind='file'",(job,)).fetchall()
                    require(len(rows)==(8 if params['case']=='gpt' else 4 if params['case']=='gpt-selected' else params['scale']['files'] if params.get('scale') else 33 if params.get('comparison') else 1 if params['case'] in ('selected','second') else 4 if params['case']=='partitions' else 2) and all(
                        r['status']=='published' and r['source_sha256']==r['staged_sha256'] and
                        r['stage_ino']==r['output_ino'] for r in rows),'Mounted manifest publication evidence differs')
                    require(not conn.execute('SELECT 1 FROM reservations WHERE job_id=?',(job,)).fetchone(),'Queue reservation not retired')
                print('PASS: ordinary reserved mounted-rsync job, independent published manifest and release',flush=True)
        finally:
            proceed.set();server.should_exit=True;thread.join(30)
            require(not thread.is_alive(),'Normal C HTTPS app did not stop')


def packaged_web(packaged,state,mount,uid,gid,params,job,env,method,case):
    from lab_run225_package import launch,offline_launcher
    if os.environ.get("XEL_CLEAN_BUNDLE"):
        from lab_run23_install import launch
    from xel_importer import mounted_session
    assert json.loads(params.read_text())["mode"]==method
    credentials={actor:secrets.token_urlsafe(24) for actor in ('operator','administrator')}
    start=offline_launcher(packaged,state,mount,uid,gid,(job,))
    launched=[]
    def packaged_consumer(*args):
        worker=start(*args)
        launched.append(worker)
        return worker
    with patch.object(mounted_session,'start_consumer',packaged_consumer):
        cli=launch(packaged,credentials,uid,gid,params,None,env)
    if case.startswith("gpt-auto"):
        print("Offline consumers",method,case,len(launched),flush=True)
        require(launched and all(worker.returncode==0 for worker in launched),"Incomplete offline continuation")
        return cli
    require(len(launched)==(8 if case.startswith('gpt') else 1) and all(worker.returncode==0 for worker in launched),
            'Missing exact packaged consumer exit')
    return cli


def mixed_disk(area):
    """Four independently formatted regular files, never write to a device."""
    from lab_run225_slice_mapping import generate_filesystem
    image=area/'gpt.img'
    families=('fat16','fat32','exfat','ntfs')
    table=['label: gpt','unit: sectors']
    with tempfile.TemporaryDirectory(dir=area) as temp:
        parts=[]
        start=2048
        for family in families:
            fixture,_=generate_filesystem(Path(temp),family,family,as_path=True,pair=True)
            size=fixture.stat().st_size//512
            parts.append((start,fixture))
            table.append(f'start={start}, size={size}, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7')
            start+=size
        with image.open('xb') as disk:disk.truncate((start+2048)*512)
        subprocess.run(['sfdisk','--no-reread','--no-tell-kernel',str(image)],
                       text=True,input='\n'.join(table)+'\n',check=True,timeout=20)
        with image.open('r+b') as disk:
            for start,fixture in parts:
                disk.seek(start*512)
                with fixture.open('rb') as source:shutil.copyfileobj(source,disk)
            disk.flush()
            os.fsync(disk.fileno())
    image.chmod(0o400)
    return image,families


def check_mixed(root,families,selected):
    expected={f'volume-{i:02}':None for i in range(1,len(families)+1)}
    for i,family in enumerate(families,1):
        filename='$ALLOC_BITMAP' if family=='exfat' else 'sample.txt'
        expected[f'volume-{i:02}/'+filename]=(family+' sample').encode()
        if not selected:expected[f'volume-{i:02}/skip.txt']=(family+' excluded').encode()
    for path in root.rglob('*'):
        key=path.relative_to(root).as_posix()
        require(key in expected and not path.is_symlink(),'Unexpected GPT output '+key)
        data=expected.pop(key)
        require(path.is_dir() if data is None else path.is_file() and path.read_bytes()==data,'GPT contents differ '+key)
    require(not expected,'Missing GPT output '+repr(list(expected)))


def trial(base,mount,share,case,uid,gid,evidence,*,mounted=False,dplus=False,bench=None,scale=None,packaged=None,reconnect=None):
    clean=os.environ.get("XEL_CLEAN_BUNDLE")
    if clean:
        assert packaged and mounted and case in ("gpt","gpt-auto","gpt-auto-selected")
        from lab_run23_install import handover
    web_timeout=7200 if scale and "qualification_pair" in scale else 580 if scale else 250
    key=('dplus-' if dplus else '')+('mounted-' if mounted else '')+case
    name='browser-'+key
    area=base/(key+('-return' if reconnect else ''));area.mkdir(mode=0o755)
    state=base/key/'state'
    if not reconnect:
        state.mkdir(mode=0o700);os.chown(state,uid,gid)
    if case in ('partitions','second'):
        import struct
        from lab_reviewed_loop import BROWSER_FILES
        image=area/'partitioned.img'
        header=bytearray(512)
        header[510:]=bytes.fromhex('55aa')
        with image.open('xb') as disk:
            for n in range(2):
                directory=area/str(n)
                directory.mkdir()
                part=directory/'volume.img'
                payloads={k:(b'second:'+v if n else v) for k,v in BROWSER_FILES.items()}
                with patch.dict(BROWSER_FILES,payloads):browser_fixture(directory,part)
                start=2048+n*32768
                struct.pack_into('<B3xB3xII',header,446+n*16,0,131,start,32768)
                disk.seek(start*512)
                with part.open('rb') as src:shutil.copyfileobj(src,disk)
            disk.seek(0)
            disk.write(header)
        image.chmod(0o600)
        expected=digest(image)
        def verify():
            root=share/name
            names={str(f.relative_to(root)) for f in root.rglob('*')}
            target=set()
            for n in ([2] if case=='second' else [1,2]):
                vid=f'volume-{n:02}'
                target.update((vid,vid+'/DOCS'))
                if case!='second':target.add(vid+'/EMPTY')
                for k,v in BROWSER_FILES.items():
                    if case=='second' and not k.startswith('DOCS/'):continue
                    target.add(vid+'/'+k)
                    item=root/vid/k
                    require(not item.is_symlink() and item.read_bytes()==(b'second:'+v if n==2 else v),'Wrong partition payload')
            require(names==target,'Partition selection leaked a sibling or omitted entries')
    elif case in ('gpt-auto','gpt-auto-selected'):
        if reconnect:image,families,expected,kept=reconnect
        else:
            image,families=mixed_disk(area)
            expected=digest(image)
        def verify():
            if reconnect:
                check_mixed(share/name,families,case=='gpt-auto-selected')
                assert kept and all(p.stat().st_ino==ino for p,ino in kept.items())
                print('PASS: automatic four-volume continuation, original inodes retained',key,flush=True)
    elif case in ('gpt','gpt-selected'):
        image,families=mixed_disk(area)
        expected=digest(image)
        def verify():check_mixed(share/name,families,case=='gpt-selected')
    elif bench is None:
        image=area/'fresh-source.img'
        from lab_reviewed_loop import BROWSER_FILES
        siblings=({f'excluded-{i:03}.txt':str(i).encode() for i in range(260)}
                  if mounted and case=='selected' else {})
        with patch.dict(BROWSER_FILES,siblings):browser_fixture(area,image)
        image.chmod(0o600)
        expected=digest(image)
        def verify():browser_manifest(share/name,case)
    else:
        from run225_paired import oracle
        image,ground_truth,expected=bench
        def verify():oracle(share/name,ground_truth)
    node=Path(subprocess.check_output(['losetup','--find','--show','--read-only',str(image)],text=True,timeout=10).strip())
    require(re.fullmatch(r'/dev/loop[0-9]+',str(node)) is not None,'Unexpected disposable loop name')
    sysfs=(Path('/sys/class/block')/node.name).resolve()
    def owned():return (sysfs/'loop/backing_file').read_text().strip()==str(image)
    try:
        require(owned(),'Refusing unowned loop')
        record=BlockIdentity(node.name,str(sysfs),tuple(map(int,(sysfs/'dev').read_text().split(':'))),
            int((sysfs/'diskseq').read_text()),int((sysfs/'size').read_text())*512,
            int((sysfs/'queue/logical_block_size').read_text()),'usb1/2' if clean else 'lab-only','Disposable C loop',
            'lab-only',(),True,True,'TARGET_QUALIFICATION_REQUIRED')
        require(record.size==image.stat().st_size and observed(record,image),'Source fixture mismatch')
        raw=record
        if clean and not dplus:
            from lab_run23_install import usb_observation
            from xel_importer.c_authority import guest_guard_report
            guard=guest_guard_report()
            require(guard["ok"],"Guest prerequisites "+str(guard))
            record=usb_observation(area,raw)
            print("PASS: VM guard and automount exclusions",flush=True)
        def current():return observed(raw,image)
        if dplus:
            from lab_run225_dplus_mount import run
            cli=None
            def web(job):
                nonlocal cli
                params=area/'parameters.json'
                params.write_text(json.dumps(dict(record=asdict(record),root=str(mount),state=str(state),
                    owned_image=str(image),case=case,evidence=str(evidence),job=job,mounted=mounted,name=name,restart=bool(reconnect),mode='D+',comparison=bench is not None,scale=scale)))
                params.chmod(0o644)
                env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','HOME':pwd.getpwuid(uid).pw_dir}
                if packaged is not None:
                    cli=packaged_web(packaged,state,mount,uid,gid,params,job,env,'D+',case)
                    return
                subprocess.run([sys.executable,'-B',str(Path.cwd()/'lab_run225_c_browser.py'),'--child',str(params)],
                               user=uid,group=gid,extra_groups=[],env=env,check=True,timeout=web_timeout)
            begin=time.monotonic()
            run(area,mount,uid,gid,record,current,state,name,web,mounted=mounted)
            verify()
            fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
            try:verify_fd(fd,record)
            finally:os.close(fd)
            require(digest(image)==expected,'Original D+ fixture changed')
            if clean and case=="gpt":handover(cli,state,'D+')
            print(f'PASS: D+ capability-free authority, HTTPS, server oracle, exclusive reopen, {key}; elapsed {time.monotonic()-begin:.3f}s',flush=True)
            return
        class Inventory:
            def scan(self):return [record] if current() else []
        class Monitor:
            def changed(self):return False
        config=AuthorityConfig(uid,gid,65533,65533,(Destination('root',str(mount),'//127.0.0.1/archive',(1,)),))
        require(uid!=65533 and gid!=65533,'Separate lab worker credentials required')
        from xel_importer.c_profile import CMountedLayout
        def open_fixture(r):
            require(r==record and current(),'Independent scope denied')
            fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
            try:
                verify_fd(fd,r)
                return fd
            except BaseException:
                os.close(fd)
                raise
        def factory(r,checks,timeout,**credentials):
            require(checks(r).allowed(),'Independent scope denied')
            fd=open_fixture(r)
            try:return ProtectedWorker(fd,r,checks,timeout,lab_stderr=True,**credentials)
            finally:os.close(fd)
        journal_dir=area/'journal';journal_dir.mkdir(mode=0o700)
        journal_fd=os.open(journal_dir,storage.DIR_FLAGS)
        try:
            AuthorityJournal.initialize(journal_fd)
            # The generated loop substitutes only for a guest sd device. The
            # authority selects the mounted engine from its paired review.
            with AuthorityJournal(journal_fd) as journal, patch('xel_importer.c_source.read_only_open',open_fixture):
                require(not {'XEL_C_DISPOSABLE_EXT4_STATE','XEL_C_DISPOSABLE_MOUNT_STATE'}.intersection(os.environ),'Unexpected inherited mounted state')
                with patch.dict(os.environ,{'XEL_C_DISPOSABLE_MOUNT_STATE':str(state)} if mounted else {}):
                    layout=CMountedLayout.load(config,PROFILE.parent.exists())
                require((layout is not None)==mounted,'Wrong C deployment mode')
                broker=CDeploymentGrantBroker(config)
                authority=Authority(config,Inventory(),Monitor(),guard=current,policy_current=current,ticket=lambda:{},
                    destination=lambda *a:False,worker_factory=factory,journal=journal,grant_broker=broker,mounted_layout=layout)
                from xel_importer.review_session import guest_review
                cid=authority.status()['sources'][0]['connection']
                reviews=contextlib.ExitStack()
                server=None;thread=None;process=None
                try:
                    if mounted:
                        from xel_importer.c_mounted_service import GuestAdmission
                        admission=GuestAdmission(authority)
                        reviews.callback(admission.close)
                        admission.refresh(name=name)
                        review=admission.review
                        admission.refresh()
                        require(review is not None and admission.review==review,'Guest review rotated unexpectedly')
                    else:
                        review=reviews.enter_context(guest_review(authority,cid,config.destinations[0],1,name))
                    preflight,job=review.preflight,review.job
                    server=Server(SOCKET,authority);os.chown(SOCKET,0,gid);SOCKET.chmod(0o660)
                    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                    params=area/'parameters.json';params.write_text(json.dumps(dict(record=asdict(record),root=str(mount),
                        state=str(state),owned_image=str(image),case=case,evidence=str(evidence),job=job,mounted=mounted,name=name,restart=bool(reconnect),mode='C',comparison=bench is not None,scale=scale)))
                    params.chmod(0o644)
                    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','HOME':pwd.getpwuid(uid).pw_dir}
                    begin=time.monotonic()
                    if packaged is not None:
                        cli=packaged_web(packaged,state,mount,uid,gid,params,job,env,'C',case)
                    else:
                        process=subprocess.Popen([sys.executable,'-B',str(Path.cwd()/'lab_run225_c_browser.py'),'--child',str(params)],
                            user=uid,group=gid,extra_groups=[],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                            text=True,start_new_session=True)
                        stdout,stderr=process.communicate(timeout=web_timeout)
                        print(stdout,end='',flush=True)
                        require(process.returncode==0,'Normal C browser failed: '+stderr)
                    require(not authority.leases and not journal.holders,'Reviewed C holder not released')
                    require({(cid,preflight),(cid,job)}<=authority.consumed,'Both independent receipts must be consumed')
                    verify()
                finally:
                    if process is not None and process.poll() is None:
                        try:os.killpg(process.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                        process.communicate(timeout=10)
                    try:authority.stop()
                    finally:
                        if server is not None:
                            if thread is not None and thread.is_alive():
                                server.shutdown();thread.join(5)
                            server.server_close()
                        SOCKET.unlink(missing_ok=True)
                        reviews.close()
        finally:os.close(journal_fd)
        fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        try:verify_fd(fd,record)
        finally:os.close(fd)
        require(digest(image)==expected,'Original fixture changed')
        if clean and case=="gpt":handover(cli,state,'C')
        print(f'PASS: C app with actual root profile, peer reader, CIFS oracle, exclusive reopen and source hash, {key}; elapsed {time.monotonic()-begin:.3f}s',flush=True)
    finally:
        if owned():subprocess.run(['losetup','--detach',str(node)],check=True,timeout=10)
        else:raise RuntimeError('Refusing to detach changed loop')
        if case in ('gpt-auto','gpt-auto-selected') and not reconnect and sys.exc_info()[0] is None:
            kept={p:p.stat().st_ino for p in (share/name/'volume-01').iterdir() if p.is_file()}
            assert len(kept)==(1 if case=='gpt-auto-selected' else 2)
            trial(base,mount,share,case,uid,gid,evidence,mounted=True,dplus=dplus,
                  packaged=packaged,reconnect=(image,families,expected,kept))


@contextlib.contextmanager
def fixture_root(parent='/run'):
    prior=Path.cwd()
    root=Path(tempfile.mkdtemp(prefix='xel-run225-normal-c-',dir=parent))
    try:
        try:yield root
        finally:os.chdir(prior)
    except BaseException:
        print('Fixture teardown incomplete. Retaining generated backing for disposable runner teardown.',flush=True)
        raise
    else:shutil.rmtree(root)


def main(evidence,pair=None,scale_case=None,packaged=None):
    require(os.geteuid()==0 and os.environ.get('CI')=='true' and os.environ.get('GITHUB_ACTIONS')=='true'
            and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','Dedicated disposable GitHub runner only')
    uid=int(os.environ['SUDO_UID']);gid=int(os.environ['SUDO_GID'])
    require(uid>0 and gid>0,'Root browser prohibited')
    require(evidence.is_dir() and evidence.stat().st_uid==uid,'Require existing runner-owned evidence directory')
    require(not PROFILE.parent.parent.exists() and not SOCKET.parent.exists(),'Refusing to reuse local C service state')
    with contextlib.ExitStack() as cleanup:
        for directory in (PROFILE.parent.parent,PROFILE.parent,SOCKET.parent):
            directory.mkdir(mode=0o755)
            cleanup.callback(directory.rmdir)
        private=SOCKET.parent/'mounts'
        private.mkdir(mode=0o700)
        cleanup.callback(private.rmdir)
        with fixture_root() as base:
            base.chmod(0o755)
            modules=base/'code';modules.mkdir(mode=0o755)
            runtime=Path(auth.__file__).resolve().parent
            if packaged is not None:
                from xel_importer import ntfs_probe
                from functools import partial
                cleanup.enter_context(patch.object(ntfs_probe,'live_marker',partial(ntfs_probe.live_marker,image=packaged)))
                staged=Path(os.environ['XEL_LAB_OFFLINE_ROOT'])/'xel_importer'
                require(runtime==staged and runtime!=Path(__file__).resolve().parents[1]/'xel_importer',
                        'Refusing host code outside the staged offline image')
                from xel_importer import generation_controller, dplus_mounted, mount_worker, c_authority
                for unit in (generation_controller,dplus_mounted,mount_worker,c_authority):
                    require(Path(unit.__file__).resolve().parent==runtime,'Unexpected supervisor module')
                print('PASS: C and D+ broker, supervisor and peer sources come from the offline image',flush=True)
            shutil.copytree(runtime,modules/'xel_importer',ignore=shutil.ignore_patterns('__pycache__'))
            for name in ('lab_run23f_install.py','lab_run23.py','lab_run225_slice_mapping.py','lab_run225_profile.py','lab_run225_package.py','lab_run225_scale.py','lab_run225_inventory_scale.py','lab_run225_simultaneous.py','run225_paired.py','qualify_run18_rsync.py','lab_run225_dplus_mount.py','test_dplus_hotplug.py','lab_run225_c_browser.py','lab_run225_cifs.py','lab_reviewed_loop.py','lab_operator_browser.py','browser_smoke.py'):
                shutil.copyfile(Path(__file__).with_name(name),modules/name)
            # All worker identities can traverse the root-owned immutable code.
            os.chdir(modules);os.environ['PYTHONPATH']=str(modules)
            with cifs(c_profile_scope=True,writer=(uid,gid),disk_backed=bool(scale_case or os.environ.get("XEL_CLEAN_BUNDLE"))) as (mount,share):
                if os.environ.get("XEL_CLEAN_BUNDLE"):
                    from xel_importer import mounted_session
                    target=os.environ.get('XEL_CLEAN_CASE','gpt')
                    if target in ('two','connected','pressure'):
                        from lab_run23f_install import exercise
                        exercise(base,mount,share,uid,gid,evidence,packaged,target,os.environ['XEL_CLEAN_METHOD'])
                        return
                    assert target in ('gpt','gpt-auto','gpt-auto-selected')
                    original=mounted_session._one_volume
                    def interrupt(*args):
                        original(*args)
                        if not args[4]['proof_only'] and not faults:
                            faults.append(True)
                            raise SourceDenied('Simulated interruption after verified volume')
                    methods={"C":(False,),"Dplus":(True,),"both":(False,True)}
                    for direct in methods[os.environ.get("XEL_CLEAN_METHOD","both")]:
                        faults=[]
                        with patch.object(mounted_session,'_one_volume',original if target=='gpt' else interrupt):
                            trial(base,mount,share,target,uid,gid,evidence,mounted=True,dplus=direct,packaged=packaged)
                        assert bool(faults)==(target!='gpt')
                    return
                if not scale_case and not pair:
                    from xel_importer import mounted_session
                    original=mounted_session._one_volume
                    def trace_part(fd,record,part,*args):
                        print('Starting private volume',part.method,part.filesystem,part.scope,flush=True)
                        try:return original(fd,record,part,*args)
                        except Exception as error:
                            print('Generated volume interrupted',part.filesystem,type(error).__name__,str(error),flush=True)
                            raise
                    cleanup.enter_context(patch.object(mounted_session,'_one_volume',trace_part))
                    for direct in (False,True):
                        if packaged is None:
                            faults=[]
                            def cut_after_first(*args):
                                trace_part(*args)
                                if not args[4]['proof_only'] and not faults:
                                    faults.append(True)
                                    raise SourceDenied('Simulated interruption after verified volume')
                            for auto_case in ('gpt-auto','gpt-auto-selected'):
                                faults.clear()
                                with patch.object(mounted_session,'_one_volume',cut_after_first):
                                    trial(base,mount,share,auto_case,uid,gid,evidence,mounted=True,dplus=direct)
                                assert faults
                        for case in ('gpt','gpt-selected'):
                            trial(base,mount,share,case,uid,gid,evidence,mounted=True,dplus=direct,packaged=packaged)
                if packaged is not None:
                    from lab_run225_simultaneous import simultaneous
                    simultaneous(base,mount,share,uid,gid,evidence,image_id=packaged)
                    for case in ('full','selected'):
                        trial(base,mount,share,case,uid,gid,evidence,mounted=True,packaged=packaged)
                    return
                if scale_case:
                    if scale_case[1]=="mounted-eco":
                        from lab_run225_eco import run
                    else:
                        from lab_run225_scale import run
                    return run(trial,base,mount,share,uid,gid,evidence,*scale_case)
                if pair:
                    from run225_paired import paired
                    return paired(trial,base,mount,share,uid,gid,evidence,*pair)
                from lab_run225_simultaneous import simultaneous
                for direct in (False,True):
                    for case in ('partitions','second'):
                        trial(base,mount,share,case,uid,gid,evidence,mounted=True,dplus=direct)
                simultaneous(base,mount,share,uid,gid,evidence)
                for case in ('full','selected'):
                    trial(base,mount,share,case,uid,gid,evidence,mounted=True,dplus=True)
                for case in ('full','selected'):
                    trial(base,mount,share,case,uid,gid,evidence,mounted=True)
                for case in ('full','selected','revoked'):
                    trial(base,mount,share,case,uid,gid,evidence)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--child':
        hook=contextlib.nullcontext()
        if os.environ.get('XEL_LAB_PROFILE')=='1':
            from lab_run225_profile import worker_profile
            hook=worker_profile()
        with hook:browse(json.loads(Path(sys.argv[2]).read_text()))
    elif len(sys.argv)==4 and sys.argv[1]=='--packaged':
        main(Path(sys.argv[2]).absolute(),packaged=sys.argv[3])
    elif len(sys.argv)==5 and sys.argv[1]=='--scale':
        main(Path(sys.argv[2]).absolute(),scale_case=(sys.argv[3],sys.argv[4]))
    elif len(sys.argv)==5 and sys.argv[1]=='--pair':
        main(Path(sys.argv[2]).absolute(),(sys.argv[3],int(sys.argv[4])))
    elif len(sys.argv)==2:main(Path(sys.argv[1]).absolute())
    else:raise SystemExit(2)
