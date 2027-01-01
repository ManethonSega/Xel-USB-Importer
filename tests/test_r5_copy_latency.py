"""Ordered file hashes should not block a slow input or race a lane change."""
import hashlib
import os
from pathlib import Path
import tempfile
from threading import Event, current_thread
import time
from unittest import TestCase
from unittest.mock import patch

from xel_importer import managed_usb as usb


class FileLatency(TestCase):
    def exercise(self, action, slow_output=False, cpu=2):
        data = b''.join(bytes([i])*usb.CHUNK for i in range(12))+b'last'
        started = Event()
        digest = hashlib.sha256()
        original = hashlib.sha256
        write = os.write
        owners = []
        class Observe:
            def update(self, block):
                owners.append(current_thread().name)
                if len(owners)==1 and not slow_output:
                    if not started.wait(5):
                        raise AssertionError('hash blocked the next source read')
                digest.update(block)
            def __getattr__(self, attr):
                return getattr(digest,attr)
        first = [True]
        def make(*args, **kw):
            if not args and first:
                first.pop()
                return Observe()
            return original(*args,**kw)
        def read(p,n):
            if p==usb.CHUNK:started.set()
            if not slow_output:time.sleep(.003)
            return data[p:p+n]
        def output(fd,b):
            if slow_output:time.sleep(.008)
            return write(fd,b)
        limits=dict(cpu=cpu,affinity=4,memory_bytes=2**30,memory_used=0)
        row=dict(action=action,job='b'*32,total=len(data),done=0)
        with (tempfile.TemporaryDirectory() as d,
              patch.object(usb.performance,'limits',return_value=limits),
              patch.object(hashlib,'sha256',make),patch.object(os,'write',output)):
            fd=os.open(d,os.O_DIRECTORY)
            try:usb.verified_file(fd,'file',len(data),read,row,lambda:None)
            finally:os.close(fd)
            self.assertEqual((Path(d)/'file').read_bytes(),data)
            self.assertEqual(row['digest'],original(data).hexdigest())
            self.assertEqual(row['done'],len(data))
        self.assertEqual(len(owners),13)
        if cpu>=3:
            self.assertTrue(all(name.startswith('xel-stream') for name in owners),owners)
            return
        self.assertTrue(owners[0].startswith('xel-write'))
        if slow_output:self.assertIn(current_thread().name,owners)
    def test_concurrent_reader_writer_digest(self):
        for action in ('copy','recover'):
            for slow in (False,True):
                with self.subTest(action=action,slow=slow):self.exercise(action,slow,4)
    def test_slow_input(self):
        for action in ('copy','recover'):
            with self.subTest(action=action):self.exercise(action)
    def test_slow_output(self):
        for action in ('copy','recover'):
            with self.subTest(action=action):self.exercise(action,True)

    def test_write_failure_resume_and_corrupt_readback(self):
        for action in ('copy','recover'):
            with self.subTest(action=action),tempfile.TemporaryDirectory() as work:
                fd=os.open(work,os.O_DIRECTORY)
                try:self.fail_and_resume(action,Path(work),fd)
                finally:os.close(fd)

    def fail_and_resume(self,action,path,folder):
        data=b''.join(bytes([n])*usb.CHUNK for n in range(10))+b'last'
        write,read=os.write,os.pread
        def delayed(fd,block):
            time.sleep(.005)
            if block[0]==5:raise OSError('injected destination failure')
            return write(fd,block)
        def corrupt(fd,n,pos):
            b=read(fd,n,pos)
            return b if pos else bytes([b[0]^1])+b[1:]
        def transfer(name,resuming=False):
            row=dict(action=action,job='a'*32,total=len(data),done=0,resuming=resuming)
            usb.verified_file(folder,name,len(data),lambda p,n:data[p:p+n],row,lambda:None)
            return row
        with patch.object(usb,'_pipeline_width',return_value=3):
            with patch.object(os,'write',delayed),self.assertRaisesRegex(OSError,'injected'):
                transfer('file')
            self.assertFalse((path/'file').exists())
            tmp,=path.glob('*.partial')
            prefix=5*usb.CHUNK
            self.assertEqual(tmp.read_bytes(),data[:prefix])
            previous=tmp.stat().st_ino
            row=transfer('file',True)
            self.assertEqual(row['reused'],prefix)
            self.assertEqual((path/'file').stat().st_ino,previous)
            self.assertEqual((path/'file').read_bytes(),data)
            with patch.object(os,'pread',corrupt),self.assertRaisesRegex(usb.SourceDenied,'Verification failed'):
                transfer('other')
            self.assertFalse((path/'other').exists())
            self.assertEqual((path/'file').read_bytes(),data)
