"""Run 20 saved-image provenance and read-side negative gates."""
import unittest
from unittest.mock import patch

import test_imaging
from xel_importer import raw_fixture, storage, native_reader
from xel_importer.devices import SourceDenied
from xel_importer.importer import ImportDenied

class SavedImageTests(unittest.TestCase):
    setUp=test_imaging.ArchiveTests.setUp
    approve=test_imaging.ArchiveTests.approve
    prepare=test_imaging.ArchiveTests.prepare
    complete=test_imaging.ArchiveTests.complete

    def test_registered_history_is_not_current_integrity(self):
        p=self.root/"saved.img"
        p.write_bytes(raw_fixture.whole_disk("fixture-b"))
        i=self.engine.register(1,"root",[],p.name,"Saved",[])
        row=self.engine.library(1)[0]
        self.assertEqual(row["status"],"registered")
        self.assertTrue(row["availability"]["eligible"])
        self.assertIn("content not rehashed",row["availability"]["state"])
        self.assertIsNone(row["coverage"])
        p.rename(self.root/"original.img")
        p.write_bytes((self.root/"original.img").read_bytes())
        row=self.engine.library(1)[0]
        self.assertEqual(row["status"],"registered")
        self.assertFalse(row["availability"]["eligible"])
        with self.assertRaises((ImportDenied,storage.StorageDenied,OSError)):
            self.engine.inspect(1,i)

    def test_missing_image_preserves_completed_history(self):
        j=self.complete()
        p=self.root/"image"/"disk.img"
        p.rename(p.with_name("retained.img"))
        row=self.engine.library(1)[0]
        self.assertEqual(row["status"],"complete")
        self.assertFalse(row["availability"]["eligible"])
        with self.assertRaises((ImportDenied,storage.StorageDenied,OSError)):
            self.engine.inspect(1,j)

    def test_unread_regions_are_refused_even_when_status_complete(self):
        j=self.complete()
        with self.db.connect() as c:
            c.execute("UPDATE image_ranges SET status='?' WHERE image_id=?",(j,))
        with self.assertRaisesRegex(ImportDenied,"unread or unresolved"):
            self.engine.inspect(1,j)
        self.assertFalse(self.engine.library(1)[0]["availability"]["eligible"])

    def test_invalid_coverage_keeps_history_visible(self):
        j=self.complete()
        with self.db.connect() as c:
            c.execute("UPDATE image_ranges SET bytes=bytes-512 WHERE image_id=? AND offset=0",(j,))
        row=self.engine.library(1)[0]
        self.assertEqual(row["status"],"complete")
        self.assertIsNone(row["coverage"])
        self.assertFalse(row["availability"]["eligible"])

    def test_nonterminal_acquisition_is_not_a_saved_image(self):
        j=self.complete()
        with self.db.connect() as c:
            c.execute("UPDATE jobs SET state='interrupted' WHERE id=?",(j,))
        with self.assertRaisesRegex(ImportDenied,"not completed"):
            self.engine.inspect(1,j)

    def test_changed_record_cannot_use_an_old_reader_binding(self):
        j=self.complete()
        i=self.engine.image(1,j)
        with self.db.connect() as c:
            c.execute("UPDATE images SET hash=? WHERE id=?",("0"*64,j))
        with self.assertRaisesRegex(ImportDenied,"record changed"):
            self.engine._check_saved(1,i)

    def test_queued_recovery_refuses_changed_digest_record_before_output(self):
        j=self.complete()
        k=self.engine.prepare_recovery(1,j,"root",[],"saved-output","extract")
        with self.db.connect() as c:
            c.execute("UPDATE images SET hash=? WHERE id=?",("0"*64,j))
        self.engine.run_recovery(k)
        self.assertEqual(self.engine._task(k)["state"],"interrupted")
        self.assertIn("binding",self.engine._task(k)["detail"])
        self.assertFalse((self.root/"saved-output").exists())

    def test_queued_recovery_refuses_changed_inventory_before_output(self):
        j=self.complete()
        k=self.engine.prepare_recovery(1,j,"root",[],"saved-output","extract")
        original=self.engine._selection
        def drift(*a,**kw):
            data,entries=original(*a,**kw)
            entries=[dict(e) for e in entries]
            entries[0]["note"]="Changed inventory"
            return data,entries
        with patch.object(self.engine,"_selection",side_effect=drift):
            self.engine.run_recovery(k)
        self.assertEqual(self.engine._task(k)["state"],"interrupted")
        self.assertFalse((self.root/"saved-output").exists())

    def test_select_file_never_expands_nested_candidates_and_collision_refused(self):
        j=self.complete()
        entries=[{"id":"one","path":["old"],"kind":"file","deleted":True,"bytes":1},
                 {"id":"two","path":["old","nested"],"kind":"file","deleted":True,"bytes":1}]
        with patch.object(self.engine,"inspect",return_value={"supported":True,"modes":["metadata"],"entries":entries}):
            _,selected=self.engine._selection(1,self.engine.image(1,j),"metadata",["one"],[],True)
            self.assertEqual([e["id"] for e in selected],["one"])
            with self.assertRaisesRegex(ImportDenied,"aliases another entry"):
                self.engine.prepare_recovery(1,j,"root",[],"collision","metadata",["one","two"])
        self.assertFalse((self.root/"collision").exists())

    def test_manual_recovery_reports_saved_acquisition_and_release(self):
        j=self.complete()
        k=self.engine.prepare_recovery(1,j,"root",[],"manual","extract")
        self.engine.run_recovery(k)
        report=self.engine.report(1,k)
        self.assertEqual(report["state"],"completed",report["detail"])
        self.assertEqual(report["acquisition_job"],j)
        self.assertIs(report["acquisition_release_recorded"],True)
        self.assertIsNone(report["parent_job"])

    def test_chain_must_bind_exact_parent_and_release(self):
        j=self.complete()
        other=self.complete("other")
        with self.db.connect() as c:
            c.execute("UPDATE images SET chain='metadata',chain_state='ready' WHERE id=?",(j,))
            c.execute("UPDATE events SET kind='legacy-release-unknown' WHERE job_id=? AND kind='image-source-released'",(j,))
        with self.assertRaisesRegex(ImportDenied,"source release"):
            self.engine.continue_chain(1,j)
        with self.assertRaisesRegex(ImportDenied,"exact completed parent"):
            self.engine.prepare_recovery(1,j,"root",[],"wrong-parent","metadata",parent=other)
        self.assertIsNone(self.engine.image(1,j)["chain_job"])

    def test_automatic_chain_cannot_cross_acquisition_grant_lifetime(self):
        j=self.complete()
        with self.db.connect() as c:
            c.execute("UPDATE images SET chain='extract',chain_state='ready' WHERE id=?",(j,))
            c.execute("INSERT INTO destination_events(actor,user_id,root_id,kind,created) VALUES(1,1,'root','revoke',0)")
            c.execute("INSERT INTO destination_events(actor,user_id,root_id,kind,created) VALUES(1,1,'root','grant',1)")
        with self.assertRaisesRegex(ImportDenied,"original acquisition grant"):
            self.engine.continue_chain(1,j,automatic=True)
        self.assertIsNone(self.engine.image(1,j)["chain_job"])
        # A fresh explicit operator action may review the same saved image.
        with patch.object(self.engine,"submit"):
            k=self.engine.continue_chain(1,j)
        self.engine.run_recovery(k)
        self.assertEqual(self.engine.report(1,k)["state"],"completed")

    def test_chain_retry_durable_after_restart_and_no_duplicate(self):
        j=self.complete()
        with self.db.connect() as c:
            c.execute("UPDATE images SET chain='extract',chain_state='ready' WHERE id=?",(j,))
        k=self.engine.prepare_recovery(1,j,"root",[],"first-output","extract",parent=j)
        # Simulate restart after enqueue, retaining prior job and relationship.
        self.db.recover()
        self.assertEqual(self.engine.image(1,j)["chain_state"],"recovery interrupted")
        k2=self.engine.prepare_recovery(1,j,"root",[],"retry-output","extract",parent=j,retry_of=k)
        with self.assertRaises(ImportDenied):
            self.engine.prepare_recovery(1,j,"root",[],"duplicate","extract",parent=j,retry_of=k)
        self.engine.run_recovery(k2)
        r=self.engine.report(1,k2)
        self.assertEqual(r["state"],"completed",r["detail"])
        self.assertEqual((r["parent_job"],r["retry_of"]),(j,k))
        self.assertEqual(self.engine.image(1,j)["chain_job"],k2)
        self.assertEqual(self.engine.report(1,k)["state"],"interrupted")

