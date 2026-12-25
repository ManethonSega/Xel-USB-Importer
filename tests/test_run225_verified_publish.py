"""Disposable manifest-backed publication fixtures, not a grant or SMB test."""
import contextlib
import os
from pathlib import Path
import tempfile
import unittest

from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.importer import ImportDenied
from xel_importer.manifest_store import ManifestStore, PlanEntry
from xel_importer.mounted_inventory import observed_stamp
from xel_importer.verified_publish import publish_staged_file


class PublicationFixture(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.db=Database(self.root/'state')
        with self.db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'owner','x')")
            c.execute("INSERT INTO jobs VALUES('job',1,NULL,NULL,'[]','import','queued',1,'pending')")
        self.allowed=True
        self.store=ManifestStore(self.db,1,'job',1,'a'*64,'b'*64,lambda:self.allowed)
        self.store.begin()
        self.source=self.root/'source';self.source.write_bytes(b'original')
        self.stage=self.root/'stage';self.stage.mkdir(mode=0o700)
        self.dest=self.root/'archive';self.dest.mkdir(mode=0o700)
        self.store.append([PlanEntry('volume-01',(b'final',),('volume-01','final'),'file',8,source_stamp=observed_stamp(self.source.stat()))])
        self.store.seal(1,8)
        self.store.advance(1,'planned','transferring',0)
        self.stagefile=self.stage/'staged';self.stagefile.write_bytes(b'original')
        st=self.stagefile.stat()
        self.exact=(st.st_dev,st.st_ino)
        self.store.advance(1,'transferring','staged',1,stage=self.exact)
        self.opens=0
        self.hook=lambda:None

    @contextlib.contextmanager
    def parents(self):
        self.opens+=1
        self.hook()
        stage=os.open(self.stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            dest=os.open(self.dest,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:yield stage,dest
            finally:os.close(dest)
        finally:os.close(stage)

    def publish(self):
        fd=os.open(self.source,os.O_RDONLY|os.O_NOFOLLOW)
        try:return publish_staged_file(self.store,1,1,fd,'staged',self.parents,lambda:self.allowed)
        finally:os.close(fd)

    def state(self):
        return self.store.page(0,1)['entries'][0]['status']

class VerifiedPublishTests(PublicationFixture):
    def test_exact_hash_and_inode_publication(self):
        self.publish()
        output=self.dest/'final'
        self.assertEqual(output.read_bytes(),b'original')
        self.assertEqual((output.stat().st_dev,output.stat().st_ino),self.exact)
        self.assertFalse(self.stagefile.exists())
        self.assertEqual(self.state(),'published')
        self.assertEqual(self.source.read_bytes(),b'original')

    def test_same_size_corrupt_staged_file(self):
        self.stagefile.write_bytes(b'corrupt!')
        with self.assertRaises((ImportDenied,SourceDenied)):self.publish()
        self.assertEqual(self.state(),'staged')
        self.assertFalse((self.dest/'final').exists())
        self.assertEqual(self.stagefile.read_bytes(),b'corrupt!')

    def test_no_overwrite(self):
        existing=self.dest/'final';existing.write_bytes(b'existing')
        with self.assertRaises((ImportDenied,SourceDenied,FileExistsError)):self.publish()
        self.assertEqual(existing.read_bytes(),b'existing')
        self.assertTrue(self.stagefile.exists())
        self.assertNotEqual(self.state(),'published')

    def test_destination_replaced_before_publication(self):
        def replace():
            if self.opens==2:
                self.dest.rename(self.root/'old-archive')
                self.dest.mkdir()
        self.hook=replace
        with self.assertRaises((ImportDenied,SourceDenied)):self.publish()
        self.assertFalse((self.dest/'final').exists())
        self.assertFalse((self.root/'old-archive'/'final').exists())
        self.assertTrue(self.stagefile.exists())
        self.assertNotEqual(self.state(),'published')

    def test_revocation_before_publication(self):
        def revoke():
            if self.opens==2:self.allowed=False
        self.hook=revoke
        with self.assertRaises((ImportDenied,SourceDenied)):self.publish()
        self.allowed=True
        self.assertFalse((self.dest/'final').exists())
        self.assertTrue(self.stagefile.exists())
        self.assertNotEqual(self.state(),'published')

    def test_replaced_stage_inode_rejected(self):
        self.stagefile.rename(self.stage/'retained')
        self.stagefile.write_bytes(b'original')
        with self.assertRaises((ImportDenied,SourceDenied)):self.publish()
        self.assertFalse((self.dest/'final').exists())
        self.assertEqual(self.state(),'staged')

    def test_interruption_after_rename_preserves_uncertain_state(self):
        def interrupt():
            if self.opens==3:raise OSError('injected loss before acknowledgment')
        self.hook=interrupt
        with self.assertRaises(OSError):self.publish()
        output=self.dest/'final'
        self.assertEqual(output.read_bytes(),b'original')
        self.assertEqual((output.stat().st_dev,output.stat().st_ino),self.exact)
        self.assertEqual(self.state(),'publishing')
        self.assertFalse(self.stagefile.exists())
        self.assertEqual(self.source.read_bytes(),b'original')

    def test_mutated_source_after_verification(self):
        def mutate():
            if self.opens==2:self.source.write_bytes(b'changed!')
        self.hook=mutate
        with self.assertRaises((ImportDenied,SourceDenied)):self.publish()
        self.assertTrue(self.stagefile.exists())
        self.assertFalse((self.dest/'final').exists())
        self.assertNotEqual(self.state(),'published')

    def test_nonprivate_stage_parent(self):
        self.stage.chmod(0o755)
        with self.assertRaises((ImportDenied,SourceDenied)):self.publish()
        self.assertEqual(self.state(),'staged')
        self.assertFalse((self.dest/'final').exists())

    def test_identical_source_replacement_after_plan_is_not_accepted(self):
        self.source.rename(self.root/'old-source')
        self.source.write_bytes(b'original')
        with self.assertRaises((ImportDenied,SourceDenied)):self.publish()
        self.assertEqual(self.state(),'staged')
        self.assertFalse((self.dest/'final').exists())
