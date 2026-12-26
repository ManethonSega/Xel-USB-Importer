"""Fresh Linux mount identity, without caching or text-decoding overhead."""
from contextlib import contextmanager
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xel_importer import storage
from xel_importer.db import Database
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


class DirectoryGrantTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        base = Path(area.name)
        root = base / "output"
        root.mkdir()
        self.db = Database(base / "state")
        st = root.stat()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'operator','test')")
            conn.execute("INSERT INTO roots VALUES('root','Output',?,'demo',NULL,?,?)",
                         (str(root), st.st_dev, st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")

    def test_one_connection_and_three_fresh_transactions_close_before_yield(self):
        connect = self.db.connect
        entered = []
        ended = []
        commands = []

        @contextmanager
        def observe():
            with connect() as conn:
                entered.append(conn)
                conn.set_trace_callback(commands.append)
                yield conn
            ended.append(True)

        with patch.object(self.db, "connect", observe):
            with storage.directory(self.db, 1, "root", ()) as (_, fd):
                self.assertEqual(os.listdir(fd), [])
                self.assertEqual(len(entered), 1)
                self.assertEqual(ended, [True])
        self.assertEqual(commands.count("BEGIN"), 3)
        self.assertEqual(commands.count("COMMIT"), 3)

    def test_cifs_root_uses_two_named_opens_one_identity_pair_and_three_fresh_checks(self):
        with self.db.connect() as conn:
            conn.execute("UPDATE roots SET kind='cifs',source='//fixture/root' WHERE id='root'")
        with patch.object(storage,'mount_records',side_effect=lambda n:[(n,str(self.root_path),'cifs','//fixture/root',['rw'])]) as mounts, \
                patch.object(storage,'absolute_directory',wraps=storage.absolute_directory) as opened, \
                patch.object(os,'fstat',wraps=os.fstat) as stats:
            self.root_path=self.db.state.parent/'output'
            with storage.directory(self.db,1,'root',()) as (_,fd):
                self.assertEqual(os.listdir(fd),[])
            self.assertEqual(opened.call_count,2)
            self.assertEqual(mounts.call_count,3)
            self.assertEqual(stats.call_count,2)

    def test_second_connection_revoke_and_regrant_seen_at_last_checkpoint(self):
        validate = storage.validate_root
        count = 0

        def change_grant(fd, grant):
            nonlocal count
            validate(fd, grant)
            count += 1
            if count == 3:
                with self.db.connect() as conn:
                    conn.execute("DELETE FROM root_grants WHERE user_id=1 AND root_id='root'")
                    conn.execute("INSERT INTO destination_events(actor,user_id,root_id,kind,created) VALUES(1,1,'root','revoke',0)")
                    conn.execute("INSERT INTO root_grants VALUES(1,'root')")

        with patch.object(storage, "validate_root", change_grant):
            with self.assertRaises(StorageDenied):
                with storage.directory(self.db, 1, "root", ()):
                    self.fail("Directory yielded after a new destination grant lifetime")


if __name__ == "__main__":
    unittest.main()
