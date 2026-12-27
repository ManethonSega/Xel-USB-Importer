"""Run 23 disposable image, migration and recovery acceptance cases."""
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import db, recovery_scan as scan, verified_image as vi, native_recovery
from xel_importer.devices import SourceDenied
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

    def test_large_disk_geometry_and_high_offset(self):
        size = 5*1024**4+512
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
        with self.assertRaises(Exception) as rejected:
            self.service.request(2,key,"status",page=10)
        self.assertIn("unauthorized",str(rejected.exception).lower())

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
