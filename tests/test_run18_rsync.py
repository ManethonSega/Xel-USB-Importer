"""Safety tests for the disposable benchmark, not a production copy API."""
from contextlib import contextmanager, redirect_stdout
import io
import hashlib
import subprocess
import os
import threading
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qualify_run18_rsync import checked_image, manifest, new_destination, rsync_copy, PhaseTimings, profile_xel, compare, worker
from types import SimpleNamespace


class RsyncLabTests(unittest.TestCase):
    def test_phase_timing_preserves_return_failure_and_inflight_count(self):
        phases = PhaseTimings()
        entered = threading.Event()
        resume = threading.Event()

        def operation(value):
            if value == "fail":
                raise ValueError("private argument")
            entered.set()
            resume.wait(2)
            return value

        wrapped = phases.wrap("phase", operation)
        result = []
        thread = threading.Thread(target=lambda: result.append(wrapped("private payload")))
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(phases.snapshot()["phase"]["inflight"], 1)
        finally:
            resume.set()
            thread.join(2)
        self.assertEqual(result, ["private payload"])
        with self.assertRaisesRegex(ValueError, "private argument"):
            wrapped("fail")
        stats = phases.snapshot()["phase"]
        self.assertEqual((stats["calls"], stats["completed"], stats["errors"], stats["inflight"]),
                         (2, 2, 1, 0))
        self.assertGreaterEqual(stats["inclusive_seconds"], 0)
        self.assertNotIn("private", str(phases.snapshot()))

    def test_context_entry_preserves_cleanup_and_exception_suppression(self):
        phases = PhaseTimings()
        events = []

        @contextmanager
        def scoped(fail=False):
            if fail:
                raise ValueError("entry")
            try:
                yield "resource"
            except KeyError:
                events.append("suppressed")
            finally:
                events.append("closed")

        wrapped = phases.context_entry("entry", scoped)
        with wrapped() as value:
            self.assertEqual(value, "resource")
            raise KeyError("body")
        self.assertEqual(events, ["suppressed", "closed"])
        with self.assertRaisesRegex(ValueError, "entry"):
            with wrapped(True):
                self.fail("Entered denied context")
        self.assertEqual(phases.snapshot()["entry"]["errors"], 1)

    def test_profile_restores_patched_operations_and_emits_on_error(self):
        import sqlite3
        original = sqlite3.connect
        output = io.StringIO()
        with redirect_stdout(output):
            with self.assertRaisesRegex(ValueError, "worker failure"):
                with profile_xel(7):
                    self.assertIsNot(sqlite3.connect, original)
                    conn = sqlite3.connect(":memory:")
                    conn.close()
                    raise ValueError("worker failure")
        self.assertIs(sqlite3.connect, original)
        self.assertIn('"snapshot": "final"', output.getvalue())
        self.assertIn('"sqlite_connect"', output.getvalue())
        self.assertNotIn("worker failure", output.getvalue())

    def test_measured_xel_worker_uses_normal_runtime_and_explicit_diagnostic_is_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "result"
            (root / "volume-01").mkdir(parents=True)
            (root / "volume-01" / "data").write_bytes(b"known")
            expected = manifest(root / "volume-01")
            report = {"state": "completed", "verified_files": 1}
            with (patch("qualify_run18_rsync.checked_lab", return_value=expected),
                  patch("qualify_run18_rsync.checked_image", return_value=b"image"),
                  patch("qualify_run18_rsync.profile_xel", wraps=profile_xel) as profiler,
                  patch("deployment.standalone.qualify_run14.run_one", return_value=(report, root)) as run,
                  redirect_stdout(io.StringIO()) as output):
                worker(base, "xel", 1, True)
                profiler.assert_not_called()
                run.assert_called_once_with(base / "xel-1", b"image", "C")
                worker(base, "xel", 1, True, diagnostic=True)
                profiler.assert_called_once_with(1)
                self.assertEqual(run.call_args.args[0], base / "xel-diagnostic-1")
            self.assertIn('RUN18_RSYNC_METRIC {"MiB_per_second"', output.getvalue())
            self.assertIn('"phase_instrumented": false', output.getvalue())
            self.assertIn('RUN18_RSYNC_DIAGNOSTIC {"MiB_per_second"', output.getvalue())

    def test_compare_failure_remains_failure_and_rechecks_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "image.sha256").write_text(hashlib.sha256(b"image").hexdigest())
            failure = subprocess.TimeoutExpired("private path", 180)
            output = io.StringIO()
            with (patch("qualify_run18_rsync.checked_lab", return_value={}),
                  patch("qualify_run18_rsync.checked_image", return_value=b"image") as image,
                  patch("qualify_run18_rsync.manifest", return_value={}) as source,
                  patch("qualify_run18_rsync.subprocess.run", side_effect=[None, failure]),
                  redirect_stdout(output)):
                with self.assertRaises(subprocess.TimeoutExpired):
                    compare(base)
            self.assertEqual(image.call_count, 2)
            source.assert_called_once_with(base / "ro")
            self.assertIn("RUN18_RSYNC_WORKER_FAILURE", output.getvalue())
            self.assertIn("RUN18_RSYNC_SOURCE_UNCHANGED", output.getvalue())
            self.assertNotIn("RUN18_RSYNC_PASS", output.getvalue())
            self.assertNotIn("private path", output.getvalue())

    def test_links_specials_and_hardlinks_rejected(self):
        for kind in ("symlink", "fifo", "hardlink"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "file").write_bytes(b"known")
                target = root / "unsafe"
                if kind == "symlink":
                    target.symlink_to("/outside")
                elif kind == "fifo":
                    os.mkfifo(target)
                else:
                    os.link(root / "file", target)
                with self.assertRaises(ValueError):
                    manifest(root)

    def test_existing_destination_rejected_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "destination"
            dest.mkdir()
            (dest / "unrelated").write_bytes(b"keep")
            (dest / "same").write_bytes(b"do not replace")
            with self.assertRaises(FileExistsError):
                new_destination(dest)
            self.assertEqual((dest / "unrelated").read_bytes(), b"keep")
            self.assertEqual((dest / "same").read_bytes(), b"do not replace")

    def test_writable_source_denied_before_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("qualify_run18_rsync.subprocess.run") as run:
                with self.assertRaises(ValueError):
                    rsync_copy(root, root / "output")
                run.assert_not_called()
            self.assertFalse((root / "output").exists())

    def test_readonly_unsafe_source_and_existing_destination_never_launch(self):
        for kind in ("symlink", "existing"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source = root / "source"; source.mkdir()
                dest = root / "dest"
                if kind == "symlink":
                    (source / "bad").symlink_to("/outside")
                else:
                    dest.mkdir()
                    (dest / "same").write_bytes(b"keep")
                with patch("qualify_run18_rsync.os.statvfs",
                           return_value=SimpleNamespace(f_flag=os.ST_RDONLY)):
                    with patch("qualify_run18_rsync.subprocess.run") as run:
                        with self.assertRaises((ValueError, FileExistsError)):
                            rsync_copy(source, dest)
                        run.assert_not_called()
                if kind == "existing":
                    self.assertEqual((dest / "same").read_bytes(), b"keep")

    def test_untrusted_image_paths_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source.img").symlink_to("/dev/zero")
            with self.assertRaises(OSError):
                checked_image(root)

    def test_manifest_tracks_empty_hidden_unicode_and_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Empty").mkdir()
            (root / ".études").write_bytes(b"abc")
            expected = manifest(root)
            self.assertEqual(set(expected), {"Empty", ".études"})
            (root / ".études").write_bytes(b"abd")
            self.assertNotEqual(manifest(root), expected)


if __name__ == "__main__":
    unittest.main()
