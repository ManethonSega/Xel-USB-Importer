import os
import tempfile
import unittest
from pathlib import Path
from xel_importer.db import Database
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_inventory import scan_manifest
from xel_importer.devices import SourceDenied


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        base=Path(work.name)
        self.db=Database(base/'state')
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            for job in ['before','after']:
                conn.execute("INSERT INTO jobs VALUES(?,1,NULL,NULL,'[]','import','running',1,'pending')",(job,))
        self.src=base/'src'
        self.src.mkdir()
        self.file=self.src/'sample'
        self.file.write_bytes(b'original')
        self.fd=os.open(self.src,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.fd)

    def proof(self,job):
        from xel_importer.mounted_continuation import content_proof
        store=ManifestStore(self.db,1,job,1,'a'*64,'b'*64,lambda:True)
        scan_manifest(store,self.fd,'volume-01',None,lambda:True,fixture=True)
        return content_proof(store,self.fd,[1,'ext4',0,8192,512])

    def test_equal_size_timestamp_and_name_are_not_content_identity(self):
        stamp=self.file.stat()
        first=self.proof('before')
        self.file.write_bytes(b'replaced')
        os.utime(self.file,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
        self.assertNotEqual(first,self.proof('after'))

    def test_same_content_after_inventory_restart(self):
        self.assertEqual(self.proof('before'),self.proof('after'))

    def seed_claim(self):
        import json
        with self.db.connect() as conn:
            conn.execute("INSERT INTO devices VALUES('c-reader-one','usb','test',NULL,'p')")
            conn.execute("INSERT INTO connections VALUES('c',NULL,'p',1)")
            conn.execute("INSERT INTO connection_details VALUES('c','c-reader-one','f',0,'[]')")
            conn.execute("UPDATE jobs SET connection_id='c' WHERE id='before'")
            conn.execute("INSERT INTO reservations VALUES('before',NULL,42)")
            for kind,detail in [('mounted-open',''),('mounted-claim',json.dumps({'digest':'a'*64}))]:
                conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES('before',?,?,1)",(kind,detail))

    def test_slow_supervisor_only_releases_exact_restart_hold(self):
        from unittest.mock import patch
        from xel_importer.mounted_continuation import recover_released
        from xel_importer.generation_journal import release_key
        self.seed_claim()
        with patch('xel_importer.dplus_hotplug.manager_request',side_effect=OSError):
            recover_released(self.db)
            self.db.recover()
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT bytes FROM reservations").fetchone()[0],42)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_quarantine").fetchone()[0],1)
        with patch('xel_importer.dplus_hotplug.manager_request',return_value=dict(protocol='generation-v2',released=True)) as manager:
            recover_released(self.db,waiting_only=True)
            recover_released(self.db,waiting_only=True)
            manager.assert_called_once_with(dict(op='slots-released',key=release_key('before',1,'a'*64)))
        with self.db.connect() as conn:
            self.assertFalse(conn.execute("SELECT 1 FROM reservations").fetchone())
            self.assertFalse(conn.execute("SELECT 1 FROM source_quarantine").fetchone())
            self.assertEqual(conn.execute("SELECT state FROM jobs WHERE id='before'").fetchone()[0],'interrupted')

    def test_prior_quarantine_survives_matching_receipt(self):
        from unittest.mock import patch
        from xel_importer.mounted_continuation import recover_released
        self.seed_claim()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO source_quarantine VALUES('c-reader-one','prior',1)")
        with patch('xel_importer.dplus_hotplug.manager_request',return_value=dict(protocol='generation-v2',released=True)):
            recover_released(self.db)
            self.db.recover()
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT reason FROM source_quarantine").fetchone()[0],'prior')
            self.assertEqual(conn.execute("SELECT bytes FROM reservations").fetchone()[0],42)

    def test_guest_restart_requires_exact_epoch_and_release_key(self):
        from unittest.mock import patch
        from xel_importer.mounted_continuation import recover_released
        from xel_importer.generation_journal import release_key
        self.seed_claim()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES('before','guest-epoch',?,1)",('e'*32,))
        with patch('xel_importer.c_client.guest_released',return_value=False) as receipt:
            recover_released(self.db,method='C')
            receipt.assert_called_once_with(release_key('before',1,'a'*64),'e'*32)
            self.db.recover()
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT bytes FROM reservations").fetchone()[0],42)
        with patch('xel_importer.c_client.guest_released',return_value=True) as receipt:
            recover_released(self.db,method='C',waiting_only=True)
            recover_released(self.db,method='C',waiting_only=True)
            receipt.assert_called_once_with(release_key('before',1,'a'*64),'e'*32)
        with self.db.connect() as conn:
            self.assertFalse(conn.execute('SELECT 1 FROM source_quarantine').fetchone())
            self.assertFalse(conn.execute('SELECT 1 FROM reservations').fetchone())
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM events WHERE kind='mounted-released'").fetchone()[0],1)

    def test_guest_rejects_mismatched_release_receipts(self):
        import json
        import struct
        from unittest.mock import patch
        from xel_importer.c_client import guest_released
        with patch('xel_importer.c_client.socket.socket') as client:
            peer=client.return_value.__enter__.return_value
            peer.getsockopt.return_value=struct.pack('3i',123,0,0)
            stream=peer.makefile.return_value.__enter__.return_value
            expected=dict(ok=True,released=True,key='a'*64,epoch='b'*32)
            for change in (dict(key='c'*64),dict(epoch='d'*32),dict(released=1),dict(ok=False)):
                stream.readline.return_value=json.dumps({**expected,**change}).encode()
                self.assertFalse(guest_released('a'*64,'b'*32))
            stream.readline.return_value=json.dumps(expected).encode()
            self.assertTrue(guest_released('a'*64,'b'*32))
            peer.getsockopt.return_value=struct.pack('3i',123,1000,0)
            self.assertFalse(guest_released('a'*64,'b'*32))