class ExfatMetadataScopeTests(unittest.TestCase):
    def test_only_readable_exfat_uses_exfat_commands(self):
        v=native_reader.NativeVolume("volume-01","ExFAT","exfat",(),native_reader.Slice(0,512),512)
        listing=b"XEL1\texfat\n1\t0\t25\tdeleted\t3\t1\t1\t3f6e616d65\nEND\t1\n"
        with native_reader.ImageReader(bytes(512)) as reader:
            reader.volumes=(v,)
            with patch.object(native_reader,"_run",side_effect=[listing,b"abc"]) as run:
                e,=reader.deleted_inventory()["volume-01"]
                self.assertEqual(e.path,("?name",))
                self.assertEqual(reader.read(v.id,e.path,0,3,deleted=True),b"abc")
                self.assertEqual(run.call_args_list[0].args[2],["deleted-exfat"])
                self.assertEqual(run.call_args_list[1].args[2],["read-deleted-exfat",25,0,3])
            # An unreadable volume may only attempt the narrow FAT fallback,
            # never be promoted from an exFAT return or run an exFAT scan.
            reader.volumes=(native_reader.NativeVolume(v.id,v.label,"unknown",(),v.slice,v.size,"unreadable"),)
            with patch.object(native_reader,"_run",return_value=listing) as run:
                with self.assertRaises(SourceDenied):reader.deleted_inventory()
                self.assertEqual(run.call_args.args[2],["deleted"])
            self.assertFalse(reader.deleted)

