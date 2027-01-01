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
    def exercise(self, action, slow_output=False):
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
        limits=dict(cpu=4,affinity=4,memory_bytes=2**30,memory_used=0)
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
        self.assertTrue(owners[0].startswith('xel-write'))
        if slow_output:self.assertIn(current_thread().name,owners)
    def test_slow_input(self):
        for action in ('copy','recover'):
            with self.subTest(action=action):self.exercise(action)
    def test_slow_output(self):
        for action in ('copy','recover'):
            with self.subTest(action=action):self.exercise(action,True)
