"""Integration with the real saved-image catalog, authorization and recovery writer."""
import base64
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xel_importer import raw_fixture, recovery_scan as scan, storage
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter, SourceDenied
from xel_importer.imaging import ArchiveEngine
from xel_importer.importer import ImportDenied, ImportEngine
from xel_importer.jobs import JobManager


class RecoveryScan(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        self.root=base/"archive"
        self.root.mkdir()
        st=self.root.stat()
        self.db=Database(base/"state")
        with self.db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'lab','fixture')")
            c.execute("INSERT INTO roots VALUES('root','Demo',?,'demo',NULL,?,?)",(str(self.root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("UPDATE import_settings SET min_free_bytes=0")
        adapter=SyntheticAdapter(self.db)
        imports=ImportEngine(self.db,adapter)
        self.addCleanup(imports.shutdown)
        self.engine=ArchiveEngine(self.db,adapter,imports)
        self.jobs=JobManager(self.db,imports,self.engine)
        self.addCleanup(self.jobs.shutdown)
        self.service=scan.ScanService(self.engine,self.jobs)
        self.addCleanup(self.service.shutdown)
        self.path=self.root/"unknown.img"
        # Non-fixture image. Header crosses the scan buffer boundary.
        self.data=bytearray(2*scan.BLOCK)
        payload=raw_fixture.png()+raw_fixture.PDF+b"GIF89aabcdef\x00\x3b"+b"\xff\xd8\xffimage\xff\xd9"
        for tag in (b"WAVE",b"AVI ",b"WEBP"):
            payload+=b"RIFF"+struct.pack("<I",9)+tag+b"abcde"
        self.data[scan.BLOCK-3:scan.BLOCK-3+len(payload)]=payload
        self.path.write_bytes(self.data)
        self.key=self.engine.register(1,"root",[],self.path.name,"example",[])

    def finish(self):
        self.service.request(1,self.key,"start")
        self.service.thread.join(10)
        state=self.service.request(1,self.key,"status")
        self.assertFalse(state["running"])
        self.assertFalse(state["error"],state["error"])
        return state

    def test_find_preview_and_recover_exact_png_without_filesystem(self):
        state=self.finish()
        self.assertEqual(len(state["entries"]),7)
        e=state["entries"][0]
        self.assertEqual(e["offset"],scan.BLOCK-3)
        info=scan.preview(self.engine,1,self.key,"carve",e["id"],0)
        self.assertEqual(base64.b64decode(info["data"]),raw_fixture.png())
        job=self.engine.prepare_recovery(1,self.key,"root",[],"Recovered","carve",[e["id"]])
        self.engine.run_recovery(job)
        report=self.engine.report(1,job)
        self.assertEqual(report["state"],"completed",report["detail"])
        self.assertEqual((self.root/"Recovered"/e["path"][0]).read_bytes(),raw_fixture.png())
        self.assertEqual(self.data,self.path.read_bytes())
        self.assertEqual(len(report["entries"]),1)

    def test_checkpoint_survives_new_service_and_no_duplicate_matches(self):
        original=scan.advance
        def once(*args):
            original(*args)
            self.service.stop.set()
        with patch.object(scan,"STEP",scan.BLOCK+7),patch.object(scan,"advance",once):
            saved=self.finish()
        self.assertLess(saved["offset"],len(self.data))
        self.service=scan.ScanService(self.engine,self.jobs)
        self.addCleanup(self.service.shutdown)
        state=self.finish()
        self.assertEqual(state["offset"],len(self.data))
        self.assertEqual(len({e["id"] for e in state["entries"]}),7)
        self.assertTrue(self.engine.library(1)[0]["scan_updated"])

    def test_unknown_selection_and_changed_source_refused(self):
        e=self.finish()["entries"][0]
        with self.assertRaises(ImportDenied):
            self.engine.prepare_recovery(1,self.key,"root",[],"Bad","carve",["carve-1-2-png"])
        with self.path.open("r+b") as f:f.write(b"changed")
        with self.assertRaises(SourceDenied):
            scan.preview(self.engine,1,self.key,"carve",e["id"],0)
        with self.assertRaises(ImportDenied):self.service.request(2,self.key,"status")
        with self.db.connect() as c:c.execute("DELETE FROM root_grants")
        with self.assertRaises((ImportDenied,storage.StorageDenied)):self.service.request(1,self.key,"status")

    def test_bounded_disk_and_deleted_text(self):
        disk=scan.preview(self.engine,1,self.key,"disk","",len(self.data)-4)
        self.assertEqual(len(base64.b64decode(disk["data"])),4)
        with self.assertRaises(ImportDenied):scan.preview(self.engine,1,self.key,"disk","",len(self.data))
        (self.root/"saved.img").write_bytes(raw_fixture.whole_disk("fixture-a"))
        key=self.engine.register(1,"root",[],"saved.img","sample",[])
        deleted=next(e for e in self.engine.inspect(1,key)["entries"] if e["deleted"])
        info=scan.preview(self.engine,1,key,"metadata",deleted["id"],0)
        self.assertIn(b"Deleted but still recoverable",base64.b64decode(info["data"]))

    def test_result_limit_and_exclusive_slot(self):
        with patch.object(scan,"LIMIT",2):
            state=self.finish()
        # LIMIT now bounds each commit, including the final short batch.
        self.assertFalse(state["limited"])
        self.assertEqual(len(state["entries"]),7)
        self.assertEqual(state["offset"],len(self.data))
        with self.jobs.large_preview(self.key):
            with self.assertRaises(ImportDenied):
                with self.jobs.large_preview(self.key,scanning=True):pass
