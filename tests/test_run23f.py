"""Cross-method workflow checks using the real HTTP app and synthetic read channels."""
import contextlib
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import test_c_authority
import test_run225_c_profile
import test_run225_multi
from xel_importer import auth, storage
from xel_importer.app import create_app
from xel_importer.c_adapter import CAdapter
from xel_importer.c_profile import CDeploymentReview
from xel_importer.devices import SourceDenied
from xel_importer.dplus_adapter import _ReviewedDynamicObservation
from xel_importer.dplus_profile import DeploymentReview
from xel_importer.native_reader import NativeEntry, NativeVolume, Slice
from xel_importer.reviewed_import import ReviewedImportAdapter


@contextlib.contextmanager
def installed(method, output, reader, *, returning=False):
    origin = 'https://testserver'
    app = create_app(output.parent/'state', method, origin)
    st = output.stat()
    fd = storage.absolute_directory(output)
    try:
        pin = ((st.st_dev, st.st_ino), storage.mount_id(fd))
    finally:
        os.close(fd)
    password = 'only-for-test-23f'
    with app.state.db.connect() as conn:
        conn.execute("INSERT OR IGNORE INTO users VALUES(1,'fixture',?)", (auth.password_hash(password),))
        conn.execute("INSERT OR IGNORE INTO roots VALUES('root','Archive',?,'cifs',?,?,?)",
                     (str(output),'//nas/archive',*pin[0]))
        conn.execute("INSERT OR IGNORE INTO root_grants VALUES(1,'root')")
        conn.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        conn.execute("UPDATE performance SET slots=2 WHERE id=1")
    with contextlib.ExitStack() as stack:
        use = stack.enter_context
        use(patch.object(storage,'validate_root'))
        use(patch('xel_importer.destination_access.validate_root'))
        use(patch.object(ReviewedImportAdapter,'_open',reader))
        if method=='C':
            records = [test_c_authority.record(size=16*1024**2),test_c_authority.record(
                name='sdb',path='/sys/devices/second',dev=(8,16),port='usb2/1',reader_hint='usb2/1/1234:abcd',diskseq=99)]
            profiles=[]
            for i,rec in enumerate(records):
                row=test_run225_c_profile.profile(str(i+1)*32,rec)
                row.update(recovery_folder='lost'+str(i),root='root',parts=[],parent=list(pin[0]),root_identity=list(pin[0]),
                           name=['import','other'][i],job=['b','d'][i]*32,preflight=['a','c'][i]*32)
                if returning and i==0:row.update(epoch='7'*32,preflight='8'*32,job='9'*32,recovery_folder='resume')
                if returning=='substitute' and i==0:row.update(epoch='4'*32,preflight='5'*32,job='6'*32,recovery_folder='substitute')
                profiles.append(CDeploymentReview.parse(row))
            inv=SimpleNamespace(policy=SimpleNamespace(ports={r.port for r in records}),scan=lambda:records)
            use(patch.object(CAdapter,'from_guest',side_effect=lambda db:CAdapter(db,inv)))
            use(patch.object(CDeploymentReview,'available',return_value=tuple(profiles)))
            use(patch.object(CDeploymentReview,'authority_current',return_value=True))
            use(patch.object(CDeploymentReview,'parent_pin',return_value=pin))
        else:
            row,_=test_run225_multi.envelope()
            for item in row['slots']:
                item['review']['parent']=list(pin[0])
                item['review']['recovery_folder']='lost'+str(item['slot'])
            if returning:
                r=row['slots'][0]['review']
                r.update(epoch='7'*32,recovery_folder='resume')
                r['import'].update(preflight='8'*32,job='9'*32)
                if returning=='substitute':
                    r.update(epoch='4'*32,recovery_folder='substitute')
                    r['import'].update(preflight='5'*32,job='6'*32)
            review=test_run225_multi.load(row)
            use(patch.object(DeploymentReview,'load',return_value=review))
            use(patch.object(DeploymentReview,'parent_pin',return_value=pin))
            use(patch.object(_ReviewedDynamicObservation,'_observe_epoch',lambda o:o.required_epoch))
        client=use(TestClient(app,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}))
        result=client.post('/api/login',json={'username':'fixture','password':password})
        assert result.status_code==200,result.text
        sources=client.get('/api/sources').json()['sources']
        assert len(sources)==2,sources
        if returning:
            yield client,{}
            return
        for source in sources:
            res=client.post('/api/sources/decision',json={'connection':source['id'],'decision':'once'})
            assert res.status_code==200,res.text
        reqs={s['reviewed_folder']:dict(connection=s['id'],root='root',parts=[],name=s['reviewed_folder'])
              for s in client.get('/api/sources').json()['sources']}
        yield client,reqs


