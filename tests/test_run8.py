"""Run 8: saved image provenance, durable catalog jobs and process supervision."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import test_imaging
from xel_importer import native_reader, native_process, raw_fixture
from xel_importer.devices import SourceDenied
from xel_importer.importer import ImportDenied

class Run8Tests(unittest.TestCase):
    setUp=test_imaging.ArchiveTests.setUp

    def indexed(self):
        p=self.root/"saved.img";p.write_bytes(raw_fixture.whole_disk("fixture-b"))
        job,image=self.engine.queue_register(1,"root",[],p.name,"Saved image",["test"])
        self.assertEqual(self.engine.image(1,image)["status"],"indexing")
        self.engine.run_catalog(job)
        self.assertEqual(self.engine.report(1,job)["state"],"completed")
        return p,image

    def test_queue_index_and_verify_preserve_original_digest(self):
        p,image=self.indexed()
        baseline=self.engine.image(1,image)["hash"]
        j=self.engine.queue_verify(1,image);self.engine.run_catalog(j)
        self.assertEqual(self.engine.report(1,j)["state"],"completed")
        with p.open("r+b") as f:f.write(b"changed")
        j=self.engine.queue_verify(1,image);self.engine.run_catalog(j)
        self.assertEqual(self.engine.report(1,j)["state"],"failed")
        self.assertEqual(self.engine.image(1,image)["hash"],baseline)

    def test_index_restart_and_retry_without_duplicate(self):
        p=self.root/"saved.img";p.write_bytes(b"x"*512)
        job,image=self.engine.queue_register(1,"root",[],p.name,"Saved",[])
        self.db.recover()
        self.assertEqual(self.engine.image(1,image)["status"],"index interrupted")
        again,same=self.engine.queue_register(1,"root",[],p.name,"Saved",[])
        self.assertEqual(same,image);self.assertNotEqual(job,again)
        self.engine.run_catalog(again)
        self.assertEqual(self.engine.image(1,image)["status"],"registered")

    def test_index_restore_permissions_and_replacement(self):
        p=self.root/"saved.img";p.write_bytes(b"x"*512)
        job,image=self.engine.queue_register(1,"root",[],p.name,"Saved",[])
        p.rename(self.root/"original.img");p.write_bytes(b"x"*512)
        self.engine.run_catalog(job)
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        self.assertIsNone(self.engine.image(1,image)["hash"])

    def test_verify_revoked_before_worker(self):
        p,image=self.indexed();j=self.engine.queue_verify(1,image)
        with self.db.connect() as c:c.execute("DELETE FROM root_grants WHERE user_id=1")
        self.engine.run_catalog(j)
        with self.db.connect() as c:
            self.assertEqual(c.execute("SELECT state FROM jobs WHERE id=?",(j,)).fetchone()[0],"interrupted")

    def test_sealed_snapshot_is_immutable_and_hash_anchored(self):
        p,image=self.indexed();record=self.engine.image(1,image);fd=os.open(p,os.O_RDONLY)
        try:
            sealed=native_reader.seal_saved(fd,record["size"],record["hash"],lambda:True)
            try:
                p.write_bytes(b"z"*record["size"])
                self.assertEqual(hashlib.sha256(os.pread(sealed,record["size"],0)).hexdigest(),record["hash"])
                with self.assertRaises(OSError):os.pwrite(sealed,b"x",0)
                with self.assertRaises(SourceDenied):native_reader.seal_saved(fd,record["size"],record["hash"],lambda:True)
            finally:os.close(sealed)
        finally:os.close(fd)

    def test_sealed_snapshot_refuses_large_and_revoked(self):
        p=self.root/"large.img"
        with p.open("wb") as w:w.truncate(native_reader.MAX_IMAGE+512)
        fd=os.open(p,os.O_RDONLY)
        try:
            with self.assertRaises(SourceDenied):native_reader.seal_saved(fd,p.stat().st_size,"x",lambda:True)
        finally:os.close(fd)
        p.write_bytes(b"x"*512);fd=os.open(p,os.O_RDONLY)
        try:
            with self.assertRaises(SourceDenied):native_reader.seal_saved(fd,512,hashlib.sha256(b"x"*512).hexdigest(),lambda:False)
        finally:os.close(fd)

    def test_supervisor_revocation_and_confirmed_reap(self):
        pidfile=self.state/"worker.pid"
        cmd=[sys.executable,"-c",f"import os,time;open({str(pidfile)!r},'w').write(str(os.getpid()));time.sleep(30)"]
        start=time.monotonic()
        def allowed():return not pidfile.exists()
        with self.assertRaises(SourceDenied):native_process.run(cmd,[],self.state,allowed,timeout=5)
        self.assertTrue(pidfile.exists())
        self.assertFalse(Path("/proc") .joinpath(pidfile.read_text()).exists())
        self.assertLess(time.monotonic()-start,6)

    def test_supervisor_output_bounds_and_success(self):
        self.assertEqual(native_process.run([sys.executable,"-c","print('ok')"],[],self.state,lambda:True),b"ok\n")
        with self.assertRaises(SourceDenied):
            native_process.run([sys.executable,"-c","print('x'*20000)"],[],self.state,lambda:True,limit=1024)


    def test_exact_requested_recovery_folder_not_source_component(self):
        image=test_imaging.ArchiveTests.complete(self)
        j=self.engine.prepare_recovery(1,image,"root",[],"requested recovery folder","extract")
        self.engine.run_recovery(j)
        self.assertEqual(self.engine.report(1,j)["state"],"completed")
        self.assertEqual((self.root/"requested recovery folder"/"DOCS"/"HELLO.TXT").read_bytes(),b"Saved on fixture-a\n")

    prepare=test_imaging.ArchiveTests.prepare
    approve=test_imaging.ArchiveTests.approve

    def test_large_sparse_catalog_geometry_and_library_filters(self):
        import struct
        path=self.root/"large-archive.img";size=native_reader.MAX_IMAGE+4096
        with path.open("wb") as fd:
            fd.truncate(size)
            mbr=bytearray(4096)
            struct.pack_into("<B3sB3sII",mbr,446,0,b"\0"*3,0x83,b"\0"*3,1,100)
            mbr[510:512]=b"\x55\xaa";fd.seek(0);fd.write(mbr)
        job,image=self.engine.queue_register(1,"root",[],path.name,"Large saved disk",["research"],4096)
        self.engine.run_catalog(job)
        record=self.engine.image(1,image)
        self.assertEqual(record["sector"],4096)
        self.assertEqual(record["size"],size)
        for query in ("Large saved","research","large-archive.img","registered","Archive",self.engine.summary(record)["date"]):
            self.assertIn(image,[i["id"] for i in self.engine.library(1,query)],query)
        preview=self.engine.inspect(1,image)
        self.assertFalse(preview["supported"]);self.assertEqual(preview["partitions"][0]["bytes"],100*4096)
        self.assertIn("geometry only",preview["partitions"][0]["status"])
        j=self.engine.queue_verify(1,image);self.engine.run_catalog(j)
        self.assertEqual(self.engine.report(1,j)["state"],"completed")
        self.assertEqual(len(self.engine.summary(record)["recovery_runs"]),2)
        with self.assertRaises(ImportDenied):self.engine.verify(1,image)
        with self.assertRaises(ImportDenied):self.engine.prepare_recovery(1,image,"root",[],"no unsafe parse","extract")

    def test_linked_jobs_hidden_after_destination_revocation(self):
        image=test_imaging.ArchiveTests.complete(self)
        self.assertIn(image,[i["id"] for i in self.engine.library(1,self.engine.summary(self.engine.image(1,image))["original_device"])])
        other=self.state/"another";other.mkdir();st=other.stat()
        with self.db.connect() as c:
            c.execute("INSERT INTO roots VALUES('second','Second',?,'demo',NULL,?,?)",(str(other),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'second')")
        k=self.engine.prepare_recovery(1,image,"second",[],"output","extract");self.engine.run_recovery(k)
        self.assertIn(k,[x["id"] for x in self.engine.summary(self.engine.image(1,image))["recovery_runs"]])
        with self.db.connect() as c:c.execute("DELETE FROM root_grants WHERE user_id=1 AND root_id='second'")
        self.assertNotIn(k,[x["id"] for x in self.engine.summary(self.engine.image(1,image))["recovery_runs"]])
