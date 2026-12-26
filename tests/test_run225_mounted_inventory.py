"""Bounded manifest enumeration on disposable directory fixtures."""
import os
from pathlib import Path
import tempfile
import unittest

from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_inventory import scan_manifest


class MountedInventoryTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base=Path(folder.name)
        self.root=base/'source';self.root.mkdir()
        self.db=Database(base/'state')
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            conn.execute("INSERT INTO jobs VALUES('job',1,NULL,NULL,'[]','import','queued',1,'pending')")
        self.allowed=True
        self.store=ManifestStore(self.db,1,'job',1,'a'*64,'b'*64,lambda:self.allowed)
        self.fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        self.addCleanup(os.close,self.fd)

    def scan(self,selected=None):
        return scan_manifest(self.store,self.fd,'volume-01',selected,lambda:self.allowed,fixture=True)

    def test_restart_retains_exact_name_and_observed_time_without_inventing_zone(self):
        import json
        stamp=1700000000123456789
        name='عطلة été 🏞.jpg'
        file=self.root/name
        file.write_bytes(b'photo')
        os.utime(file,ns=(stamp,stamp))
        scan_manifest(self.store,self.fd,'volume-01',None,lambda:True,fixture=True,filesystem='ext4')
        reopened=ManifestStore(self.db,1,'job',1,'a'*64,'b'*64,lambda:True)
        row=reopened.page(0,1)['entries'][0]
        self.assertEqual(bytes.fromhex(json.loads(row['raw_path'])[0]),os.fsencode(name))
        self.assertEqual(json.loads(row['dest_path']),['volume-01',name])
        self.assertEqual(row['mtime_ns'],stamp)
        proof=json.loads(row['time_evidence'])
        self.assertEqual(proof['observed_mtime_ns'],stamp)
        self.assertEqual(proof['native_timezone'],'unknown')
        self.assertIsNone(proof['native_precision_ns'])
        self.assertEqual(proof['basis'],'kernel-epoch-view')

    def test_selected_files_and_explicit_exclusions(self):
        (self.root/'selected').mkdir()
        (self.root/'selected'/'keep').write_bytes(b'abc')
        (self.root/'selected'/'ignore').write_bytes(b'no')
        (self.root/'selected'/'link').symlink_to('ignore')
        (self.root/'outside').mkdir()
        (self.root/'outside'/'other').write_bytes(b'not scanned')
        result=self.scan(((b'selected',b'keep'),))
        self.assertEqual(result['logical_bytes'],3)
        rows=self.store.page(0,20)['entries']
        self.assertEqual({r['raw_path'] for r in rows if r['kind']=='file'},{'["73656c6563746564","6b656570"]'})
        self.assertEqual(sum(r['kind']=='excluded' for r in rows),3)
        self.assertEqual(sum(r['kind']=='dir' for r in rows),1)
        self.assertTrue(all(r['source_stamp'] for r in rows))

    def test_unselected_sibling_collision_blocks_seal(self):
        (self.root/'Hello').write_bytes(b'selected')
        (self.root/'hello.').write_bytes(b'unselected')
        with self.assertRaises(SourceDenied):self.scan(((b'Hello',),))
        self.assertEqual(self.store.page(0,10)['state'],'scanning')

    def test_large_page_and_deep_hierarchy(self):
        for index in range(600):(self.root/f'f{index:04}').write_bytes(b'x')
        directory=self.root
        for index in range(80):
            directory=directory/'d';directory.mkdir()
        (directory/'last').write_bytes(b'123')
        result=self.scan()
        self.assertEqual((result['count'],result['logical_bytes']),(681,603))
        first=self.store.page(0,256);second=self.store.page(first['next'],256)
        self.assertEqual(len(first['entries']),256)
        self.assertEqual(len(second['entries']),256)
        self.assertEqual(len(self.store.page(second['next'],256)['entries']),169)

    def test_unreadable_name_is_retained_and_requested_missing_path_fails(self):
        fd=os.open(b'raw-\xff',os.O_CREAT|os.O_WRONLY,0o600,dir_fd=self.fd);os.close(fd)
        with self.assertRaises(SourceDenied):self.scan(((b'missing',),))
        result=self.store.page(0,10)
        self.assertEqual(result['state'],'scanning')
        self.assertIn('ff',result['entries'][0]['raw_path'])
        self.assertEqual(result['entries'][0]['kind'],'excluded')

    def test_revocation_prevents_planning(self):
        self.allowed=False
        with self.assertRaises(SourceDenied):self.scan()

    def test_normal_path_refuses_writable_fixture(self):
        with self.assertRaises(SourceDenied):
            scan_manifest(self.store,self.fd,'volume-01',None,lambda:True)

    def test_nested_mount_refusal_closes_directory_descriptor(self):
        from unittest.mock import patch
        from xel_importer import storage
        (self.root/'nested').mkdir()
        actual=storage.mount_id
        mount=actual(self.fd)
        before=set(os.listdir('/proc/self/fd'))
        def observed(fd):
            if fd==self.fd:return mount
            return mount+1
        with patch('xel_importer.mounted_inventory.storage.mount_id',side_effect=observed):
            with self.assertRaises(SourceDenied):self.scan()
        self.assertEqual(set(os.listdir('/proc/self/fd')),before)
