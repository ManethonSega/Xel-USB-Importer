"""Ordinary C profile admission, distinct from private fixture composition."""
from dataclasses import replace
from pathlib import Path
import tempfile
import os
import io
import json
import stat
import subprocess
from types import SimpleNamespace
import time
import unittest
from unittest.mock import Mock,patch

from xel_importer import auth, storage
from xel_importer.c_authority import Authority, record_token, trusted_json
from xel_importer.c_profile import CDeploymentReview, CDeploymentGrantBroker, ScopedWriterChecker, _parent
from xel_importer.c_adapter import CAdapter
from xel_importer.devices import SourceDenied
from xel_importer.app import create_app
import test_c_authority


def profile(cid, rec, **kw):
    return dict(version=1,purpose='disposable-c-browser',epoch=cid,observation=record_token(rec),
        operator=1,expires=time.time()+180,root='archive',root_path='/mnt/xel',
        source='//nas/archive',root_identity=[1,2],parts=['folder'],parent=[1,3],
        name='output',preflight='preview',job='import-job',**kw)


class CProfileTests(unittest.TestCase):
    def setUp(self):
        # Reuse the ordinary authority fixture, not a second acquisition implementation.
        self.fixture=test_c_authority.CAuthorityTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.authority=self.fixture.authority
        self.cid=self.authority.status()['sources'][0]['connection']
        self.record=self.authority.current[self.cid]
        self.row=profile(self.cid,self.record)
        self.review=CDeploymentReview.parse(self.row)
        self.broker=CDeploymentGrantBroker(self.fixture.config,loader=lambda:self.review,
                                            writer_current=lambda profile,root,uid,gid:True)
        self.authority.grant_broker=self.broker

    def test_active_renewal_never_extends_admission_or_revives_lapsed_jobs(self):
        from xel_importer.active_transfer import active, transfer_scope, pulse
        review=self.review
        with patch('time.monotonic',return_value=10) as clock:
            with transfer_scope(review):
                with patch('time.time',return_value=review.expires+1):
                    self.assertTrue(active(review))
                    self.assertEqual(CDeploymentReview.parse(self.row),review)
                    self.assertFalse(active(replace(review,name='other')))
                    with self.assertRaises(ValueError):CDeploymentReview.parse(dict(self.row,name='other'))
                    with self.assertRaises(ValueError):
                        review.ticket(review.epoch,review.job,review.operator,review.root,review.observation)
                    for tick in (30,60,90):
                        clock.return_value=tick
                        pulse(review)
                    clock.return_value=160
                    self.assertFalse(active(review))
                    with self.assertRaises(SourceDenied):pulse(review)
            self.assertFalse(active(review))
        with patch('time.time',return_value=review.expires):
            with self.assertRaises(SourceDenied),transfer_scope(review):pass

    def test_native_renewal_only_on_exact_issued_import_without_image_rights(self):
        from xel_importer.active_transfer import native_review,active,transfer_scope,pulse
        r=self.review
        self.assertIsNone(native_review(self.broker,r.epoch,r.job,r.operator,r.root))
        self.broker.issue_record(r.epoch,r.preflight,r.operator,r.root,self.fixture.config.peer_uid,self.record)
        self.assertIsNone(native_review(self.broker,r.epoch,r.preflight,r.operator,r.root))
        claim=self.broker.issue_record(r.epoch,r.job,r.operator,r.root,self.fixture.config.peer_uid,self.record)
        self.assertIsNone(native_review(self.broker,r.epoch,r.job,r.operator+1,r.root))
        self.assertEqual(native_review(self.broker,r.epoch,r.job,r.operator,r.root),r)
        with transfer_scope(r),patch('time.time',return_value=r.expires+2):
            pulse(r)
            self.assertEqual(self.broker.checks(claim),(True,True))
            self.broker.revoked.add(r.job)
            self.assertEqual(self.broker.checks(claim),(False,False))
        self.assertFalse(active(r))

    def test_renewal_survives_terminal_check_and_ends_on_close(self):
        import threading
        from types import SimpleNamespace
        from contextlib import ExitStack
        from xel_importer.active_transfer import active
        from xel_importer.mounted_session import MountedProtectedWorker
        from xel_importer.protected_worker import ProtectedWorker
        w=object.__new__(MountedProtectedWorker)
        w._review=self.review
        w.lock=threading.RLock()
        w.stop=threading.Event()
        w._config={}
        w._used=w._uncertain=False
        w._request=SimpleNamespace(method='C')
        w._mounted_fd=None
        w._writer=(10001,10001)
        w._root=None
        w._renewal=ExitStack()
        w.record=self.record
        w._active=lambda:True
        with patch('xel_importer.mounted_session.supervise'),patch.object(ProtectedWorker,'close'):
            try:
                w.transfer('a'*64,1,lambda:True)
                with patch('time.time',return_value=self.review.expires+1):
                    self.assertTrue(active(self.review))
                    self.assertEqual(CDeploymentReview.parse(self.row),self.review)
                    with self.assertRaises(SourceDenied):w.transfer('b'*64,1,lambda:True)
            finally:w.close()
        self.assertFalse(active(self.review))

    def test_mounted_dispatch_needs_profile_and_admin_opt_in(self):
        from xel_importer.c_profile import CMountedLayout
        with patch.dict(os.environ,{},clear=True):
            self.assertIsNone(CMountedLayout.load(self.fixture.config,True))
            os.environ['XEL_C_DISPOSABLE_EXT4_STATE']='/var/lib/xel-importer'
            with self.assertRaises(SourceDenied):CMountedLayout.load(self.fixture.config,False)
            os.environ['XEL_C_DISPOSABLE_EXT4_STATE']='relative'
            with self.assertRaises(SourceDenied):CMountedLayout.load(self.fixture.config,True)

    def test_mounted_paths_reject_shared_foreign_and_linked_directories(self):
        from xel_importer.c_profile import CMountedLayout
        state=Path('/state/app')
        private=Path('/run/guest/mounts')
        def info(uid,kind,mode,node):
            return SimpleNamespace(st_uid=uid,st_mode=kind|mode,st_dev=1,st_ino=node)
        root=info(0,stat.S_IFDIR,0o755,1)
        valid={state:info(123,stat.S_IFDIR,0o700,2),private:info(0,stat.S_IFDIR,0o700,3)}
        with patch.object(Path,'lstat',lambda path:valid.get(path,root)):
            self.assertEqual(CMountedLayout.identities(state,private,123),((1,2),(1,3)))
            for path,bad in ((state,info(124,stat.S_IFDIR,0o700,2)),
                             (state,info(123,stat.S_IFLNK,0o700,2)),
                             (private,info(0,stat.S_IFDIR,0o750,3)),
                             (private,info(0,stat.S_IFDIR,0o700,2)),
                             (private.parent,info(0,stat.S_IFDIR,0o777,4)),
                             (state.parent,info(123,stat.S_IFDIR,0o700,4))):
                with patch.dict(valid,{path:bad}),self.assertRaises(SourceDenied):
                    CMountedLayout.identities(state,private,123)

    def test_mounted_dispatch_uses_paired_job_and_reviewed_writer(self):
        from xel_importer.c_profile import CMountedLayout
        config=self.fixture.config
        with patch.object(CMountedLayout,'identities',return_value=('state','private')) as pins, \
                patch.dict(os.environ,XEL_C_DISPOSABLE_EXT4_STATE='/var/lib/xel-importer'), \
                patch('xel_importer.c_source.read_only_open',side_effect=lambda r:os.open('/dev/null',os.O_RDONLY)) as opened, \
                patch('xel_importer.mounted_session.MountedProtectedWorker',side_effect=lambda fd,r,checks,**kw:test_c_authority.FixtureWorker(r,checks,**kw)) as mounted:
            a=self.authority
            a.mounted_layout=CMountedLayout.load(config,True)
            pre=a.acquire(self.cid,'preview',1,'archive')
            a.release(self.cid,pre)
            mounted.assert_not_called()
            opened.assert_not_called()
            work=a.acquire(self.cid,'import-job',1,'archive')
            opened.assert_called_once_with(self.record)
            kw=mounted.call_args.kwargs
            self.assertEqual(kw['writer'],(config.peer_uid,config.peer_gid))
            self.assertEqual(kw['config'],dict(state='/var/lib/xel-importer',epoch=self.cid,job='import-job',
                root='archive',operator=1,parts=['folder'],name='output',root_path='/mnt/xel',
                parent=[1,3],share='//nas/archive'))
            self.assertEqual(kw['request'].generation,record_token(self.record))
            self.assertEqual(kw['request'].filesystem,'ext4')
            pins.return_value=('different','private')
            with self.assertRaises(SourceDenied):work.read(0,1)
            a.release(self.cid,work)

    def test_mounted_dispatch_refuses_replaced_private_state_before_open(self):
        from xel_importer.c_profile import CMountedLayout
        with patch.object(CMountedLayout,'identities',return_value=(1,2)) as pins, \
                patch.dict(os.environ,XEL_C_DISPOSABLE_EXT4_STATE='/var/lib/xel-importer'), \
                patch('xel_importer.c_source.read_only_open') as opened:
            a=self.authority
            a.mounted_layout=CMountedLayout.load(self.fixture.config,True)
            pre=a.acquire(self.cid,'preview',1,'archive')
            a.release(self.cid,pre)
            pins.return_value=(1,3)
            with self.assertRaises(SourceDenied):a.acquire(self.cid,'import-job',1,'archive')
            opened.assert_not_called()
            self.assertFalse(a.leases)

    def test_writer_close_does_not_confirm_unreaped_process(self):
        checker=ScopedWriterChecker.__new__(ScopedWriterChecker)
        checker.closed=checker.failed=False
        proc=checker.process=Mock(stdin=io.BytesIO(),stdout=io.BytesIO())
        proc.wait.side_effect=[subprocess.TimeoutExpired('checker',1),subprocess.TimeoutExpired('checker',3),0]
        with self.assertRaises(subprocess.TimeoutExpired):checker.close()
        self.assertFalse(checker.closed)
        self.assertTrue(checker.failed)
        self.assertFalse(checker.check())
        checker.close()
        self.assertTrue(checker.closed)
        self.assertEqual(proc.wait.call_count,3)
        proc.kill.assert_called_once()

    def test_unreaped_checker_blocks_completion_and_retries_release(self):
        from xel_importer.c_authority import AuthorityJournal
        with tempfile.TemporaryDirectory() as d:
            fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
            try:
                AuthorityJournal.initialize(fd)
                with AuthorityJournal(fd) as journal:
                    self.authority.journal=journal
                    self.broker.writer_current=None
                    checker=Mock()
                    checker.check.return_value=True
                    checker.close.side_effect=[subprocess.TimeoutExpired('checker',3),None]
                    with patch('xel_importer.c_profile.ScopedWriterChecker',return_value=checker):
                        worker=self.authority.acquire(self.cid,'preview',1,'archive')
                        with self.assertRaises(SourceDenied):self.authority.release(self.cid,worker)
                        self.assertTrue(worker.released)
                        self.assertEqual(self.authority.status()['busy'],1)
                        self.assertIn(self.cid,journal.holders)
                        self.assertIs(self.authority.leases[self.cid],worker)
                        self.authority.release(self.cid,worker)
                        self.assertEqual(checker.close.call_count,2)
                        self.assertEqual(self.authority.status()['busy'],0)
                        self.assertFalse(journal.holders)
            finally:os.close(fd)

    def test_preopen_source_loss_reaps_checker_or_retains_durable_holder(self):
        from xel_importer.c_authority import AuthorityJournal
        for unconfirmed in (False,True):
            with self.subTest(unconfirmed=unconfirmed):
                # Fresh authority/broker and receipt per scenario.
                fixture=test_c_authority.CAuthorityTests();fixture.setUp()
                authority=fixture.authority
                cid=authority.status()['sources'][0]['connection']
                record=authority.current[cid]
                review=CDeploymentReview.parse(profile(cid,record))
                broker=CDeploymentGrantBroker(fixture.config,loader=lambda:review)
                authority.grant_broker=broker
                checker=Mock()
                def changed():
                    fixture.inventory.scan.return_value=[]
                    return True
                checker.check.side_effect=changed
                if unconfirmed:checker.close.side_effect=subprocess.TimeoutExpired('checker',3)
                with tempfile.TemporaryDirectory() as d:
                    fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
                    try:
                        AuthorityJournal.initialize(fd)
                        with AuthorityJournal(fd) as journal:
                            authority.journal=journal
                            with patch('xel_importer.c_profile.ScopedWriterChecker',return_value=checker):
                                with self.assertRaises(SourceDenied):authority.acquire(cid,'preview',1,'archive')
                            checker.close.assert_called_once()
                            self.assertEqual(authority.status()['busy'],int(unconfirmed))
                            self.assertEqual(cid in journal.holders,unconfirmed)
                            self.assertEqual(cid in authority.leases,unconfirmed)
                    finally:os.close(fd);fixture.doCleanups()

    def test_release_of_superseded_source_does_not_close_new_source_checker(self):
        other=replace(self.record,name='sdb',path='/sys/devices/second',dev=(8,16),port='usb2/1',diskseq=99)
        self.fixture.inventory.scan.return_value=[self.record,other]
        self.authority.refresh()
        second=next(cid for cid,r in self.authority.current.items() if r==other)
        self.broker.writer_current=None
        first_checker,second_checker=Mock(),Mock()
        first_checker.check.return_value=second_checker.check.return_value=True
        with patch('xel_importer.c_profile.ScopedWriterChecker',side_effect=[first_checker,second_checker]) as factory:
            first=self.authority.acquire(self.cid,'preview',1,'archive')
            self.review=replace(CDeploymentReview.parse(profile(second,other)),preflight='preview-b',job='import-b')
            second_worker=self.authority.acquire(second,'preview-b',1,'archive')
            first_checker.close.assert_called_once()
            self.authority.release(self.cid,first)
            second_checker.close.assert_not_called()
            self.assertEqual(second_worker.read(0,1),b'x')
            self.assertEqual(factory.call_count,2)
            self.authority.release(second,second_worker)
            second_checker.close.assert_called_once()

    def test_strict_scope(self):
        for changed in ({'version':True},{'epoch':'x'*32},{'observation':'x'*64},
                        {'operator':True},{'parent':[1,True]},{'root_identity':[1,0]},
                        {'source':'/some/path'},{'root_path':'/mnt/../etc'},
                        {'parts':['..']},{'job':'preview'},{'extra':1},
                        {'expires':time.time()-1}):
            with self.subTest(changed=changed),self.assertRaises((ValueError,storage.StorageDenied)):
                CDeploymentReview.parse({**self.row,**changed})

    def test_authority_validates_once_on_each_side_of_writer_roundtrip(self):
        claim=self.broker.issue_record(self.cid,'preview',1,'archive',self.fixture.config.peer_uid,self.record)
        log=[]
        def load():
            log.append('fresh')
            return self.review
        def writer(*args):
            log.append('writer')
            return True
        self.broker.loader=load
        self.broker.writer_current=writer
        self.assertTrue(self.authority._checks(self.cid,self.record,claim).allowed())
        self.assertEqual(log,['fresh','writer','fresh'])
        def withdrawn(*args):
            self.review=replace(self.review,name='superseded')
            return True
        self.broker.writer_current=withdrawn
        self.assertFalse(self.authority._checks(self.cid,self.record,claim).allowed())
        self.assertIn('import-job',self.broker.revoked)

    def test_normal_authority_issues_both_receipts_and_denies_replay(self):
        for wrong in [(self.cid,'other',1,'archive'),(self.cid,'preview',2,'archive'),
                      (self.cid,'preview',1,'other')]:
            with self.assertRaises(SourceDenied):self.authority.acquire(*wrong)
        preflight=self.authority.acquire(self.cid,'preview',1,'archive')
        self.assertEqual(preflight.read(0,1),b'x')
        with self.assertRaises(SourceDenied):self.authority.acquire(self.cid,'import-job',1,'archive')
        self.authority.release(self.cid,preflight)
        worker=self.authority.acquire(self.cid,'import-job',1,'archive')
        self.assertEqual(worker.read(0,1),b'x')
        self.authority.release(self.cid,worker)
        with self.assertRaises(SourceDenied):self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_profile_epoch_and_digest_not_interchangeable(self):
        with self.assertRaises(SourceDenied):
            self.broker.issue_record(self.cid,'preview',1,'archive',self.fixture.config.peer_uid,
                                  replace(self.record,diskseq=self.record.diskseq+1))
        with self.assertRaises(SourceDenied):
            self.broker.issue_record('b'*32,'preview',1,'archive',self.fixture.config.peer_uid,self.record)
        self.review=replace(self.review,root_path='/mnt/other')
        with self.assertRaises(SourceDenied):self.authority.acquire(self.cid,'preview',1,'archive')

    def test_profile_revocation_and_writer_denial_never_revive(self):
        worker=self.authority.acquire(self.cid,'preview',1,'archive')
        original=self.review
        self.review=replace(original,name='different')
        with self.assertRaises(SourceDenied):worker.read(0,1)
        self.review=original
        with self.assertRaises(SourceDenied):worker.read(0,1)
        self.authority.release(self.cid,worker)
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_normal_http_profile_requires_operator_and_stays_revoked(self):
        from fastapi.testclient import TestClient
        from xel_importer.reviewed_import import ReviewedImportAdapter
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); origin="https://testserver"
            def observe(db):
                inventory=SimpleNamespace(policy=SimpleNamespace(ports={self.record.port}),
                                          scan=lambda:[self.record])
                return CAdapter(db,inventory)
            app=create_app(base/"state","C",origin)
            with app.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash("fixture-only-password"),))
            headers={"Origin":origin,"X-Xel-Request":"1"}
            current=[None]
            def load():
                if current[0] is None:raise FileNotFoundError()
                return current[0]
            with (patch.object(CAdapter,"from_guest",side_effect=observe),
                  patch.object(CDeploymentReview,"load",side_effect=load),
                  patch.object(CDeploymentReview,"authority_current",return_value=True),
                  patch.object(CDeploymentReview,"parent_pin",return_value=((1,3),1)),
                  patch.object(ReviewedImportAdapter,"_open") as opened,
                  TestClient(app,base_url=origin,headers=headers) as client):
                self.assertEqual(client.post("/api/login",json={"username":"fixture","password":"fixture-only-password"}).status_code,200)
                self.assertFalse(client.get("/api/setup").json()["reviewed_c_import"])
                current[0]=self.review
                self.assertTrue(client.get("/api/setup").json()["reviewed_c_import"])
                sources=client.get("/api/sources").json()
                self.assertFalse(sources["live_usb"])
                source,=sources["sources"]
                self.assertTrue(source["reviewed_c_import"])
                self.assertNotIn("reviewed_folder",source)
                req={"connection":source["id"],"root":"archive","parts":["folder"],"name":"output"}
                self.assertEqual(client.post("/api/imports/inventory",json=req).status_code,403)
                self.assertEqual(client.post("/api/sources/decision",json={"connection":source["id"],"decision":"once"}).status_code,200)
                self.assertNotIn("reviewed_folder",client.get("/api/sources").json()["sources"][0])
                current[0]=None
                self.assertEqual(client.post("/api/imports/inventory",json=req).status_code,409)
                current[0]=self.review
                self.assertFalse(client.get("/api/setup").json()["reviewed_c_import"])
                self.assertEqual(client.post("/api/imports/inventory",json=req).status_code,409)
                opened.assert_not_called()

    def test_standard_http_app_completes_exact_selected_job(self):
        self._selected_job()

    def test_revoke_during_final_observation_suppresses_last_page(self):
        self._selected_job(revoke=True)

    def _selected_job(self,revoke=False):
        # Controlled bytes and local destination classification only. The
        # actual authority/CIFS/browser fixture qualification is separate.
        from fastapi.testclient import TestClient
        from xel_importer.reviewed_import import ReviewedImportAdapter
        from xel_importer.native_reader import NativeEntry,NativeVolume,Slice
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);output=base/'output';target=output/'folder';target.mkdir(parents=True)
            st=output.stat();parent=target.stat()
            fd=storage.absolute_directory(target)
            try:pin=((parent.st_dev,parent.st_ino),storage.mount_id(fd))
            finally:os.close(fd)
            self.review=replace(self.review,root_identity=(st.st_dev,st.st_ino),parent=pin[0])
            payload=b'known C profile fixture bytes'
            entries=(NativeEntry(('DOCS',),'dir',0,None,None,1),
                     NativeEntry(('DOCS','é.txt'),'file',len(payload),None,None,2),
                     NativeEntry(('excluded.txt',),'file',len(payload),None,None,3))
            inventory=(NativeVolume('volume-01','Volume','ext4',entries,Slice(0,self.record.size),self.record.size),)
            receipts=[]
            class Reader:
                def __init__(self,allowed):self.fd=self;self.allowed=allowed
                def check(self):
                    if not self.allowed():raise SourceDenied('Fixture authorization revoked')
                def inventory(self):self.check();return inventory
                def read(self,volume,path,offset,length):self.check();return payload[offset:offset+length]
                def close(self):pass
            def open_reader(job,allowed):
                receipts.append(job);return Reader(allowed)
            def observe(db):
                return CAdapter(db,SimpleNamespace(policy=SimpleNamespace(ports={self.record.port}),scan=lambda:[self.record]))
            origin='https://testserver'
            app=create_app(base/'state','C',origin)
            password='fixture-only-password'
            with app.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash(password),))
                conn.execute("INSERT INTO roots VALUES('archive','Archive',?,'cifs',?,?,?)",
                             (str(output),'//nas/archive',st.st_dev,st.st_ino))
                # Separate fixture grant, not granted by the independent profile.
                conn.execute("INSERT INTO root_grants VALUES(1,'archive')")
                conn.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
            with (patch.object(CAdapter,'from_guest',side_effect=observe),
                  patch.object(CDeploymentReview,'load',return_value=self.review),
                  patch.object(CDeploymentReview,'authority_current',return_value=True),
                  patch.object(CDeploymentReview,'parent_pin',return_value=pin),
                  patch.object(storage,'validate_root'),
                  patch('xel_importer.destination_access.validate_root'),
                  patch.object(ReviewedImportAdapter,'_open',side_effect=open_reader),
                  TestClient(app,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}) as client):
                self.assertEqual(client.post('/api/login',json={'username':'fixture','password':password}).status_code,200)
                source,=client.get('/api/sources').json()['sources']
                self.assertNotIn('reviewed_folder',source)
                self.assertEqual(client.post('/api/sources/decision',json={'connection':source['id'],'decision':'once'}).status_code,200)
                self.assertEqual(client.get('/api/sources').json()['sources'][0]['reviewed_folder'],'output')
                req={'connection':source['id'],'root':'archive','parts':['folder'],'name':'output',
                     'selection':[['volume-01','DOCS']]}
                adapter=app.state.reviewed_import
                if not revoke:
                    self.assertIsNone(adapter._intent_stamp)
                    invalid=client.post('/api/imports/inventory',json=dict(req,page_size=2,cursor='f'*64))
                    self.assertEqual(invalid.status_code,403)
                    self.assertIsNone(adapter._intent_stamp)
                    self.assertEqual(receipts,[])
                result=client.post('/api/imports/inventory',json=req)
                self.assertEqual(result.status_code,200,result.text)
                full=result.json()
                self.assertIsNotNone(adapter.grant)
                with patch.object(adapter,'grant',dict(adapter.grant,grant_revocation=999)):
                    self.assertNotIn('reviewed_folder',client.get('/api/sources').json()['sources'][0])
                def page(**params):
                    return client.post('/api/imports/inventory',json={**req,'page_size':2,**params})
                self.assertEqual(page(cursor='f'*64).status_code,403)
                first=page().json()
                self.assertEqual(first['entry_count'],3)
                self.assertEqual(first['volumes'][0]['offset_bytes'],0)
                self.assertEqual(first['volumes'][0]['sector_bytes'],512)
                cursor=first['next_cursor']
                self.assertEqual(page(cursor=cursor,page_size=1).status_code,403)
                self.assertIn(page(cursor=cursor,name='wrong').status_code,(403,409))
                if revoke:
                    seen=[]
                    inspect=adapter.inspect
                    def observed(*args):
                        data=inspect(*args)
                        seen.append('read')
                        return data
                    def check():
                        if seen==['read']:
                            app.state.adapter.decide(source['id'],1,'revoke')
                            seen.append('revoked')
                        return True
                    prior=adapter._inventory_page
                    with (patch.object(adapter,'inspect',side_effect=observed),
                          patch.object(CDeploymentReview,'authority_current',side_effect=check)):
                        response=page(cursor=cursor)
                    self.assertEqual(seen,['read','revoked'])
                    self.assertEqual(response.status_code,403)
                    self.assertNotIn('entries',response.json())
                    self.assertIs(adapter._inventory_page,prior)
                    return
                last=page(cursor=cursor).json()
                self.assertEqual(last,page(cursor=cursor).json())
                self.assertEqual(first['inventory_revision'],last['inventory_revision'])
                self.assertIsNone(last['next_cursor'])
                self.assertEqual([x['path'] for x in first['entries']+last['entries']],
                                 [x['path'] for x in full['entries']])
                self.assertEqual(page().status_code,200)
                self.assertEqual(page(cursor=cursor).status_code,403)
                self.assertEqual(client.post('/api/imports',json=req).status_code,403)
                result=client.post('/api/imports/preflight',json=req)
                self.assertTrue(result.json().get('can_start'),result.text)
                first=result.json()['plan_id']
                self.assertRegex(first,'^[a-f0-9]{64}$')
                adapter=app.state.reviewed_import
                token,expiry=adapter._preview_plan
                adapter._preview_plan=(token,time.monotonic()-1)
                self.assertEqual(client.post('/api/imports',json=dict(req,plan_id=first)).status_code,403)
                self.assertEqual(client.post('/api/imports',json=req).status_code,403)
                adapter._preview_plan=(token,expiry)
                second=client.post('/api/imports/preflight',json=req).json()['plan_id']
                self.assertNotEqual(first,second)
                for bad in (dict(req,plan_id=first),dict(req,plan_id=second,selection=None),
                            dict(req,plan_id=second,parts=[]),dict(req,plan_id='0'*64)):
                    self.assertIn(client.post('/api/imports',json=bad).status_code,(403,409))
                confirmed=dict(req,plan_id=second)
                from xel_importer.importer import ImportDenied
                def unavailable(*args,**kwargs):raise ImportDenied('Simulated queue outage')
                with patch.object(app.state.jobs,'_register',side_effect=unavailable):
                    self.assertEqual(client.post('/api/imports',json=confirmed).status_code,409)
                with app.state.db.connect() as conn:
                    for table in ('jobs','reservations','job_controls','events'):
                        self.assertEqual(conn.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0)
                result=client.post('/api/imports',json=confirmed)
                self.assertEqual(result.status_code,202,result.text)
                self.assertEqual(result.json(),{'job':'import-job'})
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    report=client.get('/api/imports/import-job').json()
                    if report['state'] not in ('queued','running'):break
                    time.sleep(.025)
                self.assertEqual(report['state'],'completed',report)
                self.assertNotIn(second,json.dumps(report))
                self.assertEqual(client.post('/api/imports',json=confirmed).json(),{'job':'import-job'})
                for bad in (dict(confirmed,selection=None),dict(confirmed,plan_id=first),
                            dict(confirmed,connection='different'),dict(confirmed,timezone='UTC')):
                    self.assertIn(client.post('/api/imports',json=bad).status_code,(403,409))
                with app.state.db.connect() as conn:
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],1)
                    self.assertFalse(conn.execute("SELECT 1 FROM reservations").fetchone())
                self.assertEqual(receipts,['preview','import-job'])
                self.assertEqual((target/'output'/'volume-01'/'DOCS'/'é.txt').read_bytes(),payload)
                self.assertFalse((target/'output'/'volume-01'/'excluded.txt').exists())
                self.assertEqual(client.post('/api/imports',json=req).status_code,403)

            # A historical receipt can return an owned job ID without an
            # active profile. It cannot issue new grants or requeue the job.
            restarted=create_app(base/'state','C',origin)
            with restarted.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(2,'other',?)",(auth.password_hash(password),))
            with (patch.object(CAdapter,'from_guest',side_effect=lambda db:CAdapter(db)),
                  patch.object(CDeploymentReview,'load',side_effect=FileNotFoundError),
                  TestClient(restarted,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}) as client):
                for username in ('other','fixture'):
                    self.assertEqual(client.post('/api/login',json={'username':username,'password':password}).status_code,200)
                    result=client.post('/api/imports',json=confirmed)
                    if username=='other':self.assertIn(result.status_code,(403,409))
                    else:self.assertEqual(result.json(),{'job':'import-job'})
                with restarted.state.db.connect() as conn:
                    self.assertEqual([tuple(r) for r in conn.execute('SELECT id,state FROM jobs')],[('import-job','completed')])
                    self.assertFalse(conn.execute('SELECT 1 FROM source_grants').fetchone())
                    self.assertFalse(conn.execute('SELECT 1 FROM reservations').fetchone())

    def test_companion_receipt_cannot_be_rebound_after_preflight_release(self):
        worker=self.authority.acquire(self.cid,'preview',1,'archive')
        self.authority.release(self.cid,worker)
        self.review=replace(self.review,name='another',parent=(1,44))
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_missing_profile_between_receipts_is_sticky(self):
        worker=self.authority.acquire(self.cid,'preview',1,'archive')
        self.authority.release(self.cid,worker)
        original=self.broker.loader
        def missing():raise FileNotFoundError()
        self.broker.loader=missing
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')
        self.broker.loader=original
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_malformed_nested_json_between_receipts_is_sticky(self):
        worker=self.authority.acquire(self.cid,'preview',1,'archive')
        self.authority.release(self.cid,worker)
        original=self.broker.loader
        def corrupt():
            # Simulate trusted filesystem metadata, but use the actual JSON
            # decoder on a bounded, deeply nested malformed profile.
            with (patch.object(Path,'lstat',return_value=SimpleNamespace(st_mode=stat.S_IFDIR|0o700,st_uid=0)),
                  patch('xel_importer.c_authority.os.open',return_value=9),
                  patch('xel_importer.c_authority.os.fstat',return_value=SimpleNamespace(st_mode=stat.S_IFREG|0o600,st_uid=0,st_size=4000)),
                  patch('xel_importer.c_authority.os.fdopen',return_value=io.StringIO('['*2000+']'*2000)),
                  patch('xel_importer.c_authority.os.close')):
                return CDeploymentReview.parse(trusted_json('/etc/xel-importer/c-review/profile.json'))
        self.broker.loader=corrupt
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')
        self.broker.loader=original
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_import_cannot_be_issued_before_preflight(self):
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_parent_rewalk_detects_rename_during_authority_check(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); folder=base/'folder';folder.mkdir()
            root=base.stat();parent=folder.stat()
            identities=((root.st_dev,root.st_ino),(parent.st_dev,parent.st_ino))
            grant={'path':str(base),'kind':'cifs','source':'//nas/archive'}
            original=os.access
            def swap(*args,**kw):
                folder.rename(base/'moved')
                folder.mkdir()
                return original(*args,**kw)
            with patch.object(storage,'validate_root'),patch('xel_importer.c_profile.os.access',side_effect=swap):
                with self.assertRaises((SourceDenied,storage.StorageDenied)):
                    _parent(grant,('folder',),*identities)

    def test_wrong_parent_denied_before_open(self):
        self.broker.writer_current=lambda *args:False
        with self.assertRaises(SourceDenied):self.authority.acquire(self.cid,'preview',1,'archive')
        self.assertFalse(self.authority.leases)


if __name__=='__main__':unittest.main()