class LostPartitionCandidateTests(unittest.TestCase):
    setUp=test_imaging.ArchiveTests.setUp
    def test_explicit_layout_then_native_writer_and_ambiguous_refusal(self):
        import contextlib,shutil
        from types import SimpleNamespace
        from xel_importer import native_recovery,recovery_scan
        if not shutil.which("xel-fs-reader"):self.skipTest("Actual TSK reader not available")
        lost=bytearray(raw_fixture.whole_disk("fixture-a"));lost[446:510]=bytes(64)
        p=self.root/"lost-clone.img";p.write_bytes(lost)
        i=self.engine.register(1,"root",[],p.name,"Lost clone",[])
        self.assertFalse(self.engine.inspect(1,i)["supported"])
        log="Disk /fixture - CHS 1 255 63\n * FAT16 <32M 0 0 33 0 130 34 8192 [XEL FIXTURE]"
        jobs=SimpleNamespace(large_preview=lambda *a,**k:contextlib.nullcontext())
        with self.assertRaises(SourceDenied):
            native_recovery.fat16_layout(log+"\n * FAT16 <32M 0 0 34 0 130 35 8192 [OTHER]",len(lost)//512)
        with patch.object(native_recovery,"available",return_value=True),patch.object(native_recovery,"execute",return_value=log):
            layout=recovery_scan.discover_layout(self.engine,jobs,1,self.engine.image(1,i))
        self.assertEqual((layout["start_sector"],layout["sectors"]),(32,8192))
        view=self.engine.inspect(1,i)
        self.assertIn("Recovered FAT16 candidate",view["partitions"][0]["status"])
        j=self.engine.prepare_recovery(1,i,"root",[],"layout-tree","extract")
        self.engine.run_recovery(j);r=self.engine.report(1,j)
        self.assertEqual(r["state"],"completed",r["detail"])
        self.assertEqual((self.root/"layout-tree"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes(),b"Saved on fixture-a\n")
        k=self.engine.prepare_recovery(1,i,"root",[],"layout-changed","extract")
        import json
        with self.db.connect() as conn:
            old=json.loads(conn.execute("SELECT payload FROM recovery_scans WHERE image_id=?",(i,)).fetchone()[0])
            old["layout"]["note"]="changed after approval"
            conn.execute("UPDATE recovery_scans SET payload=? WHERE image_id=?",(json.dumps(old),i))
        self.engine.run_recovery(k)
        self.assertEqual(self.engine.report(1,k)["state"],"interrupted")
        self.assertFalse((self.root/"layout-changed").exists())
        self.assertEqual(p.read_bytes(),lost)

class GenericCandidateBindingTests(unittest.TestCase):
    setUp=test_imaging.ArchiveTests.setUp
    def test_native_candidate_storage_preview_selected_writer_and_tamper(self):
        import contextlib,json,base64,hashlib
        from types import SimpleNamespace
        from xel_importer import recovery_scan,native_recovery
        p=self.root/"native-clone.img"
        p.write_bytes(raw_fixture.whole_disk("fixture-a")[:-1]+bytes([17]))
        i=self.engine.register(1,"root",[],p.name,"Clone",[])
        original=p.read_bytes()
        service=recovery_scan.ScanService(self.engine,SimpleNamespace(large_preview=lambda *a,**k:contextlib.nullcontext()))
        expected=b"%PDF-1.0\nknown candidate\n"
        with patch.object(native_recovery,"execute",return_value=[(".pdf",expected)]):
            grant=json.dumps(storage.granted_root(self.db,1,"root"),sort_keys=True)
            service.native_worker(1,self.engine.image(1,i),"whole",grant)
        state=service.request(1,i,"status")
        self.assertNotIn("native_payloads",state)
        entry,=state["entries"]
        self.assertTrue(entry["native_carved"])
        self.assertEqual(entry["native_mode"],"whole")
        with self.assertRaises(ImportDenied):service.request(1,i,"start-native-free")
        with self.assertRaises(ImportDenied):service.request(1,i,"start")
        self.assertEqual(entry["sha256"],hashlib.sha256(expected).hexdigest())
        preview=recovery_scan.preview(self.engine,1,i,"carve",entry["id"],0)
        self.assertEqual(base64.b64decode(preview["data"]),expected)
        j=self.engine.prepare_recovery(1,i,"root",[],"native-recovery","carve",[entry["id"]])
        self.engine.run_recovery(j)
        report=self.engine.report(1,j)
        self.assertEqual(report["state"],"completed",report["detail"])
        self.assertEqual((self.root/"native-recovery"/entry["path"][0]).read_bytes(),expected)
        k=self.engine.prepare_recovery(1,i,"root",[],"tampered","carve",[entry["id"]])
        with self.db.connect() as conn:
            old=json.loads(conn.execute("SELECT payload FROM recovery_scans WHERE image_id=?",(i,)).fetchone()[0])
            old["native_payloads"][entry["id"]]=base64.b64encode(b"tampered").decode()
            conn.execute("UPDATE recovery_scans SET payload=? WHERE image_id=?",(json.dumps(old),i))
        self.engine.run_recovery(k)
        self.assertEqual(self.engine.report(1,k)["state"],"interrupted")
        self.assertFalse((self.root/"tampered").exists())
        self.assertEqual(p.read_bytes(),original)

class NativeFreeDomainTests(unittest.TestCase):
    setUp=test_imaging.ArchiveTests.setUp
    def test_mask_and_independent_free_extent_and_mirror_refusal(self):
        import shutil
        from xel_importer import recovery_scan
        if not shutil.which("xel-fs-reader"):self.skipTest("Actual TSK reader not available")
        raw=bytearray(raw_fixture.whole_disk("fixture-a"))
        allocated=b"%PDF-1.4\nallocated only\n%%EOF\n"
        pos=raw_fixture.cluster(3);raw[pos:pos+len(allocated)]=allocated
        p=self.root/"free-clone.img";p.write_bytes(raw)
        i=self.engine.register(1,"root",[],p.name,"FAT clone",[])
        with self.engine._saved_reader(1,self.engine.image(1,i)) as reader:
            geo=recovery_scan._free_domain(reader,len(raw))
            masked=recovery_scan._masked_free(bytes(raw),geo)
            self.assertNotIn(allocated,masked)
            self.assertIn(raw_fixture.PDF,masked)
            self.assertEqual(recovery_scan._free_candidates(bytes(raw),geo,[(".pdf",allocated),(".pdf",raw_fixture.PDF)]),[(".pdf",raw_fixture.PDF)])
        raw[(raw_fixture.START+1+raw_fixture.FAT_SECTORS)*512+12]=1
        p=self.root/"mirror-corrupt.img";p.write_bytes(raw)
        j=self.engine.register(1,"root",[],p.name,"Disagreeing FAT",[])
        with self.engine._saved_reader(1,self.engine.image(1,j)) as reader:
            with self.assertRaises((ImportDenied,SourceDenied)):recovery_scan._free_domain(reader,len(raw))

    def test_stale_grant_refuses_both_worker_paths(self):
        import contextlib,json
        from types import SimpleNamespace
        from xel_importer import recovery_scan,native_recovery
        p=self.root/"scan-grant.img";p.write_bytes(raw_fixture.whole_disk("fixture-a"))
        i=self.engine.register(1,"root",[],p.name,"Grant",[])
        image=self.engine.image(1,i)
        grant=json.dumps(storage.granted_root(self.db,1,"root"),sort_keys=True)
        with self.db.connect() as c:
            c.execute("DELETE FROM root_grants WHERE user_id=1 AND root_id='root'")
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("INSERT INTO destination_events(actor,user_id,root_id,kind,created) VALUES(1,1,'root','revoke',0)")
            c.execute("INSERT INTO destination_events(actor,user_id,root_id,kind,created) VALUES(1,1,'root','grant',1)")
        service=recovery_scan.ScanService(self.engine,SimpleNamespace(large_preview=lambda *a,**k:contextlib.nullcontext()))
        with patch.object(native_recovery,"execute") as execute:
            service.native_worker(1,image,"whole",grant)
            execute.assert_not_called()
        service.worker(1,image,grant)
        self.assertTrue(service.errors[i])
        self.assertEqual(recovery_scan.load(self.engine,image)["offset"],0)

class NativeStagingTests(unittest.TestCase):
    def test_strict_stage_refused_without_dedicated_mount(self):
        from pathlib import Path
        import tempfile
        from xel_importer import native_recovery
        with tempfile.TemporaryDirectory() as tmp,patch.object(native_recovery,"STAGE",Path(tmp)):
            with self.assertRaisesRegex(SourceDenied,"dedicated bounded private tmpfs"):
                native_recovery.execute("probe",b"known","probe")

    def test_native_candidate_only_regular_allowed_signature_and_bounds(self):
        from pathlib import Path
        import tempfile,os
        from xel_importer import native_recovery
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp);out=work/"carved.1";out.mkdir()
            candidate=out/"file.pdf";candidate.write_bytes(b"%PDF-1.0")
            self.assertEqual(native_recovery._outputs(work,"whole"),[(".pdf",b"%PDF-1.0")])
            candidate.write_bytes(b"not PDF")
            with self.assertRaises(SourceDenied):native_recovery._outputs(work,"whole")
            candidate.write_bytes(b"%PDF-1.0")
            other=out/"linked.pdf";os.link(candidate,other)
            with self.assertRaises(SourceDenied):native_recovery._outputs(work,"whole")

class NtfsMetadataProtocolTests(unittest.TestCase):
    def test_stream_and_parent_generation_preserved(self):
        data=b"XELNTFS1\n1\t32\t2\t6\t1234\t1078084942\t1078084942\t1\t646972/66696c652e646174\t414453\nEND\t1\n"
        e,=native_reader.parse_ntfs_deleted(data)
        self.assertEqual((e.inode,e.sequence,e.attribute_id,e.path,e.stream_name,e.path_uncertain),
                         (32,2,6,("dir","file.dat"),"ADS",True))
        self.assertEqual(e.size,1234)

    def test_reject_ambiguous_path_and_attribute(self):
        row=b"1\t32\t2\t6\t1234\t1\t1\t0\t66696c652e646174\t414453"
        with self.assertRaises(SourceDenied):
            native_reader.parse_ntfs_deleted(b"XELNTFS1\n"+row+b"\n2"+row[1:]+b"\nEND\t2\n")

    def test_refuse_competing_mft_records_even_with_distinct_streams(self):
        rows=b"1\t32\t2\t6\t1234\t1\t1\t0\t66696c652e646174\t414453\n2\t33\t3\t6\t1234\t1\t1\t0\t66696c652e646174\t41445332\n"
        with self.assertRaises(SourceDenied):
            native_reader.parse_ntfs_deleted(b"XELNTFS1\n"+rows+b"END\t2\n")

    def test_reject_invalid_path_and_missing_completion(self):
        row=b"1\t32\t2\t6\t1234\t1\t1\t0\t2e2e\t414453"
        for data in (b"XELNTFS1\n"+row+b"\nEND\t1\n",b"XELNTFS1\n"+row+b"\n"):
            with self.assertRaises(SourceDenied):native_reader.parse_ntfs_deleted(data)

if __name__=="__main__":
    unittest.main()