class ParallelImports(unittest.TestCase):
    def exercise(self,method):
        overlap=threading.Barrier(2,timeout=12)
        payload={'import':b'first drive','other':b'second drive'}
        def opened(adapter,job,allowed):
            data=payload[adapter.name]
            entries=tuple(NativeEntry((name,),'file',len(data),None,None,i+1)
                          for i,name in enumerate(('keep','extra')))
            if adapter.name=="other":
                from xel_importer.inventory_pages import Pages
                paged=Pages("")
                for n,e in enumerate(entries,1):paged.append(n,e)
                entries=paged.seal()
            class Reader:
                def __init__(self):
                    self.fd=self
                    self.started=False
                def check(self):
                    if not allowed():raise SourceDenied('withdrawn')
                def inventory(self):
                    self.check()
                    return (NativeVolume('volume-01','Volume','ext4',entries,
                                         Slice(0,adapter.record.size),adapter.record.size),)
                def read(self,volume,path,offset,length):
                    self.check()
                    if not self.started:
                        self.started=True
                        overlap.wait()
                    return data[offset:offset+length]
                def close(self):pass
            return Reader()
        with tempfile.TemporaryDirectory() as folder:
            output=Path(folder)/'archive'
            output.mkdir()
            with installed(method,output,opened) as (client,reqs):
                reqs['other']['selection']=[['volume-01','keep']]
                for req in reqs.values():
                    r=client.post('/api/imports/preflight',json=req)
                    self.assertTrue(r.json().get('can_start'),r.text)
                    req['plan_id']=r.json()['plan_id']
                jobs=[]
                for req in reqs.values():
                    r=client.post('/api/imports',json=req)
                    self.assertEqual(r.status_code,202,r.text)
                    jobs.append(r.json()['job'])
                for _ in range(180):
                    reports=[client.get('/api/imports/'+j).json() for j in jobs]
                    if all(r.get('state') not in ('running','queued') for r in reports):break
                    time.sleep(.1)
                self.assertEqual([r.get('state') for r in reports],['completed']*2,
                                 [r.get('detail') for r in reports])
                for name,data in payload.items():
                    dest=output/name/'volume-01'
                    self.assertEqual((dest/'keep').read_bytes(),data)
                    self.assertEqual((dest/'extra').exists(),name=='import')
                    if name=='import':self.assertEqual((dest/'extra').read_bytes(),data)
    def test_scheduled_permission_loss(self):
        from datetime import datetime,timezone
        calls=[]
        def opened(adapter,job,allowed):
            calls.append(job)
            entry=NativeEntry(('keep',),'file',3,None,None,1)
            volume=NativeVolume('volume-01','Volume','ext4',(entry,),Slice(0,adapter.record.size),adapter.record.size)
            return SimpleNamespace(inventory=lambda:(volume,),close=lambda:None)
        for method in ('C','D+'):
            with self.subTest(method=method),tempfile.TemporaryDirectory() as folder:
                output=Path(folder)/'archive'
                output.mkdir()
                calls.clear()
                with installed(method,output,opened) as (client,reqs):
                    due=datetime.fromtimestamp(time.time()+4,timezone.utc).isoformat()
                    request=dict(reqs['import'],local_time=due,timezone='UTC')
                    plan=client.post('/api/imports/preflight',json=request)
                    self.assertTrue(plan.is_success,plan.text)
                    request['plan_id']=plan.json()['plan_id']
                    immediate=dict(request,local_time=None,timezone=None)
                    self.assertFalse(client.post('/api/imports',json=immediate).is_success)
                    start=client.post('/api/imports',json=request)
                    self.assertEqual(start.status_code,202,start.text)
                    self.assertEqual(start.json(),client.post('/api/imports',json=request).json())
                    job=start.json()['job']
                    self.assertEqual(client.get('/api/imports/'+job).json()['state'],'queued')
                    denied=client.post('/api/sources/decision',json=dict(connection=request['connection'],decision='revoke'))
                    self.assertTrue(denied.is_success,denied.text)
                    for _ in range(90):
                        report=client.get('/api/imports/'+job).json()
                        if report.get('state') not in ('running','queued'):break
                        time.sleep(.1)
                    self.assertIn(report.get('state'),('interrupted','cancelled','failed'),report)
                    self.assertEqual(len(calls),1)
                    self.assertFalse(list(output.iterdir()))

    def test_guest(self):self.exercise('C')
    def test_container(self):self.exercise('D+')


