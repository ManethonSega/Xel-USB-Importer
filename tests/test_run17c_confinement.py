"""Disposable deterministic races; server ACL confinement still needs real CIFS."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import storage
from xel_importer.db import Database


class FolderConfinementTests(unittest.TestCase):
    def test_move_parent_during_directory_validation_denies_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);db=Database(base/"state")
            root=base/"archive";root.mkdir();parent=root/"parent";parent.mkdir()
            outside=base/"outside";outside.mkdir();st=root.stat()
            with db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'admin','fixture')")
                conn.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",
                             (str(root),st.st_dev,st.st_ino))
                conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            original=storage.validate_root
            calls=0
            def race(fd,grant):
                nonlocal calls
                original(fd,grant);calls+=1
                if calls==2:
                    parent.rename(outside/"moved")
                    parent.mkdir()
            with patch.object(storage,"validate_root",side_effect=race):
                with self.assertRaises(storage.StorageDenied):
                    storage.create_folder(db,1,"root",["parent"],"new")
            self.assertEqual(list((outside/"moved").iterdir()),[])
            self.assertEqual(list(parent.iterdir()),[])
            storage.create_folder(db,1,"root",["parent"],"new")
            self.assertTrue((parent/"new").is_dir())

    def test_revoke_regrant_changes_durable_grant_snapshot(self):
        from xel_importer import destination_access
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);db=Database(base/"state")
            root=base/"archive";root.mkdir();st=root.stat()
            with db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'admin','fixture'),(2,'operator','fixture')")
                conn.execute("INSERT INTO user_roles VALUES(1,'admin')")
                conn.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",
                             (str(root),st.st_dev,st.st_ino))
                conn.execute("INSERT INTO root_grants VALUES(2,'root')")
                conn.execute("INSERT INTO folder_requests VALUES(1,2,?,0)",(str(root),))
            before=storage.granted_root(db,2,"root")
            destination_access.revoke(db,1,2,"root")
            destination_access.decide(db,1,1,"approve","root")
            after=storage.granted_root(db,2,"root")
            self.assertNotEqual(before,after)
            # Other users or destinations must not invalidate this receipt.
            self.assertEqual(after,storage.granted_root(db,2,"root"))
