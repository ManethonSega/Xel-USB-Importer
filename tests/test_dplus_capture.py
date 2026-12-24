"""D+ native acquisition transport and map integrity on disposable files."""
import hashlib
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xel_importer.devices import SourceDenied
from xel_importer.c_source import BlockIdentity, LeaseChecks


class NativeDplusCaptureTests(unittest.TestCase):
    def test_new_rescued_ranges_exclude_retained_bytes_and_refuse_regression(self):
        from xel_importer.dplus_capture import newly_rescued
        old=[(0,512,"+"),(512,1024,"?"),(1536,512,"-")]
        now=[(0,1024,"+"),(1024,512,"?"),(1536,512,"-")]
        self.assertEqual(list(newly_rescued(old,now)),[(512,512)])
        with self.assertRaises(SourceDenied):
            list(newly_rescued(old,[(0,512,"?"),(512,1536,"+")]))

    def test_descriptor_protocol_only_receives_regular_output_map_and_cancel(self):
        from xel_importer.dplus_capture import receive_fds, send_fds
        left,right=socket.socketpair()
        try:
            with tempfile.TemporaryFile() as output,tempfile.TemporaryFile() as mapping:
                r,w=os.pipe()
                try:
                    send_fds(left,(output.fileno(),mapping.fileno(),r))
                    actual=receive_fds(right)
                    try:
                        self.assertEqual(os.fstat(actual[0]).st_ino,os.fstat(output.fileno()).st_ino)
                        self.assertEqual(os.fstat(actual[1]).st_ino,os.fstat(mapping.fileno()).st_ino)
                        self.assertTrue(all(not os.get_inheritable(fd) for fd in actual))
                    finally:
                        for fd in actual:os.close(fd)
                finally:os.close(r);os.close(w)
        finally:left.close();right.close()

    def test_native_pass_copies_only_newly_rescued_bytes(self):
        from xel_importer.dplus_capture import NativeCaptureWorker
        rec=BlockIdentity("sdz","/sys/devices/disposable",(7,1),12,2048,512,"usb1/2","Fixture",
                          "dynamic-host-rule",(),True,True,"DOCKER_HOTPLUG_AUTHORIZED")
        checks=lambda r:LeaseChecks(True,True,True,True,True)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"source";src.write_bytes(b"X"*2048)
            fd=os.open(src,os.O_RDONLY)
            output=root/"output";output.write_bytes(b"A"*512+b"?"*1536)
            out=os.open(output,os.O_RDWR)
            rawmap=b"0x0 ? 1\n0x0 0x200 +\n0x200 0x600 ?\n"
            mapping=tempfile.TemporaryFile();mapping.write(rawmap);mapping.flush()
            mp=mapping.fileno()
            st=os.fstat(out)
            review={"output":[st.st_dev,st.st_ino],"domain":[512,512],"retries":0,"map_sha256":hashlib.sha256(rawmap).hexdigest(),"max_read_rate":524288}
            r,w=os.pipe()
            def native(args,fds,work,authorized,**kwargs):
                self.assertTrue(authorized())
                if "--version" in args:return b"GNU ddrescue test\n"
                self.assertEqual(fds[0],fd)
                self.assertIn("--max-read-rate=524288",args)
                os.pwrite(fds[1],b"X"*512,512)
                Path(args[-1]).write_text("0x0 ? 1\n0x0 0x400 +\n0x400 0x400 ?\n")
                return b""
            try:
                with patch("xel_importer.dplus_capture.read_only_open",return_value=fd), \
                     patch("xel_importer.dplus_capture.verify_fd"), \
                     patch("xel_importer.dplus_capture.ddrescue_argv",side_effect=lambda source,output,mapping,*a,**k:["ddrescue",str(mapping)]), \
                     patch("xel_importer.dplus_capture.tool",return_value="/usr/bin/ddrescue"), \
                     patch("xel_importer.dplus_capture.run",side_effect=native):
                    worker=NativeCaptureWorker(rec,checks,capture_review=lambda:review)
                    other=root/"other";other.write_bytes(b"Z"*2048)
                    wrong=os.open(other,os.O_RDWR)
                    try:
                        with self.assertRaises(SourceDenied):worker.capture_pass(wrong,mp,r,512,512,0,lambda:True)
                    finally:os.close(wrong)
                    self.assertEqual(other.read_bytes(),b"Z"*2048)
                    with self.assertRaises(SourceDenied):worker.capture_pass(out,mp,r,0,512,0,lambda:True)
                    with self.assertRaises(SourceDenied):worker.capture_pass(out,mp,r,512,512,1,lambda:True)
                    self.assertTrue(worker.capture_pass(out,mp,r,512,512,0,lambda:True).startswith("GNU ddrescue "))
                    self.assertEqual(output.read_bytes(),b"A"*512+b"X"*512+b"?"*1024)
                    self.assertIn(b"0x400 +",os.pread(mp,8192,0))
                    with self.assertRaises(SourceDenied):worker.capture_pass(out,mp,r,512,512,0,lambda:True)
                    worker.close()
                    self.assertTrue(worker.released)
            finally:os.close(out);mapping.close();os.close(r);os.close(w)

    def test_dynamic_registry_new_authority_epoch_invalidates_operator_grant(self):
        from xel_importer.dplus_adapter import DplusReviewedRegistry
        from xel_importer.db import Database
        rec=BlockIdentity("sdz","/sys/devices/disposable",(7,1),12,2048,512,"usb1/2","Fixture",
                          "dynamic-host-rule",(),True,True,"DOCKER_HOTPLUG_AUTHORIZED")
        with tempfile.TemporaryDirectory() as d:
            db=Database(Path(d))
            with db.connect() as conn:conn.execute("INSERT INTO users VALUES(1,'fixture','hash')")
            registry=DplusReviewedRegistry(db,rec)
            epoch="a"*32
            with patch.object(registry.inventory,"epoch",side_effect=lambda:epoch):
                source,=registry.discover()
                registry.decide(source.id,1,"once")
                self.assertEqual(registry.describe(source.id,1)["authorization"],"once")
                epoch="b"*32
                fresh,=registry.discover()
                self.assertNotEqual(source.id,fresh.id)
                self.assertEqual(registry.describe(fresh.id,1)["authorization"],"ask")
                with db.connect() as conn:
                    self.assertFalse(conn.execute("SELECT attached FROM connections WHERE id=?",(source.id,)).fetchone()[0])

    def test_reviewed_dplus_http_routes_expose_both_private_workflows(self):
        from fastapi.testclient import TestClient
        from xel_importer import auth, storage
        from xel_importer.app import create_app
        from xel_importer.dplus_adapter import DplusReviewedRegistry
        from xel_importer.reviewed_imaging import CaptureAttempt
        rec=BlockIdentity("sdz","/sys/devices/disposable",(7,1),12,2048,512,"usb1/2","Fixture",
                          "dynamic-host-rule",(),True,True,"DOCKER_HOTPLUG_AUTHORIZED")
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);root=base/"output";root.mkdir()
            fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
            try:
                st=os.fstat(fd);pin=((st.st_dev,st.st_ino),storage.mount_id(fd))
            finally:os.close(fd)
            def compose(db):
                registry=DplusReviewedRegistry(db,rec)
                source,=registry.discover()
                imp=registry.reviewed_import(source,1,"root",(),"import","a"*32,"b"*32,pin)
                img=registry.reviewed_image(source,1,"root",(),"image",CaptureAttempt("c"*32,"c"*32),
                                            "d"*64,pin,0)
                return registry,imp,img
            origin="https://127.0.0.1:8765"
            app=create_app(base/"state","D+",origin,reviewed_dplus_lab=compose)
            with app.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash("fixture-only-password"),))
            with patch("xel_importer.dplus_adapter._ReviewedDynamicObservation.epoch",return_value="e"*32):
                with TestClient(app,base_url=origin) as client:
                    r=client.post("/api/login",json={"username":"fixture","password":"fixture-only-password"},
                        headers={"Origin":origin,"X-Xel-Request":"1"})
                    self.assertEqual(r.status_code,200)
                    setup=client.get("/api/setup").json()
                    self.assertTrue(setup["reviewed_c_import"] and setup["reviewed_c_imaging"])
                    self.assertFalse(setup["live_usb"])
                    sources=client.get("/api/sources").json()["sources"]
                    self.assertEqual(len(sources),1)
                    self.assertTrue(sources[0]["reviewed_c_import"] and sources[0]["reviewed_c_imaging"])
                    self.assertEqual(sources[0]["authorization"],"ask")
                    self.assertFalse(sources[0]["physical_access"])