class ConnectedRecovery(unittest.TestCase):
    def exercise(self,method):
        from xel_importer import raw_fixture as fat
        from xel_importer.c_client import QualificationReader
        from xel_importer.native_reader import ImageReader
        import hashlib
        import shutil
        disk=fat.whole_disk('fixture-a').ljust(16*1024**2,b'\0')
        expected=b'Deleted but still recoverable on fixture-a\n'
        before=hashlib.sha256(disk).digest()
        readers=[]
        def opened(adapter,job,allowed,*,scan=False):
            self.assertTrue(scan)
            self.assertEqual(adapter.preflight_job,job)
            channel=QualificationReader.__new__(QualificationReader)
            channel.record=adapter.record
            self.assertEqual(channel.record.size,len(disk))
            def check():
                if not allowed():raise SourceDenied('Revoked during recovery')
            def read(offset,length):
                check()
                data=disk[offset:offset+length]
                return bytes([data[0]^1])+data[1:] if job=='5'*32 and offset==0 and data else data
            channel.check=check
            channel.read=read
            channel.close=lambda:True
            readers.append(job)
            return ImageReader.authority(channel,allowed)

        # The hosted regression builds the real TSK parser. The local fallback
        # exercises channel, permission, export and report code only.
        def parser(fd,section,args,authorized,limit,**kwargs):
            self.assertTrue(authorized())
            if args[0]=='list':return b'XEL1\tfat16\nEND\t0\n'
            if args[0]=='deleted':
                return b'XEL1\tfat16\n1\t0\t5\tdeleted\t%d\t0\t0\t4c4f53542e545854\nEND\t1\n'%len(expected)
            self.assertEqual(args[0],'read-deleted')
            return fd.read(fat.cluster(5)+args[-2],args[-1])

        with tempfile.TemporaryDirectory() as folder,contextlib.ExitStack() as stack:
            native=bool(shutil.which('xel-fs-reader'))
            print('Run 23F direct recovery',method,'native parser' if native else 'simulated parser',flush=True)
            if not native:
                stack.enter_context(patch('xel_importer.native_reader._run',parser))
            output=Path(folder)/'archive'
            output.mkdir()
            first=stack.enter_context(contextlib.ExitStack())
            client,reqs=first.enter_context(installed(method,output,opened))
            target='/api/recovery/connected'
            req=dict(reqs['import'],name='lost0',confirm_healthy=True)
            self.assertEqual(client.post(target,json=dict(req,confirm_healthy=False)).status_code,409)
            dest=output/'lost0'
            dest.mkdir()
            (dest/'keep').write_bytes(b'unrelated')
            self.assertEqual(client.post(target,json=req).status_code,409)
            dest.rename(output/'preserved')
            self.assertFalse(readers)
            from xel_importer import direct_recovery
            original=direct_recovery.export
            def interrupted(*args):
                original(*args)
                raise SourceDenied('Simulated disconnection after saving one candidate')
            first.enter_context(patch.object(direct_recovery,'export',interrupted))
            from datetime import datetime,timezone
            due=datetime.fromtimestamp(time.time()+3,timezone.utc).isoformat()
            r=client.post(target,json=dict(req,local_time=due,timezone='UTC'))
            self.assertEqual(r.status_code,202,r.text)
            self.assertFalse(dest.exists())
            url='/api/jobs/'+r.json()['job']+'/report'
            for _ in range(300):
                report=client.get(url).json()
                if report.get('state') not in ('running','queued'):break
                time.sleep(.1)
            self.assertEqual(report.get('state'),'interrupted',report)
            self.assertEqual((dest/'candidate-00000001.bin').read_bytes(),expected)
            first.close()
            with installed(method,output,opened,returning='substitute') as (wrong,_):
                for _ in range(150):
                    with wrong.app.state.db.connect() as conn:
                        probe=conn.execute("SELECT state,detail FROM jobs WHERE id=?",('6'*32,)).fetchone()
                    if probe and probe[0]=='interrupted':break
                    time.sleep(.1)
                self.assertIsNotNone(probe)
                self.assertIn('signature changed',probe[1])
                self.assertFalse((output/'substitute').exists())
            client,_=stack.enter_context(installed(method,output,opened,returning=True))
            for _ in range(220):
                with client.app.state.db.connect() as conn:
                    row=conn.execute("SELECT state FROM jobs WHERE id=?",('9'*32,)).fetchone()
                if row and row[0] not in ('running','queued'):break
                time.sleep(.1)
            report=client.get('/api/jobs/'+'9'*32+'/report').json()
            self.assertEqual(report.get('state'),'completed',report)
            self.assertTrue(any(event['kind']=='continued-from' for event in report['events']))
            self.assertEqual((output/'resume'/'candidate-00000001.bin').read_bytes(),expected)
            self.assertEqual(report['saved_files'],1)
            self.assertEqual(report['candidates'],1)
            self.assertEqual((dest/'candidate-00000001.bin').read_bytes(),expected)
            self.assertEqual((output/'preserved'/'keep').read_bytes(),b'unrelated')
            self.assertEqual(len(readers),3)
            self.assertEqual(hashlib.sha256(disk).digest(),before)
            self.assertFalse(list(output.rglob('*.img')))
            if native:
                with ImageReader(disk) as saved:
                    saved.inventory()
                    lost=saved.deleted_inventory()['volume-01']
                    self.assertEqual(len(lost),1)
                    self.assertEqual(saved.read('volume-01',lost[0].path,0,len(expected),deleted=True),expected)

    def test_guest(self):self.exercise('C')
    def test_container(self):self.exercise('D+')


