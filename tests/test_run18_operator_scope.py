"""Private reviewed-operator boundary tests, not browser/actual SMB proof."""
from contextlib import contextmanager
import importlib.util
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from xel_importer import auth, storage
from xel_importer.app import create_app
from xel_importer.c_adapter import CAdapter
from xel_importer.c_source import BlockIdentity
from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.importer import ImportEngine
from xel_importer.native_reader import NativeEntry, NativeVolume, Slice
from xel_importer.reviewed_import import ReviewedImportAdapter


class OperatorScopeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        root = base / "output"
        root.mkdir()
        st = root.stat()
        self.db = Database(base / "state")
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'operator','test-only')")
            conn.execute("INSERT INTO users VALUES(2,'other','test-only')")
            conn.execute("INSERT INTO roots VALUES('root','Reviewed output',?,'demo',NULL,?,?)", (str(root), st.st_dev, st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            conn.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        self.record = BlockIdentity("loop-test", "/sys/disposable", (7, 42), 42, 1048576, 512,
                                    "lab-only", "Disposable loop", "test", (), True, True, "LAB_ONLY")
        self.adapter = ReviewedImportAdapter(self.db, self.record, "a" * 32, 1, "root", (), "new-folder",
                                             "preflight", "import-job", socket_path=str(base / "authority.sock"),
                                             authority_uid=1000, source_current=lambda r: r == self.record,
                                             require_expiring_intent=True)
        self.cid = self.adapter.connection.id

    def intent(self, expires=None):
        with self.db.connect() as conn:
            conn.execute("INSERT OR IGNORE INTO source_grants VALUES(1,?)", (self.cid,))
            if expires is not None:
                conn.execute("INSERT OR REPLACE INTO c_grant_expiry VALUES(1,?,?)", (self.cid, expires))
                conn.execute("INSERT INTO source_events(connection_id,user_id,kind,detail,created) VALUES(?,1,'once','unit-test intent',?)", (self.cid, time.time()))

    def bind_intent(self):
        return self.adapter.bind_operator_intent(self.cid, 1, "root", (), "new-folder")

    def test_cancellation_committed_during_final_observation_denies_read(self):
        self.intent(time.time()+60)
        self.bind_intent()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO jobs VALUES('import-job',1,?,'root','output','import','running',1,'')",(self.cid,))
            conn.execute("INSERT INTO job_controls(job_id,queue_order) VALUES('import-job',1)")
        self.assertTrue(self.adapter._local(job_check=lambda grant,fd:True))
        observed=[]
        def current(record):
            observed.append(record)
            if len(observed)==2:
                with self.db.connect() as conn:
                    conn.execute("UPDATE job_controls SET request='cancel' WHERE job_id='import-job'")
            return True
        with patch.object(self.adapter,'source_current',side_effect=current):
            self.assertFalse(self.adapter._local(job_check=lambda grant,fd:True))
            self.assertEqual(len(observed),2)

    def test_expiring_once_intent_required_before_native_open(self):
        with patch.object(self.adapter, "_open") as opened:
            for expiry in (None, time.time() - 1, time.time() + 901):
                self.intent(expiry)
                with self.assertRaises(SourceDenied):
                    self.bind_intent()
                with self.assertRaises(SourceDenied):
                    self.adapter.inspect(self.cid, 1)
            opened.assert_not_called()
        stamp = time.time() + 60
        self.intent(stamp)
        self.assertFalse(self.adapter._local())
        self.bind_intent()
        self.assertTrue(self.adapter._local())
        # Even reissuing a grant with exactly the same expiry cannot revive it.
        self.intent(stamp)
        self.assertFalse(self.adapter._local())
        with self.assertRaises(SourceDenied):
            self.bind_intent()  # reapproval cannot resurrect an independently reviewed job
        self.intent(time.time() - 1)
        self.assertFalse(self.adapter._local())

    def test_exact_bind_rejects_wrong_scope_and_missing_once_event(self):
        stamp = time.time() + 60
        self.intent(stamp)
        with self.db.connect() as conn:
            conn.execute("DELETE FROM source_events WHERE connection_id=?", (self.cid,))
        with self.assertRaises(SourceDenied):
            self.bind_intent()
        self.intent(stamp)
        for args in (("b" * 32, 1, "root", (), "new-folder"),
                     (self.cid, 2, "root", (), "new-folder"),
                     (self.cid, 1, "other", (), "new-folder"),
                     (self.cid, 1, "root", ("other",), "new-folder"),
                     (self.cid, 1, "root", (), "other")):
            with self.subTest(args=args), self.assertRaises(SourceDenied):
                self.adapter.bind_operator_intent(*args)
        self.bind_intent()
        self.assertTrue(self.adapter._local())
        self.adapter.source_current = lambda _: False
        self.assertFalse(self.adapter._local())

    def test_exact_job_lookup_needs_preflight_and_fresh_scope(self):
        self.intent(time.time() + 60)
        self.bind_intent()
        def lookup(cid=self.cid, uid=1, root="root", parts=(), name="new-folder", selection=None):
            return self.adapter.reviewed_job_for(cid, uid, root, parts, name, selection)
        with self.assertRaises(SourceDenied):
            lookup()
        # A cached inventory alone has no successful operator preflight.
        self.adapter.preflight_used = True
        self.adapter.volumes = (object(),)
        with self.assertRaises(SourceDenied):
            lookup()
        self.adapter.record_preview(None)
        self.assertEqual(lookup(), "import-job")
        with self.assertRaises(SourceDenied):
            lookup(selection=[["volume-01"]])
        for change in ({"cid": "b" * 32}, {"uid": 2}, {"root": "other"}, {"parts": ("other",)}, {"name": "other"}):
            with self.subTest(change=change), self.assertRaises(SourceDenied):
                lookup(**change)
        self.intent(time.time() - 1)
        with self.assertRaises(SourceDenied):
            lookup()

    def test_revocation_during_destination_check_is_denied(self):
        self.intent(time.time() + 60)
        self.bind_intent()
        actual_directory = storage.directory
        @contextmanager
        def revoke_during_check(*args):
            with actual_directory(*args) as value:
                yield value
            with self.db.connect() as conn:
                conn.execute("INSERT INTO connection_blocks VALUES(1,?)", (self.cid,))
        with patch.object(storage, "directory", revoke_during_check):
            self.assertFalse(self.adapter._local())

    def test_prepare_rejects_reissued_grant_at_admission(self):
        self.intent(time.time() + 60)
        self.bind_intent()
        selection = [["volume-01"]]
        self.adapter.preflight_used = True
        self.adapter.volumes = (object(),)
        self.adapter.record_preview(selection)
        engine = ImportEngine(self.db, self.adapter)
        self.addCleanup(engine.shutdown)

        def plan(*args):
            self.intent(time.time() + 60)
            entry = {"path": ["volume-01"], "kind": "dir", "bytes": 0,
                     "mtime_ns": None, "atime_ns": None, "status": "pending", "detail": ""}
            return self.adapter.connection, [], [entry], []

        with patch.object(engine, "_plan", side_effect=plan):
            with self.assertRaises(SourceDenied):
                engine.prepare(1, self.cid, "root", (), "new-folder", selection,
                               reviewed_job="import-job")
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 0)

    def test_existing_observation_does_not_create_grants_or_unpin_destination(self):
        current = self.adapter.connection
        with self.db.connect() as conn:
            conn.execute("DELETE FROM root_grants")
            conn.execute("UPDATE roots SET kind='cifs',source='//127.0.0.1/archive'")
        reviewed = ReviewedImportAdapter(
            self.db, self.record, current, 1, "root", (), "new-folder", "another-preflight",
            "another-import", socket_path=self.adapter.socket_path, authority_uid=1000,
            source_current=lambda r: r == self.record, require_expiring_intent=True,
            parent_pin=(self.adapter.parent, self.adapter.mount),
        )
        self.intent(time.time() + 60)
        with self.assertRaises(storage.StorageDenied):
            reviewed.bind_operator_intent(current.id, 1, "root", (), "new-folder")
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM connections").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM root_grants").fetchone()[0], 0)
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
        # Simulate mount classification only. The real C/SMB integration belongs in its lab.
        with patch.object(storage, "validate_root"):
            reviewed.bind_operator_intent(current.id, 1, "root", (), "new-folder")
            self.assertTrue(reviewed._local())
            with self.db.connect() as conn:
                conn.execute("UPDATE roots SET source='//127.0.0.1/different'")
            self.assertFalse(reviewed._local())

    def test_job_already_allocated_and_destination_revocation_denied(self):
        self.intent(time.time() + 60)
        self.bind_intent()
        self.adapter.preflight_used = True
        self.adapter.volumes = (object(),)
        self.adapter.record_preview(None)
        args = (self.cid, 1, "root", (), "new-folder", None)
        self.assertEqual(self.adapter.reviewed_job_for(*args), "import-job")
        with self.db.connect() as conn:
            conn.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?)", ("import-job", 1, self.cid, "root", '["new-folder"]', "import", "queued", time.time(), "unit-test"))
        with self.assertRaises(SourceDenied):
            self.adapter.reviewed_job_for(*args)
        with self.db.connect() as conn:
            conn.execute("DELETE FROM root_grants WHERE user_id=1 AND root_id='root'")
        self.assertFalse(self.adapter._local())


    def test_registry_reviewed_imaging_uses_same_key_and_expiring_scope(self):
        from xel_importer.reviewed_imaging import CaptureAttempt,ReviewedImageAdapter
        from xel_importer.imaging import ArchiveEngine
        import hashlib
        from dataclasses import replace
        r=replace(self.record,name="loop42")
        observer=CAdapter(self.db,SimpleNamespace(policy=SimpleNamespace(ports={r.port}),scan=lambda:[r]))
        source,=observer.discover()
        # Independently pin actual destination; simulate CIFS classification only.
        with self.db.connect() as conn:
            conn.execute("DELETE FROM root_grants")
            conn.execute("UPDATE roots SET kind='cifs',source='//127.0.0.1/archive'")
        attempt=CaptureAttempt("image-job","image-job",domain=(512,512))
        factory=lambda *args: self.fail("No holder may be opened by preview or prepare")
        reviewed=ReviewedImageAdapter(self.db,r,source,1,"root",(),"image",attempt,hashlib.sha256(bytes(r.size)).hexdigest(),
                    source_current=lambda value:value==r,lease_factory=factory,registry=observer,
                    parent_pin=(self.adapter.parent,self.adapter.mount),reviewed_retries=1)
        self.assertEqual(reviewed.connection,source)
        self.assertNotEqual(reviewed.connection.device,self.adapter.connection.device)
        imports=ImportEngine(self.db,observer);self.addCleanup(imports.shutdown)
        engine=ArchiveEngine(self.db,reviewed,imports)
        with patch.object(storage,"validate_root"):
            with self.assertRaises((SourceDenied,storage.StorageDenied)):
                reviewed.bind_preview_scope(source.id,1,"root",(),"image",1,(512,512))
            observer.decide(source.id,1,"once")
            with self.assertRaises((SourceDenied,storage.StorageDenied)):
                reviewed.bind_preview_scope(source.id,1,"root",(),"image",1,(512,512))
            with self.db.connect() as conn:
                conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            for changed in (("elsewhere",1,(512,512)),("image",0,(512,512)),("image",1,None)):
                with self.assertRaises(SourceDenied):
                    reviewed.bind_preview_scope(source.id,1,"root",(),*changed)
            reviewed.bind_preview_scope(source.id,1,"root",(),"image",1,(512,512))
            with self.assertRaises(SourceDenied):
                engine.prepare(1,source.id,"root",[],"image",1,reviewed_job=attempt.job)
            self.assertTrue(engine.preview(1,source.id,"root",[],"image",reviewed_job=attempt.job)["can_start"])
            reviewed.record_preview(1,(512,512))
            with self.assertRaises(SourceDenied):
                engine.prepare(1,source.id,"root",[],"image",0,reviewed_job=attempt.job)
            # Reissue after preliminary source check, during destination probe:
            # the admission transaction itself must refuse the changed stamp.
            actual_probe=storage.probe_write
            def race(fd):
                actual_probe(fd)
                observer.decide(source.id,1,"once")
            with patch.object(storage,"probe_write",side_effect=race),self.assertRaises(SourceDenied):
                engine.prepare(1,source.id,"root",[],"image",1,reviewed_job=attempt.job)
            with self.db.connect() as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM connections").fetchone()[0],2)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],0)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],0)
            with self.assertRaises(SourceDenied):
                reviewed.bind_preview_scope(source.id,1,"root",(),"image",1,(512,512))
            # New independent review of the exact observation shares the
            # import adapter's device key, not another synthetic alias.
            fresh=ReviewedImageAdapter(self.db,r,source,1,"root",(),"image",attempt,hashlib.sha256(bytes(r.size)).hexdigest(),
                    source_current=lambda value:value==r,lease_factory=factory,registry=observer,
                    parent_pin=(self.adapter.parent,self.adapter.mount),reviewed_retries=1)
            import_review=ReviewedImportAdapter(self.db,r,source,1,"root",(),"files","inventory-job","file-job",
                    socket_path=self.adapter.socket_path,authority_uid=1000,source_current=lambda value:value==r,
                    require_expiring_intent=True,parent_pin=(self.adapter.parent,self.adapter.mount))
            self.assertEqual(fresh.connection.device,import_review.connection.device)
            engine.adapter=fresh
            fresh.bind_preview_scope(source.id,1,"root",(),"image",1,(512,512))
            self.assertTrue(engine.preview(1,source.id,"root",[],"image",reviewed_job=attempt.job)["can_start"])
            fresh.record_preview(1,(512,512))
            self.assertEqual(engine.prepare(1,source.id,"root",[],"image",1,reviewed_job=attempt.job),attempt.job)
            with patch.object(storage,"mount_id",return_value=fresh.mount+1),self.assertRaises(SourceDenied):
                with engine._parent(engine._task(attempt.job)):self.fail("Remounted parent yielded")
            with self.db.connect() as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM connections").fetchone()[0],2)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],1)
                fresh.authorize_checkpoint(conn)
            observer.decide(source.id,1,"revoke")
            with self.db.connect() as conn,self.assertRaises(SourceDenied):
                fresh.authorize_checkpoint(conn)

            # Private in-process renewal boundary. Only generated retained
            # files, no native or raw holder in this unit exercise.
            import threading
            from xel_importer.reviewed_imaging import renew_reviewed_image
            observer.decide(source.id,1,"once")
            previous=ReviewedImageAdapter(self.db,r,source,1,"root",(),"image",attempt,fresh.expected_digest,
                source_current=lambda value:value==r,lease_factory=factory,registry=observer,
                parent_pin=(fresh.parent,fresh.mount),reviewed_retries=1)
            previous.bind_preview_scope(source.id,1,"root",(),"image",1,(512,512))
            engine.adapter=previous
            with engine._output(engine._task(attempt.job),create=True) as folder:
                disk,mp=engine._open_capture(folder,engine.image(1,attempt.job))
                try:
                    digests=[hashlib.sha256(os.pread(fd,os.fstat(fd).st_size,0)).hexdigest() for fd in (disk,mp)]
                finally:os.close(disk);os.close(mp)
            previous.used=True
            with self.db.connect() as conn:
                conn.execute("UPDATE images SET status='interrupted' WHERE id=?",(attempt.job,))
                engine._finish_transaction(conn,attempt.job,"interrupted","Unit test stopped retained output")
            manager=SimpleNamespace(lock=threading.RLock(),archives=engine,db=self.db,stopping=False,preview_source=None,active={})
            def next_review(receipt="new-receipt",domain=(512,512)):
                return ReviewedImageAdapter(self.db,r,source,1,"root",(),"image",CaptureAttempt(attempt.job,receipt,*digests,domain),
                    fresh.expected_digest,source_current=lambda value:value==r,lease_factory=factory,registry=observer,
                    parent_pin=(fresh.parent,fresh.mount),reviewed_retries=2)
            with self.assertRaises(SourceDenied):renew_reviewed_image(manager,previous,next_review())
            observer.decide(source.id,1,"revoke");observer.decide(source.id,1,"once")
            with self.assertRaises(SourceDenied):renew_reviewed_image(manager,previous,next_review(domain=(0,512)))
            with self.assertRaises(SourceDenied):renew_reviewed_image(manager,previous,next_review(receipt=attempt.job))
            manager.active["other"]=(source.device,False,None)
            with self.assertRaises(SourceDenied):renew_reviewed_image(manager,previous,next_review())
            manager.active.clear()
            renewed=renew_reviewed_image(manager,previous,next_review())
            self.assertIs(engine.adapter,renewed)
            self.assertEqual(engine.resume(1,attempt.job,source.id,2,reviewed_attempt=renewed.attempt.receipt),attempt.job)



    def test_reviewed_image_does_not_probe_replaced_parent(self):
        from xel_importer.reviewed_imaging import CaptureAttempt,ReviewedImageAdapter
        from xel_importer.imaging import ArchiveEngine
        from dataclasses import replace
        import hashlib
        r=replace(self.record,name="loop42")
        observer=CAdapter(self.db,SimpleNamespace(policy=SimpleNamespace(ports={r.port}),scan=lambda:[r]))
        source,=observer.discover()
        path=Path(self.adapter.grant["path"]);child=path/"child";child.mkdir()
        fd=storage.absolute_directory(child)
        try:
            st=os.fstat(fd);pin=((st.st_dev,st.st_ino),storage.mount_id(fd))
        finally:os.close(fd)
        with self.db.connect() as conn:conn.execute("UPDATE roots SET kind='cifs',source='//127.0.0.1/archive'")
        observer.decide(source.id,1,"once")
        review=ReviewedImageAdapter(self.db,r,source,1,"root",("child",),"image",CaptureAttempt("image-job","image-job"),
            hashlib.sha256(bytes(r.size)).hexdigest(),source_current=lambda value:value==r,lease_factory=lambda *a:self.fail("Unexpected source read"),
            registry=observer,parent_pin=pin,reviewed_retries=0)
        imports=ImportEngine(self.db,observer);self.addCleanup(imports.shutdown);engine=ArchiveEngine(self.db,review,imports)
        with patch.object(storage,"validate_root"):
            review.bind_preview_scope(source.id,1,"root",("child",),"image",0,None)
            real=engine._reviewed
            def swap(*args,**kwargs):
                result=real(*args,**kwargs)
                child.rename(path/"original-child");child.mkdir()
                return result
            with patch.object(engine,"_reviewed",side_effect=swap),patch.object(storage,"probe_write") as probe:
                with self.assertRaises((SourceDenied,storage.StorageDenied)):
                    engine.preview(1,source.id,"root",["child"],"image",reviewed_job=review.attempt.job)
                probe.assert_not_called()
            self.assertEqual(list(child.iterdir()),[])



class OperatorHttpTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("httpx"),"HTTP test client is a developer dependency")
    def test_https_reviewed_image_requires_exact_scope_and_preview(self):
        from fastapi.testclient import TestClient
        from xel_importer.reviewed_imaging import CaptureAttempt,ReviewedImageAdapter
        import hashlib
        area=tempfile.TemporaryDirectory();self.addCleanup(area.cleanup)
        base=Path(area.name);output=base/"output";output.mkdir();st=output.stat()
        record=BlockIdentity("loop42","/sys/disposable",(7,42),42,1048576,512,"lab-only",
                             "Disposable loop","lab-only",(),True,True,"LAB_ONLY")
        attempts=[]
        def compose(db):
            observer=CAdapter(db,SimpleNamespace(policy=SimpleNamespace(ports={record.port}),scan=lambda:[record]))
            source,=observer.discover()
            fd=storage.absolute_directory(output)
            try:pin=((st.st_dev,st.st_ino),storage.mount_id(fd))
            finally:os.close(fd)
            def factory(a,allowed):
                self.assertTrue(allowed())
                attempts.append(a.receipt)
                raise SourceDenied("Unit test does not acquire a real raw source")
            reviewed=ReviewedImageAdapter(db,record,source,1,"root",(),"image",CaptureAttempt("image-job","image-job",domain=(512,512)),
                    hashlib.sha256(bytes(record.size)).hexdigest(),source_current=lambda value:value==record,lease_factory=factory,
                    registry=observer,parent_pin=pin,reviewed_retries=1)
            return observer,None,reviewed
        origin="https://testserver"
        app=create_app(base/"state","C",origin,reviewed_c_lab=compose)
        password="disposable example password";stored=auth.password_hash(password)
        with app.state.db.connect() as conn:
            conn.executemany("INSERT INTO users VALUES(?,?,?)",[(1,"operator",stored),(2,"administrator",stored)])
            conn.execute("INSERT INTO user_roles VALUES(2,'admin')")
            conn.execute("INSERT INTO roots VALUES('root','Archive',?,'cifs',?,?,?)",
                         (str(output),"//127.0.0.1/archive",st.st_dev,st.st_ino))
            conn.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        headers={"origin":origin,"x-xel-request":"1"}
        with patch.object(storage,"validate_root"),patch("xel_importer.destination_access.validate_root"),TestClient(app,base_url=origin,headers=headers) as client:
            self.assertEqual(client.post("/api/login",json={"username":"operator","password":password}).status_code,200)
            self.assertTrue(client.get("/api/setup").json()["reviewed_c_imaging"])
            source,=client.get("/api/sources").json()["sources"]
            self.assertTrue(source["reviewed_c_imaging"])
            self.assertFalse(source["physical_access"])
            body={"connection":source["id"],"root":"root","name":"image","retries":1,"capture_domain":[512,512]}
            self.assertEqual(client.post("/api/images/preflight",json=body).status_code,403)
            self.assertEqual(client.post("/api/sources/decision",json={"connection":source["id"],"decision":"once"}).status_code,200)
            self.assertEqual(client.post("/api/images/preflight",json=body).status_code,403)
            self.assertEqual(client.post("/api/folder-requests",json={"path":str(output)}).status_code,201)
            cookie=client.cookies.get("xel_session")
            self.assertEqual(client.post("/api/login",json={"username":"administrator","password":password}).status_code,200)
            self.assertFalse(client.get("/api/setup").json()["reviewed_c_imaging"])
            request,=client.get("/api/destination-access").json()["pending"]
            self.assertEqual(client.post("/api/destination-access/review",json={"request_id":request["id"],"decision":"approve","root":"root"}).status_code,200)
            self.assertEqual(client.post("/api/images/preflight",json=body).status_code,403)
            client.cookies.clear();client.cookies.set("xel_session",cookie)
            self.assertEqual(client.post("/api/images",json=body).status_code,403)
            for changed in ({"capture_domain":None},{"capture_domain":[0,512]},{"name":"elsewhere"},{"retries":2},{"chain":"deep"},{"local_time":"2027-01-01T10:00"}):
                result=client.post("/api/images/preflight",json={**body,**changed})
                self.assertIn(result.status_code,(403,409),result.text)
            for malformed in (True,1.0,"1"):
                response=client.post("/api/images/preflight",json={**body,"retries":malformed})
                self.assertEqual(response.status_code,422,response.text)
            self.assertEqual(attempts,[])
            preflight=client.post("/api/images/preflight",json=body)
            self.assertEqual(preflight.status_code,200,preflight.text)
            self.assertEqual(preflight.json()["capture_domain"],[512,512])
            result=client.post("/api/images",json={**body,"capture_domain":None})
            self.assertIn(result.status_code,(403,409),result.text)
            # Ordinary start, then known test-only refusal to open a raw holder.
            result=client.post("/api/images",json=body)
            self.assertEqual(result.status_code,202,result.text)
            self.assertEqual(result.json()["job"],"image-job")
            self.assertIn(client.post("/api/images",json=body).status_code,(403,409))
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                report=client.get("/api/archive-jobs/image-job")
                if report.status_code==200 and report.json()["state"]=="interrupted":break
                time.sleep(.025)
            self.assertEqual(report.json()["state"],"interrupted",report.text)
            self.assertEqual(attempts,["image-job"])
            listed,=client.get("/api/jobs").json()
            self.assertEqual(listed["estimated_bytes"],512)
            self.assertEqual(listed["work_bytes"],0)
            self.assertEqual(listed["work_label"],"journaled readable")
            self.assertIsNone(listed["speed"])
            self.assertIsNone(report.json()["image"]["sha256"])
            self.assertFalse((output/"image").exists())

    @unittest.skipUnless(importlib.util.find_spec("httpx"), "HTTP test client is a developer dependency")
    def test_https_actor_reviews_selection_and_exact_job(self):
        from fastapi.testclient import TestClient
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        base = Path(area.name)
        output = base / "output"
        output.mkdir()
        record = BlockIdentity("loop-test", "/sys/disposable", (7, 42), 42, 1048576,
                               512, "lab-only", "Disposable loop", "lab-only", (), True, True, "LAB_ONLY")
        payload = b"known test bytes"
        items = (NativeEntry(("DOCS",), "dir", 0, None, None, 1),
                 NativeEntry(("DOCS", "é.txt"), "file", len(payload), None, None, 2),
                 NativeEntry(("other.txt",), "file", len(payload), None, None, 3))
        volumes = (NativeVolume("volume-01", "Volume", "ext4", items, Slice(0, record.size), record.size),)

        class Reader:
            def __init__(self):
                self.fd = self

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.close()

            def inventory(self):
                return volumes

            def check(self):
                pass

            def read(self, volume, path, offset, length):
                return payload[offset:offset+length]

            def close(self):
                pass

        def compose(db):
            inventory = SimpleNamespace(policy=SimpleNamespace(ports={record.port}), scan=lambda: [record])
            observer = CAdapter(db, inventory)
            source, = observer.discover()
            fd = storage.absolute_directory(output)
            try:
                st = output.stat()
                pin = ((st.st_dev, st.st_ino), storage.mount_id(fd))
            finally:
                os.close(fd)
            def current(value):
                with observer.lock:
                    return observer.active.get(source.id) == (source, value)
            reviewed = ReviewedImportAdapter(
                db, record, source, 1, "root", (), "copy", "preflight", "import-job",
                socket_path=str(base / "unused.sock"), authority_uid=0, source_current=current,
                require_expiring_intent=True, parent_pin=pin,
            )
            return observer, reviewed

        origin = "https://testserver"
        app = create_app(base / "state", "C", origin, reviewed_c_lab=compose)
        password = "disposable example password"
        stored = auth.password_hash(password)
        st = output.stat()
        with app.state.db.connect() as conn:
            conn.executemany("INSERT INTO users VALUES(?,?,?)",
                             [(1, "operator", stored), (2, "administrator", stored)])
            conn.execute("INSERT INTO user_roles VALUES(2,'admin')")
            conn.execute("INSERT INTO roots VALUES('root','Archive',?,'cifs',?,?,?)",
                         (str(output), "//127.0.0.1/archive", st.st_dev, st.st_ino))
            conn.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        headers = {"origin": origin, "x-xel-request": "1"}
        # This API regression uses controlled source bytes and a simulated mount
        # classifier. The separate hosted browser lab must provide actual C/CIFS.
        with (patch.object(storage, "validate_root"),
              patch("xel_importer.destination_access.validate_root"),
              patch.object(ReviewedImportAdapter, "_open", side_effect=lambda *args: Reader()) as opened,
              TestClient(app, base_url=origin, headers=headers) as client):
            self.assertEqual(client.post("/api/login", json={"username":"operator","password":password}).status_code, 200)
            sources = client.get("/api/sources").json()
            source, = sources["sources"]
            self.assertTrue(source["reviewed_c_import"])
            self.assertFalse(sources["live_usb"])
            request = {"connection":source["id"],"root":"root","name":"copy","selection":[["volume-01","DOCS"]]}
            self.assertEqual(client.post("/api/imports/inventory", json=request).status_code, 403)
            opened.assert_not_called()
            decision = {"connection":source["id"],"decision":"once"}
            self.assertEqual(client.post("/api/sources/decision", json=decision).status_code, 200)
            self.assertEqual(client.post("/api/imports/inventory", json=request).status_code, 403)
            self.assertEqual(client.post("/api/folder-requests", json={"path":str(output)}).status_code, 201)
            operator_cookie = client.cookies.get("xel_session")
            self.assertEqual(client.post("/api/login", json={"username":"administrator","password":password}).status_code, 200)
            self.assertFalse(client.get("/api/setup").json()["reviewed_c_import"])
            approval, = client.get("/api/destination-access").json()["pending"]
            review = {"request_id":approval["id"],"decision":"approve","root":"root"}
            self.assertEqual(client.post("/api/destination-access/review", json=review).status_code, 200)
            self.assertEqual(client.post("/api/imports/inventory", json=request).status_code, 403)
            client.cookies.clear()
            client.cookies.set("xel_session", operator_cookie)
            wrong = {**request, "name":"unreviewed"}
            self.assertEqual(client.post("/api/imports/inventory", json=wrong).status_code, 403)
            opened.assert_not_called()
            manager=app.state.jobs
            with manager.source_preview(app.state.reviewed_import.connection.device):
                response=client.post("/api/imports/inventory", json=request)
                self.assertEqual(response.status_code,409,response.text)
                self.assertIn("source preview",response.json()["detail"])
                self.assertEqual(client.get("/api/performance").json()["active_source_previews"],1)
                opened.assert_not_called()
            self.assertEqual(client.get("/api/performance").json()["active_source_previews"],0)
            self.assertEqual(client.post("/api/imports/inventory", json=request).status_code, 200)
            self.assertEqual(client.post("/api/imports", json=request).status_code, 403)
            self.assertTrue(client.post("/api/imports/preflight", json=request).json()["can_start"])
            self.assertEqual(client.post("/api/imports", json={**request,"selection":None}).status_code, 403)
            submit = client.post("/api/imports", json=request)
            self.assertEqual(submit.status_code, 202, submit.text)
            self.assertEqual(submit.json(), {"job":"import-job"})
            self.assertEqual(client.post("/api/imports", json=request).status_code, 403)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                report = client.get("/api/imports/import-job").json()
                if report["state"] not in ("queued","running"):
                    break
                time.sleep(0.05)
            self.assertEqual(report["state"], "completed", report)
        volume = output / "copy" / "volume-01"
        self.assertEqual((volume / "DOCS" / "é.txt").read_bytes(), payload)
        self.assertFalse((volume / "other.txt").exists())


if __name__ == "__main__":
    unittest.main()
