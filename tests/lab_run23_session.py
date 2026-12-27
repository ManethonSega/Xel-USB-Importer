"""Portable Xel scan checkpoint through the stopped maintenance path, both modes."""
import unittest
from unittest.mock import patch

from test_recovery_scan import RecoveryScan
from xel_importer import maintenance, raw_fixture, recovery_scan as scan
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter
from xel_importer.imaging import ArchiveEngine
from xel_importer.importer import ImportEngine
from xel_importer.jobs import JobManager


class PortableScan(RecoveryScan):
    def runTest(self):
        self.db.bind_mode(self.mode)
        advance = scan.advance

        def stop_after_page(*args):
            advance(*args)
            self.service.stop.set()

        with patch.object(scan, "STEP", scan.BLOCK + 7), patch.object(scan, "advance", stop_after_page):
            saved = self.finish()
        self.assertTrue(0 < saved["offset"] < len(self.data))
        self.service.shutdown()
        self.jobs.shutdown()
        backup = self.root.parent / "checkpoint"
        maintenance.backup(self.db.state, backup)
        restored = self.root.parent / "restored"
        maintenance.restore(restored, backup)
        db = Database(restored)
        db.bind_mode(self.mode)
        with db.connect() as conn:
            self.assertTrue(conn.execute("SELECT 1 FROM root_review WHERE root_id='root'").fetchone())
        maintenance.review_root(db, "root")
        adapter = SyntheticAdapter(db)
        imports = ImportEngine(db, adapter)
        self.addCleanup(imports.shutdown)
        engine = ArchiveEngine(db, adapter, imports)
        jobs = JobManager(db, imports, engine)
        self.addCleanup(jobs.shutdown)
        self.service = scan.ScanService(engine, jobs)
        self.addCleanup(self.service.shutdown)
        status = self.service.request(1, self.key, "status")
        self.assertEqual(status["offset"], saved["offset"])
        state = self.finish()
        self.assertEqual(state["offset"], len(self.data))
        self.assertEqual(len({entry["id"] for entry in state["entries"]}), 7)
        entry = state["entries"][0]
        job = engine.prepare_recovery(1, self.key, "root", [], "Restored", "carve", [entry["id"]])
        engine.run_recovery(job)
        self.assertEqual(engine.report(1, job)["state"], "completed")
        self.assertEqual((self.root / "Restored" / entry["path"][0]).read_bytes(), raw_fixture.png())
        self.assertEqual(self.data, self.path.read_bytes())
        print("PASS", self.mode, "stopped backup, restored checkpoint", saved["offset"],
              "resumed, 7 distinct results, exact PNG and unchanged image")


if __name__ == "__main__":
    suite = unittest.TestSuite()
    for mode in ("C", "D+"):
        case = PortableScan()
        case.mode = mode
        suite.addTest(case)
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit(1)
