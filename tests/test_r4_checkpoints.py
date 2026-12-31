"""Interruption at publication, wrong source and map loss on disposable files."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import managed_usb as usb, managed_rescue as rescue
from xel_importer.devices import SourceDenied


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.folder = os.open(work.name, os.O_DIRECTORY)
        self.addCleanup(os.close, self.folder)
        self.data = b'0123456789abcdef' * 131072
        self.row = dict(job='f'*32,action='image',total=len(self.data),done=0)
        self.partial = self.root/usb.image_partial(self.row['job'])
        self.final = self.root/'disk.img'

    def capture(self, **kw):
        return usb.verified_file(self.folder, 'disk.img', len(self.data),
                                 lambda p,n:self.data[p:p+n],self.row,lambda:None,**kw)

    def test_interruption_after_rename(self):
        rename = usb.rename_exclusive
        saved = {}
        def before(inode,digest):
            saved.update(self.row,published_inode=inode,digest=digest)
        def crash(*args):
            rename(*args)
            raise OSError('interrupted after rename')
        with patch.object(usb,'rename_exclusive',side_effect=crash):
            with self.assertRaisesRegex(OSError,'interrupted'):
                self.capture(before_publish=before)
        self.assertEqual(self.final.stat().st_ino,saved['published_inode'])
        self.row = dict(saved,resuming=True,reused=0)
        self.assertEqual(self.capture()[0],hashlib.sha256(self.data).hexdigest())
        self.assertEqual(self.row['reused'],len(self.data))
        self.assertEqual(self.final.read_bytes(),self.data)
        self.assertFalse(self.partial.exists())

    def test_unrelated_final_is_preserved(self):
        self.final.write_bytes(self.data)
        self.row.update(resuming=True)
        with self.assertRaisesRegex(SourceDenied,'unrelated'):
            self.capture()
        self.assertEqual(self.final.read_bytes(),self.data)

    def test_changed_prefix_and_missing_partial_do_not_start_over(self):
        prior = b'other'*1024
        self.partial.write_bytes(prior)
        self.row.update(resuming=True,partial_found=True)
        with self.assertRaisesRegex(SourceDenied,'differ'):
            self.capture()
        self.assertEqual(self.partial.read_bytes(),prior)
        self.partial.rename(self.root/'offline')
        with self.assertRaisesRegex(SourceDenied,'missing'):
            self.capture()
        self.assertFalse(self.partial.exists())
        self.assertFalse(self.final.exists())

    @unittest.skipUnless(rescue.ADAPTER.exists() and shutil.which('ddrescue'),'bundled GNU reader')
    def test_missing_map_and_mismatched_mapped_data(self):
        self.row.update(resuming=True,engine='ddrescue',retries=1)
        self.partial.write_bytes(self.data)
        path = self.root/('rescue-'+self.row['job']+'.map')
        class Wrong:
            def read(self,p,n):return bytes(n)
        with self.partial.open('r+b') as f:
            def run():
                rescue.acquire(self.root,Wrong(),512,f.fileno(),self.row,lambda:None,None,usb.meter)
            with self.assertRaisesRegex(SourceDenied,'Missing GNU'):
                run()
            path.write_text('0 + 1\n0 1048576 +\n1048576 1048576 ?\n')
            with self.assertRaisesRegex(SourceDenied,'differs'):
                run()
        self.assertEqual(self.partial.read_bytes(),self.data)
        self.assertFalse(self.final.exists())
