import asyncio
from contextlib import asynccontextmanager
import hashlib
import io
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

from run225_truenas_harness import CallError, ROOT, load


THIRD_PARTY = ROOT / "third_party" / "truenas-scale-22.12"


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


class ScriptedPopen:
    scripts = []
    calls = []

    def __init__(self, argv, **kwargs):
        self.argv = argv
        self.returncode, self.output = self.scripts.pop(0)
        self.calls.append(argv)

    def communicate(self):
        return self.output, ""


class AsyncProcess:
    def __init__(self, lines=(b"1,024 50% 1.00MB/s 0:00:01 xfr#1, to-chk=1/2\n", b""), returncode=0):
        self.lines = list(lines)
        self.stdout = self
        self.returncode = returncode
        self.terminated = False
        self.killed = False

    async def readline(self):
        return self.lines.pop(0)

    async def wait(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        self.returncode = -15

    def kill(self):
        self.killed = True
        self.returncode = -9


class Run225ProvenanceTests(unittest.TestCase):
    def test_pristine_files_match_pinned_git_blobs_and_sha256(self):
        provenance = json.loads((THIRD_PARTY / "PROVENANCE.json").read_text())
        self.assertEqual(provenance["revision"], "15eae93aa50aa8e18944a791b41175121e150522")
        self.assertFalse(provenance["runtime_imported"])
        for item in provenance["files"]:
            data = (THIRD_PARTY / item["path"]).read_bytes()
            self.assertEqual(git_blob(data), item["git_blob_sha1"], item["path"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), item["sha256"], item["path"])

    def test_license_and_dependency_intake_are_explicit(self):
        notice = (THIRD_PARTY / "LICENSE").read_text()
        copyright_record = (THIRD_PARTY / "pristine" / "debian-copyright").read_text()
        dependencies = json.loads((ROOT / "deployment" / "standalone" / "run225_dependencies.json").read_text())
        self.assertIn("BSD 2-Clause", notice)
        self.assertIn("Copyright (c) 2016 William Grzybowski", notice)
        self.assertIn("Files: *", copyright_record)
        self.assertIn("License: BSD-2-Clause", copyright_record)
        # Approved package candidate now contains new executables, but must
        # not claim an active route or promotion based on provenance alone.
        self.assertIs(dependencies["runtime_change"], True)
        self.assertIs(dependencies["runtime_route"], False)
        self.assertIs(dependencies["active_promotion"], False)
        self.assertEqual(dependencies["status"], "approved-locked-tool-candidate")
        lock = json.loads((ROOT / "deployment" / "standalone" /
                           dependencies["intake_evidence"]["lock"]).read_text())
        self.assertEqual(set(lock["executables"]), {"/usr/sbin/blkid", "/usr/bin/rsync"})
        self.assertEqual(set(lock["packages"]), {"util-linux", "rsync"})
        self.assertEqual(len(lock["sources"]), 6)
        for digest in (*lock["executables"].values(), *lock["sources"].values()):
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(dependencies["current_xel_decision"]["middlewared"], "not adopted")

    def test_upstream_filesystem_detection_fixture(self):
        module = load("import_disk")
        service = module.PoolService()
        cases = [
            ([(0, '/dev/test: TYPE="vfat"')], "msdosfs"),
            ([(0, '/dev/test: TYPE="ntfs"')], "ntfs"),
            ([(0, '/dev/test: TYPE="ext2"')], "ext2fs"),
            ([(0, '/dev/test: TYPE="ext3"')], "ext2fs"),
            ([(0, '/dev/test: TYPE="exfat"')], None),
            ([(2, ""), (0, "/dev/test: Unix Fast File system")], "ufs"),
        ]
        for scripts, expected in cases:
            with self.subTest(scripts=scripts):
                ScriptedPopen.scripts = list(scripts)
                ScriptedPopen.calls = []
                with patch.object(module.subprocess, "Popen", ScriptedPopen):
                    self.assertEqual(service.import_disk_autodetect_fs_type("/dev/test"), expected)
        ScriptedPopen.scripts = [(2, ""), (0, "unexpected")]
        with patch.object(module.subprocess, "Popen", ScriptedPopen), self.assertRaises(CallError):
            service.import_disk_autodetect_fs_type("/dev/test")

    def test_upstream_linux_mount_arguments_fixture(self):
        module = load("import_disk_linux")
        calls = []
        process = types.SimpleNamespace(returncode=0)
        async def communicate():
            return b"", b""
        process.communicate = communicate
        async def popen(argv, **kwargs):
            calls.append(argv)
            return process
        with patch.object(module, "Popen", popen):
            self.assertTrue(asyncio.run(module.mount("/dev/test", "/mnt/test", "msdosfs", {"locale": "utf8"}, ["ro"])))
            self.assertTrue(asyncio.run(module.mount("/dev/test", "/mnt/test", "ext2fs", {}, ["ro"])))
        self.assertEqual(calls[0], ["mount", "-t", "vfat", "-o", "ro,utf8", b"/dev/test", b"/mnt/test"])
        self.assertEqual(calls[1], ["mount", "-t", "ext2", "-o", "ro", b"/dev/test", b"/mnt/test"])

    def test_upstream_mount_context_attempts_exact_unmount(self):
        module = load("import_disk_linux")
        calls = []
        async def mounted(middleware, path):
            calls.append(("mounted", path))
            return True
        async def mount(*args, **kwargs):
            calls.append(("mount", args, kwargs))
        async def run(*args):
            calls.append(("run", args))
        manager = module.MountFsContextManager(object(), "/dev/test", "/mnt/test", "ext2fs", {}, ["ro"])
        with (patch.object(module, "mount", mount), patch.object(module, "is_mounted", mounted),
              patch.object(module, "run", run), patch.object(module.os.path, "realpath", return_value="/real/mount")):
            async def exercise():
                async with manager:
                    pass
            asyncio.run(exercise())
        self.assertEqual(calls[0][0], "mount")
        self.assertEqual(calls[1], ("mounted", "/real/mount"))
        self.assertEqual(calls[2], ("run", ("umount", "/mnt/test")))

    def test_upstream_import_orchestration_fixture(self):
        module = load("import_disk")
        process = AsyncProcess()
        calls = []
        async def popen(argv, **kwargs):
            calls.append(argv)
            return process
        @asynccontextmanager
        async def context():
            yield
        class Middleware:
            async def call(self, name, *args):
                return context()
        class Job:
            def __init__(self):
                self.progress = []
                self.logs_fd = io.BytesIO()
            def set_progress(self, percent, **kwargs):
                self.progress.append((percent, kwargs))
        job = Job()
        service = module.PoolService(Middleware())
        with tempfile.TemporaryDirectory() as tmp:
            mountpoint = Path(tmp) / "mount"
            with (patch.object(module, "Popen", popen),
                  patch.object(module.os.path, "join", return_value=str(mountpoint)),
                  patch.object(module.os.path, "exists", return_value=False)):
                asyncio.run(service.import_disk(job, "/dev/test", "msdosfs", {}, "/destination"))
        self.assertEqual(calls, [["rsync", "--info=progress2", "--modify-window=1", "-rltvh", "--no-perms", str(mountpoint) + "/", "/destination"]])
        self.assertEqual(job.progress[0][1]["description"], "Mounting")
        self.assertEqual(job.progress[-1], (100, {"description": "Done", "extra": ""}))
        self.assertIn(b"50%", job.logs_fd.getvalue())

    def test_upstream_import_failure_terminates_and_removes_mountpoint(self):
        module = load("import_disk")
        process = AsyncProcess(lines=())
        process.returncode = None
        async def readline():
            raise RuntimeError("controlled stdout failure")
        process.readline = readline
        process.stdout = process
        async def popen(argv, **kwargs):
            return process
        @asynccontextmanager
        async def context():
            yield
        class Middleware:
            async def call(self, name, *args):
                return context()
        job = types.SimpleNamespace(set_progress=lambda *args, **kwargs: None, logs_fd=io.BytesIO())
        with tempfile.TemporaryDirectory() as tmp:
            mountpoint = Path(tmp) / "mount"
            with (patch.object(module, "Popen", popen),
                  patch.object(module.os.path, "join", return_value=str(mountpoint)),
                  patch.object(module.os.path, "exists", return_value=False)):
                with self.assertRaisesRegex(RuntimeError, "controlled stdout failure"):
                    asyncio.run(module.PoolService(Middleware()).import_disk(
                        job, "/dev/test", "msdosfs", {}, "/destination"))
            self.assertFalse(mountpoint.exists())
        self.assertTrue(process.terminated)
        self.assertFalse(process.killed)


if __name__ == "__main__":
    unittest.main()