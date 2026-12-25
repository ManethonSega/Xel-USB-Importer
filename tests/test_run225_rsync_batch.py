"""Fixed local rsync batching on disposable, already-authorized directory FDs."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_inventory import scan_manifest
from xel_importer.rsync_import import batch_list, stage_page


class RsyncBatchTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base=Path(folder.name)
        self.root=base/'source';self.root.mkdir()
        self.stage=base/'stage';self.stage.mkdir(mode=0o700)
        self.db=Database(base/'state')
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            conn.execute("INSERT INTO jobs VALUES('job',1,NULL,NULL,'[]','import','queued',1,'pending')")
        self.allowed=True
        self.store=ManifestStore(self.db,1,'job',1,'a'*64,'b'*64,lambda:self.allowed)
        self.srcfd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        self.stagefd=os.open(self.stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        self.addCleanup(os.close,self.srcfd);self.addCleanup(os.close,self.stagefd)
        (self.root/'chosen').mkdir();(self.root/'chosen'/'empty').mkdir()
        (self.root/'chosen'/'keep').write_bytes(b'known fixture')
        (self.root/'chosen'/'outside').write_bytes(b'unselected')
        (self.root/'chosen'/'link').symlink_to('outside')
        scan_manifest(self.store,self.srcfd,'volume-01',((b'chosen',b'keep'),(b'chosen',b'empty')),
                      lambda:self.allowed,fixture=True)

    def test_batch_is_explicit_nul_delimited_and_has_no_unselected_names(self):
        entries=self.store.page(0,256)['entries']
        selected,listing,expected=batch_list(entries,'volume-01')
        self.assertEqual(set(listing.split(b'\0')[:-1]),{b'chosen',b'chosen/keep',b'chosen/empty'})
        self.assertEqual({row['kind'] for row in selected},{'file','dir'})
        self.assertEqual(expected,{(b'chosen',):'dir',(b'chosen',b'empty'):'dir',(b'chosen',b'keep'):'file'})

    def test_wrong_volume_forged_path_and_mapping_denied(self):
        entries=self.store.page(0,256)['entries']
        with self.assertRaises(SourceDenied):batch_list(entries,'volume-02')
        row=next(row for row in entries if row['kind']=='file')
        for change in ({'raw_path':'["2e2e"]'},{'dest_path':json.dumps(['volume-01','elsewhere'])},
                       {'source_stamp':None},{'status':'verified'}):
            with self.subTest(change=change),self.assertRaises(SourceDenied):
                batch_list([dict(row,**change)],'volume-01')

    @unittest.skipUnless(shutil.which('rsync'),'Actual rsync available on hosted lab')
    def test_actual_selected_copy_and_stage_state(self):
        result=stage_page(self.store,self.srcfd,self.stagefd,'volume-01',0,lambda:self.allowed,fixture=True,
                          fixture_diagnostic=lambda data:print('DISPOSABLE rsync:',repr(data),flush=True))
        self.assertIsNone(result['next'])
        self.assertEqual((self.stage/'chosen'/'keep').read_bytes(),b'known fixture')
        self.assertTrue((self.stage/'chosen'/'empty').is_dir())
        self.assertFalse((self.stage/'chosen'/'outside').exists())
        self.assertFalse((self.stage/'chosen'/'link').exists())
        self.assertTrue(all(r['status'] in ('staged','skipped') for r in self.store.page(0,256)['entries']))

    def test_nonempty_stage_refused_before_transfer(self):
        (self.stage/'existing').write_bytes(b'preserve')
        with self.assertRaises(SourceDenied):
            stage_page(self.store,self.srcfd,self.stagefd,'volume-01',0,lambda:self.allowed,fixture=True)
        self.assertEqual((self.stage/'existing').read_bytes(),b'preserve')

    def test_changed_source_denied_before_transfer(self):
        (self.root/'chosen'/'keep').write_bytes(b'changed source')
        with self.assertRaises(SourceDenied):
            stage_page(self.store,self.srcfd,self.stagefd,'volume-01',0,lambda:self.allowed,fixture=True)
        self.assertFalse(any(self.stage.iterdir()))
