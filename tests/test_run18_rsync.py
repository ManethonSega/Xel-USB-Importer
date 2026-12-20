"""Safety tests for the disposable benchmark, not a production copy API."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qualify_run18_rsync import checked_image, manifest, new_destination, rsync_copy
from types import SimpleNamespace


class RsyncLabTests(unittest.TestCase):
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
