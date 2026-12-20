"""Supervisor protocol tests with controlled child, not actual TSK evidence."""
import os
import selectors
import socket
import struct
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xel_importer.native_reader import PersistentReadSession, ReadChannel, Slice, seal_image
from xel_importer.devices import SourceDenied

CHILD="""#!/usr/bin/python3
import struct,sys,time
while True:
    data=sys.stdin.buffer.read(32)
    if not data:break
    token,inode,offset,n=struct.unpack('=QQQQ',data)
    if inode==90:token-=1
    if inode==91:time.sleep(2)
    if inode==92:sys.exit(2)
    if inode==93:n+=1
    sys.stdout.buffer.write(struct.pack('=QQQQQ',token,inode,offset,n,n)+b'x'*n)
    sys.stdout.buffer.flush()
"""

class PersistentReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        tool=Path(self.temp.name)/"child";tool.write_text(CHILD);tool.chmod(0o700)
        self.fd=seal_image(b"\0"*4096);self.addCleanup(os.close,self.fd)
        self.tool=patch("xel_importer.native_reader.checked_tool",return_value=str(tool));self.tool.start();self.addCleanup(self.tool.stop)
        self.allowed=True
        self.reader=PersistentReadSession(self.fd,Slice(0,4096),lambda:self.allowed)
        self.addCleanup(self.reader.close);self.reader.start()

    def test_multiple_reads_one_process(self):
        pid=self.reader.process.pid
        for offset in (0,10,20):
            self.assertEqual(self.reader.read(5,offset,10,10),b"x"*10)
            self.assertEqual(self.reader.process.pid,pid)
        self.assertEqual(self.reader.count,3)
        self.reader.close()
        self.assertIsNone(self.reader.process)

    def test_revocation_reaps(self):
        self.reader.read(5,0,1,1)
        self.allowed=False
        with self.assertRaises(SourceDenied):self.reader.read(5,1,1,1)
        self.assertIsNone(self.reader.process)
        self.assertTrue(self.reader.closed)

    def test_stale_token_rejected(self):
        with self.assertRaises(SourceDenied):self.reader.read(90,0,1,1)
        self.assertIsNone(self.reader.process)

    def test_timeout_reaps(self):
        with self.assertRaises(SourceDenied):self.reader.read(91,0,1,1,timeout=.1)
        self.assertIsNone(self.reader.process)

    def test_truncation_reaps(self):
        with self.assertRaises(SourceDenied):self.reader.read(92,0,1,1)
        self.assertIsNone(self.reader.process)

    def test_wrong_count_reaps(self):
        with self.assertRaises(SourceDenied):self.reader.read(93,0,1,1)
        self.assertIsNone(self.reader.process)

    def test_broker_budget_denies_before_source_read(self):
        class Source:
            def read(self,*args):raise AssertionError("Denied broker read executed")
        left,right=socket.socketpair()
        with left,right,selectors.DefaultSelector() as sel:
            channel=ReadChannel(left,Source(),Slice(0,4096));sel.register(left,selectors.EVENT_READ)
            right.sendall(struct.pack("=QQ",0,512))
            def deny(n):raise SourceDenied("budget")
            with self.assertRaises(SourceDenied):channel.ready(sel,selectors.EVENT_READ,deny)
