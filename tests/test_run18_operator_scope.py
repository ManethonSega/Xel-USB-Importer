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


class OperatorHttpTests(unittest.TestCase):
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
