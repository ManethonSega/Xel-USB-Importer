"""Run 23 disposable image, migration and recovery acceptance cases."""
import hashlib
import json
import shutil
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import db, recovery_scan as scan, verified_image as vi, native_recovery
from xel_importer.devices import SourceDenied
from xel_importer.importer import ImportDenied
from xel_importer import recovery_catalog
from xel_importer.reviewed_native_acquisition import capture_scope
from test_recovery_scan import RecoveryScan as _Base


class Upgrade(unittest.TestCase):
    def test_interrupted_upgrade_rolls_back_every_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)/"s"
            with patch.object(db,"MIGRATIONS",db.MIGRATIONS[:14]):
                database = db.Database(state)
            with database.connect() as c:
                c.execute("INSERT INTO users VALUES(1,'lab','fixture')")
            with patch.object(db,"MIGRATIONS",(*db.MIGRATIONS,"CREATE TABLE bad(;")):
                with self.assertRaises(sqlite3.Error):
                    db.Database(state)
            with sqlite3.connect(database.path) as c:
                self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],14)
            db.Database(state)
            with db.Database(state).connect() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM scan_matches").fetchone()[0],0)
                self.assertEqual(c.execute("SELECT username FROM users").fetchone()[0],"lab")
            dest = Path(tmp)/"rollback"
            db.restore_migration_backup(state,14,dest)
            with sqlite3.connect(dest/"state.sqlite") as c:
                self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],14)
                self.assertEqual(c.execute("SELECT username FROM users").fetchone()[0],"lab")

    def test_failed_upgrade_keeps_verified_backup_during_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)/"s"
            with patch.object(db,"MIGRATIONS",db.MIGRATIONS[:15]):
                database=db.Database(state)
            with patch.object(db,"MIGRATIONS",(*db.MIGRATIONS,"CREATE TABLE bad(;")):
                with self.assertRaises(sqlite3.Error):
                    db.Database(state)
            backup=state/"migration-backups"/"state-v15.sqlite"
            saved=backup.read_bytes()
            with database.connect() as c:
                c.execute("INSERT INTO users VALUES(1,'second','fixture')")
            db.Database(state)
            self.assertEqual(backup.read_bytes(),saved)
            copies=list(backup.parent.glob("state-v15-*.sqlite"))
            self.assertEqual(len(copies),1)
            digest=hashlib.sha256(copies[0].read_bytes()).hexdigest()
            dest=Path(tmp)/"latest"
            db.restore_migration_backup(state,15,dest,digest=digest)
            with sqlite3.connect(dest/"state.sqlite") as c:
                self.assertEqual(c.execute("SELECT username FROM users").fetchone()[0],"second")

    def test_large_disk_geometry_and_high_offset(self):
        from xel_importer.app import FilePreview
        size = 5*1024**4+512
        self.assertEqual(FilePreview(mode="disk",offset=size-1).offset,size-1)
        self.assertEqual(capture_scope(size,512,None),(0,size))
        with self.assertRaises(SourceDenied):
            capture_scope(2**63,512,None)
        with tempfile.TemporaryDirectory() as tmp:
            disk = Path(tmp)/"high.img"
            with disk.open("wb") as w:
                w.seek(size-512)
                w.write(b"x"*512)
            hashes = bytes(vi.manifest_length(size)-32)+hashlib.sha256(b"x"*512).digest()
            with disk.open("rb") as f:
                saved = vi.VerifiedImage(f.fileno(),size,hashes,lambda:True)
                self.assertEqual(saved.read(size-1,1),b"x")
                with self.assertRaises(SourceDenied):
                    saved.read(size-513,1)


