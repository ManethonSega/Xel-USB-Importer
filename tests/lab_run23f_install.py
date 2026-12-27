"""Two read-only loops or a deleted-file fixture, in the exact installed web image."""
import contextlib
from dataclasses import asdict,replace
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import socket
import subprocess
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch


def browser(origin,passwords,params):
    from browser_smoke import navigate
    from playwright.sync_api import sync_playwright,expect
    assert os.geteuid()==10001 and params['trusted_install']
    pressure=params['case']=='pressure'
    if params['restart']:
        import sqlite3
        assert not passwords
        job=params['jobs'][0]['job']
        with sqlite3.connect((Path(params['state'])/'state.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            if params.get('substitute_for'):
                original=params['substitute_for']
                until=time.monotonic()+70
                while time.monotonic()<until:
                    if db.execute("SELECT 1 FROM events WHERE job_id=? AND kind='continuation-held'",(original,)).fetchone():
                        break
                    time.sleep(.25)
                else:raise AssertionError('No explicit refusal for replacement on the same port')
                assert not db.execute("SELECT 1 FROM jobs WHERE id=?",(job,)).fetchone()
                assert db.execute("SELECT state FROM jobs WHERE id=?",(original,)).fetchone()==('interrupted',)
                assert db.execute("SELECT COUNT(*) FROM source_events WHERE kind='once'").fetchone()[0]==2
                print('PASS: equal-size replacement held on original port without resuming or requesting a decision',flush=True)
                return
            until=time.monotonic()+(840 if pressure else 175)
            while time.monotonic()<until:
                row=db.execute('SELECT state,detail FROM jobs WHERE id=?',(job,)).fetchone()
                if row and row[0] not in ('running','queued'):break
                time.sleep(.25)
            assert row and row[0]=='completed',row
            kinds=[r[0] for r in db.execute('SELECT kind FROM events WHERE job_id=?',(job,))]
            assert 'continued-from' in kinds and 'mounted-released' in kinds and 'revalidated' in kinds,kinds
            assert db.execute("SELECT COUNT(*) FROM source_events WHERE kind='once'").fetchone()[0]==(1 if pressure else 2)
            assert not db.execute("SELECT 1 FROM reservations").fetchone()
        print('PASS: returned drive continued without a browser session or new approval',flush=True)
        return
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_context(timezone_id="UTC").new_page()
        page.goto(origin)
        page.locator('#login [name=username]').fill('operator')
        page.locator('#login [name=password]').fill(passwords['operator'])
        page.locator('#login button').click()
        page.locator('#workspace').wait_for(state='visible')
        navigate(page,'import-panel')
        def post(path,row):
            r=page.request.post(origin+'/api/'+path,data=row,
                headers={'origin':origin,'x-xel-request':'1'},timeout=340000)
            assert r.ok,(path,r.status,r.text()[:400])
            return r.json()
        rows=params['jobs']
        sources=page.request.get(origin+'/api/sources').json()['sources']
        ids={s['port']:s['id'] for s in sources}
        assert set(ids)=={r['port'] for r in rows},ids
        if pressure:
            admin=browser.new_context().new_page()
            admin.goto(origin)
            admin.locator('#login [name=username]').fill('administrator')
            admin.locator('#login [name=password]').fill(passwords['administrator'])
            admin.locator('#login button').click()
            admin.locator('#workspace').wait_for(state='visible')
            old=page.request.get(origin+'/api/import-settings').json()['min_free_bytes']
            def floor(value):
                r=admin.request.post(origin+'/api/import-settings',data=dict(min_free_bytes=value),
                                     headers={'origin':origin,'x-xel-request':'1'})
                assert r.ok,r.text()
        if params['case']=='connected':
            row,=rows
            page.locator('#once').click()
            expect(page.locator('#scan-connected')).to_be_enabled(timeout=30000)
            page.screenshot(path=str(Path(params['evidence'])/'connected.png'))
            from datetime import datetime,timezone
            begin=(int(time.time())//60+2)*60
            page.get_by_text("Schedule and free space",exact=True).click()
            page.locator("#import-schedule").fill(datetime.fromtimestamp(begin,timezone.utc).strftime("%Y-%m-%dT%H:%M"))
            def confirm(dialog):
                assert "Scheduled for" in dialog.message
                assert row['folder'] in dialog.message and row['port'] in dialog.message
                dialog.accept()
            page.once('dialog',confirm)
            with page.expect_response(lambda r:r.url==origin+'/api/recovery/connected',timeout=30000) as result:
                page.locator('#scan-connected').click()
            assert result.value.ok,result.value.text()
            assert result.value.json()['job']==row['job']
            assert time.time()<begin
            assert page.request.get(origin+'/api/jobs/'+row['job']+'/report').json()['state']=='queued'
            print('PASS: direct scan scheduled through the signed-in browser',flush=True)
        else:
            plans=[]
            for i,row in enumerate(rows):
                cid=ids[row['port']]
                body=dict(connection=cid,root='root',parts=[],name=row['name'],
                          selection=[['volume-01','DOCS']] if i else None)
                if pressure:
                    page.locator('#once').click()
                    expect(page.locator('#import-name')).to_have_value(row['name'])
                    started=time.monotonic()
                    with page.expect_response(lambda r:r.url==origin+'/api/imports/inventory',timeout=340000) as response:
                        page.locator('#inventory').click()
                    r=response.value
                    assert r.ok,(r.status,r.text()[:400])
                    listing=r.json()
                    assert listing['entry_count']==1000422,listing['volumes']
                    expect(page.locator('#source-count')).to_contain_text('of 1000423',timeout=30000)
                    page.locator('#all-files').uncheck()
                    page.locator('#source-filter').fill('RECORD-0999-0998')
                    expect(page.locator('#selection')).to_contain_text('record-0999-0998.txt',timeout=30000)
                    page.locator('#source-filter').fill('selected')
                    expect(page.locator('#source-count')).to_contain_text('of 422',timeout=30000)
                    page.get_by_role('button',name='Open volume-01 / selected',exact=True).locator('..').locator('input').check()
                    expect(page.locator('#import-scope')).to_contain_text('1 paths selected')
                    page.screenshot(path=str(Path(params['evidence'])/'million.png'))
                    body['selection']=[['volume-01','selected']]
                    print('PASS: installed inventory, tail search and browser selection',listing['entry_count'],
                          'seconds',time.monotonic()-started,flush=True)
                    conflict=Path(params['root'])/row['name']
                    with conflict.open('xb') as f:f.write(b'existing bytes')
                    test=post('imports/preflight',body)
                    assert not test['can_start'] and test['conflict'] and conflict.read_bytes()==b'existing bytes'
                    prior=conflict.with_name('preserved-marker')
                    assert not prior.exists()
                    conflict.rename(prior)
                    from datetime import datetime,timezone
                    due=time.time()+60
                    body.update(local_time=datetime.fromtimestamp(due,timezone.utc).isoformat(),timezone='UTC')
                else:
                    post('sources/decision',dict(connection=cid,decision='once'))
                    listing=post('imports/inventory',dict(body,page_size=256))
                    assert any(e['path'][-1]==('études.txt' if i else 'sample.txt') for e in listing['entries'])
                plan=post('imports/preflight',body)
                assert plan['can_start'],plan
                if pressure:assert plan['files']==321 and plan['directories']==102
                plans.append(dict(body,plan_id=plan['plan_id']))
            # Submit both requests without making a heavy multi-volume
            # job wait behind the smaller selection's mount handoff.
            for row,body in zip(rows,plans):
                assert post('imports',body)['job']==row['job']
                print('Job admitted',row['port'],flush=True)
        if pressure:
            assert time.time()<due and not conflict.exists()
            assert page.request.get(origin+'/api/imports/'+rows[0]['job']).json()['state']=='queued'
            print('PASS: approved future start queued without early output',flush=True)
            until=time.monotonic()+620
            lowered=False
            while time.monotonic()<until:
                report=page.request.get(origin+'/api/imports/'+rows[0]['job']).json()
                if report['state'] not in ('running','queued'):break
                if not lowered and any(path.is_file() for path in conflict.rglob('*')):
                    # Withdraw usable capacity through the administrator's
                    # actual free-space setting. Never fill the runner disk.
                    floor(2**55)
                    lowered=True
                time.sleep(.15)
            assert report['state']=='interrupted' and lowered,(report['state'],report['detail'])
            summary=report['transfer_summary']
            # A rename may be visible before the fsync and final receipt.
            # Check every byte independently. Only a pinned, unfinished
            # publication may be visible without being credited as retained.
            import sqlite3
            existing={p.relative_to(conflict).as_posix():p for p in conflict.rglob('*') if p.is_file()}
            expected={'volume-01/selected/file-%03d.txt'%n:str(n).encode() for n in range(320)}
            expected['volume-01/selected/'+'d/'*100+'nested']=b'deep'
            assert 0<len(existing)<321
            expected={k:hashlib.sha256(v).digest() for k,v in expected.items()}
            expected['volume-01/selected/file-319.txt']=bytes.fromhex(params['large_digest'])
            assert all(image_hash(p)==expected[key] for key,p in existing.items())
            reported={'/'.join(e['path']):e['publication']['sha256']
                      for e in report['entries'] if e['kind']=='file' and 'publication' in e}
            assert reported.keys()<=existing.keys()
            assert all(image_hash(existing[k]).hex()==v for k,v in reported.items())
            with sqlite3.connect((Path(params['state'])/'state.sqlite').as_uri()+'?mode=ro',uri=True) as db:
                records=db.execute('SELECT dest_path,status,stage_dev,stage_ino,source_sha256,staged_sha256 FROM import_plan_entries WHERE job_id=? AND kind=?',
                                   (rows[0]['job'],'file')).fetchall()
            assert len(records)==321
            durable=set()
            pending=set()
            for raw,status,dev,ino,source,staged in records:
                key='/'.join(json.loads(raw))
                if status=='published':durable.add(key)
                if status=='publishing' and key in existing:
                    p=existing[key]
                    assert (p.stat().st_dev,p.stat().st_ino)==(dev,ino)
                    assert source==staged==image_hash(p).hex()
                    pending.add(key)
            assert durable==set(reported) and set(existing)==durable|pending
            assert len(pending)<=1
            n=len(durable)
            assert summary['verified_files']==0 and summary['retained_files']==n
            assert summary['remaining_files']==321-n and 0<n<321,(summary,n)
            print('Observed',len(existing),'receipt-backed',n,'in-flight at withdrawal',len(pending),flush=True)
            assert prior.read_bytes()==b'existing bytes'
            floor(old)
            print('PASS: existing path refused, incomplete report matches published files',summary,flush=True)
        browser.close()
    # Do not keep a browser tab or a signed-in client alive during the work.
    import sqlite3
    deadline=time.monotonic()+205
    with sqlite3.connect((Path(params['state'])/'state.sqlite').as_uri()+'?mode=ro',uri=True) as db:
        while True:
            results=db.execute('SELECT id,state,detail FROM jobs').fetchall()
            if len(results)==len(rows) and all(state not in ('running','queued') for _,state,_ in results):break
            if time.monotonic()>deadline:raise RuntimeError(results)
            time.sleep(.25)
        expected={r['job']:'completed' for r in rows}
        if params['case'] in ('two','pressure'):expected[rows[0]['job']]='interrupted'
        assert {j:s for j,s,_ in results}==expected,results
        assert not db.execute('SELECT 1 FROM reservations').fetchone()
        print('PASS: installed HTTPS outcomes with browser closed',params['mode'],params['case'],flush=True)


@contextlib.contextmanager
def guest(area,state,images,target,uid,gid):
    from xel_importer import storage
    from xel_importer.c_source import GuestPolicy,verify_fd
    from xel_importer.c_authority import (Authority,AuthorityConfig,AuthorityJournal,Server,SOCKET,guest_guard_report)
    from xel_importer.c_profile import CMountedLayout,CDeploymentGrantBroker
    from xel_importer.c_mounted_service import GuestAdmission
    from xel_importer.protected_worker import ProtectedWorker
    from test_run6 import SysfsFixture
    assert guest_guard_report()['ok']
    fixture=SysfsFixture(area/'inventory')
    nodes=[]
    with contextlib.ExitStack() as cleanup:
        for i,image in enumerate(images):
            loop=Path(subprocess.check_output(['losetup','--find','--show','--read-only',str(image)],text=True).strip())
            assert re.fullmatch('/dev/loop[0-9]+',str(loop))
            path=(Path('/sys/class/block')/loop.name).resolve()
            def valid(path=path,image=image):
                return ((path/'loop/backing_file').read_text().strip()==str(image)
                        and (path/'ro').read_text().strip()=='1')
            def detach(loop=loop,valid=valid):
                assert valid()
                fd=os.open(loop,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
                os.close(fd)
                assert valid()
                subprocess.run(['losetup','--detach',str(loop)],check=True)
            cleanup.callback(detach)
            assert valid()
            if i:
                import shutil
                usb=fixture.device.with_name('1-3')
                shutil.copytree(fixture.device,usb)
                (usb/'devpath').write_text('3')
                disk=usb/fixture.disk.relative_to(fixture.device)
                disk=disk.rename(disk.with_name('sdb'))
            else:
                disk=fixture.disk
                (fixture.block/'sda').unlink()
            (fixture.block/disk.name).symlink_to(os.path.relpath(disk,fixture.block))
            for key in ('dev','diskseq','size','queue/logical_block_size'):
                (disk/key).write_text((path/key).read_text())
            nodes.append((loop,valid))
        fixture.inv.policy=GuestPolicy('0000:00:14.0',frozenset(f'usb1/{2+i}' for i in range(len(images))))
        records=[replace(r,path=str(Path('/sys')/Path(r.path).relative_to(fixture.sys))) for r in fixture.inv.scan()]
        assert len(records)==len(nodes) and all(r.eligible and r.read_only for r in records)
        def current():return all(valid() for _,valid in nodes)
        def original(r):
            assert current()
            node=nodes[records.index(r)][0]
            fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
            try:verify_fd(fd,r)
            except BaseException:os.close(fd);raise
            return fd
        def factory(r,checks,timeout,**credentials):
            assert checks(r).allowed()
            fd=original(r)
            try:return ProtectedWorker(fd,r,checks,timeout,lab_stderr=True,**credentials)
            finally:os.close(fd)
        journal_dir=area/'journal'
        journal_dir.mkdir(mode=0o700)
        fd=os.open(journal_dir,storage.DIR_FLAGS)
        cleanup.callback(os.close,fd)
        AuthorityJournal.initialize(fd)
        journal=cleanup.enter_context(AuthorityJournal(fd))
        cleanup.enter_context(patch('xel_importer.c_source.read_only_open',original))
        config=AuthorityConfig(uid,gid,65533,65533,(target,))
        with patch.dict(os.environ,{'XEL_C_DISPOSABLE_MOUNT_STATE':str(state)}):
            layout=CMountedLayout.load(config,True)
        a=Authority(config,SimpleNamespace(scan=lambda:records),SimpleNamespace(changed=lambda:False),
                    guard=current,policy_current=current,ticket=lambda:{},destination=lambda *args:False,
                    worker_factory=factory,journal=journal,grant_broker=CDeploymentGrantBroker(config),mounted_layout=layout)
        a.refresh()
        admission=GuestAdmission(a)
        cleanup.callback(admission.close)
        admission.refresh()
        rows=[]
        for r,_ in admission.slots.values():
            rec=a.current[r.epoch]
            rows.append(dict(job=r.job,port=rec.port,name=r.name,folder=r.recovery_folder,record=asdict(rec)))
        assert len(rows)==len(images)
        server=Server(SOCKET,a)
        cleanup.callback(SOCKET.unlink,missing_ok=True)
        cleanup.callback(server.server_close)
        os.chown(SOCKET,0,gid)
        SOCKET.chmod(0o660)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        cleanup.callback(thread.join,5)
        cleanup.callback(server.shutdown)
        cleanup.callback(a.stop)
        yield sorted(rows,key=lambda r:r['port'])
        assert not a.leases and not journal.holders
        if area.name=='connected':
            r=admission.review
            assert (r.epoch,r.preflight) in a.scan_releases and (r.epoch,r.job) not in a.consumed


@contextlib.contextmanager
def container(area,state,images,target,uid,gid):
    from xel_importer.dplus_authority import DYNAMIC_SOCKET
    from xel_importer.dplus_profile import PROFILE
    from xel_importer.dplus_service import MountedService
    from xel_importer.generation_journal import JournalStore
    from lab_run225_simultaneous import attachment
    from lab_run225_c_browser import observed
    journal=JournalStore(area/'journal')
    (area/'journal').mkdir(mode=0o700)
    journal.initialize()
    with contextlib.ExitStack() as stack:
        for parent in (PROFILE.parent,DYNAMIC_SOCKET.parent.parent,DYNAMIC_SOCKET.parent.parent/'slots'):
            parent.mkdir(mode=0o755)
            stack.callback(parent.rmdir)
        media=stack.enter_context(contextlib.ExitStack())
        service=MountedService(journal,uid,gid,lambda b:observed(b.request.record(),images[b.slot]))
        manager=stack.enter_context(service.open(lambda manager:None))
        manager.enable()
        obs=[media.enter_context(attachment(image,i,manager)) for i,image in enumerate(images)]
        bindings={b.request:b for b in journal.load().entries}
        profile=service.admit([(bindings[req],p) for req,p in obs],target,1)
        rows=[dict(job=r.import_review[2],name=r.import_review[0],folder=r.recovery_folder,
                   port=b.request.port,record=asdict(b.request.record())) for b,r in profile.entries]
        service.start()
        with service.serve(state,area) as results:
            yield sorted(rows,key=lambda r:r['port'])
            if area.name!='substitute':
                for task in results:task.result(timeout=30)
        workers=dict(service.workers)
        service.retire()
        for binding,review in profile.entries:
            _,preview,job=review.import_review
            expected=[preview] if area.name in ('connected','substitute') else sorted((preview,job))
            assert workers[binding.slot].receipts==expected
        assert not manager.status()['blocked'] and not journal.load().entries


def image_hash(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()


def exercise(base,mount,share,uid,gid,evidence,packaged,case,method):
    from lab_run23_install import launch
    from lab_run225_package import offline_launcher
    from lab_reviewed_loop import browser_fixture,BROWSER_FILES
    selected={'DOCS/études.txt':BROWSER_FILES['DOCS/études.txt']}
    selected.update({f'DOCS/peer-{n:03}.txt':str(n).encode() for n in range(192)})
    def verify_peer(out):
        assert [p.name for p in out.iterdir()]==['volume-01']
        v=out/'volume-01'
        assert [p.name for p in v.iterdir()]==['DOCS']
        assert {p.relative_to(v).as_posix():p.read_bytes() for p in (v/'DOCS').iterdir()}==selected
    from xel_importer import mounted_session
    from xel_importer.c_authority import Destination
    from lab_run23 import disk
    from lab_run225_c_browser import mixed_disk,check_mixed
    from xel_importer.devices import SourceDenied
    assert (os.geteuid(),uid,gid)==(0,10001,10001) and os.environ['RUNNER_ENVIRONMENT']=='github-hosted'
    assert case in ('two','connected','pressure') and method in ('C','Dplus')
    mode='C' if method=='C' else 'D+'
    area=base/case
    area.mkdir(mode=0o755)
    state=area/'state'
    state.mkdir(mode=0o700)
    os.chown(state,uid,gid)
    images=[]
    originals=[]
    for i in range(2 if case=='two' else 1):
        parent=area/('media-'+str(i))
        parent.mkdir(mode=0o755)
        image=parent/'disk.img'
        if case=='pressure':

            import tempfile
            with tempfile.TemporaryDirectory(dir='/var/tmp') as directory:
                tree=Path(directory)
                for bucket in range(1000):
                    sub=tree/f'd{bucket:04}'
                    sub.mkdir()
                    for j in range(999):
                        with (sub/f'record-{bucket:04}-{j:04}.txt').open('xb') as f:
                            if j==998:f.write(f'known:{bucket}'.encode())
                source=tree/'selected'
                source.mkdir()
                for n in range(320):(source/f'file-{n:03}.txt').write_bytes(str(n).encode())
                deep=source.joinpath(*(['d']*100))
                deep.mkdir(parents=True)
                (deep/'nested').write_bytes(b'deep')
                # Keep the source sparse, hash the full byte stream on both sides.
                big=source/'file-319.txt'
                with big.open('r+b') as f:
                    f.seek(4*1024**3+1048576-4)
                    f.write(b'TAIL')
                with image.open('xb') as f:f.truncate(6*1024**3)
                subprocess.run(['mkfs.ext4','-q','-F','-b','4096','-N','1050000','-d',str(tree),str(image)],check=True)
                subprocess.run(['debugfs','-w','-R','rmdir lost+found',str(image)],check=True,capture_output=True)
                expected={p.relative_to(source):image_hash(p) for p in source.rglob('*') if p.is_file()}
            print('Generated disposable million-entry disk',flush=True)
        elif case=='two':
            if i==0:
                image,families=mixed_disk(parent)
            else:
                with patch.dict(BROWSER_FILES,selected):
                    browser_fixture(parent,image)
        else:
            image.write_bytes(disk())
        image.chmod(0o600)
        images.append(image)
        originals.append(image_hash(image))
    target=Destination('root',str(mount),'//127.0.0.1/archive',(1,))
    supervisor=guest if mode=='C' else container
    with supervisor(area,state,images,target,uid,gid) as rows:
        params=area/'parameters.json'
        params.write_text(json.dumps(dict(record=rows[0]['record'],root=str(mount),state=str(state),
            large_digest=expected[Path('file-319.txt')].hex() if case=='pressure' else None,
            case=case,evidence=str(evidence),mounted=True,mode=mode,jobs=rows,restart=False)))
        params.chmod(0o644)
        credentials={actor:secrets.token_urlsafe(24) for actor in ('operator','administrator')}
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','HOME':pwd.getpwuid(uid).pw_dir}
        start=offline_launcher(packaged,state,mount,uid,gid,tuple(r['job'] for r in rows))
        overlap=threading.Event()
        barrier=threading.Barrier(2,action=overlap.set,timeout=95)
        def synchronized_start(*args):
            # Let the real broker finish its descriptor handoff first.
            # A timeout here follows the normal received-directory release.
            config=args[6]
            if not config['proof_only'] and not overlap.is_set():
                print('Independent mount ready',config['index'],config['proof_only'],flush=True)
                barrier.wait()
            return start(*args)
        publish=mounted_session._one_volume
        def interrupt(*args):
            publish(*args)
            config=args[4]
            if config['job']==rows[0]['job'] and not config['proof_only']:
                # Only interrupt after observing some real publications on B.
                peer=share/rows[1]['name']/'volume-01'/'DOCS'
                until=time.monotonic()+35
                while not peer.is_dir() or not any(peer.iterdir()):
                    if time.monotonic()>=until:raise AssertionError('No peer publication')
                    time.sleep(.05)
                count=len(list(peer.iterdir()))
                assert 0<count<len(selected),count
                print('Observed peer files when first source stopped',count,'of',len(selected),flush=True)
                raise SourceDenied('Simulated source interruption after a verified volume')
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(mounted_session,'start_consumer',synchronized_start if case=='two' else start))
            if case=='two':
                # Observe kernel limits while both worker handoff sockets are live.
                import lab_run225_package as package
                import struct
                original=package.handoff
                samples={}
                measured=threading.Event()
                def compare():
                    assert len(samples)==2 and len({m[0] for m in samples.values()})==2
                    assert sum(m[1] for m in samples.values())==2
                    assert sum(m[2] for m in samples.values())==1024**3
                    print('PASS: concurrent workers, aggregate kernel limits 2 CPU / 1 GiB, combined current bytes',
                          sum(m[3] for m in samples.values()),flush=True)
                    measured.set()
                ready=threading.Barrier(2,action=compare,timeout=12)
                def observe(peer,data,*args):
                    if not json.loads(data)['proof_only'] and not measured.is_set():
                        pid,_,_=struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                        group=next(line[3:] for line in Path(f'/proc/{pid}/cgroup').read_text().splitlines() if line.startswith('0::'))
                        path=Path('/sys/fs/cgroup')/group.lstrip('/')
                        quota,period=map(int,(path/'cpu.max').read_text().split())
                        samples[json.loads(data)['job']]=(group,quota/period,int((path/'memory.max').read_text()),
                                                         int((path/'memory.current').read_text()))
                        ready.wait()
                    return original(peer,data,*args)
                stack.enter_context(patch.object(package,'handoff',observe))
                stack.enter_context(patch.object(mounted_session,'_one_volume',interrupt))
            launch(packaged,credentials,uid,gid,params,None,env)
        if case=='pressure':
            output=share/rows[0]['name']
            retained={p:p.stat().st_ino for p in output.rglob('*') if p.is_file()}
            assert 0<len(retained)<321
        elif case=='two':
            assert overlap.is_set() and measured.is_set()
            output=share/rows[0]['name']
            other=share/rows[1]['name']
            verify_peer(other)
            print('PASS: peer finished all 193 selected files across interruption on first drive',flush=True)
            retained={p:p.stat().st_ino for p in (output/'volume-01').iterdir() if p.is_file()}
            assert len(retained)==2
        else:
            folder=share/rows[0]['folder']
            assert {p.name:p.read_bytes() for p in folder.iterdir()}=={
                'candidate-00000001.bin':b'Deleted but still recoverable on fixture-a\n'}
            assert not (share/rows[0]['name']).exists()
    if case=='two':
        # Reuse the port and reported geometry, change the contents. The
        # monitor must reject this inventory and preserve the original job.
        area=base/'substitute'
        area.mkdir(mode=0o755)
        swap=area/'different.img'
        with swap.open('xb') as f:f.truncate(images[0].stat().st_size)
        subprocess.run(['mkfs.ext4','-q','-F',str(swap)],check=True,timeout=40)
        swap.chmod(0o400)
        def digest(path):
            with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
        before=digest(swap)
        files={p:(p.stat().st_ino,digest(p)) for p in share.rglob('*') if p.is_file()}
        with supervisor(area,state,[swap],target,uid,gid) as replacements:
            assert replacements[0]['name']==rows[0]['name']
            params=area/'parameters.json'
            params.write_text(json.dumps(dict(record=replacements[0]['record'],root=str(mount),state=str(state),
                case=case,evidence=str(evidence),mounted=True,mode=mode,jobs=replacements,restart=True,
                substitute_for=rows[0]['job'])))
            params.chmod(0o644)
            start=offline_launcher(packaged,state,mount,uid,gid,(replacements[0]['job'],))
            with patch.object(mounted_session,'start_consumer',start):
                launch(packaged,{},uid,gid,params,None,dict(env))
        assert digest(swap)==before
        assert files=={p:(p.stat().st_ino,digest(p)) for p in share.rglob('*') if p.is_file()}
    if case in ('two','pressure'):
        area=base/'returned'
        area.mkdir(mode=0o755)
        with supervisor(area,state,images[:1],target,uid,gid) as returned:
            params=area/'parameters.json'
            params.write_text(json.dumps(dict(record=returned[0]['record'],root=str(mount),state=str(state),
                case=case,evidence=str(evidence),mounted=True,mode=mode,jobs=returned,restart=True)))
            params.chmod(0o644)
            start=offline_launcher(packaged,state,mount,uid,gid,(returned[0]['job'],))
            with patch.object(mounted_session,'start_consumer',start):
                launch(packaged,{},uid,gid,params,None,dict(env))
            if case=='pressure':
                assert [p.name for p in (output/'volume-01').iterdir()]==['selected']
                root=output/'volume-01'/'selected'
                assert {p.relative_to(root):image_hash(p) for p in root.rglob('*') if p.is_file()}==expected
                assert (root/'file-319.txt').stat().st_size==4296015872
                assert len([p for p in root.rglob('*') if p.is_dir()])==100
                print('PASS: selected 321 files including 4296015872 bytes and depth 100, every hash matched',flush=True)
                assert (share/'preserved-marker').read_bytes()==b'existing bytes'
            else:
                check_mixed(output,families,False)
                verify_peer(other)
            assert all(p.stat().st_ino==ino for p,ino in retained.items())
    assert [image_hash(p) for p in images]==originals
    print('PASS: installed',mode,case,'independent server comparison, original hashes, exclusive reopen',flush=True)
