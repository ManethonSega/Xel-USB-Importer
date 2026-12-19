"""Durable, attributable web settings changes (no credentials in audit rows)."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from xel_importer import auth
from xel_importer.app import create_app
from xel_importer.db import Database


class SettingsAuditTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state=Path(temp.name)/"state"
        self.app=create_app(self.state)
        self.db=self.app.state.db
        with self.db.connect() as c:
            for uid,username in ((1,"operator"),(2,"administrator")):
                c.execute("INSERT INTO users VALUES(?,?,?)",(uid,username,auth.password_hash("fixture-only-password")))
            c.execute("INSERT INTO user_roles VALUES(2,'admin')")
        self.origin="http://127.0.0.1:8765"
        self.headers={"Origin":self.origin,"X-Xel-Request":"1"}
        self.client=TestClient(self.app,base_url=self.origin)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)

    def post(self,path,body):
        return self.client.post(path,json=body,headers=self.headers)

    def login(self,name):
        self.assertEqual(self.post("/api/login",{"username":name,"password":"fixture-only-password"}).status_code,200)

    def events(self):
        # Read through a freshly opened database instance, not application memory.
        with Database(self.state).connect() as c:
            return [dict(row) for row in c.execute("SELECT * FROM settings_events ORDER BY id")]

    def test_admin_changes_attributed_and_invalid_or_denied_not_recorded(self):
        self.login("operator")
        self.assertEqual(self.post("/api/import-settings",{"min_free_bytes":0}).status_code,403)
        self.post("/api/logout",{})
        self.login("administrator")
        self.assertEqual(self.post("/api/import-settings",{"min_free_bytes":-1}).status_code,422)
        self.assertEqual(self.post("/api/import-settings",{"min_free_bytes":8192}).status_code,200)
        self.assertEqual(self.post("/api/activation",{"requested":True}).status_code,200)
        observed={"cpu":2,"memory_bytes":4*2**30,"memory_used":1,"cpu_usage_usec":1,"affinity":8,"cgroup_v2":True}
        with patch("xel_importer.performance.limits",return_value=observed):
            self.assertEqual(self.post("/api/performance",{"profile":"Eco","cpu":2,"ram_gib":4,"slots":2}).status_code,200)
        self.assertEqual(self.post("/api/import-settings",{"min_free_bytes":4096}).status_code,200)
        events=self.events()
        self.assertEqual([e["scope"] for e in events],["space","activation","performance","space"])
        self.assertEqual([e["actor"] for e in events],[2,2,2,2])
        before=[json.loads(e["before"]) for e in events]
        after=[json.loads(e["after"]) for e in events]
        self.assertEqual(before[0],{"min_free_bytes":1073741824})
        self.assertEqual(after[0],{"min_free_bytes":8192})
        self.assertEqual(before[1],{"requested":False})
        self.assertEqual(after[1],{"requested":True})
        self.assertEqual(before[2]["profile"],"Balanced")
        self.assertEqual(after[2]["profile"],"Eco")
        self.assertEqual(after[2]["slots"],1)
        self.assertEqual(before[3],after[0])
        self.assertEqual(after[3],{"min_free_bytes":4096})
        self.assertNotIn("fixture-only-password",json.dumps(events))
        self.assertTrue(all(isinstance(e["created"],float) and e["created"]>0 for e in events))

    def test_audit_failure_rolls_back_setting_change(self):
        self.login("administrator")
        with self.db.connect() as c:
            # Simulate the durable audit store rejecting an append (for example,
            # a write fault). The setting and record must share one transaction.
            c.execute("CREATE TRIGGER reject_setting_audit BEFORE INSERT ON settings_events BEGIN SELECT RAISE(ABORT,'audit storage refused'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError,"audit storage refused"):
            self.post("/api/import-settings",{"min_free_bytes":0})
        with self.assertRaisesRegex(sqlite3.IntegrityError,"audit storage refused"):
            self.post("/api/activation",{"requested":True})
        observed={"cpu":2,"memory_bytes":4*2**30,"memory_used":1,"cpu_usage_usec":1,"affinity":8,"cgroup_v2":True}
        with patch("xel_importer.performance.limits",return_value=observed):
            with self.assertRaisesRegex(sqlite3.IntegrityError,"audit storage refused"):
                self.post("/api/performance",{"profile":"Eco","cpu":2,"ram_gib":4,"slots":2})
        with self.db.connect() as c:
            self.assertEqual(c.execute("SELECT min_free_bytes FROM import_settings").fetchone()[0],1073741824)
            self.assertEqual(c.execute("SELECT activation_requested FROM deployment").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM maintenance_events WHERE kind='activation-request'").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT profile FROM performance").fetchone()[0],"Balanced")
        self.assertEqual(self.events(),[])
