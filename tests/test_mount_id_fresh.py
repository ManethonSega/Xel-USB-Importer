"""Fresh Linux mount identity, without caching or text-decoding overhead."""
import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from xel_importer.storage import StorageDenied, mount_id


class FreshMountIdTests(unittest.TestCase):
    def test_reads_fresh_binary_fdinfo_on_every_check(self):
        with patch("builtins.open", side_effect=[
            io.BytesIO(b"pos:\t0\nflags:\t0100000\nmnt_id:\t42\nino:\t31\n"),
            io.BytesIO(b"other_mnt_id:\t42\nmnt_id:\t99\n")
        ]) as read:
            self.assertEqual(mount_id(123456), 42)
            self.assertEqual(mount_id(123456), 99)
            self.assertEqual(read.call_count, 2)
            for call in read.call_args_list:
                self.assertEqual(call.args, ("/proc/self/fdinfo/123456", "rb"))

    def test_missing_and_malformed_mount_identity_denied(self):
        for raw, error in [(b"other_mnt_id:\t1\n", StorageDenied),
                           (b"mnt_id:\tno-number\n", ValueError),
                           (b"mnt_id:\n", IndexError)]:
            with self.subTest(raw=raw), patch("builtins.open", return_value=io.BytesIO(raw)):
                with self.assertRaises(error):
                    mount_id(123456)

    def test_failed_proc_open_is_not_cached_or_accepted(self):
        with patch("builtins.open", side_effect=[io.BytesIO(b"mnt_id:\t42\n"), FileNotFoundError]):
            self.assertEqual(mount_id(123456), 42)
            with self.assertRaises(FileNotFoundError):
                mount_id(123456)

    def test_real_descriptor_matches_kernel_text(self):
        fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY)
        try:
            expected = next(int(line.split()[1]) for line in
                            Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
                            if line.startswith("mnt_id:"))
            self.assertEqual(mount_id(fd), expected)
        finally:
            os.close(fd)


if __name__ == "__main__":
    unittest.main()
