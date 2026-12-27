"""Automatic successor admission and per-volume publication on generated media."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_import import run_mounted_import


class VolumeRecovery(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base=Path(work.name)
        self.db=Database(self.base/'state')
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            for job in ['one','two','three']:
                conn.execute("INSERT INTO jobs VALUES(?,1,NULL,NULL,'[]','import','running',1,'pending')",(job,))
        for i in (1,2,3):
            src=self.base/f'source{i}'
            src.mkdir()
            for name in ('a','b'):
                (src/name).write_bytes((name+str(i)).encode())
            (self.base/f'out{i}').mkdir(mode=0o700)

    def transfer(self,job,i,prior=None,cut=False,*,multiple=True):
        stage=self.base/f'{job}-{i}'
        stage.mkdir(mode=0o700)
        fds=[]
        for path in (self.base/f'source{i}',stage,self.base/f'out{i}'):
            fd=os.open(path,os.O_DIRECTORY|os.O_RDONLY)
            self.addCleanup(os.close,fd)
            fds.append(fd)
        store=ManifestStore(self.db,1,job,i,'a'*64,'b'*64,lambda:True)
        from xel_importer.verified_publish import publish_staged_file
        from xel_importer.mounted_continuation import bind_volume
        if multiple:bind_volume(store,fds[0],[i,'ext4',i*8192,8192,512],f'volume-{i:02}',None,'ext4',None,prior,fixture=True)
        def publish(*args,**kwargs):
            publish_staged_file(*args,**kwargs)
            if cut:raise SourceDenied('simulated disconnect')
        def copy(src,dest,listing,*args):
            import shutil
            for name in listing.split(b'\0'):
                if name:shutil.copy2(f'/proc/self/fd/{src}/'+name.decode(),f'/proc/self/fd/{dest}/'+name.decode())
        with patch('xel_importer.rsync_import._run_rsync',copy),patch('xel_importer.mounted_import.publish_staged_file',publish):
            return run_mounted_import(store,*fds,f'volume-{i:02}',None,lambda:True,lambda *_:True,
                fixture=True,route=[i,'ext4',i*8192,8192,512],prior=prior,multiple=multiple)

    def interrupt(self,job,successor):
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET state='interrupted' WHERE id=?",(job,))
            for j,kind,detail in [(job,'mounted-released',''),(successor,'continued-from',job)]:
                conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,1)",(j,kind,detail))

    def test_explicit_restart_is_eligible_for_the_next_interruption(self):
        from xel_importer.auto_resume import waiting
        with self.assertRaises(SourceDenied):self.transfer('one',1,cut=True,multiple=False)
        self.interrupt('one','two')
        with self.db.connect() as conn:
            conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES('one','control','stop',1)")
        with self.assertRaises(SourceDenied):self.transfer('two',1,'one',cut=True,multiple=False)
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET state='interrupted' WHERE id='two'")
            self.assertFalse(waiting(conn,'one'))
            self.assertTrue(waiting(conn,'two'))

    def test_completed_partial_and_new_volume_across_two_reconnects(self):
        from xel_importer.mounted_continuation import bind_volume
        source=os.open(self.base/'source3',os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,source)
        store=ManifestStore(self.db,1,'one',3,'a'*64,'b'*64,lambda:True)
        bind_volume(store,source,[3,'ext4',24576,8192,512],'volume-03',None,'ext4',None,None,fixture=True)
        self.transfer('one',1)
        with self.assertRaisesRegex(SourceDenied,'simulated disconnect'):self.transfer('one',2,cut=True)
        kept={path:path.stat().st_ino for path in self.base.glob('out*/*')}
        self.assertEqual(len(kept),3)
        self.interrupt('one','two')
        self.transfer('two',1,'one')
        self.interrupt('two','three')
        for i in (1,2,3):
            self.transfer('three',i,'two')
            for name in ('a','b'):
                path=self.base/f'out{i}'/name
                self.assertEqual(path.read_bytes(),(name+str(i)).encode())
                if path in kept:self.assertEqual(path.stat().st_ino,kept[path])

    def test_changed_prior_volume_or_output_stops(self):
        for i in (1,2):self.transfer('one',i)
        self.interrupt('one','two')
        for i,where in [(1,'source'),(2,'out')]:
            path=self.base/f'{where}{i}'/'a'
            stamp=path.stat()
            path.write_bytes(b'xx')
            os.utime(path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
            with self.assertRaises(SourceDenied):self.transfer('two',i,'one')
            self.assertEqual(path.read_bytes(),b'xx')

    def test_unreached_partition_content_change_is_refused(self):
        from xel_importer.mounted_continuation import bind_volume
        source=os.open(self.base/'source3',os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,source)
        store=ManifestStore(self.db,1,'one',3,'a'*64,'b'*64,lambda:True)
        bind_volume(store,source,[3,'ext4',24576,8192,512],'volume-03',None,'ext4',None,None,fixture=True)
        self.transfer('one',1)
        self.interrupt('one','two')
        path=self.base/'source3'/'b'
        before=path.stat()
        path.write_bytes(b'zz')
        os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
        with self.assertRaisesRegex(SourceDenied,'content changed'):self.transfer('two',3,'one')
        self.assertEqual(list((self.base/'out3').iterdir()),[])


    def test_rename_before_receipt_uses_correct_volume_staging_folder(self):
        import contextlib
        from xel_importer.importer import ImportEngine
        self.transfer('one',2)
        original=(self.base/'out2'/'a').stat().st_ino
        self.interrupt('one','two')
        with self.db.connect() as conn:
            changed=conn.execute("""UPDATE import_plan_entries SET status='publishing',
                output_dev=NULL,output_ino=NULL WHERE job_id='one' AND revision=2
                AND dest_path='["volume-02","a"]'""")
            self.assertEqual(changed.rowcount,1)
        old=self.base/'old-stage'
        old.mkdir(mode=0o700)
        (self.base/'one-2').rename(old/'volume-02')
        @contextlib.contextmanager
        def dirs(engine,row):
            fd=os.open(old,os.O_DIRECTORY|os.O_RDONLY)
            try:yield None,fd
            finally:os.close(fd)
        with patch.object(ImportEngine,'_owned',return_value={}),patch.object(ImportEngine,'_dirs',dirs):
            self.transfer('two',2,'one')
        self.assertEqual((self.base/'out2'/'a').stat().st_ino,original)



class AutomaticAdmission(unittest.TestCase):
    """Use the production dispatcher, reviewed adapters and SQLite transactions.

    Replace only the SMB classification, hardware profiles and acquisition
    with disposable observations. Stop inside the worker at mounted transfer.
    """
    def setUp(self):
        from xel_importer import storage
        from xel_importer.native_reader import NativeEntry,NativeVolume,Slice
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        base=Path(work.name)
        self.db=Database(base/'state')
        self.root=base/'output'
        self.root.mkdir()
        fd=os.open(self.root,os.O_DIRECTORY|os.O_RDONLY)
        self.addCleanup(os.close,fd)
        st=os.fstat(fd)
        self.pin=((st.st_dev,st.st_ino),storage.mount_id(fd))
        self.enterContext(patch.object(storage,'validate_root'))
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            conn.execute("INSERT INTO roots VALUES('root','Archive',?,'cifs','//server/root',?,?)",
                         (str(self.root),*self.pin[0]))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            conn.execute("UPDATE import_settings SET min_free_bytes=0")
        entry=NativeEntry(('keep',),'file',16,None,None,7)
        self.inventory=tuple(NativeVolume(f'volume-{i:02}','test','ext4',(entry,),Slice(i*4096,4096),4096)
                             for i in [1,2])
        self.selection=[['volume-01','keep'],['volume-02']]

    def route(self,method,old=False):
        from types import SimpleNamespace
        from xel_importer.c_adapter import CAdapter
        from xel_importer.c_profile import CDeploymentReview
        from xel_importer.dplus_adapter import _ReviewedDynamicObservation
        from xel_importer.dplus_profile import DeploymentReview
        from test_run225_multi import envelope
        from test_run225_c_profile import profile
        from test_c_authority import record
        if method=='C':
            observation=record()
            data=profile('c'*32,observation)
            data.update(root='root',parts=[],name='import',parent=list(self.pin[0]),job='old' if old else 'new')
            review=CDeploymentReview.parse(data)
            registry=CAdapter(self.db,SimpleNamespace(scan=lambda:[observation]))
            self.enterContext(patch.object(CDeploymentReview,'parent_pin',return_value=self.pin))
            self.enterContext(patch.object(CDeploymentReview,'authority_current',return_value=True))
            self.enterContext(patch.object(CDeploymentReview,'load',return_value=review))
            imports=adapter=review.compose(self.db,registry)
        else:
            data=envelope()[0]
            data['slots']=data['slots'][:1]
            first=data['slots'][0]['review']
            first['parent']=list(self.pin[0])
            first['import']['job']='1'*32 if old else '2'*32
            from xel_importer.dplus_multi import MultiReview
            review=MultiReview.parse(data)
            self.enterContext(patch.object(DeploymentReview,'load',return_value=review))
            self.enterContext(patch.object(DeploymentReview,'parent_pin',return_value=self.pin))
            self.enterContext(patch.object(_ReviewedDynamicObservation,'_observe_epoch',lambda o:o.required_epoch))
            registry,imports,_=review.compose(self.db)
            adapter,=imports.routes.values()
        self.addCleanup(registry.shutdown)
        from xel_importer.importer import ImportEngine
        from xel_importer.jobs import JobManager
        engine=ImportEngine(self.db,imports)
        self.addCleanup(engine.shutdown)
        manager=JobManager(self.db,engine,None)
        self.addCleanup(manager.shutdown)
        engine.manager=manager
        reader=SimpleNamespace(inventory=lambda:self.inventory,close=lambda:None,fd=SimpleNamespace(check=lambda:None))
        self.enterContext(patch.object(adapter,'_open',return_value=reader))
        def transfer(row,lease):
            def stop():raise SourceDenied('fixture worker checkpoint')
            return stop
        self.enterContext(patch.object(adapter,'mounted_transfer',side_effect=transfer))
        return registry,engine,adapter

    def wait(self,engine,adapter):
        import time
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            row=engine._record(adapter.import_job)
            if row['state']=='interrupted':
                self.assertEqual(row['detail'],'fixture worker checkpoint')
                return
            time.sleep(.025)
        self.fail('No worker checkpoint')

    def seed(self,method,*,ready=True):
        registry,engine,a=self.route(method,True)
        cid=a.connection.id
        registry.decide(cid,1,'once')
        a.bind_preview_scope(cid,1,'root',[],'import')
        args=(1,cid,'root',[],'import',self.selection)
        preview=engine.preview(*args)
        engine.prepare(*args,reviewed_job=a.import_job,reviewed_plan=preview['plan_id'])
        self.wait(engine,a)
        if ready:
            with self.db.connect() as conn:
                engine._event(conn,a.import_job,'resume-ready','Fixture baseline')
        engine.manager.shutdown()
        registry.shutdown()
        self.db.recover()
        return a.import_job

    def exercise(self,method):
        from xel_importer.auto_resume import resume
        from xel_importer.reviewed_import import current_operator_intent
        parent=self.seed(method)
        _,engine,a=self.route(method)
        with engine.manager.lock:
            engine.manager.active={'first':('other',False,None),'second':('other2',False,None)}
            try:self.assertIsNone(resume(engine,a))
            finally:engine.manager.active.clear()
            self.assertFalse(a.preflight_used)
            self.assertEqual(resume(engine,a),a.import_job)
        self.wait(engine,a)
        self.assertIsNone(resume(engine,a))
        with self.assertRaises(SourceDenied):a.inspect(a.connection.id,1)
        with self.db.connect() as conn:
            self.assertFalse(conn.execute('SELECT 1 FROM source_grants').fetchone())
            self.assertIsNone(current_operator_intent(conn,1,a.connection.id))
            self.assertIsNone(current_operator_intent(conn,1,a.connection.id,job='unrelated'))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_events WHERE kind='once'").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='continued-from'",
                                          (a.import_job,)).fetchone()[0],parent)
        self.assertEqual(json.loads(engine._record(a.import_job)['selection']),self.selection)

    def test_guest_automatic_worker_without_second_grant(self):self.exercise('C')
    def test_slot_automatic_worker_without_second_grant(self):self.exercise('D+')

    def test_stop_while_detached(self):
        from xel_importer.auto_resume import resume
        parent=self.seed('C')
        _,engine,a=self.route('C')
        engine.manager.action(1,parent,'stop-auto')
        self.assertIsNone(resume(engine,a))
        self.assertFalse(a.preflight_used)

    def test_revoke_survives_another_reattachment(self):
        from xel_importer.auto_resume import resume
        self.seed('D+')
        registry,engine,a=self.route('D+')
        registry.decide(a.connection.id,1,'revoke')
        engine.manager.shutdown()
        registry.shutdown()
        self.db.recover()
        _,engine,b=self.route('D+')
        self.assertIsNone(resume(engine,b))
        self.assertFalse(b.preflight_used)

    def test_restore_cannot_reactivate_an_old_job(self):
        from xel_importer.maintenance import _invalidate
        from xel_importer.auto_resume import resume
        self.seed('C')
        with self.db.connect() as conn:
            _invalidate(conn,'test restore')
            conn.execute('DELETE FROM root_review')
        _,engine,a=self.route('C')
        self.assertIsNone(resume(engine,a))
        self.assertFalse(a.preflight_used)

    def test_replaced_target_or_selection_is_not_used(self):
        from xel_importer.auto_resume import resume
        from xel_importer.importer import ImportDenied
        self.seed('C')
        _,engine,a=self.route('C')
        (self.root/'import').rename(self.root/'retained')
        (self.root/'import').mkdir()
        with self.assertRaises(ImportDenied):resume(engine,a)
        self.assertFalse(list((self.root/'import').iterdir()))
        self.assertTrue((self.root/'retained'/'volume-02').is_dir())
        with self.db.connect() as conn:self.assertEqual(conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0],1)

    def test_initial_hash_interruption_does_not_authorize_unchecked_files(self):
        from xel_importer.auto_resume import resume
        self.seed('C',ready=False)
        _,engine,a=self.route('C')
        self.assertIsNone(resume(engine,a))
        self.assertFalse(a.preflight_used)

    def test_stop_during_automatic_preflight_invalidates_next_read(self):
        from xel_importer.auto_resume import resume
        parent=self.seed('C')
        _,engine,a=self.route('C')
        def check(job,allowed):
            self.assertTrue(allowed())
            engine.manager.action(1,parent,'stop-auto')
            self.assertFalse(allowed())
            raise SourceDenied('stopped')
        with patch.object(a,'_open',side_effect=check),self.assertRaisesRegex(SourceDenied,'stopped'):
            resume(engine,a)
