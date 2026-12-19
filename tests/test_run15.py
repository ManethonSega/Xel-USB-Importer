"""Reviewed imaging safety contracts. Actual ddrescue and loops run in CI labs."""
import fcntl
import hashlib
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from xel_importer import native_reader,raw_fixture,reviewed_native_acquisition as native
from xel_importer.c_source import BlockIdentity
from xel_importer.devices import SourceDenied
from xel_importer.db import Database
from xel_importer.importer import ImportDenied
from xel_importer.jobs import quarantine_source
from xel_importer.reviewed_imaging import CaptureAttempt
from xel_importer.tool_engines import parse_ddrescue_map,ddrescue_argv

class Control:
    def __init__(self):self.current=True;self.closed=False;self.confirm=True
    def check(self):
        if not self.current:raise SourceDenied("Independent control revoked")
    def close(self):self.closed=True;return self.confirm

class Tests(unittest.TestCase):
    def setUp(self):
        self.payload=b"x"*4096
        self.record=BlockIdentity("sda","/sys/generated",(8,0),12,len(self.payload),512,"usb1/1","Test","fixture",(),True,True,"DISPOSABLE_ONLY")
        self.sha=hashlib.sha256(self.payload).hexdigest()

    def test_exact_sealed_fd_and_revocation(self):
        control=Control();fd=native_reader.seal_image(self.payload)
        lease=native.CaptureLease(fd,self.record,control,self.sha,fixture=True)
        self.assertTrue(lease.check())
        control.current=False
        with self.assertRaises(SourceDenied):lease.check()
        self.assertTrue(lease.close());self.assertTrue(control.closed)
        with self.assertRaises(OSError):os.fstat(fd)

    def test_unsealed_file_refused(self):
        with tempfile.TemporaryFile() as f:
            f.write(self.payload);f.flush()
            fd=os.open("/proc/self/fd/"+str(f.fileno()),os.O_RDONLY)
            control=Control()
            with self.assertRaises((SourceDenied,OSError)):native.CaptureLease(fd,self.record,control,self.sha,fixture=True)
            self.assertTrue(control.closed)
            with self.assertRaises(OSError):os.fstat(fd)

    def test_wrong_digest_refused(self):
        control=Control();fd=native_reader.seal_image(self.payload)
        with self.assertRaises(SourceDenied):native.CaptureLease(fd,self.record,control,"0"*64,fixture=True)
        self.assertTrue(control.closed)

    def test_no_physical_fd_from_regular_fixture(self):
        control=Control();fd=native_reader.seal_image(self.payload)
        with self.assertRaises(SourceDenied):native.CaptureLease(fd,self.record,control,self.sha)
        self.assertTrue(control.closed)

    def test_release_not_claimed_on_control_failure(self):
        control=Control();fd=native_reader.seal_image(self.payload)
        lease=native.CaptureLease(fd,self.record,control,self.sha,fixture=True)
        control.confirm=False
        with self.assertRaisesRegex(SourceDenied,"release"):lease.close()
        with self.assertRaises(OSError):os.fstat(fd)

    def test_native_child_unreaped_means_unconfirmed(self):
        control=Control();fd=native_reader.seal_image(self.payload)
        lease=native.CaptureLease(fd,self.record,control,self.sha,fixture=True);lease.tainted=True
        with self.assertRaises(SourceDenied):lease.close()

    def test_distinguishes_bad_pending_and_readable(self):
        # Actual parser semantics; not a manufactured claim of physical I/O errors.
        parsed=parse_ddrescue_map("0x0 ? 1\n0 512 +\n512 512 -\n1024 512 *\n1536 512 /\n2048 2048 ?\n",4096)
        with tempfile.TemporaryFile() as f:
            f.write(self.payload);f.flush()
            rows=native._checkpoint_rows(f.fileno(),parsed,[],512,lambda:True)
        self.assertEqual([(r["status"],r["bytes"]) for r in rows],[("+",512),("-",512),("?",512),("?",512),("?",2048)])
        self.assertIsNone(rows[1]["hash"])

    def test_map_regression_and_changed_bytes_denied(self):
        previous=[dict(offset=0,bytes=512,status="+",hash=hashlib.sha256(b"x"*512).hexdigest())]
        with tempfile.TemporaryFile() as f:
            f.write(self.payload);f.flush()
            parsed=parse_ddrescue_map("0 ? 1\n0 4096 ?\n",4096)
            with self.assertRaises(SourceDenied):native._checkpoint_rows(f.fileno(),parsed,previous,512,lambda:True)
            parsed=parse_ddrescue_map("0 ? 1\n0 4096 +\n",4096)
            f.seek(0);f.write(b"a");f.flush()
            with self.assertRaises(SourceDenied):native._checkpoint_rows(f.fileno(),parsed,previous,512,lambda:True)

    def test_map_non_sector_boundary_denied(self):
        parsed=parse_ddrescue_map("0 ? 1\n0 513 +\n513 3583 ?\n",4096)
        with tempfile.TemporaryFile() as f:
            with self.assertRaises(SourceDenied):native._checkpoint_rows(f.fileno(),parsed,[],512,lambda:True)

    def test_resume_requires_both_digests(self):
        with self.assertRaises(ValueError):CaptureAttempt("job","attempt",self.sha)
        with self.assertRaises(ValueError):CaptureAttempt("job","attempt","invalid",self.sha)
        self.assertEqual(CaptureAttempt("job","attempt",self.sha,self.sha).receipt,"attempt")

    def test_quarantine_persists_after_restart(self):
        with tempfile.TemporaryDirectory() as d:
            db=Database(Path(d)/"state")
            with db.connect() as c:
                c.execute("INSERT INTO media VALUES('m','medium','digest')")
                c.execute("INSERT INTO devices VALUES('dev','device','model',NULL,'port')")
                c.execute("INSERT INTO connections VALUES('cid','m','port',1)")
                c.execute("INSERT INTO connection_details VALUES('cid','dev','digest',0,'[]')")
            quarantine_source(db,"cid","unconfirmed")
            Database(db.state).recover()
            with db.connect() as c:self.assertEqual(c.execute("SELECT reason FROM source_quarantine WHERE device_id='dev'").fetchone()[0],"unconfirmed")

    def test_block_contract_cannot_use_regular_fd(self):
        fd=native_reader.seal_image(self.payload)
        try:
            with tempfile.TemporaryDirectory() as directory:
                with (Path(directory)/"out").open("w+b") as out:
                    with self.assertRaises(ValueError):ddrescue_argv(fd,out.fileno(),Path(directory)/"map",512,4096,reviewed_block=self.record)
        finally:os.close(fd)
