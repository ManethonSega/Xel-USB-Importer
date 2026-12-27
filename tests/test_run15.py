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

    def test_admission_revoked_during_sealed_fingerprint_closes_holder(self):
        control=Control();fd=native_reader.seal_image(self.payload)
        checks=0
        def allowed():
            nonlocal checks
            checks+=1
            return checks<3
        with self.assertRaisesRegex(SourceDenied,"admission"):
            native.CaptureLease(fd,self.record,control,self.sha,fixture=True,admission_check=allowed)
        self.assertTrue(control.closed)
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

    def test_selected_copy_windows_and_retry_stay_inside_exact_scope(self):
        from xel_importer.native_acquisition import acquisition_passes, scope_readable
        domain=4*1024**2;size=3*domain;selection=(domain-512,domain+1024)
        claims=[]
        def claim(offset,length):claims.append((offset,length));return True
        passes=list(acquisition_passes(size,domain,1,lambda:1,claim,selection=selection))
        self.assertEqual(passes,[(domain-512,512,0),(domain,domain,0),(2*domain,512,0),(*selection,1)])
        self.assertEqual(claims,[p[:2] for p in passes[:-1]])
        self.assertEqual(scope_readable([(0,domain,'+'),(domain,domain,'?'),(2*domain,domain,'+')],selection),1024)

    def test_selected_geometry_is_immutable_and_bounded(self):
        from xel_importer.reviewed_native_acquisition import capture_scope
        size=4*1024**3+4096;selection=(size-2048,1024)
        self.assertEqual(capture_scope(size,512,selection),selection)
        for invalid in [(True,512),(512,0),(-512,512),(1,512),(size,512),(0,size),[512,513]]:
            with self.subTest(invalid=invalid),self.assertRaises(SourceDenied):capture_scope(size,512,invalid)
        self.assertEqual(capture_scope(size,512,None),(0,size))
        self.assertEqual(capture_scope(8*1024**3+512,512,None),(0,8*1024**3+512))
        with self.assertRaises(SourceDenied):capture_scope(2**63,512,None)
        with self.assertRaises(ValueError):CaptureAttempt('job','job',domain=[512,1024])
        self.assertEqual(CaptureAttempt('job','job',domain=selection).domain,selection)

    def test_large_whole_geometry_and_durable_policy(self):
        from dataclasses import replace
        from xel_importer.reviewed_imaging import ReviewedImageAdapter
        from xel_importer.imaging import ArchiveEngine,native_copy_domain,native_copy_policy
        from xel_importer.importer import ImportEngine
        from xel_importer.native_acquisition import acquisition_passes
        size=4*1024**3+4096;domain=1024**3
        self.assertEqual(native_copy_domain(native.ENGINE,size,None),domain)
        self.assertEqual(native_copy_domain(native.ENGINE,size,(512,512)),native.DOMAIN)
        self.assertEqual(native_copy_policy(native.ENGINE,None,size),f"copy-only-domain-v2:{domain}:whole:{size}")
        self.assertEqual(native_copy_policy(native.ENGINE,(512,512),size),f"copy-only-domain-v1:{native.DOMAIN}:selected:512:512")
        self.assertEqual(native_copy_policy(native.ENGINE,None,4096),f"copy-only-domain-v1:{native.DOMAIN}")
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db=Database(base/"state");root=base/"root";root.mkdir();st=root.stat()
            with db.connect() as c:
                c.execute("INSERT INTO users VALUES(1,'lab','placeholder')")
                c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,'root')")
                c.execute("UPDATE import_settings SET min_free_bytes=0")
            cid,job=uuid.uuid4().hex,uuid.uuid4().hex
            record=replace(self.record,size=size)
            attempt=CaptureAttempt(job,job)
            adapter=ReviewedImageAdapter(db,record,cid,1,"root",(),"large",attempt,self.sha,
                 source_current=lambda r:r==record,lease_factory=lambda *a:self.fail("Unit contract must not open source"))
            with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
            imports=ImportEngine(db,adapter);self.addCleanup(imports.shutdown);archives=ArchiveEngine(db,adapter,imports)
            # Mock capacity only: the hosted managed gate must reserve actual
            # logical space and acquire/hash all bytes. No data copied here.
            with patch.object(archives,"_capacity",return_value={}):
                archives.prepare(1,cid,"root",[],"large",1,reviewed_job=job)
            with db.connect() as c:
                c.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
                self.assertEqual([tuple(r) for r in c.execute("SELECT offset,bytes,status FROM image_ranges WHERE image_id=?",(job,))],[(0,size,"?")])
            self.assertTrue(archives._claim_native_copy(job,0,domain))
            self.assertFalse(archives._claim_native_copy(job,0,domain))
            with self.assertRaises(ImportDenied):archives._claim_native_copy(job,domain,native.DOMAIN)
            attempts=list(acquisition_passes(size,domain,1,lambda:archives._claim_native_retry(job),lambda o,n:archives._claim_native_copy(job,o,n)))
            self.assertEqual(attempts,[(domain,domain,0),(2*domain,domain,0),(3*domain,domain,0),(4*domain,4096,0),(0,size,1)])
            with db.connect() as c:c.execute("UPDATE events SET detail=? WHERE kind='native-copy-policy' AND job_id=?",(f"copy-only-domain-v1:{native.DOMAIN}",job))
            with self.assertRaisesRegex(ImportDenied,"lifetime policy"):
                archives._claim_native_copy(job,domain,domain)
            with self.assertRaisesRegex(ImportDenied,"lifetime policy"):
                archives._claim_native_retry(job)

    def test_retained_review_rechecks_scope_after_hash_read(self):
        from xel_importer.reviewed_imaging import ReviewedImageAdapter
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db=Database(base/"state");root=base/"root";root.mkdir();st=root.stat()
            with db.connect() as c:
                c.execute("INSERT INTO users VALUES(1,'lab','placeholder')")
                c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,'root')")
            cid,job=uuid.uuid4().hex,uuid.uuid4().hex
            map_bytes=b"0 ? 1\n0 4096 ?\n"
            attempt=CaptureAttempt(job,"fresh-receipt",self.sha,hashlib.sha256(map_bytes).hexdigest())
            scope_current=True
            adapter=ReviewedImageAdapter(db,self.record,cid,1,"root",(),"retained",attempt,self.sha,
                 source_current=lambda r:scope_current,lease_factory=lambda *a:self.fail("No source opening during retained review"))
            with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
            t=dict(id=job,connection_id=cid,user_id=1,root_id="root",parent_parts="[]",name="retained",selection="null")
            image=base/"image";mp=base/"map";image.write_bytes(self.payload);mp.write_bytes(map_bytes)
            with image.open("rb") as f,mp.open("rb") as m:
                actual=os.pread
                def revoke(fd,n,off):
                    nonlocal scope_current
                    if fd==m.fileno():self.fail("Read map after source review revoked")
                    data=actual(fd,n,off);scope_current=False;return data
                with patch("xel_importer.reviewed_imaging.os.pread",side_effect=revoke):
                    with self.assertRaisesRegex(SourceDenied,"unavailable"):
                        adapter.validate_resume(t,{},f.fileno(),m.fileno())
                scope_current=True;checks=0
                def mutate_after_read():
                    nonlocal checks
                    checks+=1
                    if checks==2:
                        with image.open("r+b") as output:output.write(b"y");output.flush()
                with self.assertRaisesRegex(SourceDenied,"changed"):
                    adapter.validate_resume(t,{},f.fileno(),m.fileno(),check=mutate_after_read)

    def test_selected_archive_scope_policy_and_report(self):
        from xel_importer.reviewed_imaging import ReviewedImageAdapter
        from xel_importer.imaging import ArchiveEngine
        from xel_importer.importer import ImportEngine
        from xel_importer import native_process
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db=Database(base/"state");root=base/"root";root.mkdir();st=root.stat()
            with db.connect() as c:
                c.execute("INSERT INTO users VALUES(1,'lab','placeholder')")
                c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,'root')")
                c.execute("UPDATE import_settings SET min_free_bytes=0")
            cid,job=uuid.uuid4().hex,uuid.uuid4().hex;domain=(512,1024);control=Control()
            attempt=CaptureAttempt(job,job,domain=domain)
            adapter=ReviewedImageAdapter(db,self.record,cid,1,"root",(),"selected",attempt,self.sha,
                source_current=lambda r:r==self.record,
                lease_factory=lambda a,allowed:native.CaptureLease(native_reader.seal_image(self.payload),self.record,control,self.sha,fixture=True,domain=a.domain,admission_check=allowed))
            with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
            imports=ImportEngine(db,adapter);archives=ArchiveEngine(db,adapter,imports)
            commands=[]
            def builder(src,dst,map_path,sector,size,retries,first,offset,length,**kwargs):
                commands.append((offset,length,retries));return ["fake",str(map_path)]
            def worker(argv,fds,work,authorized,**kwargs):
                self.assertTrue(authorized())
                if "--version" in argv:return b"GNU ddrescue test\n"
                self.assertEqual(os.pwrite(fds[1],os.pread(fds[0],domain[1],domain[0]),domain[0]),domain[1])
                Path(argv[1]).write_text("0 + 1\n0 512 ?\n512 1024 +\n1536 2560 ?\n")
                return b""
            try:
                self.assertEqual(archives.preview(1,cid,"root",[],"selected",reviewed_job=job)["capture_domain"],list(domain))
                archives.prepare(1,cid,"root",[],"selected",2,reviewed_job=job)
                with patch.object(native,"tool",return_value="fake"),patch.object(native,"ddrescue_argv",side_effect=builder),patch.object(native,"run",side_effect=worker):
                    archives.run_image(job)
                report=archives.report(1,job)
                self.assertEqual(report["state"],"completed",report["detail"])
                self.assertEqual(report["image"]["status"],"partial")
                self.assertEqual(report["capture_domain"],{"offset":512,"bytes":1024,"readable_bytes":1024,"excluded_bytes":3072})
                self.assertEqual(report["native_retry_passes_reserved"],0)
                self.assertEqual(report["native_copy_domains_reserved"],1)
                self.assertEqual(commands,[(512,1024,0)])
                self.assertTrue(control.closed)
                self.assertTrue(archives.verify(1,job)["map_matches"])
                self.assertEqual((root/"selected"/"disk.img").read_bytes(),bytes(512)+self.payload[512:1536]+bytes(2560))
                with self.assertRaises(ImportDenied):archives.resume(1,job,cid,2,reviewed_attempt=job)
                with self.assertRaises(ImportDenied):archives.inspect(1,job)
                # The selected grant transaction used to omit jobs.operation.
                # Exercise a positive charged reservation (no native command).
                with db.connect() as c:c.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
                self.assertEqual(archives._claim_native_retry(job),1)
                with db.connect() as c:
                    c.execute("UPDATE native_checkpoints SET publish_state='pending' WHERE image_id=?",(job,))
                self.assertIsNone(archives.report(1,job)["capture_domain"]["readable_bytes"])
                with db.connect() as c:
                    c.execute("UPDATE native_checkpoints SET publish_state='committed' WHERE image_id=?",(job,))
                    c.execute("UPDATE archive_tasks SET selection='[0,512]' WHERE job_id=?",(job,))
                with self.assertRaises(ImportDenied):archives.report(1,job)
                with db.connect() as c,self.assertRaises(ImportDenied):
                    archives._require_selected_policy(c,archives._task(job),archives.image(1,job))
                # Even a new whole-disk review must not be able to erase
                # this job's original selected policy to spend a full retry.
                with db.connect() as c:
                    c.execute("UPDATE archive_tasks SET selection=NULL WHERE job_id=?",(job,))
                    c.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
                with self.assertRaisesRegex(ImportDenied,"Original selected"):
                    archives._claim_native_retry(job)
                with self.assertRaises(SourceDenied):
                    native_process.run(["/not-ddrescue"],[],base,lambda:True,file_limit=4*1024**3)
            finally:imports.shutdown()
