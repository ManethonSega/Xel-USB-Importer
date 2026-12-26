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
