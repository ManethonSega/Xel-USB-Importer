"""Local protocol and input contracts; the separate CI job boots a real guest."""
import errno
import hashlib
import io
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from virtual_lab import host


class VirtualLabTests(unittest.TestCase):
    def test_manifest_exact_unique_and_digest(self):
        digest=hashlib.sha512(b"x").hexdigest()
        name=host.IMAGE
        self.assertEqual(host.manifest_digest(f"{digest}  ./{name}\n",name),digest)
        for text in (f"{digest}  {name}.old\n",f"{digest} {name}\n{digest} {name}\n",
                     f"bad  {name}\n"):
            with self.assertRaises(ValueError):host.manifest_digest(text,name)

    def test_guest_provisions_only_required_packages(self):
        config=host.guest_cloud_config(b"archive",{},"#!/bin/sh\ntrue\n")
        self.assertIn("polkitd",config["packages"])
        options=next(x for x in config["write_files"]
                     if x["path"]=="/etc/apt/apt.conf.d/99-xel-lab")
        self.assertEqual(options["content"],'APT::Install-Recommends "false";\n')
        self.assertTrue(config["package_update"])
        self.assertNotIn("fuse3",config["packages"])
        self.assertNotIn("smartmontools",config["packages"])  # separately masked before guest-only install

    def test_udisks_block_registration_matches_exact_device(self):
        from virtual_lab import guest
        rec=SimpleNamespace(name="sda",dev=(8,0),size=8192)
        path="/org/freedesktop/UDisks2/block_devices/sda"
        block="org.freedesktop.UDisks2.Block"
        valid={"Size":8192,"DeviceNumber":os.makedev(8,0)}
        self.assertIsNone(guest.udisks_block({},path,rec))
        self.assertIsNone(guest.udisks_block({path:{}},path,rec))
        self.assertEqual(guest.udisks_block({path:{block:valid}},path,rec),valid)
        for bad in ({"Size":8192,"DeviceNumber":os.makedev(8,16)}, {"Size":4096,"DeviceNumber":os.makedev(8,0)}, {"Size":8192}):
            with self.subTest(bad=bad), self.assertRaises((AssertionError,ValueError)):
                guest.udisks_block({path:{block:bad}},path,rec)

    def test_independent_udisks_outcome_cannot_be_missing_or_failure(self):
        good=["XEL:PROVISIONED","SMART:LIMIT","XEL:OFFLINE","UDISKS:PASS","XEL:UNPLUG","XEL:REATTACH","USBREAD:PASS","CRASH:PASS","SERVICE:PASS","IO:PASS","C:PASS","XEL:PASS"]
        host.verify_guest_outcomes(good)
        for bad in (good[:3]+good[4:],good[:3]+["UDISKS:LIMIT"]+good[4:],good[:1]+good[2:],good[:1]+["SMART:PASS"]+good[2:],[m for m in good if m!="IO:PASS"],[m for m in good if m!="USBREAD:PASS"],good+["UDISKS:PASS"],good+["XEL:FAIL"]):
            with self.subTest(bad=bad),self.assertRaises(RuntimeError):host.verify_guest_outcomes(bad)

    def test_backing_verification_attempts_both_even_when_first_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp);(work/"b.img").write_bytes(b"valid")
            good=hashlib.sha256(b"valid").hexdigest()
            result=host.backing_checks(work,{"a":{"sha256":"missing"},"b":{"sha256":good}})
            self.assertIsNone(result["a"]["actual"])
            self.assertEqual(result["a"]["error"],"FileNotFoundError")
            self.assertEqual(result["b"]["actual"],good)

    def test_guest_exclusivity_requires_busy_from_actual_open(self):
        from virtual_lab import guest
        import stat
        rec=SimpleNamespace(name="sda",dev=(8,0),read_only=False,reason="BLOCK_READ_ONLY_REQUIRED")
        inventory=SimpleNamespace(scan=lambda:[rec])
        st=SimpleNamespace(st_mode=stat.S_IFBLK,st_rdev=os.makedev(*rec.dev))
        busy=OSError(errno.EBUSY,"busy")
        with patch.object(guest,"_unmounted_everywhere",return_value=True), patch.object(Path,"lstat",return_value=st):
            with patch.object(guest.os,"open",side_effect=busy):
                self.assertIsNone(guest.experimental_open(rec,inventory,expect_busy=True))
            with patch.object(guest.os,"open",return_value=42), patch.object(guest.os,"close") as close:
                with self.assertRaises(AssertionError):
                    guest.experimental_open(rec,inventory,expect_busy=True)
                close.assert_called_once_with(42)
        with patch.object(guest,"_unmounted_everywhere",side_effect=busy):
            with self.assertRaises(OSError):
                guest.experimental_open(rec,inventory,expect_busy=True)

    def test_failed_spawn_keeps_generated_source_checksums(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            evidence=Path(tmp)
            def prepare(work,evidence):
                sources={}
                for label in ("a","b"):
                    data=label.encode()
                    (work/f"{label}.img").write_bytes(data)
                    sources[label]={"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}
                return sources
            with patch.dict(os.environ,{"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted"}), patch.object(
                    host.os,"geteuid",return_value=1000), patch.object(host,"prepare",side_effect=prepare), patch.object(
                    host.subprocess,"Popen",side_effect=FileNotFoundError("QEMU")):
                with self.assertRaises(FileNotFoundError):host.main(evidence)
            checks=json.loads((evidence/"source-checksums.json").read_text())
            self.assertEqual(set(checks),{"a","b"})
            self.assertTrue(all(x["actual"]==x["expected"] for x in checks.values()))

    def test_qmp_events_before_result_and_matching_id(self):
        data=io.BytesIO(b'{"QMP":{"version":{}}}\n'
                        b'{"event":"DEVICE_DELETED","data":{"device":"b"}}\n'
                        b'{"return":{},"id":1}\n')
        output=io.BytesIO()
        q=host.QMP(data,output)
        self.assertEqual(q.command("qmp_capabilities"),{})
        self.assertEqual(q.events[0]["data"]["device"],"b")
        self.assertIn(b'"id": 1',output.getvalue())

    def test_qmp_failure_and_mismatched_reply(self):
        for response in (b'{"error":{"desc":"denied"},"id":1}\n',
                         b'{"return":{},"id":2}\n',b''):
            with self.assertRaises(RuntimeError):
                host.QMP(io.BytesIO(b'{"QMP":{}}\n'+response),io.BytesIO()).command("qmp_capabilities")