class RestartAndCapacity(unittest.TestCase):
    """Restart across real SQLite state and a failed page on the shared mounted path."""
    def exercise(self,method):
        from xel_importer.db import Database
        from xel_importer.mounted_import import run_mounted_import
        from xel_importer.manifest_store import ManifestStore, publication_progress
        from xel_importer.importer import ImportEngine
        import shutil
        import hashlib
        with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
            base=Path(folder)
            source=base/'source'
            target=base/'target'
            source.mkdir()
            target.mkdir(mode=0o700)
            original=base/'other-import'
            original.write_bytes(b'preserve me')
            for i in range(260):
                (source/f'f{i}').write_bytes(f'{method}-{i}'.encode())
            deep=source.joinpath(*(['d']*100))
            deep.mkdir(parents=True)
            (deep/'file').write_bytes(b'deep')
            def tree(root):
                return {p.relative_to(root):p.read_bytes() for p in root.rglob('*') if p.is_file()}
            expected=tree(source)
            def copy(src,dest,listing,*args):
                for name in listing.split(b'\0'):
                    if name:
                        path=Path(f'/proc/self/fd/{dest}')/os.fsdecode(name)
                        original=Path(f'/proc/self/fd/{src}')/os.fsdecode(name)
                        folder=Path(f'/proc/self/fd/{dest}')
                        for part in Path(os.fsdecode(name)).parts[:-1]:
                            folder/=part
                            folder.mkdir(mode=0o700,exist_ok=True)
                        if original.is_dir():path.mkdir(mode=0o700,exist_ok=True)
                        else:shutil.copy2(original,path)
            stack.enter_context(patch('xel_importer.rsync_import._run_rsync',copy))
            db=Database(base/'state')
            db.bind_mode(method)
            with db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'lab','fixture')")
            def transfer(job,prior=None):
                with db.connect() as conn:
                    conn.execute("INSERT INTO jobs VALUES(?,1,NULL,NULL,'[]','import','running',1,'pending')",(job,))
                    if prior:ImportEngine._event(conn,job,'continued-from',prior)
                stage=base/job
                stage.mkdir(mode=0o700)
                def opened(path):
                    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
                    stack.callback(os.close,fd)
                    return fd
                store=ManifestStore(db,1,job,1,hashlib.sha256(method.encode()).hexdigest(),'a'*64,lambda:True)
                def gate(rows):
                    return job=='finish' or rows[0]['ordinal']<=256
                return run_mounted_import(store,opened(source),opened(stage),opened(target),
                    'volume-01',None,lambda:True,lambda *_:True,fixture=True,
                    page_gate=gate,route=[1,'ext4',0,8192,512],prior=prior)
            with self.assertRaisesRegex(SourceDenied,'space for next batch'):
                transfer('begin')
            kept=tree(target)
            self.assertTrue(kept)
            self.assertLess(len(kept),len(expected))
            with db.connect() as conn:
                partial=publication_progress(conn,1,'begin')
                self.assertEqual(len(kept),partial['published'])
                self.assertEqual(sum(map(len,kept.values())),partial['bytes'])
                ImportEngine._event(conn,'begin','mounted-released','disposable fixture')
            db=Database(base/'state')
            db.bind_mode(method)
            db.recover()
            with db.connect() as conn:
                self.assertEqual(conn.execute("SELECT state FROM jobs WHERE id='begin'").fetchone()[0],'interrupted')
            stamps={path:(target/path).stat().st_ino for path in kept}
            transfer('finish','begin')
            self.assertEqual(tree(target),expected)
            self.assertEqual(tree(source),expected)
            self.assertEqual(original.read_bytes(),b'preserve me')
            self.assertEqual(stamps,{path:(target/path).stat().st_ino for path in kept})
    def test_guest(self):self.exercise('C')
    def test_container(self):self.exercise('D+')


