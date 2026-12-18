"""Run 5 maintenance and manual activation safety contracts."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from xel_importer.db import Database, MIGRATIONS
from xel_importer import diagnostics, maintenance


class Run5Tests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.state=self.base/"state"
        self.db=Database(self.state)
        self.db.bind_mode("demo")
        with self.db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'private-account','secret-hash')")
            c.execute("INSERT INTO users VALUES(2,'other-account','other-secret')")
            c.execute("INSERT INTO sessions VALUES('private-token',1,9999999999)")
            c.execute("INSERT INTO media VALUES('private-medium','private-label','private-identity')")
            c.execute("INSERT INTO connections VALUES('private-connection','private-medium','private-port',1)")
            c.execute("INSERT INTO source_grants VALUES(1,'private-connection')")
            c.execute("INSERT INTO medium_rules VALUES(1,'private-medium','private-fingerprint','allow')")
        self.archive=self.base/"private-archive"
        self.archive.mkdir()
        (self.archive/"disk.img").write_bytes(b"partial bytes")
        (self.archive/"disk.map").write_bytes(b"map bytes")

    def test_request_persists_but_never_enables(self):
        for mode in ("demo","C","D+"):
            data=diagnostics.set_activation(self.db,mode,True)
            self.assertTrue(data["requested"])
            self.assertFalse(data["effective"])
            self.assertFalse(any(c["passed"] for c in data["checks"]))
            self.assertTrue(diagnostics.activation(Database(self.state),mode)["requested"])
        self.assertFalse(diagnostics.set_activation(self.db,"demo",False)["requested"])

    def test_lock_switch_and_restore(self):
        diagnostics.set_activation(self.db,"demo",True)
        with self.db.singleton():
            with self.assertRaises(RuntimeError):maintenance.backup(self.state,self.base/"blocked")
            with self.assertRaises(RuntimeError):maintenance.switch_mode(self.db,"demo","C",self.base/"blocked")
        with self.assertRaises(RuntimeError):maintenance.switch_mode(self.db,"C","D+",self.base/"wrong")
        maintenance.switch_mode(self.db,"demo","C",self.base/"backup")
        self.assertFalse(diagnostics.activation(self.db,"C")["requested"])
        with self.assertRaises(RuntimeError):self.db.bind_mode("D+")
        restored=self.base/"restored"
        maintenance.restore(restored,self.base/"backup")
        with self.assertRaises(RuntimeError):maintenance.restore(restored,self.base/"backup")
        with Database(restored).connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM source_grants").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM medium_rules WHERE decision='allow'").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM review_approvals").fetchone()[0],1)
        self.assertEqual((self.archive/"disk.img").read_bytes(),b"partial bytes")
        self.assertEqual((self.archive/"disk.map").read_bytes(),b"map bytes")

    def test_corrupt_backup_refused(self):
        backup=self.base/"backup"
        maintenance.backup(self.state,backup)
        with (backup/"state.sqlite").open("ab") as f:f.write(b"tamper")
        dest=self.base/"restore"
        with self.assertRaisesRegex(RuntimeError,"checksum"):maintenance.restore(dest,backup)
        self.assertFalse((dest/"state.sqlite").exists())

    def test_diagnostics_redaction(self):
        with patch("xel_importer.diagnostics.shutil.which",return_value=None):
            data=diagnostics.report(self.db,1,"D+",True)
        self.assertIn("HELPER_UNAVAILABLE",{i["code"] for i in data["issues"]})
        self.assertIn("DEPENDENCY_DDRESCUE_MISSING",{i["code"] for i in data["issues"]})
        blob=json.dumps(data)
        for secret in ("private-account","secret-hash","private-token","private-medium","private-port","private-label","private-fingerprint",str(self.base)):
            self.assertNotIn(secret,blob)

    def test_packaged_tool_versions_are_allowlisted(self):
        path=self.base/"inventory.json"
        path.write_text(json.dumps({"os":[{"name":"gddrescue","version":"1.27-1"},{"name":"testdisk","version":"secret /private/path"}]}))
        with patch.object(diagnostics,"PACKAGE_INVENTORY",path):
            versions=diagnostics.tool_versions({"ddrescue":True,"testdisk":True,"photorec":True})
        self.assertEqual(versions["ddrescue"],"1.27-1")
        self.assertIsNone(versions["testdisk"])
        self.assertIsNone(versions["photorec"])
        self.assertIsNone(versions["fls"])

    def test_schema5_upgrade_and_exact_rollback(self):
        legacy=self.base/"legacy";legacy.mkdir(mode=0o700)
        path=legacy/"state.sqlite"
        with sqlite3.connect(path) as c:
            for index,sql in enumerate(MIGRATIONS[:5],1):
                c.executescript(sql+f"\nPRAGMA user_version={index};")
        path.chmod(0o600)
        backup=self.base/"old-backup"
        maintenance.backup(legacy,backup)
        original=path.read_bytes()
        restored=self.base/"upgrade"
        maintenance.restore(restored,backup)
        with Database(restored).connect() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],len(MIGRATIONS))
        rollback=self.base/"rollback"
        maintenance.restore(rollback,backup,rollback_exact=True)
        with sqlite3.connect(rollback/"state.sqlite") as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],5)
        self.assertEqual(path.read_bytes(),original)

if __name__=="__main__":unittest.main()
