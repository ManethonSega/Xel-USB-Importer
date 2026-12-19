"""Transactional image terminal state, using disposable fixture data only."""
import unittest
from unittest.mock import patch
import test_imaging


class ImageAtomicityTests(unittest.TestCase):
    def test_terminal_transaction_failure_never_commits_complete_image(self):
        x=test_imaging.ArchiveTests()
        x.setUp();self.addCleanup(x.doCleanups)
        job=x.prepare()
        event=x.engine._event
        failed=[]
        def crash(conn,j,kind,detail):
            if j==job and kind=="completed":
                failed.append(True)
                raise RuntimeError("Injected final transaction interruption")
            return event(conn,j,kind,detail)
        with patch.object(x.engine,"_event",side_effect=crash):
            with self.assertRaisesRegex(RuntimeError,"Injected final"):
                x.engine.run_image(job)
        self.assertTrue(failed)
        x.db.recover()
        image=x.engine.image(1,job)
        with x.db.connect() as conn:
            state=conn.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()[0]
        self.assertEqual(state,"interrupted")
        self.assertNotEqual(image["status"],"complete")
        self.assertFalse(image["protected"])

    def test_explicit_regrant_does_not_revive_queued_acquisition(self):
        from xel_importer import destination_access
        x=test_imaging.ArchiveTests()
        x.setUp();self.addCleanup(x.doCleanups)
        job=x.prepare()
        with x.db.connect() as conn:
            conn.execute("INSERT INTO user_roles VALUES(2,'admin')")
            conn.execute("INSERT INTO folder_requests VALUES(1,1,?,0)",(str(x.root),))
        destination_access.revoke(x.db,2,1,"root")
        destination_access.decide(x.db,2,1,"approve","root")
        x.engine.run_image(job)
        self.assertEqual(x.engine.report(1,job)["state"],"interrupted")
        self.assertFalse((x.root/"image").exists())
        # Fresh reviewed job under the renewed grant can complete.
        fresh=x.complete("fresh")
        self.assertEqual(x.engine.image(1,fresh)["status"],"complete")
