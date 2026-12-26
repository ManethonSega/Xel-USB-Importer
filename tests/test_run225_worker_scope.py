"""Fresh grant snapshots and kernel records within a single queue worker."""
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from xel_importer.db import Database
from xel_importer import storage


class WorkerScopeTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db=Database(Path(folder.name))

    def test_scoped_connection_sees_external_commit_and_never_nests_transaction(self):
        with self.db.worker_connections():
            with self.db.connect() as first:
                first.execute('BEGIN')
                self.assertEqual(first.execute('SELECT COUNT(*) FROM users').fetchone()[0],0)
                with self.db.connect() as nested:
                    self.assertIsNot(first,nested)
                    nested.execute("INSERT INTO users VALUES(1,'first','x')")
                self.assertEqual(first.execute('SELECT COUNT(*) FROM users').fetchone()[0],0)
            with self.db.connect() as second:
                self.assertIs(first,second)
                self.assertEqual(second.execute('SELECT COUNT(*) FROM users').fetchone()[0],1)
            with self.assertRaises(RuntimeError),self.db.connect() as failed:
                failed.execute('DELETE FROM users')
                raise RuntimeError('rollback')
            with self.db.connect() as fresh:
                self.assertEqual(fresh.execute('SELECT COUNT(*) FROM users').fetchone()[0],1)
        with self.assertRaises(sqlite3.ProgrammingError):first.execute('SELECT 1')

    def test_mounted_watch_observes_commits_but_never_reuses_a_changed_scope(self):
        from xel_importer.job_grant import watch_commits
        calls=[]
        def permitted():
            with self.db.connect() as conn:
                calls.append(1)
                return not conn.execute('SELECT 1 FROM users').fetchone()
        with self.db.worker_connections(),watch_commits(self.db) as current:
            for i in range(10):self.assertTrue(current(1,permitted))
            self.assertEqual(len(calls),1)
            self.assertTrue(current(2,permitted))
            self.assertEqual(len(calls),2)
            with self.db.connect() as conn:conn.execute("INSERT INTO users VALUES(1,'writer','x')")
            self.assertFalse(current(2,permitted))
            with sqlite3.connect(self.db.path) as other:other.execute('DELETE FROM users')
            other.close()
            self.assertTrue(current(2,permitted))
            self.db.path.rename(self.db.path.with_suffix('.prior'))
            with self.assertRaises((OSError,RuntimeError)):current(2,permitted)

    def test_partial_cursor_cannot_pin_snapshot_across_checkouts(self):
        with self.db.worker_connections():
            with self.db.connect() as conn:
                conn.executemany("INSERT INTO users VALUES(?,?,'x')",[(1,'first'),(2,'second')])
            with self.db.connect() as conn:
                cursor=conn.execute('SELECT * FROM users')
                cursor.fetchone()
            with sqlite3.connect(self.db.path) as other:
                other.execute("INSERT INTO users VALUES(3,'third','x')")
            other.close()
            with self.db.connect() as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM users').fetchone()[0],3)
            with self.assertRaises(sqlite3.ProgrammingError):cursor.fetchone()
            self.db.path.chmod(0o644)
            with self.assertRaises(RuntimeError),self.db.connect():self.fail('permission changed')

    def test_stopped_registry_denies_stale_reference(self):
        from xel_importer.dplus_adapter import DplusReviewedRegistry
        from xel_importer.dplus_profile import DeploymentReview
        from test_dplus_profile import profile
        review=DeploymentReview.parse(profile()[0])
        registry=DplusReviewedRegistry(self.db,review.request.record(),epoch=review.epoch)
        registry.shutdown()
        self.assertFalse(registry._pinned_current(None,None))

    def test_replaced_db_denies_reuse(self):
        with self.db.worker_connections():
            with self.db.connect() as conn:conn.execute('SELECT 1')
            self.db.path.rename(self.db.path.with_suffix('.retained'))
            self.db.path.touch()
            with self.assertRaises(RuntimeError),self.db.connect():self.fail('replaced state reused')

    def test_mount_lookup_reads_exact_id_fresh_each_time(self):
        original='19 1 4:2 / /other rw - cifs //bad/root rw\n1 0 4:3 / /archive rw - cifs //lab/root rw\n'
        with patch.object(Path,'read_text',side_effect=[original,original.replace('archive','moved')]):
            self.assertEqual(list(storage.mount_records(1)),[(1,'/archive','cifs','//lab/root',['rw'])])
            self.assertEqual(list(storage.mount_records(1))[0][1],'/moved')

    def test_native_only_acquire_does_not_import_optional_mount_runtime(self):
        import json
        import socket
        import sys
        from types import SimpleNamespace
        from xel_importer.c_authority import Handler
        released=[]
        native=object()
        authority=SimpleNamespace(config=SimpleNamespace(peer_uid=os.getuid()),
            acquire=lambda *args:native,release=lambda cid,w:released.append(w))
        server,client=socket.socketpair()
        with server,client,patch.dict(sys.modules,{'xel_importer.mounted_session':None}):
            scope=dict(op='acquire',connection='a'*32,job='lab',operator=1,destination='lab')
            client.sendall(json.dumps(scope).encode()+b'\n{"op":"release"}\n')
            client.shutdown(socket.SHUT_WR)
            Handler(server,None,SimpleNamespace(authority=authority))
            with client.makefile('rb') as stream:
                self.assertEqual(json.loads(stream.readline()),{'ok':True})
                self.assertEqual(json.loads(stream.readline()),{'ok':True,'released':True})
        self.assertEqual(released,[native])

    def test_dplus_epoch_loss_cannot_revive(self):
        from xel_importer.dplus_adapter import _ReviewedDynamicObservation
        from xel_importer.dplus_profile import DeploymentReview
        from test_dplus_profile import profile
        review=DeploymentReview.parse(profile()[0])
        observer=_ReviewedDynamicObservation(review.request.record(),review.epoch)
        with patch.object(observer,'_observe_epoch',side_effect=[review.epoch,None,review.epoch]) as peer:
            self.assertEqual(observer.epoch(),review.epoch)
            self.assertIsNone(observer.epoch())
            self.assertIsNone(observer.epoch())
            self.assertEqual(peer.call_count,2)
