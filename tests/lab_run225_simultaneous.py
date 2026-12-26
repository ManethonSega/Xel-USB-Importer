"""Two generated disks, two helpers, one unprivileged HTTPS app and queue."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack,contextmanager
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import select
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch
import uuid

from xel_importer import mounted_session
from xel_importer.dplus_authority import DYNAMIC_SOCKET
from xel_importer.dplus_hotplug import HostHotplugPolicy,admit
from xel_importer.dplus_profile import DeploymentReview,PROFILE
from xel_importer.dplus_mounted import serve_once
from lab_run225_dplus_mount import route
from lab_reviewed_loop import browser_fixture,browser_manifest,BROWSER_FILES
from test_dplus_hotplug import source,policy_row


def exercise(origin,passwords,params,app):
    from playwright.sync_api import sync_playwright
    with socket.socket(fileno=params['sync']) as sync,sync_playwright() as pw:
        sync.settimeout(75)
        browser=pw.chromium.launch()
        page=browser.new_context(ignore_https_errors=True).new_page()
        page.goto(origin)
        for key,value in [('username','operator'),('password',passwords['operator'])]:
            page.locator('#login [name="'+key+'"]').fill(value)
        page.locator('#login button').click()
        page.locator('#workspace').wait_for(state='visible')
        def post(path,body,deny=False):
            response=page.request.post(origin+'/api/'+path,data=body,
                headers={'origin':origin,'x-xel-request':'1'},timeout=60000)
            assert (response.status in (403,409) if deny else response.ok),(path,response.status,response.text())
            return response.json()
        rows=page.request.get(origin+'/api/sources').json()['sources']
        sources={s['port']:s['id'] for s in rows if s.get('reviewed_c_import')}
        assert len(rows)==len(sources)==len(params['slots']),rows
        requests=[]
        if params['case']=='reconnected':
            with app.state.db.connect() as conn:
                old=conn.execute('SELECT connection_id,state FROM jobs WHERE id=?',(params['paused'],)).fetchone()
                assert old[1]=='interrupted' and old[0] not in sources.values()
                assert not conn.execute('SELECT 1 FROM connections WHERE id=? AND attached=1',(old[0],)).fetchone()
            post('imports/'+params['paused']+'/resume',dict(connection=next(iter(sources.values()))),True)
        for slot in params['slots']:
            cid=sources[slot['port']]
            req=dict(connection=cid,root='root',name=slot['name'],selection=None)
            post('imports/inventory',req,True)
            post('sources/decision',dict(connection=cid,decision='once'))
            post('imports/inventory',req)
            if slot['selected']:req['selection']=[['volume-01','DOCS']]
            assert post('imports/preflight',req)['can_start']
            requests.append(req)
        for req in requests:post('imports',req)
        assert sync.recv(32)==b'mounted'
        with app.state.db.connect() as conn:
            jobs={r[0] for r in conn.execute("SELECT id FROM jobs WHERE state='running'")}
            assert jobs=={s['job'] for s in params['slots']},jobs
            assert jobs=={r[0] for r in conn.execute('SELECT job_id FROM reservations')}
        if params['pause']:post('jobs/'+params['paused']+'/action',dict(action='pause'))
        sync.sendall(b'continue')
        for slot in params['slots']:
            job=slot['job']
            deadline=time.monotonic()+120
            while True:
                report=page.request.get(origin+'/api/imports/'+job).json()
                if report['state'] not in ('running','queued'):break
                assert time.monotonic()<deadline,report['state']
                time.sleep(.25)
            paused=params['pause'] and job==params['paused']
            assert report['state']==('interrupted' if paused else 'completed'),(report.get('detail'),report['issues'])
            kinds=[e['kind'] for e in report['events']]
            assert 'mounted-open' in kinds and 'mounted-released' in kinds,kinds
            if not paused:
                assert kinds.count('mounted-rsync')==1 and report['verified_files']==(1 if slot['selected'] else 2)
            with app.state.db.connect() as conn:
                assert not conn.execute('SELECT 1 FROM reservations WHERE job_id=?',(job,)).fetchone()
                assert not conn.execute('SELECT 1 FROM source_quarantine').fetchone()
        page.screenshot(path=str(Path(params['evidence'])/(params['case']+'.png')))
        browser.close()


@contextmanager
def attachment(image,index):
    from lab_run225_c_browser import observed
    loop=Path(subprocess.check_output(['losetup','--find','--show','--read-only',str(image)],
                                    text=True,timeout=10).strip())
    assert re.fullmatch(r'/dev/loop[0-9]+',str(loop))
    path=(Path('/sys/class/block')/loop.name).resolve()
    def owned():return (path/'loop/backing_file').read_text().strip()==str(image)
    try:
        assert owned()
        port='usb1/'+str(2+index)
        host=HostHotplugPolicy.parse(policy_row(allowed_ports=[port],allowed_majors=[7],destinations={'root':[1]}))
        req,policy=admit(host,source(host_name=['sdb','sdc'][index],port=port,sysfs_path=str(path),
            dev=tuple(map(int,(path/'dev').read_text().split(':'))),diskseq=int((path/'diskseq').read_text()),
            size=int((path/'size').read_text())*512,sector=int((path/'queue/logical_block_size').read_text())))
        assert req.size==image.stat().st_size and observed(req.record(),image)
        yield req,policy
        assert observed(req.record(),image)
        os.close(os.open(loop,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK))
    finally:
        if owned():subprocess.run(['losetup','--detach',str(loop)],check=True,timeout=10)


@contextmanager
def peer(binding,policy,uid,gid):
    with ExitStack() as stack:
        folder=binding.socket_path.parent
        folder.mkdir(mode=0o755)
        stack.callback(folder.rmdir)
        os.chown(folder,binding.uid,binding.gid)
        alias=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='xel-disposable-slot-',dir='/tmp')))
        alias.chmod(0o711)
        node=alias/binding.node
        os.mknod(node,stat.S_IFBLK|0o440,os.makedev(*binding.request.dev))
        os.chown(node,0,binding.gid)
        channel,remote=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        stack.enter_context(channel);stack.enter_context(remote)
        channel.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
        channel.settimeout(140)
        command=['/usr/bin/setpriv','--no-new-privs','--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all',
                 '--clear-groups',f'--reuid={binding.uid}',f'--regid={binding.gid}',sys.executable,'-B',
                 str(Path.cwd()/'lab_run225_dplus_mount.py'),str(remote.fileno()),str(node),json.dumps(policy),
                 str(uid),'1',str(binding.slot)]
        proc=subprocess.Popen(command,pass_fds=(remote.fileno(),),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        remote.close()
        stack.callback(binding.socket_path.unlink,missing_ok=True)
        try:
            assert select.select([proc.stdout],[],[],20)[0] and proc.stdout.readline()=='ready\n'
            os.chown(binding.socket_path,binding.uid,gid);binding.socket_path.chmod(0o660)
            yield channel,proc
            proc.communicate('stop\n',timeout=15)
            assert proc.returncode==0
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=10)


def simultaneous(base,mount,share,uid,gid,evidence):
    from lab_run225_c_browser import observed
    case_root=base/'simultaneous';case_root.mkdir(mode=0o755)
    state=case_root/'state';state.mkdir(mode=0o700);os.chown(state,uid,gid)
    images=[];hashes=[];expected=[]
    for i in range(2):
        folder=case_root/str(i);folder.mkdir(mode=0o755)
        image=folder/'disposable.img'
        payload={k:v+bytes([i])*2048 for k,v in BROWSER_FILES.items()}
        with patch.dict(BROWSER_FILES,payload):browser_fixture(folder,image)
        image.chmod(0o600)
        expected.append(payload);images.append(image);hashes.append(hashlib.sha256(image.read_bytes()).digest())
    paused=None;previous=None
    for case in ('dual','pause','reconnected'):
        restart=case!='dual'
        count=1 if case=='reconnected' else 2
        area=case_root/case;area.mkdir(mode=0o755)
        with ExitStack() as stack:
            for folder in (PROFILE.parent,DYNAMIC_SOCKET.parent.parent,DYNAMIC_SOCKET.parent.parent/'slots'):
                folder.mkdir(mode=0o755)
                stack.callback(folder.rmdir)
            rows=[];policies=[];slots=[]
            parent=[mount.stat().st_dev,mount.stat().st_ino]
            for i in range(count):
                req,policy=stack.enter_context(attachment(images[i],i))
                if i==0:
                    assert req.generation!=previous
                    previous=req.generation
                name=f'dplus-{case}-{i}'
                job=uuid.uuid4().hex
                if case=='pause' and i==0:paused=job
                slots.append(dict(port=req.port,job=job,name=name,selected=bool(i)))
                row=dict(version=1,purpose='disposable-dplus-browser',request=req.row(),epoch=uuid.uuid4().hex,
                         operator=1,expires=time.time()+600,root='root',parts=[],parent=parent,image=None)
                row['import']=dict(name=name,preflight=uuid.uuid4().hex,job=job)
                policies.append(policy);rows.append(dict(slot=i,review=row))
            with PROFILE.open('x') as out:json.dump(dict(version=2,purpose='disposable-dplus-imports',slots=rows),out)
            stack.callback(PROFILE.unlink);PROFILE.chmod(0o644)
            profile=DeploymentReview.load()
            local,remote=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
            stack.enter_context(local);stack.enter_context(remote)
            local.settimeout(35)
            def overlap():
                local.sendall(b'mounted')
                assert local.recv(32)==b'continue'
                print('Confirmed simultaneous private read-only mount count',count,case,flush=True)
            barrier=threading.Barrier(count,action=overlap,timeout=45)
            original=mounted_session.receive_view
            def view(channel):
                fd,pin=original(channel)
                try:barrier.wait()
                except BaseException:os.close(fd);raise
                return fd,pin
            stack.enter_context(patch.object(mounted_session,'receive_view',view))
            tasks=[];channels=[]
            for binding,review in profile.entries:
                i=binding.slot
                channel,proc=stack.enter_context(peer(binding,policies[i],uid,gid))
                private=area/str(i);private.mkdir(mode=0o700)
                rec=binding.request.record()
                settings=dict(state=str(state),epoch=review.epoch,job=slots[i]['job'],root='root',operator=1,parts=[],
                    name=slots[i]['name'],root_path=str(mount),parent=parent,share='//127.0.0.1/archive')
                def live(p=proc,r=rec,index=i):
                    return p.poll() is None and observed(r,images[index]) and DeploymentReview.load()==profile
                tasks.append((channel,proc.pid,binding.uid,rec,route(rec),private,settings,(uid,gid),live))
                channels.append(channel)
            params=area/'parameters.json'
            params.write_text(json.dumps(dict(record=asdict(rec),root=str(mount),state=str(state),owned_image=str(images[0]),
                case=case,evidence=str(evidence),mounted=True,mode='D+',slots=slots,sync=remote.fileno(),restart=restart,
                pause=case=='pause',paused=paused)))
            params.chmod(0o644)
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','HOME':pwd.getpwuid(uid).pw_dir}
            with ThreadPoolExecutor(max_workers=count) as pool:
                results=[pool.submit(serve_once,*task) for task in tasks]
                try:
                    subprocess.run([sys.executable,'-B',str(Path.cwd()/'lab_run225_c_browser.py'),'--child',str(params)],
                        user=uid,group=gid,extra_groups=[],pass_fds=(remote.fileno(),),env=env,check=True,timeout=240)
                finally:
                    barrier.abort()
                    for channel,result in zip(channels,results):
                        if not result.done():channel.shutdown(socket.SHUT_RDWR)
                        result.result(timeout=40)
            for i,slot in enumerate(slots):
                output=share/slot['name']
                if case=='pause' and i==0:
                    assert output.is_dir() and not any(p.is_file() for p in output.rglob('*'))
                    retained=output.stat().st_ino
                else:
                    with patch.dict(BROWSER_FILES,expected[i]):
                        browser_manifest(output,'selected' if i else 'full')
                assert hashes[i]==hashlib.sha256(images[i].read_bytes()).digest()
            if case=='reconnected':
                prior=share/'dplus-pause-0'
                assert prior.stat().st_ino==retained and not any(p.is_file() for p in prior.rglob('*'))
        print('PASS: D+ ordinary simultaneous lab',case,'independent outputs, exclusive reopen and unchanged source hashes',flush=True)