class Paging(unittest.TestCase):
    setUp = _Base.setUp
    def test_reuse_handles_across_reads_but_recheck_current_grants(self):
        # The same two MiB scan and its export must not reopen SQLite on
        # every authorization probe. Keep concurrent revocation observable.
        with patch.object(sqlite3,"connect",wraps=sqlite3.connect) as connections:
            self.service.request(1,self.key,"start")
            self.service.thread.join(20)
            result=self.service.request(1,self.key,"status")
            self.assertFalse(result["running"])
            self.assertFalse(result["error"])
            scan_opens=connections.call_count
            entry=result["entries"][0]
            job=self.engine.prepare_recovery(1,self.key,"root",[],"single","carve",[entry["id"]])
            connections.reset_mock()
            self.engine.run_recovery(job)
            export_opens=connections.call_count
        self.assertEqual(self.engine.report(1,job)["state"],"completed")
        self.assertLess(export_opens,10)
        self.assertLess(scan_opens,40)
        job=self.engine.prepare_recovery(1,self.key,"root",[],"denied","carve",[entry["id"]])
        with self.db.connect() as c:
            c.execute("DELETE FROM root_grants")
        self.engine.run_recovery(job)
        self.assertFalse((self.root/"denied").exists())
        with self.db.connect() as c:
            self.assertNotEqual(c.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()[0],"completed")

    def test_many_matches_restart_last_page_and_recover(self):
        data = (b"%PDF-abc%%EOF"*5001).ljust(1024**2,b"\0")
        (self.root/"many.img").write_bytes(data)
        key = self.engine.register(1,"root",[],"many.img","many",[])
        self.service.request(1,key,"start")
        self.service.thread.join(20)
        result = scan.ScanService(self.engine,self.jobs).request(1,key,"status",page=10)
        self.assertIsNone(result["error"])
        self.assertEqual(result["offset"],len(data))
        self.assertEqual(result["total"],5001)
        self.assertEqual(len(result["entries"]),1)
        item, = result["entries"]
        self.assertEqual(item["offset"],5000*13)
        job = self.engine.prepare_recovery(1,key,"root",[],"Many","carve",[item["id"]])
        self.engine.run_recovery(job)
        self.assertEqual((self.root/"Many"/item["path"][0]).read_bytes(),data[:13])
        image = self.engine.image(1,key)
        recovery_catalog.replace(self.db,1,key,"d"*64,{"entries":[],"scan_digest":image["hash"],"scan_count":5001})
        found=recovery_catalog.search(self.db,1,key,types=["pdf"],offset=5000)
        self.assertEqual(found["total"],5001)
        self.assertEqual(found["entries"][0]["id"],item["id"])
        with self.assertRaises(ImportDenied) as rejected:
            self.service.request(2,key,"status",page=10)
        self.assertIn("unauthorized",str(rejected.exception).lower())

    def test_low_space_preserves_legacy_results_and_resume(self):
        image=self.engine.image(1,self.key)
        old=dict(offset=512,limited=True,pending={},elapsed=1,entries=[scan.match("png",5,102)])
        with self.db.connect() as c:
            c.execute("INSERT INTO recovery_scans VALUES(?,?,?,1)",(self.key,image["hash"],json.dumps(old)))
        with patch.object(shutil,"disk_usage",return_value=shutil._ntuple_diskusage(1024,1024,0)):
            self.service.request(1,self.key,"start")
            self.service.thread.join(10)
        state=self.service.request(1,self.key,"status")
        self.assertIn("space",state["error"])
        self.assertEqual(scan.load(self.engine,image),old)
        self.service.request(1,self.key,"start")
        self.service.thread.join(10)
        state=self.service.request(1,self.key,"status")
        self.assertEqual(state["total"],8)
        self.assertEqual(state["entries"][0],old["entries"][0])
        self.assertEqual(state["offset"],image["size"])

    def test_contiguous_candidate_over_64_mib(self):
        # Resume at a distant footer without allocating the intervening file.
        offset = 80*1024**2
        state = dict(entries=[],pending={"pdf":0},offset=offset,limited=False)
        with patch.object(scan,"read",return_value=b" "*12+b"%%EOF"):
            scan.advance(None,state,offset+5)
        self.assertEqual(state["entries"][0]["bytes"],offset+5)

del _Base

