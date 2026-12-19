"""Root requests do not create an app grant when actual writer access is denied."""
import errno
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import destination_access,storage
from xel_importer.db import Database


class DestinationReviewTests(unittest.TestCase):
    def test_write_refusal_leaves_request_pending_and_no_grant(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);db=Database(base/'state');root=base/'archive';root.mkdir();st=root.stat()
            with db.connect() as c:
                c.execute("INSERT INTO users VALUES(1,'admin','fixture'),(2,'operator','fixture')")
                c.execute("INSERT INTO user_roles VALUES(1,'admin')")
                c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
                c.execute("INSERT INTO folder_requests VALUES(1,2,?,0)",(str(root),))
            original=storage.os.open
            def deny_write(path,flags,*args,**kwargs):
                if flags & storage.os.O_CREAT:
                    raise PermissionError(errno.EACCES,'denied by writer fixture')
                return original(path,flags,*args,**kwargs)
            with patch.object(storage.os,'open',side_effect=deny_write):
                with self.assertRaises(storage.StorageDenied):
                    destination_access.decide(db,1,1,'approve','root')
            with self.assertRaises(storage.StorageDenied):storage.granted_root(db,2,'root')
            self.assertEqual(destination_access.overview(db,2)['requests'][0]['status'],'pending')
            self.assertEqual(list(root.iterdir()),[])
            destination_access.decide(db,1,1,'approve','root')
            self.assertEqual(storage.granted_root(db,2,'root')['label'],'Archive')
            self.assertEqual(list(root.iterdir()),[])
