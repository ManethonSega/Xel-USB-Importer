import errno
import hashlib
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter, SourceDenied
from xel_importer.importer import ImportDenied, ImportEngine
from xel_importer.imaging import ArchiveEngine
from xel_importer import raw_fixture as fixture, storage

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.state=Path(self.temp.name);self.db=Database(self.state)
        self.root=self.state/"archive";self.root.mkdir();st=self.root.stat()
        with self.db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'xel','placeholder')")
            c.execute("INSERT INTO users VALUES(2,'other','placeholder')")
            c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(self.root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("UPDATE import_settings SET min_free_bytes=0")
        self.adapter=SyntheticAdapter(self.db)
        self.imports=ImportEngine(self.db,self.adapter);self.addCleanup(self.imports.shutdown)
        self.engine=ArchiveEngine(self.db,self.adapter,self.imports)
        self.a,self.b=self.adapter.discover()

    def approve(self,source=None):
        source=source or self.a;self.adapter.approve(source.id,1);return source

    def prepare(self,name="image",retries=0,chain=None):
        self.approve()
        return self.engine.prepare(1,self.a.id,"root",[],name,retries,chain)

    def complete(self,name="image"):
        j=self.prepare(name);self.engine.run_image(j)
        self.assertEqual(self.engine.report(1,j)["state"],"completed",self.engine.report(1,j)["detail"])
        return j

    def resume(self,j,retries=0,source=None):
        source=self.approve(source)
        self.engine.resume(1,j,source.id,retries)
        self.engine.run_image(j)

    def test_whole_disk_compare_coverage_and_protection(self):
        j=self.complete()
        raw=fixture.whole_disk(self.a.medium);image=self.root/"image"/"disk.img"
        self.assertEqual(image.read_bytes(),raw)
        self.assertEqual(len(raw)%512,0)
        self.assertEqual(raw[-512:-496],b"XEL-TAIL-ARCHIVE")
        r=self.engine.report(1,j)
        self.assertEqual(r["image"]["coverage"]["readable_bytes"],len(raw))
        self.assertEqual(r["image"]["sha256"],hashlib.sha256(raw).hexdigest())
        self.assertEqual(r["output_allocated_bytes"],image.stat().st_blocks*512)
        self.assertIsNone(r["native_retry_passes_reserved"])
        self.assertEqual(image.stat().st_mode&0o777,0o400)
        self.assertTrue(self.adapter.status(self.a.id)["safe_to_remove"])
        self.assertTrue(self.engine.verify(1,j)["matches"])
        self.approve()
        with self.assertRaises(ImportDenied):self.engine.compare(1,j,self.a.id,False)
        self.assertTrue(self.engine.compare(1,j,self.a.id,True)["matches"])
        # Explicit byte modification detects saved-image tampering.
        image.chmod(0o600)
        with image.open("r+b") as f:f.write(b"BAD")
        self.assertFalse(self.engine.verify(1,j)["matches"])
        with self.assertRaises(ImportDenied):self.engine.inspect(1,j)

    def test_bad_sector_first_pass_and_bounded_retry(self):
        j=self.prepare(retries=1)
        orig=self.adapter.read_raw;calls=[];bad=fixture.CHUNK+512
        def damaged(connection,lease,offset,length):
            calls.append((offset,length))
            if offset<=bad<offset+length:raise OSError(errno.EIO,"Bad sector")
            return orig(connection,lease,offset,length)
        with patch.object(self.adapter,"read_raw",side_effect=damaged):self.engine.run_image(j)
        r=self.engine.report(1,j);cv=r["image"]["coverage"]
        self.assertEqual(r["image"]["status"],"partial",r["detail"])
        self.assertEqual(cv["unreadable_bytes"],512);self.assertEqual(cv["untried_bytes"],0)
        self.assertEqual(cv["readable_bytes"],fixture.SIZE-512)
        self.assertEqual(sum(r["attempts"] for r in r["ranges"] if r["offset"]==bad),2)
        first_sector=next(i for i,(_,n) in enumerate(calls) if n==512)
        self.assertGreater(first_sector,10)
        self.assertTrue(self.engine.verify(1,j)["matches"])
        with self.assertRaises(ImportDenied):self.engine.inspect(1,j)
        self.resume(j,2)
        self.assertEqual(self.engine.report(1,j)["image"]["status"],"complete")
        self.assertEqual((self.root/"image"/"disk.img").read_bytes(),fixture.whole_disk(self.a.medium))

    def test_native_retry_charge_survives_interrupted_job_and_database_reopen(self):
        with patch("xel_importer.native_acquisition.enabled",return_value=True):
            job=self.prepare(retries=2)
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
        self.assertTrue(self.engine._claim_native_retry(job))

        self.db=Database(self.state)
        self.db.recover()
        self.engine.db=self.db
        self.assertFalse(self.engine._claim_native_retry(job))
        self.assertEqual(self.engine.report(1,job)["native_retry_passes_reserved"],1)
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
        self.assertTrue(self.engine._claim_native_retry(job))
        self.assertFalse(self.engine._claim_native_retry(job))
        self.assertEqual(self.engine.report(1,job)["native_retry_passes_reserved"],2)

    def test_archive_report_does_not_read_allocation_from_replaced_image(self):
        job=self.complete()
        image=self.root/"image"/"disk.img"
        moved=image.with_name("retained.img")
        image.rename(moved)
        image.write_bytes(moved.read_bytes())
        self.assertIsNone(self.engine.report(1,job)["output_allocated_bytes"])

    def test_legacy_native_job_without_retry_history_fails_closed(self):
        with patch("xel_importer.native_acquisition.enabled",return_value=True):
            job=self.prepare(retries=1)
            with self.db.connect() as conn:
                conn.execute("DELETE FROM events WHERE job_id=? AND kind='native-retry-budget'",(job,))
                conn.execute("UPDATE jobs SET state='interrupted' WHERE id=?",(job,))
                conn.execute("UPDATE images SET status='interrupted' WHERE id=?",(job,))
                conn.execute("DELETE FROM reservations WHERE job_id=?",(job,))
            self.engine.resume(1,job,self.a.id,2)
            with self.db.connect() as conn:
                conn.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
        self.assertFalse(self.engine._claim_native_retry(job))
        self.assertIsNone(self.engine.report(1,job)["native_retry_passes_reserved"])

    def test_stop_disconnect_wrong_source_then_resume(self):
        j=self.prepare()
        orig=self.adapter.read_raw
        def remove(connection,lease,offset,length):
            result=orig(connection,lease,offset,length)
            if offset==fixture.CHUNK:self.adapter.disconnect(connection)
            return result
        with patch.object(self.adapter,"read_raw",side_effect=remove):self.engine.run_image(j)
        self.assertEqual(self.engine.report(1,j)["state"],"interrupted")
        self.assertGreater(self.engine.report(1,j)["image"]["coverage"]["untried_bytes"],0)
        self.approve(self.b)
        with self.assertRaises(ImportDenied):self.engine.resume(1,j,self.b.id,0)
        a=self.adapter.attach("demo-1","fixture-a","Sample USB A")
        self.resume(j,source=a)
        self.assertEqual(self.engine.report(1,j)["state"],"completed")

    def test_deliberate_stop_and_map_tamper(self):
        j=self.prepare()
        orig=self.adapter.read_raw
        def stop(connection,lease,offset,length):
            if offset==fixture.CHUNK:self.engine.stop(1,j)
            return orig(connection,lease,offset,length)
        with patch.object(self.adapter,"read_raw",side_effect=stop):self.engine.run_image(j)
        self.assertEqual(self.engine.report(1,j)["state"],"interrupted")
        mp=self.root/"image"/"disk.map"
        before=mp.read_bytes();mp.write_bytes(before+b"# different map")
        self.approve()
        with self.assertRaises(ImportDenied):self.engine.resume(1,j,self.a.id,0)
        mp.write_bytes(before)
        self.resume(j)
        self.assertEqual(self.engine.report(1,j)["state"],"completed")

    def test_revocation_and_retained_image_tampering(self):
        j=self.prepare();orig=self.adapter.read_raw
        def revoke(connection,lease,offset,length):
            data=orig(connection,lease,offset,length)
            if offset==fixture.CHUNK:self.adapter.revoke(connection,1)
            return data
        with patch.object(self.adapter,"read_raw",side_effect=revoke):self.engine.run_image(j)
        self.assertEqual(self.engine.report(1,j)["state"],"interrupted")
        p=self.root/"image"/"disk.img"
        with p.open("r+b") as f:f.write(b"tamper")
        self.approve()
        with self.assertRaises(ImportDenied):self.engine.resume(1,j,self.a.id,0)

    def test_extract_tree_and_deleted_metadata_detached(self):
        j=self.complete()
        self.adapter.release(self.a.id)
        scan=self.engine.inspect(1,j)
        self.assertTrue(scan["supported"])
        self.assertEqual(scan["partitions"][0]["start_sector"],fixture.START)
        docs=next(e["id"] for e in scan["entries"] if e["path"]==["DOCS"])
        k=self.engine.prepare_recovery(1,j,"root",[],"extract","extract",[docs])
        self.engine.run_recovery(k)
        report=self.engine.report(1,k)
        self.assertEqual(report["state"],"completed",report["detail"])
        self.assertEqual((self.root/"extract"/"DOCS"/"HELLO.TXT").read_bytes(),b"Saved on fixture-a\n")
        self.assertFalse((self.root/"extract"/"EMPTY").exists())
        full=self.engine.prepare_recovery(1,j,"root",[],"all","extract")
        self.engine.run_recovery(full)
        self.assertTrue((self.root/"all"/"EMPTY").is_dir())
        deleted=next(e["id"] for e in scan["entries"] if e["deleted"])
        k=self.engine.prepare_recovery(1,j,"root",[],"deleted","metadata",[deleted])
        self.engine.run_recovery(k)
        r=self.engine.report(1,k)
        self.assertEqual(r["state"],"completed",r["detail"])
        self.assertEqual((self.root/"deleted"/"_OST.TXT").read_bytes(),b"Deleted but still recoverable on fixture-a\n")
        self.assertIn("missing",r["entries"][0]["note"])
        self.assertTrue(self.engine.verify(1,j)["matches"])

    def test_deep_signature_selection_and_free_space(self):
        j=self.complete()
        self.adapter.release(self.a.id)
        k=self.engine.prepare_recovery(1,j,"root",[],"carve","deep",types=["png"],free_only=True)
        self.engine.run_recovery(k)
        r=self.engine.report(1,k)
        self.assertEqual(r["state"],"completed",r["detail"])
        results=list((self.root/"carve").iterdir());self.assertEqual(len(results),1)
        self.assertEqual(results[0].suffix,".png");self.assertEqual(results[0].read_bytes(),fixture.png())
        self.assertIn("unknown",r["entries"][0]["note"])
        self.assertTrue(self.engine.verify(1,j)["matches"])

    def test_register_existing_image_search_unsupported_and_permissions(self):
        p=self.root/"known.img";p.write_bytes(fixture.whole_disk("fixture-b"))
        j=self.engine.register(1,"root",[],"known.img","Old laptop",["archive","laptop"])
        self.assertEqual(len(self.engine.library(1,"laptop")),1)
        self.assertEqual(self.engine.library(2),[])
        self.assertTrue(self.engine.inspect(1,j)["supported"])
        self.assertEqual(self.engine.library(1,"archive")[0]["status"],"registered")
        self.assertEqual(p.stat().st_mode&0o777,0o644)
        with self.assertRaises(ImportDenied):self.engine.inspect(2,j)
        with self.assertRaises(ImportDenied):self.engine.register(1,"root",[],"known.img","other",[])
        unknown=self.root/"unknown.img";unknown.write_bytes(b"\0"*512)
        k=self.engine.register(1,"root",[],"unknown.img","Unknown",[])
        self.assertFalse(self.engine.inspect(1,k)["supported"])
        with self.assertRaises(ImportDenied):self.engine.prepare_recovery(1,k,"root",[],"unsafe","deep")
        (self.root/"symlink.img").symlink_to(p)
        with self.assertRaises((ImportDenied,storage.StorageDenied)):self.engine.register(1,"root",[],"symlink.img","Refuse",[])
        self.engine.tag(1,j,["updated"])
        self.assertEqual(self.engine.library(1,"updated")[0]["id"],j)
        with self.db.connect() as conn:conn.execute("DELETE FROM root_grants WHERE user_id=1")
        self.assertEqual(self.engine.library(1),[])
        with self.assertRaises(storage.StorageDenied):self.engine.inspect(1,j)

    def test_space_and_cross_engine_source_and_output_reservations(self):
        self.approve()
        with self.db.connect() as conn:conn.execute("UPDATE import_settings SET min_free_bytes=?",(2**60,))
        with self.assertRaises(ImportDenied):self.engine.prepare(1,self.a.id,"root",[],"blocked")
        with self.db.connect() as conn:conn.execute("UPDATE import_settings SET min_free_bytes=0")
        j=self.prepare()
        with self.assertRaises(ImportDenied):self.imports.prepare(1,self.a.id,"root",[],"file",None)
        self.approve(self.b)
        with self.assertRaises(ImportDenied):self.imports.prepare(1,self.b.id,"root",[],"image",None)
        self.engine.run_image(j)
        with self.assertRaises(ImportDenied):self.engine.prepare_recovery(1,j,"root",[],"image","extract")

    def test_chain_complete_and_incomplete(self):
        j=self.prepare(chain="metadata")
        self.engine.run_image(j)
        for _ in range(100):
            i=self.engine.image(1,j)
            if i["chain_state"]=="recovery completed":break
            time.sleep(.02)
        self.assertEqual(i["chain_state"],"recovery completed",i)
        self.assertEqual(self.engine.report(1,i["chain_job"])["state"],"completed")
        self.assertTrue(self.adapter.status(self.a.id)["safe_to_remove"])
        k=self.prepare(name="partial",chain="deep")
        orig=self.adapter.read_raw
        def damaged(connection,lease,offset,length):
            if offset==0:raise OSError(errno.EIO,"Read error")
            return orig(connection,lease,offset,length)
        with patch.object(self.adapter,"read_raw",side_effect=damaged):self.engine.run_image(k)
        i=self.engine.image(1,k)
        self.assertEqual(i["chain_state"],"review required")
        self.assertIsNone(i["chain_job"])
        with self.assertRaises(ImportDenied):self.engine.continue_chain(1,k)

    def test_chain_insufficient_space_pauses_then_retries(self):
        j=self.prepare(chain="metadata")
        original=self.engine.prepare_recovery
        def no_space(*args,**kwargs):
            with self.db.connect() as conn:conn.execute("UPDATE import_settings SET min_free_bytes=?",(2**60,))
            return original(*args,**kwargs)
        with patch.object(self.engine,"prepare_recovery",side_effect=no_space):self.engine.run_image(j)
        i=self.engine.image(1,j)
        self.assertEqual(i["status"],"complete")
        self.assertIn("review required",i["chain_state"])
        self.assertIsNone(i["chain_job"])
        with self.db.connect() as conn:conn.execute("UPDATE import_settings SET min_free_bytes=0")
        k=self.engine.continue_chain(1,j)
        for _ in range(100):
            if self.engine.report(1,k)["state"] not in ("queued","running"):break
            time.sleep(.02)
        self.assertEqual(self.engine.report(1,k)["state"],"completed")

    def test_completed_map_tamper_separate_from_checksum(self):
        j=self.complete()
        p=self.root/"image"/"disk.map";p.chmod(0o600);p.write_bytes(b"bad map")
        r=self.engine.verify(1,j)
        self.assertTrue(r["matches"])
        self.assertFalse(r["map_matches"])
        with self.assertRaises(ImportDenied):self.engine.inspect(1,j)
        self.adapter.approve(self.a.id,1)
        with self.assertRaises(ImportDenied):self.engine.compare(1,j,self.a.id,True)

    def test_resume_after_restart(self):
        j=self.prepare()
        self.db.recover()
        self.assertEqual(self.engine.image(1,j)["status"],"interrupted")
        self.assertEqual(self.engine.report(1,j)["state"],"interrupted")
        # No stale permission survives the restart.
        adapter=SyntheticAdapter(self.db);self.engine.adapter=adapter;self.a=adapter.discover()[0]
        self.adapter=adapter
        self.resume(j)
        self.assertEqual(self.engine.report(1,j)["state"],"completed")

if __name__=="__main__":unittest.main()
