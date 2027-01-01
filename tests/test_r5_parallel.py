"""Concurrent preview ownership and byte-for-byte USB pipeline checks, on disposable media."""
import hashlib
import os
from pathlib import Path
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from xel_importer import jobs, managed_usb as usb, performance, verified_image
from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.importer import ImportDenied

KERNEL = dict(cpu=4, affinity=4, memory_bytes=1024**3, memory_used=1024**2)


class PreviewSlots(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=Database(Path(tmp.name)/'state')
        with db.connect() as c:
            c.execute('UPDATE performance SET slots=3,deep_slots=2 WHERE id=1')
        self.prefs=patch.object(performance,'limits',return_value=KERNEL)
        self.prefs.start()
        self.addCleanup(self.prefs.stop)
        self.jobs=jobs.JobManager(db,None,None)
        self.addCleanup(self.jobs.shutdown)

    def test_independent_scans_and_preview_drain(self):
        queue=self.jobs
        with queue.large_preview('one',scanning=True):
            with queue.large_preview('two',scanning=True):
                with self.assertRaisesRegex(ImportDenied,'scan'):
                    with queue.large_preview('three',scanning=True):pass
                with queue.large_preview('three'):
                    with self.assertRaisesRegex(ImportDenied,'transfer'):
                        with queue.large_preview('four'):pass
                    self.assertEqual(len(queue.preview_images),3)
            self.assertTrue(queue.preview_active)
            self.assertEqual(queue.preview_image,'one')
            with self.assertRaisesRegex(ImportDenied,'image'):
                with queue.large_preview('one',scanning=True):pass
        self.assertFalse(queue.preview_active)
        self.assertFalse(queue.scanning)

    def test_pressure_wait_and_abort(self):
        with patch.object(performance,'limits',return_value=dict(KERNEL,memory_used=1024**3)):
            with self.assertRaisesRegex(ImportDenied,'memory'):
                with self.jobs.large_preview('one'):pass
            with self.assertRaisesRegex(ImportDenied,'cancelled'):
                with self.jobs.large_preview('one',on_wait=lambda reason:False):pass
        self.assertFalse(self.jobs.preview_active)

    def test_background_read_waits_and_retries(self):
        queue=self.jobs
        waiting=threading.Event()
        def next_read():
            with queue.large_preview('one',scanning=True,on_wait=lambda why: waiting.set()):
                return 'done'
        with ThreadPoolExecutor(1) as pool:
            with queue.large_preview('one'):
                future=pool.submit(next_read)
                self.assertTrue(waiting.wait(2))
                self.assertFalse(future.done())
            self.assertEqual(future.result(timeout=3),'done')
        self.assertFalse(queue.preview_active)


class OrderedPipeline(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)
        self.folder=os.open(temp.name,os.O_DIRECTORY)
        self.addCleanup(os.close,self.folder)
        self.data=b''.join(bytes([n])*usb.CHUNK for n in range(10))+bytes(512)
        self.row=dict(job='c'*32,action='image',total=len(self.data),done=0)
        self.final=self.path/'disk.img'
        self.partial=self.path/usb.image_partial(self.row['job'])

    def run_image(self, read, **opts):
        return usb.verified_file(self.folder,'disk.img',len(self.data),read,self.row,lambda:None,**opts)

    @patch.object(performance,'limits',return_value=KERNEL)
    def test_disconnect_resume_order_and_manifest(self,_):
        def read(p,n):
            if p==5*usb.CHUNK:raise SourceDenied('Unplugged')
            return self.data[p:p+n]
        with self.assertRaisesRegex(SourceDenied,'Unplugged'):
            self.run_image(read)
        self.assertEqual(self.partial.read_bytes(),self.data[:5*usb.CHUNK])
        self.assertEqual(self.row['done'],5*usb.CHUNK)
        self.row.update(resuming=True,reused=0)
        digest,manifest,_=self.run_image(lambda p,n:self.data[p:p+n])
        self.assertEqual(digest,hashlib.sha256(self.data).hexdigest())
        step=verified_image.CHUNK
        self.assertEqual(manifest,b''.join(hashlib.sha256(self.data[p:p+step]).digest() for p in range(0,len(self.data),step)))
        self.assertEqual(self.final.read_bytes(),self.data)
        self.assertEqual(self.row['reused'],5*usb.CHUNK)
        self.assertGreater(self.row['timings']['verification_read'],0)

    @patch.object(performance,'limits',return_value=KERNEL)
    def test_ordered_hash_can_overlap_writes(self,_):
        writing=threading.Event()
        hashing=threading.Event()
        original_write=os.write
        original_sha=hashlib.sha256
        class Digest:
            def __init__(self):self.sha=original_sha()
            def update(self,block):
                if len(block)==usb.CHUNK:
                    hashing.set()
                    if not writing.wait(2):raise AssertionError('hash blocked the writer')
                self.sha.update(block)
            def __getattr__(self,key):
                return getattr(self.sha,key)
        def write(fd,data):
            writing.set()
            if not hashing.wait(2):raise AssertionError('writer blocked the hash')
            return original_write(fd,data)
        with patch.object(os,'write',write),patch.object(hashlib,'sha256',lambda *a:original_sha(*a) if a else Digest()):
            self.run_image(lambda p,n:self.data[p:p+n])
        self.assertEqual(self.final.read_bytes(),self.data)

    @patch.object(performance,'limits',return_value=KERNEL)
    def test_failed_write_does_not_append_later_blocks(self,_):
        original=os.write
        def write(fd,data):
            if data[0]==2:raise OSError('injected space error')
            return original(fd,data)
        with patch.object(os,'write',write):
            with self.assertRaisesRegex(OSError,'injected space error'):
                self.run_image(lambda p,n:self.data[p:p+n])
        self.assertEqual(self.partial.read_bytes(),self.data[:2*usb.CHUNK])
        self.assertFalse(self.final.exists())

    def test_low_memory_skips_extra_buffers(self):
        with patch.object(performance,'limits',return_value=dict(KERNEL,memory_used=1024**3)):
            digest,_,_=self.run_image(lambda p,n:self.data[p:p+n])
        self.assertEqual(digest,hashlib.sha256(self.data).hexdigest())
        self.assertEqual(self.final.read_bytes(),self.data)

    @patch.object(performance,'limits',return_value=KERNEL)
    def test_corrupted_readback_cannot_publish(self,_):
        original=os.fsync
        def damaged(fd):
            os.pwrite(fd,b'wrong',usb.CHUNK)
            return original(fd)
        with patch.object(os,'fsync',damaged):
            with self.assertRaisesRegex(SourceDenied,'Verification failed'):
                self.run_image(lambda p,n:self.data[p:p+n])
        self.assertTrue(self.partial.exists())
        self.assertFalse(self.final.exists())

    @patch.object(performance,'limits',return_value=KERNEL)
    def test_normal_file_uses_transfer_path_without_image_manifest(self,_):
        self.row['action']='copy'
        name='Example.dat'
        usb.verified_file(self.folder,name,len(self.data),lambda p,n:self.data[p:p+n],self.row,lambda:None)
        self.assertEqual(self.row['digest'],hashlib.sha256(self.data).hexdigest())
        self.assertEqual((self.path/name).read_bytes(),self.data)
        self.assertEqual(self.row['file_done'],len(self.data))

    def test_width_follows_requested_and_live_limits(self):
        db=Database(self.path/'state')
        pacer=performance.CopyPacer(db)
        with db.connect() as c:
            c.execute('UPDATE performance SET cpu=3 WHERE id=1')
        with patch.object(performance,'limits',return_value=KERNEL):
            self.assertEqual(usb._pipeline_width(len(self.data),pacer),3)
        with patch.object(performance,'limits',return_value=dict(KERNEL,cpu=1)):
            self.assertEqual(usb._pipeline_width(len(self.data),pacer),1)
        with patch.object(performance,'limits',return_value=dict(KERNEL,affinity=2)):
            self.assertEqual(usb._pipeline_width(len(self.data),pacer),2)
        with patch.object(performance,'limits',return_value=dict(KERNEL,memory_used=1024**3)):
            self.assertEqual(usb._pipeline_width(len(self.data),pacer),1)