class Windows(unittest.TestCase):
    def test_worker_sees_tail_and_cross_boundary_bytes_without_large_reads(self):
        class Source:
            def authorized(self):return True
        payload=b"%PDF-abc%%EOF"
        data=bytearray(4096)
        data[2044:2044+len(payload)]=payload
        data[-512:-512+len(payload)]=payload
        sizes=[]
        def execute(tool,block,mode,allowed):
            sizes.append(len(block))
            return [(".pdf",payload)] if payload in block else []
        with patch.object(native_recovery,"MAX_INPUT",2048),patch.object(native_recovery,"MAX_OUTPUT",512),\
              patch.object(native_recovery,"execute",execute),patch.object(scan,"read",lambda r,p,n:bytes(data[p:p+n])):
            matches=list(scan.photo_windows(Source(),len(data),None))
        self.assertEqual(len(matches),2)
        self.assertEqual(sizes,[2048,2048,1024])

    def test_free_only_does_not_expose_allocated_bytes(self):
        class Source:
            def authorized(self):return True
        data=b"x"*4096
        blocks=[]
        with patch.object(native_recovery,"MAX_INPUT",2048),patch.object(native_recovery,"MAX_OUTPUT",512),\
              patch.object(native_recovery,"execute",lambda k,b,m,a:blocks.append(b) or []),\
              patch.object(scan,"read",lambda r,p,n:data[p:p+n]):
            list(scan.photo_windows(Source(),len(data),(512,[(3072,3584)])))
        self.assertTrue(blocks)
        self.assertTrue(all(b.count(b"x")==512 for b in blocks))

class AdvisoryTests(unittest.TestCase):
    def test_paginated_public_query_and_incomplete_reply(self):
        from audit_run23_dependencies import queries,check
        items=queries({"components":[dict(name="example",version="2",purl="pkg:pypi/example@2"),
            dict(name="public",type="library",version="1",purl="pkg:cargo/public@1"),
            dict(name="unearth",type="application",version="0",purl="pkg:cargo/unearth@0")]},
            "sample\t3\n")
        self.assertEqual(len(items),3)
        replies=iter([[{},{"next_page_token":"next"},{}],[{"vulns":[{"id":"test"}]}]])
        self.assertEqual(check(items,lambda _:next(replies))[0]["id"],"test")
        with self.assertRaises(ValueError):check(items,lambda _:[])


