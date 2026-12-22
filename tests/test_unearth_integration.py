"""Repaired fork adapter regression, no original media or runtime dependency."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import native_recovery, native_reader, unearth_recovery
from xel_importer.devices import SourceDenied


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.out = self.work / "named"
        self.out.mkdir()
        self.payload = b"known test bytes"
        self.file = self.out / "old.txt"
        self.file.write_bytes(self.payload)
        self.row = dict(filesystem="ext2/3/4", volume_offset=0, path="old.txt",
                        size=len(self.payload), recovered=False, status="unverified", method="metadata",
                        sha256=hashlib.sha256(self.payload).hexdigest())

    def parse(self, rows):
        (self.work / "report.json").write_text(json.dumps(rows))
        return unearth_recovery.outputs(self.work, inspection=True)

    def test_exact_export_and_skipped_name(self):
        skipped = dict(self.row, path="missing.txt", status="skipped", sha256="", size=0)
        self.assertEqual(self.parse([self.row, skipped]), [(("old.txt",), self.payload,"metadata")])

    def test_report_only_default_and_no_unrequested_payload(self):
        self.file.unlink()
        report_only = dict(self.row, sha256="")
        (self.work / "report.json").write_text(json.dumps([report_only]))
        self.assertEqual(unearth_recovery.outputs(self.work), [])
        self.file.write_bytes(self.payload)
        with self.assertRaises(SourceDenied):
            unearth_recovery.outputs(self.work)
        (self.work / "report.json").write_text(json.dumps([self.row]))
        with self.assertRaises(SourceDenied):
            unearth_recovery.outputs(self.work)

    def test_reference_exact_binding_and_validation(self):
        ref = f"old.txt:{len(self.payload)}:{self.row['sha256']}"
        row = dict(self.row, method="content-correlated")
        (self.work / "report.json").write_text(json.dumps([row]))
        self.assertEqual(unearth_recovery.outputs(self.work, references=(ref,)),
                         [(("old.txt",), self.payload, "content-correlated")])
        for refs in ((), ("old.txt:1:"+"0"*64,), ("other.txt:"+ref.split(":",1)[1],)):
            with self.assertRaises(SourceDenied):
                unearth_recovery.outputs(self.work, references=refs)
        for refs in (("--help",), ("../"+ref,), (ref,ref), (ref.replace("old.txt","/old.txt"),)):
            with self.assertRaises(SourceDenied):
                unearth_recovery.reference_options(refs)

    def test_fail_closed_bad_report(self):
        for changes in (dict(recovered=True), dict(status="recovered"),
                        dict(path="../old.txt"), dict(path="/old.txt"),
                        dict(volume_offset=512), dict(filesystem="ntfs"), dict(filesystem="ext4"),
                        dict(size=1), dict(sha256="0"*64)):
            with self.subTest(changes=changes), self.assertRaises(SourceDenied):
                self.parse([dict(self.row, **changes)])

    def test_extra_and_duplicate_and_link_denied(self):
        with self.assertRaises(SourceDenied):
            self.parse([self.row, self.row])
        with self.assertRaises(SourceDenied):
            self.parse([self.row, dict(self.row,status="skipped",sha256="")])
        extra = self.out / "extra"
        extra.write_bytes(b"extra")
        with self.assertRaises(SourceDenied):
            self.parse([self.row])
        extra.unlink()
        self.file.unlink()
        self.file.symlink_to("/etc/passwd")
        with self.assertRaises(SourceDenied):
            self.parse([self.row])

    def test_tsk_geometry_and_conflict(self):
        s = native_reader.Slice(512, 1024)
        live = native_reader.NativeEntry(("allocated.txt",), "file", 1, None, None, 2)
        directory = native_reader.NativeEntry(("allocated-dir",), "dir", 0, None, None, 3)
        v = native_reader.NativeVolume("volume-01", "v", "ext4", (live,directory), s, s.length)
        with native_reader.ImageReader(bytes(2048)) as reader:
            with patch.object(reader,"inventory",return_value=(v,)), patch.object(
                    native_recovery,"execute",return_value=[(("old.txt",),self.payload,"metadata")]) as run:
                self.assertEqual(unearth_recovery.combined(reader),
                                 [("volume-01",("old.txt",),self.payload,"metadata")])
                self.assertEqual(run.call_args.args[:3],("unearth",bytes(1024),"ext4"))
            for candidate in (("allocated.txt",),("allocated.txt","child"),("allocated-dir",)):
                with patch.object(reader,"inventory",return_value=(v,)), patch.object(
                        native_recovery,"execute",return_value=[(candidate,self.payload,"metadata")]):
                    with self.assertRaises(SourceDenied):
                        unearth_recovery.combined(reader)
            with patch.object(reader,"inventory",return_value=()):
                with self.assertRaises(SourceDenied):
                    unearth_recovery.combined(reader)

    def test_large_verified_image_routes_only_partition_to_broker(self):
        import os
        from xel_importer import verified_image
        size=129*1024**2
        image=self.work/"large.dd"
        with image.open("xb") as f:f.truncate(size)
        block=hashlib.sha256(bytes(verified_image.CHUNK)).digest()
        tail=hashlib.sha256(bytes(size%verified_image.CHUNK)).digest()
        digests=block*(size//verified_image.CHUNK)+tail
        fd=os.open(image,os.O_RDONLY)
        try:
            s=native_reader.Slice(512,size-512)
            v=native_reader.NativeVolume("volume-01","v","ext4",(),s,s.length)
            with native_reader.ImageReader.verified(fd,size,digests,lambda:True) as reader:
                with patch.object(reader,"inventory",return_value=(v,)), patch.object(
                    native_recovery,"execute_unearth_stream",return_value=[(("old.txt",),self.payload,"metadata")],create=True) as run:
                    self.assertEqual(unearth_recovery.combined(reader),[("volume-01",("old.txt",),self.payload,"metadata")])
                    self.assertIs(run.call_args.args[0],reader.fd)
                    self.assertEqual(run.call_args.args[1],s)
        finally:os.close(fd)

class CurrentImageTests(unittest.TestCase):
    def test_full_revalidation_refuses_change_outside_previously_read_range(self):
        import os
        from xel_importer import verified_image
        chunk=verified_image.CHUNK
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"saved.dd"
            with path.open("xb") as f:f.truncate(2*chunk)
            blank=bytes(chunk)
            expected=hashlib.sha256(blank+blank).hexdigest()
            manifest=hashlib.sha256(blank).digest()*2
            fd=os.open(path,os.O_RDONLY)
            try:
                view=verified_image.VerifiedImage(fd,2*chunk,manifest,lambda:True)
                self.assertEqual(view.read(0,512),bytes(512))
                view.verify_digest(expected)
                with path.open("r+b") as f:f.seek(chunk+10);f.write(b"x")
                with self.assertRaises(verified_image.IntegrityDenied):view.check()
                # A freshly opened view has the new stat identity. It still
                # must reject changed bytes outside the earlier read range.
                fresh=verified_image.VerifiedImage(fd,2*chunk,manifest,lambda:True)
                self.assertEqual(fresh.read(0,512),bytes(512))
                with self.assertRaisesRegex(verified_image.IntegrityDenied,"before export"):
                    fresh.verify_digest(expected)
            finally:os.close(fd)


class BrokerTests(unittest.TestCase):
    def test_real_supervised_socketpair_roundtrip_and_refusals(self):
        import socket, sys
        from xel_importer import native_process
        class Source:
            def read(self,offset,length):return b"Q"*length
        with tempfile.TemporaryDirectory() as work:
            for offset,length,short,expected in ((512,8,False,True),(511,8,False,False),
                    (512,1048577,False,False),(512,8,True,False)):
                a,b=socket.socketpair()
                try:
                    channel=native_reader.ReadChannel(a,Source(),native_reader.Slice(512,1024))
                    code=("import os,struct; h=struct.pack('=QQ',"+str(offset)+","+str(length)+");"
                          "os.write(0,h[:8]);"+("os._exit(0)" if short else
                          "os.write(0,h[8:]); d=os.read(0,1048576); print(d.decode())"))
                    args=[sys.executable,"-c",code]
                    if expected:
                        self.assertEqual(native_process.run(args,[],work,lambda:True,broker=channel,broker_child=b),b"QQQQQQQQ\n")
                    else:
                        with self.assertRaises(SourceDenied):
                            native_process.run(args,[],work,lambda:True,broker=channel,broker_child=b)
                finally:a.close();b.close()


class CatalogTests(unittest.TestCase):
    def setUp(self):
        from test_recovery_scan import RecoveryScan
        RecoveryScan.setUp(self)

    def test_explicit_gate_and_combined_output_writer(self):
        from xel_importer import recovery_scan
        from xel_importer.importer import ImportDenied
        with patch.object(unearth_recovery, "available", return_value=False):
            with self.assertRaises(ImportDenied):
                self.service.request(1,self.key,"start-unearth")
        original=self.path.read_bytes()
        data=b"candidate only, not original integrity"
        with patch.object(unearth_recovery,"available",return_value=True), patch.object(
                native_recovery,"available",return_value=True),patch.object(
                unearth_recovery,"combined",return_value=[("volume-01",("old.txt",),data,"metadata")]):
            self.service.request(1,self.key,"start-unearth",inspection=True)
            self.service.thread.join(10)
            state=self.service.request(1,self.key,"status")
            self.assertFalse(state["running"])
            self.assertFalse(state["error"],state["error"])
            self.assertNotIn("native_payloads",state)
            e,=state["entries"]
            self.assertEqual(e["candidate_engine"],unearth_recovery.BACKEND)
            self.assertFalse(e["reconstructed"])
            self.assertEqual(e["source_revision"],unearth_recovery.REVISION)
            self.assertTrue(e["candidate_inspection"])
            with self.assertRaises(ImportDenied):
                self.service.request(1,self.key,"start-unearth")
            with self.assertRaises(ImportDenied):
                self.service.request(1,self.key,"start-unearth",inspection=True,references=("old.txt:1:"+"0"*64,))
            self.assertEqual(recovery_scan.native_payloads(self.engine,1,self.engine.image(1,self.key),[e])[e["id"]],data)
            job=self.engine.prepare_recovery(1,self.key,"root",[],"Unearth-output","carve",[e["id"]])
            self.engine.run_recovery(job)
            report=self.engine.report(1,job)
            self.assertEqual(report["state"],"completed",report["detail"])
            self.assertEqual(report["recovery_engine"],unearth_recovery.BACKEND)
            self.assertEqual(report["recovery_provenance"],"unverified ext4 named candidate")
            self.assertTrue(report["recovery_inspection_opt_in"])
            self.assertEqual(self.root.joinpath("Unearth-output",*e["path"]).read_bytes(),data)
            self.assertEqual(self.path.read_bytes(),original)
            with self.assertRaises(ImportDenied):
                self.service.request(1,self.key,"start-native-whole")
            # A historical cache must be refused at preflight, not just at write.
            with self.db.connect() as c:
                row=c.execute("SELECT payload FROM recovery_scans WHERE image_id=?",(self.key,)).fetchone()
                saved=json.loads(row[0]);saved["entries"][0]["source_revision"]="old"
                c.execute("UPDATE recovery_scans SET payload=? WHERE image_id=?",(json.dumps(saved),self.key))
            with self.assertRaises(ImportDenied):
                self.engine.prepare_recovery(1,self.key,"root",[],"Stale","carve",[e["id"]])
            self.assertFalse((self.root/"Stale").exists())

    def test_default_catalog_refuses_nonzero_metadata_and_unreferenced_bytes(self):
        from xel_importer import recovery_scan
        from xel_importer.importer import ImportDenied
        data=b"not zero"
        for method in ("metadata","content-correlated"):
            with self.assertRaises(ImportDenied):
                recovery_scan.unearth_scan_state([("volume-01",("old.txt",),data,method)],0,512)
        zeros=bytes(1024)
        value=recovery_scan.unearth_scan_state([("volume-01",("old.txt",),zeros,"metadata")],0,512)
        self.assertFalse(value["entries"][0]["candidate_inspection"])

    def test_strict_pin_and_duplicate_keys(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            pin=root/"pin"
            manifest=root/"manifest"
            executable=root/"unearth"
            executable.write_bytes(b"fixture")
            digest=hashlib.sha256(b"fixture").hexdigest()
            manifest.write_text(digest+"  "+str(executable)+"\n")
            pin.write_text(json.dumps(dict(repository=unearth_recovery.FORK,
                                           revision=unearth_recovery.REVISION,binary_sha256=digest)))
            with patch.object(unearth_recovery,"PIN",pin),patch.object(
                unearth_recovery.engine_identity,"TOOL_HASHES",manifest),patch.object(
                unearth_recovery.shutil,"which",return_value=str(executable)):
                self.assertEqual(unearth_recovery.pinned_tool(),str(executable))
                # An authentic previous build must not satisfy the new exact pin.
                stale=json.dumps(dict(repository=unearth_recovery.FORK,
                    revision="a8e08581c069f35e4e2e3456d4f5be590b5c37df",binary_sha256=digest))
                for bad in (stale, "{}", '{"repository":"a","repository":"b"}', " "*4097):
                    pin.write_text(bad)
                    with self.assertRaises(SourceDenied):
                        unearth_recovery.pinned_tool()
        with self.assertRaises(ValueError):
            json.loads('{"recovered":true,"recovered":false}',object_pairs_hook=unearth_recovery._strict_object)
