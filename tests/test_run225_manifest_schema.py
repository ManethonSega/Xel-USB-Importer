"""Approved additive schema v15: disposal fixtures only, no source grants."""
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from xel_importer.db import Database, MIGRATIONS, restore_migration_backup


class ManifestSchemaTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.state = self.base/'state'
        self.state.mkdir(mode=0o700)
        path = self.state/'state.sqlite'
        with sqlite3.connect(path) as old:
            for version, sql in enumerate(MIGRATIONS[:14], 1):
                old.executescript(sql)
                old.execute(f'PRAGMA user_version={version}')
            old.execute("INSERT INTO users VALUES(1,'owner','x')")
            old.execute("INSERT INTO sessions VALUES('old',1,9999999999)")
            old.execute("INSERT INTO jobs VALUES('job',1,NULL,NULL,'[]','import','queued',1,'pending')")
        os.chmod(path,0o600)
        self.db = Database(self.state)

    def test_exact_v14_backup_and_rollback(self):
        with self.db.connect() as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],len(MIGRATIONS))
            self.assertEqual(conn.execute("SELECT username FROM users").fetchone()[0],'owner')
            self.assertEqual(conn.execute("SELECT count(*) FROM import_plans").fetchone()[0],0)
        backup=self.state/'migration-backups/state-v14.sqlite'
        self.assertEqual(backup.stat().st_mode&0o077,0)
        restore_migration_backup(self.state,14,self.base/'restored')
        with sqlite3.connect(self.base/'restored/state.sqlite') as old:
            self.assertEqual(old.execute('PRAGMA user_version').fetchone()[0],14)
            self.assertEqual(old.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(old.execute('SELECT count(*) FROM sessions').fetchone()[0],0)
            self.assertEqual(old.execute("SELECT state FROM jobs WHERE id='job'").fetchone()[0],'interrupted')

    def test_manifest_state_and_identity_constraints(self):
        with self.db.connect() as conn:
            conn.execute("INSERT INTO import_plans(job_id,revision,source_generation,scope_digest,state,created) VALUES('job',1,?,?,'scanning',1)",('a'*64,'b'*64))
            def row(ordinal, path, status='planned', **kw):
                fields=dict(job_id='job',revision=1,ordinal=ordinal,volume='volume-01',
                            raw_path=path,dest_path=path,dest_key=path,kind='file',bytes=4,status=status,attempt=0)
                fields.update(kw)
                conn.execute('INSERT INTO import_plan_entries('+','.join(fields)+') VALUES('+','.join('?'*len(fields))+')',tuple(fields.values()))
            row(1,'["61"]')
            with self.assertRaises(sqlite3.IntegrityError): row(2,'["61"]')
            with self.assertRaises(sqlite3.IntegrityError): row(2,'["62"]',status='verified')
            with self.assertRaises(sqlite3.IntegrityError): row(2,'["62"]',bytes=-1)
            with self.assertRaises(sqlite3.IntegrityError): row(2,'["62"]',dest_path='["61"]')
            with self.assertRaises(sqlite3.IntegrityError): row(2,'["62"]',status='published',stage_dev=1,stage_ino=2,source_sha256='a'*64,staged_sha256='b'*64,output_dev=1,output_ino=3)
            row(2,'["62"]',status='verified',attempt=1,stage_dev=1,stage_ino=2,source_sha256='a'*64,staged_sha256='a'*64)
            self.assertEqual(conn.execute('SELECT ordinal FROM import_plan_entries WHERE job_id=? AND revision=? AND ordinal>? ORDER BY ordinal LIMIT ?',('job',1,1,1)).fetchone()[0],2)
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(),[])
