"""Private reviewed-operator boundary tests, not browser/actual SMB proof."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from xel_importer import storage
from xel_importer.c_source import BlockIdentity
from xel_importer.db import Database
from xel_importer.devices import SourceDenied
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
        def lookup(cid=self.cid, uid=1, root="root", parts=(), name="new-folder"):
            return self.adapter.reviewed_job_for(cid, uid, root, parts, name)
        with self.assertRaises(SourceDenied):
            lookup()
        # Simulated successful private preflight, not a native I/O test.
        self.adapter.preflight_used = True
        self.adapter.volumes = (object(),)
        self.assertEqual(lookup(), "import-job")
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

    def test_job_already_allocated_and_destination_revocation_denied(self):
        self.intent(time.time() + 60)
        self.bind_intent()
        self.adapter.preflight_used = True
        self.adapter.volumes = (object(),)
        args = (self.cid, 1, "root", (), "new-folder")
        self.assertEqual(self.adapter.reviewed_job_for(*args), "import-job")
        with self.db.connect() as conn:
            conn.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?)", ("import-job", 1, self.cid, "root", '["new-folder"]', "import", "queued", time.time(), "unit-test"))
        with self.assertRaises(SourceDenied):
            self.adapter.reviewed_job_for(*args)
        with self.db.connect() as conn:
            conn.execute("DELETE FROM root_grants WHERE user_id=1 AND root_id='root'")
        self.assertFalse(self.adapter._local())


if __name__ == "__main__":
    unittest.main()
