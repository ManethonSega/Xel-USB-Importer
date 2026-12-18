"""Run 9 failure reproductions and bounded-read contracts."""
import hashlib
import os
from pathlib import Path
import tempfile
import selectors
import socket
import subprocess
import sys
import time
from unittest.mock import patch
import unittest

from xel_importer import verified_image
from xel_importer.devices import SourceDenied

class VerifiedImageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"source.img"
        self.data=b"A"*verified_image.CHUNK+b"B"*512
        self.path.write_bytes(self.data)
        self.fd=os.open(self.path,os.O_RDONLY)
        self.allowed=True
        self.hashes=b"".join(hashlib.sha256(self.data[o:o+verified_image.CHUNK]).digest()
                             for o in range(0,len(self.data),verified_image.CHUNK))
    def tearDown(self):
        os.close(self.fd);self.temp.cleanup()
    def reader(self):
        return verified_image.VerifiedImage(self.fd,len(self.data),self.hashes,lambda:self.allowed)
    def test_exact_cross_chunk_and_bounds(self):
        r=self.reader()
        self.assertEqual(r.read(verified_image.CHUNK-4,8),b"AAAABBBB")
        self.assertEqual(r.read(len(self.data),0),b"")
        for a,b in [(-1,1),(len(self.data),1),(0,verified_image.MAX_READ+1),(True,1)]:
            with self.assertRaises(SourceDenied):r.read(a,b)
    def test_revocation_and_mutation(self):
        r=self.reader()
        self.assertEqual(r.read(0,512),b"A"*512)
        with self.path.open("r+b") as f:f.write(b"X")
        with self.assertRaises(SourceDenied):r.read(0,512)
        # Even if the file was changed before a new session, old catalog
        # digests prevent admitting changed bytes.
        with self.assertRaises(SourceDenied):self.reader().read(0,512)
        self.allowed=False
        with self.assertRaises(SourceDenied):r.read(verified_image.CHUNK,512)
    def test_wrong_manifest_or_writable_descriptor_refused(self):
        with self.assertRaises(SourceDenied):verified_image.VerifiedImage(self.fd,len(self.data),b"bad",lambda:True)
        fd=os.open(self.path,os.O_RDWR)
        try:
            with self.assertRaises(SourceDenied):verified_image.VerifiedImage(fd,len(self.data),self.hashes,lambda:True)
        finally:os.close(fd)

class BoundaryAndBudgetTests(unittest.TestCase):
    def test_resource_envelope_rejects_wider_budget(self):
        from xel_importer.performance import resource_envelope
        prefs={"cpu":1.5,"ram_gib":3}
        result=resource_envelope(prefs,2,4)
        self.assertEqual(result["services"]["web"]["mem_limit"],3*2**30)
        self.assertEqual(set(result["services"]["web"]),{"cpus","mem_limit","environment"})
        with self.assertRaises(ValueError):resource_envelope(prefs,1,4)
        with self.assertRaises(ValueError):resource_envelope(prefs,2,float("nan"))

    def test_admin_ceiling_separate_from_observed_cap(self):
        from xel_importer.performance import availability
        observed={"affinity":16,"cpu":1,"memory_bytes":2*2**30}
        with patch.dict(os.environ,{"XEL_ADMIN_CPU_MAX":"4","XEL_ADMIN_RAM_MAX_GIB":"8"}):
            self.assertEqual(availability(observed),(4,8))
        with patch.dict(os.environ,{"XEL_ADMIN_CPU_MAX":"bad","XEL_ADMIN_RAM_MAX_GIB":"8"}):
            self.assertEqual(availability(observed),(1,2))

    def test_native_channel_rejects_partition_escape_and_partial_request(self):
        from xel_importer.native_reader import ReadChannel,Slice
        class Source:
            def read(self,offset,n):return b"V"*n
        for offset,n in ((0,512),(512,0),(1024,512),(512,1048577)):
            parent,child=socket.socketpair()
            with parent,child,selectors.DefaultSelector() as sel:
                channel=ReadChannel(parent,Source(),Slice(512,512))
                sel.register(parent,selectors.EVENT_READ,"broker")
                child.sendall(channel.REQUEST.pack(offset,n))
                with self.assertRaises(SourceDenied):channel.ready(sel,selectors.EVENT_READ)
        parent,child=socket.socketpair()
        with parent,child,selectors.DefaultSelector() as sel:
            channel=ReadChannel(parent,Source(),Slice(512,512));sel.register(parent,selectors.EVENT_READ,"broker")
            child.sendall(channel.REQUEST.pack(512,16)[:3]);channel.ready(sel,selectors.EVENT_READ)
            child.sendall(channel.REQUEST.pack(512,16)[3:]);channel.ready(sel,selectors.EVENT_READ)
            channel.ready(sel,selectors.EVENT_WRITE);self.assertEqual(child.recv(16),b"V"*16)
            child.sendall(b"x");channel.ready(sel,selectors.EVENT_READ);child.shutdown(socket.SHUT_WR)
            with self.assertRaises(SourceDenied):channel.ready(sel,selectors.EVENT_READ)

    def test_native_child_metrics_owned_and_reaped(self):
        from xel_importer import telemetry
        with telemetry.worker_scope("owned"):
            p=subprocess.Popen([sys.executable,"-c","import time;time.sleep(5)"])
            try:
                telemetry.attach(p)
                self.assertEqual(telemetry.snapshot("owned")["active_native_processes"],1)
                self.assertEqual(telemetry.snapshot("unrelated")["active_native_processes"],0)
            finally:p.kill();p.wait();telemetry.detach(p)
        self.assertEqual(telemetry.snapshot("owned")["active_native_processes"],0)

if __name__=="__main__":unittest.main()
