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

    def test_late_stop_during_source_release_blocks_terminal_success(self):
        job=self.prepare();close=self.adapter.close
        def stop_during_close(*args):
            self.engine.stop(1,job)
            return close(*args)
        with patch.object(self.adapter,"close",side_effect=stop_during_close):
            self.engine.run_image(job)
        report=self.engine.report(1,job)
        self.assertEqual(report["state"],"interrupted",report)
        self.assertNotEqual(report["image"]["status"],"complete",report)
        self.assertIn("terminal publication withheld",report["detail"])

    def test_native_copy_domain_reservation_survives_reopen_and_never_replays_free(self):
        from xel_importer.native_acquisition import DEMO_DOMAIN,acquisition_passes
        with patch("xel_importer.native_acquisition.enabled",return_value=True):
            job=self.prepare(retries=1)
        with self.db.connect() as conn:conn.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
        self.assertTrue(self.engine._claim_native_copy(job,0,DEMO_DOMAIN))
        # Simulate interruption after charge, before any map checkpoint.
        self.db=Database(self.state);self.engine.db=self.db
        self.assertFalse(self.engine._claim_native_copy(job,0,DEMO_DOMAIN))
        with self.assertRaises(ImportDenied):self.engine._claim_native_copy(job,512,DEMO_DOMAIN)
        attempts=list(acquisition_passes(fixture.SIZE,DEMO_DOMAIN,1,lambda:self.engine._claim_native_retry(job),
                                         lambda offset,length:self.engine._claim_native_copy(job,offset,length)))
        self.assertNotIn((0,DEMO_DOMAIN,0),attempts)
        self.assertEqual(attempts[-1],(0,fixture.SIZE,1))
        self.assertEqual(self.engine.report(1,job)["native_retry_passes_reserved"],1)
        self.assertEqual(self.engine.report(1,job)["native_copy_domains_reserved"],(fixture.SIZE+DEMO_DOMAIN-1)//DEMO_DOMAIN)
        self.assertEqual(list(acquisition_passes(fixture.SIZE,DEMO_DOMAIN,1,lambda:self.engine._claim_native_retry(job),
                                                lambda offset,length:self.engine._claim_native_copy(job,offset,length))),[])
        # Independently prepared pre-policy image: an unreserved domain must
        # still fail closed, not merely be blocked by the duplicate check.
        self.approve(self.b)
        with patch("xel_importer.native_acquisition.enabled",return_value=True):
            legacy=self.engine.prepare(1,self.b.id,"root",[],"legacy-copy",0)
        with self.db.connect() as conn:
            conn.execute("UPDATE events SET kind='legacy-copy-policy' WHERE job_id=? AND kind='native-copy-policy'",(legacy,))
            conn.execute("UPDATE jobs SET state='running' WHERE id=?",(legacy,))
        self.assertFalse(self.engine._claim_native_copy(legacy,0,DEMO_DOMAIN))
        self.assertIsNone(self.engine.report(1,legacy)["native_copy_domains_reserved"])
        with self.db.connect() as conn:
            conn.execute("UPDATE events SET kind='native-copy-policy',detail='copy-only-domain-v1:4096' WHERE job_id=? AND kind='legacy-copy-policy'",(legacy,))
        self.assertFalse(self.engine._claim_native_copy(legacy,0,DEMO_DOMAIN))
        self.assertIsNone(self.engine.report(1,legacy)["native_copy_domains_reserved"])


    def test_native_checkpoint_full_engine_contract_with_simulated_native_result(self):
        from xel_importer.tool_engines import parse_ddrescue_map
        from xel_importer import reviewed_native_acquisition as native
        with patch("xel_importer.native_acquisition.enabled",return_value=True):
            job=self.prepare()
        original=fixture.whole_disk(self.a.medium)
        def result(i,image,current_map,authorized,claim_retry,claim_copy):
            self.assertTrue(authorized());self.assertEqual(parse_ddrescue_map(current_map.decode(),i["size"])["readable_bytes"],0)
            os.pwrite(image,original,0);os.fsync(image)
            parsed=parse_ddrescue_map(f"{i['size']} + 1\n0 {i['size']} +\n",i["size"],sector=i["sector"])
            yield native._checkpoint_rows(image,parsed,[],512,authorized),"GNU ddrescue simulated",parsed
        with patch("xel_importer.native_acquisition.capture",side_effect=result):self.engine.run_image(job)
        report=self.engine.report(1,job)
        self.assertEqual(report["state"],"completed",report["detail"])
        self.assertEqual(report["native_map_checkpoint"]["publication"],"committed")
        self.assertEqual(report["native_map_checkpoint"]["status_bytes"]["+"],len(original))
        self.assertTrue(self.engine.verify(1,job)["map_matches"])
        # The stopped archive portability path must certify the exact committed
        # map, not regenerate the legacy three-state serialization.
        from xel_importer import archive_portability
        manifest=archive_portability.build(self.db,"root")
        saved_map=self.root/"image"/"disk.map"
        map_record=next(e for e in manifest["entries"] if e["kind"]=="map")
        self.assertEqual(map_record["sha256"],hashlib.sha256(saved_map.read_bytes()).hexdigest())
        self.assertEqual(map_record["bytes"],saved_map.stat().st_size)
        # Pending publication is not a certified archive, even with exact bytes.
        with self.db.connect() as conn:conn.execute("UPDATE native_checkpoints SET publish_state='pending' WHERE image_id=?",(job,))
        with self.assertRaisesRegex(RuntimeError,"publication pending"):
            archive_portability.build(self.db,"root")
        with self.db.connect() as conn:conn.execute("UPDATE native_checkpoints SET publish_state='committed' WHERE image_id=?",(job,))
        saved_map.chmod(0o600);data=saved_map.read_bytes()
        saved_map.write_bytes(data[:-2]+b"-\n")
        with self.assertRaisesRegex(RuntimeError,"Canonical map differs"):
            archive_portability.build(self.db,"root")

    def test_native_checkpoint_upgrade_preserves_legacy_rows(self):
        import sqlite3
        from xel_importer.db import MIGRATIONS
        from xel_importer import maintenance
        from xel_importer.imaging import write_all
        separate=tempfile.TemporaryDirectory();self.addCleanup(separate.cleanup)
        external=Path(separate.name);legacy=external/"legacy-state";root=external/"legacy-archive";root.mkdir()
        # Construct the actual prior schema without removing any existing table.
        with patch("xel_importer.db.MIGRATIONS",MIGRATIONS[:-1]):
            previous_db=Database(legacy)
        st=root.stat()
        with previous_db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'legacy-user','placeholder')")
            conn.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            conn.execute("UPDATE import_settings SET min_free_bytes=0")
        adapter=SyntheticAdapter(previous_db);imports=ImportEngine(previous_db,adapter);self.addCleanup(imports.shutdown)
        engine=ArchiveEngine(previous_db,adapter,imports)
        source=adapter.discover()[0];adapter.approve(source.id,1)
        with patch("xel_importer.native_acquisition.enabled",return_value=True):
            job=engine.prepare(1,source.id,"root",[],"old-image")
        # Generated legacy-format completed archive, not evidence that GNU ran.
        t=engine._task(job);i=engine.image(1,job);data=fixture.whole_disk(source.medium)
        with engine._output(t,create=True) as folder:
            image,mp=engine._open_capture(folder,i)
            try:
                write_all(image,data);os.fsync(image)
                original=engine._ranges(job)
                with previous_db.connect() as conn:
                    for row in original:
                        pos,n=row["offset"],row["bytes"]
                        conn.execute("UPDATE image_ranges SET status='+',attempts=1,hash=? WHERE image_id=? AND offset=?",
                                     (hashlib.sha256(data[pos:pos+n]).hexdigest(),job,pos))
                    conn.execute("UPDATE images SET status='complete',hash=? WHERE id=?",(hashlib.sha256(data).hexdigest(),job))
                    conn.execute("UPDATE jobs SET state='completed' WHERE id=?",(job,))
                engine._sync_map(mp,i)
            finally:os.close(image);os.close(mp)
        original=engine._ranges(job);saved_map=(root/"old-image"/"disk.map").read_bytes()
        backup=external/"before-upgrade";maintenance.backup(legacy,backup)
        destination=external/"migrated";maintenance.restore(destination,backup)
        upgraded=Database(destination)
        with upgraded.connect() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],len(MIGRATIONS))
            self.assertEqual([dict(r) for r in conn.execute("SELECT * FROM image_ranges WHERE image_id=? ORDER BY offset",(job,))],original)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM native_checkpoints").fetchone()[0],0)
        engine.db=upgraded;i=engine.image(1,job)
        self.assertEqual(engine._current_map(i),saved_map)
        with (root/"old-image"/"disk.map").open("rb") as mp:engine._check_map(mp.fileno(),i)
        self.assertEqual((root/"old-image"/"disk.img").read_bytes(),data)
        self.assertEqual((root/"old-image"/"disk.map").read_bytes(),saved_map)
        rollback=external/"rollback";maintenance.restore(rollback,backup,rollback_exact=True)
        with sqlite3.connect(rollback/"state.sqlite") as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],len(MIGRATIONS)-1)

    def test_native_checkpoint_exact_status_and_pending_map_recovery(self):
        from xel_importer.tool_engines import parse_ddrescue_map
        from xel_importer import reviewed_native_acquisition as native
        with patch("xel_importer.native_acquisition.enabled",return_value=True):
            j=self.prepare()
        with self.db.connect() as conn:conn.execute("UPDATE jobs SET state='running' WHERE id=?",(j,))
        t=self.engine._task(j);i=self.engine.image(1,j)
        with self.engine._output(t,create=True) as folder:
            image,mp=self.engine._open_capture(folder,i)
            try:
                i=self.engine.image(1,j)
                prior=os.pread(mp,os.fstat(mp).st_size,0)
                parsed=parse_ddrescue_map(f"0x400 / 2\n0 512 +\n512 512 *\n1024 512 /\n1536 512 -\n2048 {i['size']-2048} ?\n",i['size'],sector=i['sector'])
                os.pwrite(image,b'x'*512,0);os.fsync(image)
                rows=native._checkpoint_rows(image,parsed,[],512,lambda:True)
                # Simulate interruption exactly after the database transaction,
                # before the map file is written. Ordinary verification denies.
                from xel_importer import native_checkpoint
                with patch.object(native_checkpoint,"read_map",return_value=b"unexpected map"):
                    with self.assertRaisesRegex(ImportDenied,"Prior native map differs"):
                        self.engine._stage_native_checkpoint(i,image,mp,rows,parsed,"GNU ddrescue test",lambda:True)
                self.assertIsNone(self.engine._native_checkpoint(i))
                self.engine._stage_native_checkpoint(i,image,mp,rows,parsed,"GNU ddrescue test",lambda:True)
                with self.assertRaises(ImportDenied):self.engine._check_map(mp,i)
                self.assertEqual(self.engine.report(1,j)["native_map_checkpoint"]["publication"],"pending")
                self.assertEqual(self.engine.report(1,j)["native_map_checkpoint"]["status_bytes"]["*"],512)
                pending=self.engine.report(1,j)
                self.assertIsNone(pending["bytes_done"])
                self.assertIsNone(pending["image"]["coverage"])
                self.assertEqual(pending["ranges"],[])
                self.assertIsNone(self.engine.library(1)[0]["coverage"])
                self.assertEqual(os.pread(mp,len(prior),0),prior)
                self.engine.db=Database(self.state)
                self.engine._check_map(mp,i,allow_pending=True)
                os.pwrite(mp,b'changed',0);os.fsync(mp)
                with self.assertRaises(ImportDenied):self.engine._check_map(mp,i,allow_pending=True)
                os.pwrite(mp,prior,0);os.ftruncate(mp,len(prior));os.fsync(mp)
                with self.assertRaises(ImportDenied):self.engine._publish_native_checkpoint(i,image,mp,lambda:False)
                os.pwrite(image,b'z',0);os.fsync(image)
                with self.assertRaisesRegex(ImportDenied,"readable bytes changed"):
                    self.engine._publish_native_checkpoint(i,image,mp,lambda:True)
                os.pwrite(image,b'x',0);os.fsync(image)
                self.engine._publish_native_checkpoint(i,image,mp,lambda:True)
                self.engine._check_map(mp,i)
                now=parse_ddrescue_map(os.pread(mp,os.fstat(mp).st_size,0).decode(),i['size'],sector=i['sector'])
                self.assertEqual(now,parsed)
                published=self.engine.report(1,j)
                self.assertEqual(published["bytes_done"],512)
                self.assertEqual(published["image"]["coverage"]["readable_bytes"],512)
                os.pwrite(mp,b'torn',0);os.fsync(mp)
                torn=self.engine.report(1,j)
                self.assertEqual(torn["native_map_checkpoint"]["publication"],"invalid")
                self.assertIsNone(torn["bytes_done"])
                self.assertIsNone(torn["image"]["coverage"])
                self.assertEqual(torn["ranges"],[])
                self.assertIsNone(self.engine.library(1)[0]["coverage"])
                parsed_bytes=self.engine._native_checkpoint(i)["map_data"]
                os.pwrite(mp,parsed_bytes,0)
                os.ftruncate(mp,len(parsed_bytes));os.fsync(mp)
                from xel_importer import archive_portability
                manifest=archive_portability.build(self.db,"root")
                map_record=next(e for e in manifest["entries"] if e["kind"]=="map")
                self.assertEqual(map_record["sha256"],hashlib.sha256(os.pread(mp,os.fstat(mp).st_size,0)).hexdigest())
                self.assertFalse(next(e for e in manifest["entries"] if e["kind"]=="image")["prior_digest_verified"])
                with self.engine.db.connect() as conn:
                    self.assertEqual(conn.execute("SELECT publish_state FROM native_checkpoints WHERE image_id=?",(j,)).fetchone()[0],"committed")
                # Changed bytes in an already committed readable range cannot be
                # adopted simply because a subsequent engine returned new hashes.
                os.pwrite(image,b'y'*512,0);os.fsync(image)
                changed=native._checkpoint_rows(image,parsed,[],512,lambda:True)
                with self.assertRaisesRegex(ImportDenied,"Previously committed readable range"):
                    self.engine._stage_native_checkpoint(i,image,mp,changed,parsed,"GNU ddrescue test",lambda:True)
                os.pwrite(image,b'x'*512,0);os.fsync(image)
                # Second crash window: new file fsynced, DB not marked committed.
                changed_phase={**parsed,"phase":(2048,"?",3)}
                self.engine._stage_native_checkpoint(i,image,mp,rows,changed_phase,"GNU ddrescue test",lambda:True)
                journal=self.engine._native_checkpoint(i)
                os.pwrite(mp,journal["map_data"],0);os.ftruncate(mp,len(journal["map_data"]));os.fsync(mp)
                self.engine.db=Database(self.state)
                self.engine._publish_native_checkpoint(i,image,mp,lambda:True)
                self.engine._check_map(mp,i)
            finally:os.close(image);os.close(mp)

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