class StoppedHandover(unittest.TestCase):
    def setUp(self):
        from test_run10 import ArchiveTests
        with patch.object(db,"MIGRATIONS",db.MIGRATIONS[:15]):
            ArchiveTests.setUp(self)
        self.partial=self.root/"unfinished.part"
        self.partial.write_bytes(b"partial output")
        with self.db.connect() as c:
            c.execute("UPDATE deployment SET mode='C'")
            c.execute("INSERT INTO sessions VALUES('old',1,9999999999)")
            c.execute("INSERT INTO devices VALUES('dev','disk','lab','abc','port-1')")
            c.execute("INSERT INTO media VALUES('medium','disk','abc')")
            c.execute("INSERT INTO connections VALUES('conn','medium','port-1',1)")
            c.execute("INSERT INTO source_grants VALUES(1,'conn')")
            c.execute("INSERT INTO events VALUES(1,'job','completed','archive verified',1)")
            c.execute("INSERT INTO jobs(id,user_id,root_id,relative_path,operation,state,created) VALUES('waiting',1,'root','[]','import','queued',1)")
            c.execute("INSERT INTO job_controls(job_id,queue_order) VALUES('waiting',7)")
            c.execute("INSERT INTO recovery_catalog VALUES(1,'i',?,'e','a.txt','a.txt','txt','file',1,NULL,0,0,'saved')",(self.digest,))
            c.execute("UPDATE import_settings SET min_free_bytes=987654")

    def snapshot(self,database):
        with database.connect() as c:
            rows={t:[tuple(r) for r in c.execute("SELECT * FROM "+t)] for t in
                  ("devices","media","images","image_ranges","verified_chunks","recovery_catalog","import_settings","archive_tasks")}
            rows["report"]=tuple(c.execute("SELECT * FROM events WHERE id=1").fetchone())
            rows["order"]=c.execute("SELECT queue_order FROM job_controls WHERE job_id='waiting'").fetchone()[0]
        return rows,[(p.stat().st_ino,hashlib.sha256(p.read_bytes()).digest()) for p in (self.img,self.map,self.partial)]

    def test_roundtrip(self):
        from xel_importer import maintenance,storage
        original=self.snapshot(self.db)
        state=self.db.state
        maintenance.backup(state,self.base/"old")
        for _ in range(2):
            current=db.Database(state)
            self.assertEqual(self.snapshot(current),original)
        for old,new in (("C","D+"),("D+","C")):
            with current.singleton(),self.assertRaises(RuntimeError):
                maintenance.switch_mode(current,old,new,self.base/"live")
            maintenance.switch_mode(current,old,new,self.base/("before-"+old))
            current=db.Database(state)
            current.bind_mode(new)
            with self.assertRaises(RuntimeError):current.bind_mode(old)
            self.assertEqual(self.snapshot(current),original)
            with current.connect() as c:
                self.assertEqual(c.execute("SELECT state FROM jobs WHERE id='waiting'").fetchone()[0],"interrupted")
                for t in ("sessions","source_grants"):
                    self.assertFalse(c.execute("SELECT * FROM "+t).fetchall())
                self.assertEqual(c.execute("SELECT attached FROM connections").fetchone()[0],0)
                self.assertTrue(c.execute("SELECT 1 FROM root_review").fetchone())
        for name,mode in (("before-D+","D+"),("before-C","C"),("old","C")):
            dest=self.base/("rollback-"+name)
            maintenance.restore(dest,self.base/name,rollback_exact=True)
            with sqlite3.connect(dest/"state.sqlite") as c:
                self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],15 if name=="old" else 16)
            restored=db.Database(dest)
            restored.bind_mode(mode)
            self.assertEqual(self.snapshot(restored),original)
            maintenance.review_root(restored,"root")
        self.root.rename(self.base/"original")
        self.root.mkdir()
        with self.assertRaises(storage.StorageDenied):maintenance.review_root(current,"root")
        with current.connect() as c:
            self.assertTrue(c.execute("SELECT 1 FROM root_review").fetchone())

    def test_unconfirmed_release(self):
        from xel_importer import maintenance
        current=db.Database(self.db.state)
        with current.connect() as c:
            c.execute("INSERT INTO events VALUES(2,'waiting','mounted-open','admitted',2)")
        with self.assertRaisesRegex(RuntimeError,"release"):
            maintenance.switch_mode(current,"C","D+",self.base/"unsafe")
        current.bind_mode("C")
        with current.connect() as c:
            c.execute("INSERT INTO events VALUES(3,'waiting','mounted-released','closed',3)")
            c.execute("INSERT INTO source_quarantine VALUES('dev','unconfirmed',4)")
        with self.assertRaisesRegex(RuntimeError,"release"):
            maintenance.switch_mode(current,"C","D+",self.base/"held")
        with current.connect() as c:
            c.execute("DELETE FROM source_quarantine")
            c.execute("UPDATE jobs SET state='running' WHERE id='waiting'")
        with self.assertRaisesRegex(RuntimeError,"release"):
            maintenance.switch_mode(current,"C","D+",self.base/"running")
        with current.connect() as c:
            c.execute("UPDATE jobs SET state='interrupted' WHERE id='waiting'")
            c.execute("INSERT INTO source_events VALUES(1,'conn',1,'reviewed-preflight-start','a',5)")
            c.execute("INSERT INTO source_events VALUES(2,'conn',1,'reviewed-preflight-released','b',6)")
        with self.assertRaisesRegex(RuntimeError,"release"):
            maintenance.switch_mode(current,"C","D+",self.base/"orphan")
        with current.connect() as c:
            c.execute("INSERT INTO source_events VALUES(3,'conn',1,'reviewed-preflight-released','a',7)")
        maintenance.switch_mode(current,"C","D+",self.base/"safe")
