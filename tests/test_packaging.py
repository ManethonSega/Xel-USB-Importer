"""Packaging orchestration tests with a strict fake Docker CLI.

These do not claim that Docker or the native programs ran; the separate CI
build and clean-load job must actually execute those commands.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from deployment.standalone import bundle_metadata,qualify

ROOT=Path(__file__).resolve().parents[1]
IMAGE_ID="sha256:"+"a"*64
BASE="python@sha256:"+"b"*64
FAKE='''#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
a=sys.argv[1:]
with open(os.environ["FAKE_DOCKER_LOG"],"a") as f:f.write(json.dumps(a)+"\\n")
if a[:2]==["image","inspect"]:
    if "--format" in a:
        if "RepoDigests" in a[3]:print("python@sha256:"+"b"*64)
        else:print("sha256:"+"a"*64)
    else:
        sys.exit(0 if Path(os.environ["FAKE_LOADED"]).exists() else 1)
elif a[:2]==["image","save"]:sys.stdout.buffer.write(b"synthetic exported archive")
elif a[:2]==["image","load"]:Path(os.environ["FAKE_LOADED"]).touch()
elif a and a[0]=="run":
    if "--network" not in a or a[a.index("--network")+1]!="none" or "--pull" not in a or a[a.index("--pull")+1]!="never":sys.exit(9)
    if any(x in a for x in ("--privileged","--device","--volume","-v","--mount")):sys.exit(9)
    if "/opt/xel-importer/qualify.py" in a and os.environ.get("FAIL_NATIVE"):sys.exit(2)
    if "--entrypoint" in a and a[a.index("--entrypoint")+1]=="sh":print("synthetic package inventory")
elif a and a[0] in ("pull","build"):pass
else:sys.exit(8)
'''
class PackagingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.w=Path(self.temp.name);self.output=self.w/"bundle.tar"
        self.log=self.w/"docker.jsonl";self.loaded=self.w/"loaded"
        docker=self.w/"docker";docker.write_text(FAKE);docker.chmod(0o700)
        self.env={**os.environ,"PATH":str(self.w)+os.pathsep+os.environ["PATH"],
                  "FAKE_DOCKER_LOG":str(self.log),"FAKE_LOADED":str(self.loaded)}
        self.env.pop("FAIL_NATIVE",None)

    def invoke(self,script,env=None):
        return subprocess.run(["sh",str(ROOT/"deployment/standalone"/script),str(self.output)],
            cwd=ROOT,env=self.env if env is None else env,text=True,capture_output=True,timeout=25)

    def commands(self):
        return [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []

    def build(self):
        r=self.invoke("build_bundle.sh");self.assertEqual(r.returncode,0,r.stderr);return r

    def test_service_modules_are_explicit_and_complete(self):
        manifest=ROOT/'deployment/standalone/import_service_modules.txt'
        self.assertEqual(manifest.read_text().splitlines(),
                         sorted('xel_importer/'+p.name for p in (ROOT/'xel_importer').glob('*.py')))

    def test_run21_preview_tools_are_not_falsely_reported_missing(self):
        report={name:{"status":"blocked"} for name in ("ffmpeg","ffprobe","raw-identify","dcraw_emu")}
        old=qualify.shutil.which
        try:
            qualify.shutil.which=lambda name:"/usr/bin/"+name
            qualify.mark_preview_tool_presence(report)
        finally:qualify.shutil.which=old
        self.assertTrue(all(value["status"]=="passed" for value in report.values()))

    def test_run17_publication_files_are_in_build_context(self):
        ignore=(ROOT/".dockerignore").read_text().splitlines()
        dockerfile=(ROOT/"deployment/standalone/Dockerfile").read_text()
        for path in ("tests/test_imaging.py","tests/test_run17_publication.py","tests/test_run17c_atomic.py","tests/test_run17c_confinement.py","tests/test_run17d_archive.py","tests/test_run17d_import.py","tests/test_importer.py","tests/test_mount_id_fresh.py","tests/test_run18_operator_scope.py","deployment/c/udev_inventory.py"):
            self.assertTrue((ROOT/path).is_file())
            self.assertIn("!"+path,ignore)
            self.assertIn(path,dockerfile)

    def test_package_receipt_requires_same_revision_and_same_sidecars(self):
        import hashlib
        archive=self.output
        archive.parent.mkdir(parents=True,exist_ok=True)
        archive.write_bytes(b'generated image')
        revision='3'*40
        manifest=Path(str(archive)+'.manifest.json')
        for suffix in ('.config.tar.gz','.c-config.tar.gz','.dplus-disabled.tar.gz','.inventory.txt'):
            Path(str(archive)+suffix).write_bytes(b'generated')
        Path(str(archive)+'.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name+'\n')
        def write():
            manifest.write_text(json.dumps(bundle_metadata.create(archive,IMAGE_ID,BASE,revision)))
        write()
        expected=bundle_metadata.receipt(archive,revision)
        self.assertEqual(expected,hashlib.sha256(manifest.read_bytes()).hexdigest())
        for wrong in ('4'*40,'unknown',revision[:7],''):
            with self.assertRaises(ValueError):bundle_metadata.receipt(archive,wrong)
        Path(str(archive)+'.dplus-disabled.tar.gz').write_bytes(b'different template')
        with self.assertRaises(ValueError):bundle_metadata.receipt(archive,revision)
        write()
        self.assertNotEqual(bundle_metadata.receipt(archive,revision),expected)
        result=subprocess.run([sys.executable,bundle_metadata.__file__,'receipt',str(archive),revision],
                              text=True,capture_output=True,check=True)
        self.assertEqual(result.stdout.strip(),bundle_metadata.receipt(archive,revision))

    def test_build_then_clean_reload(self):
        self.build()
        self.assertEqual(bundle_metadata.verify(self.output),IMAGE_ID)
        cmds=self.commands()
        self.assertTrue(any("BASE_IMAGE="+BASE in x for x in cmds))
        self.assertTrue(any("/opt/xel-importer/qualify.py" in x for x in cmds))
        self.assertTrue(any("/opt/xel-importer/qualify_c.py" in x for x in cmds))
        self.assertTrue(any("/opt/xel-importer/qualify_native.py" in x for x in cmds))
        self.assertTrue(any("/opt/xel-importer/offline_smoke.py" in x for x in cmds))
        self.assertTrue(any("/opt/xel-importer/lifecycle_smoke.py" in x for x in cmds))
        self.assertTrue(any("/opt/xel-importer/probes/ddrescue_probe.py" in x for x in cmds))
        self.assertTrue(Path(str(self.output)+".c-config.tar.gz").is_file())
        self.assertTrue(Path(str(self.output)+".dplus-disabled.tar.gz").is_file())
        resource=next(x for x in cmds if "/opt/xel-importer/qualify_resources.py" in x)
        self.assertEqual(resource[resource.index("--cpus")+1],"2")
        self.assertEqual(resource[resource.index("--memory")+1],"4g")
        r=self.invoke("verify_bundle.sh")
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue(self.loaded.exists())
        self.assertEqual(sum("/opt/xel-importer/qualify.py" in x for x in self.commands()),2)
        self.assertEqual(sum("/opt/xel-importer/deployment/standalone/qualify_dftt.py" in x for x in self.commands()),2)
        self.assertEqual(sum("/opt/xel-importer/qualify_c.py" in x for x in self.commands()),2)
        self.assertEqual(sum("/opt/xel-importer/qualify_native.py" in x for x in self.commands()),2)
        self.assertEqual(sum("test_recovery_scan" in x for x in self.commands()),2)
        self.assertEqual(sum("test_c_authority" in x for x in self.commands()),2)
        self.assertEqual(sum("test_dplus_authority" in x for x in self.commands()),2)
        self.assertEqual(sum("test_run14" in x for x in self.commands()),2)
        self.assertEqual(sum("test_run17_publication" in x for x in self.commands()),2)
        self.assertEqual(sum("test_run17c_atomic" in x and "test_run17c_confinement" in x for x in self.commands()),2)
        self.assertEqual(sum("test_run17d_archive" in x and "test_run17d_import" in x for x in self.commands()),2)
        self.assertEqual(sum("test_mount_id_fresh" in x for x in self.commands()),2)
        self.assertEqual(sum("test_run18_operator_scope" in x for x in self.commands()),2)
        self.assertEqual(sum("/opt/xel-importer/qualify_run14.py" in x for x in self.commands()),2)
        acquisitions=[x for x in self.commands() if "/opt/xel-importer/qualify_run15.py" in x]
        self.assertEqual(len(acquisitions),6)
        self.assertEqual(sum("--large-selected-only" in x for x in acquisitions),2)
        self.assertEqual(sum("--large-whole-only" in x for x in acquisitions),2)
        self.assertEqual(sum("--skip-large-selected" in x for x in acquisitions),2)
        for command in acquisitions:
            self.assertIn("--require-envelope",command)
            size="6g" if "--large-selected-only" in command or "--large-whole-only" in command else "256m"
            self.assertEqual(command[command.index("--tmpfs")+1],"/tmp:rw,noexec,nosuid,nodev,size="+size)
            self.assertEqual(command[command.index("--network")+1],"none")
            self.assertIn("--read-only",command)
            self.assertEqual(command[command.index("--cap-drop")+1],"ALL")
            self.assertEqual(command[command.index("--cpus")+1],"2")
            self.assertEqual(command[command.index("--memory")+1],"6g" if "--large-whole-only" in command else "4g")
        import tarfile
        with tarfile.open(str(self.output)+".c-config.tar.gz") as archive:
            self.assertIn("xel_importer/c_authority.py",archive.getnames())
            self.assertIn("xel_importer/import_grants.py",archive.getnames())
            self.assertIn("deployment/c/xel-c-authority.service.example",archive.getnames())
            self.assertIn("deployment/c/xel-c-mounted.conf.example",archive.getnames())
            self.assertIn("xel_importer/c_mounted_service.py",archive.getnames())
            self.assertIn("xel_importer/review_session.py",archive.getnames())
        with tarfile.open(str(self.output)+".dplus-disabled.tar.gz") as archive:
            self.assertIn("xel_importer/dplus_authority.py",archive.getnames())
            self.assertIn("deployment/dplus/static-policy.example.json",archive.getnames())
            self.assertIn("deployment/dplus/mounted.example.json",archive.getnames())
            self.assertIn("deployment/dplus/compose.mounted.example.yaml",archive.getnames())
            self.assertIn("deployment/dplus/xel_dplus_host.py",archive.getnames())
            self.assertIn("xel_importer/dplus_slot.py",archive.getnames())
            self.assertIn("xel_importer/dplus_peer.py",archive.getnames())
            self.assertIn("xel_importer/dplus_service.py",archive.getnames())
        self.assertEqual(sum("/opt/xel-importer/offline_smoke.py" in x for x in self.commands()),2)
        self.assertEqual(sum("/opt/xel-importer/qualify_resources.py" in x for x in self.commands()),2)
        self.assertNotEqual(self.invoke("verify_bundle.sh").returncode,0)

    def test_failed_native_check_never_exports(self):
        r=self.invoke("build_bundle.sh",{**self.env,"FAIL_NATIVE":"1"})
        self.assertNotEqual(r.returncode,0)
        self.assertFalse(any(self.w.glob("bundle.tar*")))
        self.assertFalse(any(a[:2]==["image","save"] for a in self.commands()))

    def test_refuse_overwrite_and_detect_modified_archive(self):
        self.build()
        previous=self.output.read_bytes()
        count=len(self.commands())
        self.assertNotEqual(self.invoke("build_bundle.sh").returncode,0)
        self.assertEqual(self.output.read_bytes(),previous)
        self.assertEqual(len(self.commands()),count)
        self.output.write_bytes(b"modified")
        self.assertNotEqual(self.invoke("verify_bundle.sh").returncode,0)
        self.assertEqual(len(self.commands()),count)

    def test_verify_sidecars_and_base_pin(self):
        self.build()
        side=Path(str(self.output)+".inventory.txt");old=side.read_text();side.write_text("changed")
        with self.assertRaises(ValueError):bundle_metadata.verify(self.output)
        side.write_text(old)
        config=Path(str(self.output)+".config.tar.gz");config_old=config.read_bytes();config.write_bytes(b"changed")
        with self.assertRaises(ValueError):bundle_metadata.verify(self.output)
        config.write_bytes(config_old)
        with self.assertRaises(ValueError):bundle_metadata.create(self.output,IMAGE_ID,"python:latest","unknown")
        Path(str(self.output)+".sha256").write_text("0"*64+"  bundle.tar\n")
        with self.assertRaises(ValueError):bundle_metadata.verify(self.output)