class GuestBroker(unittest.TestCase):
    def test_two_holders_with_one_withdrawn_while_peer_keeps_reading(self):
        from dataclasses import replace
        from xel_importer.c_profile import CDeploymentGrantBroker
        fixture=test_c_authority.CAuthorityTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        a=fixture.authority
        a.status()
        first=next(iter(a.current.values()))
        other=replace(first,name='sdb',path='/sys/devices/second',dev=(8,16),port='usb2/1',diskseq=99)
        fixture.inventory.scan.return_value=[first,other]
        a.refresh()
        profiles=[]
        for i,(cid,record) in enumerate(a.current.items()):
            row=test_run225_c_profile.profile(cid,record)
            row.update(name='drive'+str(i),preflight='preview'+str(i),job='import'+str(i))
            profiles.append(CDeploymentReview.parse(row))
        a.grant_broker=CDeploymentGrantBroker(fixture.config,writer_current=lambda *args:True)
        with patch.object(CDeploymentReview,'available',side_effect=lambda:tuple(profiles)):
            workers=[a.acquire(p.epoch,p.preflight,1,'archive') for p in profiles]
            self.assertEqual(len(workers),2)
            drop=profiles.pop(0)
            with self.assertRaises(SourceDenied):workers[0].read(0,1)
            a.release(drop.epoch,workers[0])
            self.assertEqual(workers[1].read(0,1),b'x')
            a.release(profiles[0].epoch,workers[1])
            self.assertFalse(a.leases)


class LiveSlots(unittest.TestCase):
    def test_returning_disk_renews_only_its_own_host_slot(self):
        import json
        from test_dplus_hotplug import source,policy_row
        from xel_importer.dplus_hotplug import HostHotplugPolicy
        from xel_importer.dplus_service import MountedService
        from xel_importer.generation_journal import JournalStore
        from xel_importer.generation_controller import supervisor_session
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            root=Path(tmp)
            store=JournalStore(root,expected_uid=os.getuid())
            store.initialize()
            path=root/'profile.json'
            from xel_importer.review_session import publish_document
            stack.enter_context(patch('xel_importer.review_session.publish_document',
                                      lambda p,row,g:publish_document(p,row,os.getgid())))
            for key,value in [('D_PROFILE',path),('require_parent',lambda path:None),
                              ('destination_pin',lambda t,u:[1,2])]:
                stack.enter_context(patch('xel_importer.review_session.'+key,value))
            stack.enter_context(patch('xel_importer.dplus_profile.trusted_json',
                                      lambda p:json.loads(path.read_text())))
            service=MountedService(store,10001,10001,lambda b:True)
            service.resources=stack.enter_context(contextlib.ExitStack())
            returned=threading.Event()
            seen=[]
            class Worker:
                def __init__(self,b):
                    self.key=b
                    self.revoked=threading.Event()
                def validate(self,b):assert self.key==b
                create=start=validate
                def revoke(self):self.revoked.set()
                def stop(self,b):assert b==self.key and self.revoked.is_set()
                remove=stop
                def serve(self,state,area,target):
                    review=DeploymentReview.load()
                    seen.append(self.key.request.diskseq)
                    if self.key.request.diskseq==92:
                        while not returned.wait(.1):
                            if self.revoked.is_set():raise AssertionError('Neighbour revoked')
                        assert dict(review.entries)[self.key]==dict(DeploymentReview.load().entries)[self.key]
                    if self.key.request.diskseq==93:returned.set()
            manager=stack.enter_context(supervisor_session(store,Worker))
            service.controller=manager
            manager.enable()
            policy=HostHotplugPolicy.parse(policy_row(allowed_ports=['usb1/2','usb1/3'],destinations={'root':[1]}))
            def add(device):return manager.attach_host(lambda:(policy,device))
            b=source(host_name='sdc',port='usb1/3',dev=(8,32),diskseq=92,
                     sysfs_path=source().sysfs_path.replace('1-2','1-3').replace('sdb','sdc'))
            service.admit([add(source()),add(b)],SimpleNamespace(id='root'),1)
            service.start()
            def discover(manager,active):
                self.assertEqual([x.request.diskseq for x in active],[92])
                return [add(source(diskseq=93))]
            start=time.monotonic()
            class Stop:
                def wait(self,delay):
                    time.sleep(.1)
                    return time.monotonic()-start>8
            service.serve_live(root,root,Stop(),discover,lambda active:None)
            self.assertCountEqual(seen,[91,92,93])
            service.retire()
            self.assertFalse(store.load().entries)
