"""Mounted import integration on disposable private directory fixtures."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_import import run_mounted_import,publish_page
from xel_importer.mounted_inventory import scan_manifest
from xel_importer.rsync_import import batch_list


class MountedImportTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.src=self.base/'src';self.stage=self.base/'stage';self.dest=self.base/'dest'
        self.fds=[]
        for path in (self.src,self.stage,self.dest):
            path.mkdir(mode=0o700)
            fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            self.addCleanup(os.close,fd);self.fds.append(fd)
        self.db=Database(self.base/'state')
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            conn.execute("INSERT INTO jobs VALUES('job',1,NULL,NULL,'[]','import','queued',1,'pending')")
        self.allowed=True;self.authorized=lambda:self.allowed
        self.store=ManifestStore(self.db,1,'job',1,'a'*64,'b'*64,self.authorized)
        (self.src/'d').mkdir();(self.src/'d'/'empty').mkdir();(self.src/'d'/'keep').write_bytes(b'known fixture')
        (self.src/'d'/'unselected').write_bytes(b'not selected')
        (self.src/'d'/'link').symlink_to('keep')
        self.selection=((b'd',b'keep'),(b'd',b'empty'))

    def run_import(self,reserve,selection=None):
        return run_mounted_import(self.store,*self.fds,'volume-01',selection,self.authorized,reserve,fixture=True)

    def prepare_stage(self):
        # Independent test fixture only, not a substitute for real rsync tests.
        scan_manifest(self.store,self.fds[0],'volume-01',self.selection,self.authorized,fixture=True)
        rows,_,_=batch_list(self.store.page()['entries'],'volume-01')
        for row in rows:
            import json
            path=self.stage.joinpath(*json.loads(row['dest_path'])[1:])
            if row['kind']=='dir':path.mkdir(mode=0o700)
            else:path.write_bytes(b'known fixture')
            st=path.stat();attempt=self.store.advance(row['ordinal'],'planned','transferring',0)
            self.store.advance(row['ordinal'],'transferring','staged',attempt,stage=(st.st_dev,st.st_ino))

    def test_capacity_denial_precedes_transfer_or_publication(self):
        with self.assertRaises(SourceDenied):self.run_import(lambda size,count:False,self.selection)
        self.assertFalse(any(self.stage.iterdir()));self.assertFalse(any(self.dest.iterdir()))
        self.assertTrue(all(r['status'] in ('planned','skipped') for r in self.store.page()['entries']))

    def test_overlapping_or_nonempty_roots_denied(self):
        with self.assertRaises(SourceDenied):
            run_mounted_import(self.store,self.fds[0],self.fds[1],self.fds[1],'volume-01',None,self.authorized,lambda *_:True,fixture=True)
        (self.dest/'retain').write_bytes(b'old')
        with self.assertRaises(SourceDenied):self.run_import(lambda *_:True)
        self.assertEqual((self.dest/'retain').read_bytes(),b'old')

    def test_published_selection_hash_and_empty_directory(self):
        self.prepare_stage()
        result=publish_page(self.store,*self.fds,'volume-01',0,self.authorized)
        self.assertEqual(result['published'],3)
        self.assertEqual((self.dest/'d'/'keep').read_bytes(),b'known fixture')
        self.assertTrue((self.dest/'d'/'empty').is_dir())
        self.assertFalse((self.dest/'d'/'unselected').exists())
        digest=hashlib.sha256(b'known fixture').hexdigest()
        row=next(row for row in self.store.page()['entries'] if row['kind']=='file')
        self.assertEqual((row['status'],row['source_sha256'],row['staged_sha256']),('published',digest,digest))
        self.assertFalse((self.stage/'d'/'keep').exists())

    def test_directory_conflict_retains_original(self):
        self.prepare_stage();(self.dest/'d').mkdir();(self.dest/'d'/'old').write_bytes(b'old')
        with self.assertRaises(FileExistsError):publish_page(self.store,*self.fds,'volume-01',0,self.authorized)
        self.assertEqual((self.dest/'d'/'old').read_bytes(),b'old')
        self.assertEqual((self.stage/'d'/'keep').read_bytes(),b'known fixture')
        self.assertTrue(any(row['kind']=='dir' and row['status']=='publishing' for row in self.store.page()['entries']))

    def test_revocation_retains_stage(self):
        self.prepare_stage();self.allowed=False
        with self.assertRaises(SourceDenied):publish_page(self.store,*self.fds,'volume-01',0,self.authorized)
        self.assertFalse(any(self.dest.iterdir()));self.assertTrue((self.stage/'d'/'keep').exists())

    @unittest.skipUnless(shutil.which('rsync'),'Actual rsync available on hosted lab')
    def test_actual_multi_page_and_directory_mtime(self):
        for i in range(270):(self.src/'d'/f'f{i:03}').write_bytes(str(i).encode())
        stamp=1700000000123456789
        os.utime(self.src/'d',ns=(stamp,stamp))
        os.utime(self.src/'d'/'keep',ns=(stamp,stamp))
        result=self.run_import(lambda size,count:size>0 and count>256)
        self.assertEqual(result['published'],274)
        self.assertEqual((self.dest/'d').stat().st_mtime_ns,stamp)
        self.assertEqual((self.dest/'d'/'keep').stat().st_mtime_ns,stamp)
        for i in range(270):self.assertEqual((self.dest/'d'/f'f{i:03}').read_bytes(),str(i).encode())
        self.assertFalse((self.dest/'d'/'link').exists())
        self.assertEqual(len(list(self.stage.iterdir())),2)
