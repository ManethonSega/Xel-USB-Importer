"""Fresh-grant disposable recovery tests for a lost publication acknowledgement."""
import hashlib
import os
from test_run225_verified_publish import PublicationFixture
from xel_importer.importer import ImportDenied
from xel_importer.devices import SourceDenied
from xel_importer.verified_publish import reconcile_published_file


class PublicationRecoveryTests(PublicationFixture):
    def interrupted(self):
        def interrupt():
            if self.opens==3:raise OSError('injected loss before acknowledgement')
        self.hook=interrupt
        with self.assertRaises(OSError):self.publish()
        self.hook=lambda:None
        self.opens=0
        self.assertEqual(self.state(),'publishing')

    def reconcile(self):
        # A caller must have reopened exact authorized source and destination.
        fd=os.open(self.source,os.O_RDONLY|os.O_NOFOLLOW)
        try:return reconcile_published_file(self.store,1,1,fd,'staged',self.parents,lambda:self.allowed)
        finally:os.close(fd)

    def test_exact_unacknowledged_output_can_be_confirmed(self):
        self.interrupted()
        self.assertEqual(self.reconcile(),hashlib.sha256(b'original').hexdigest())
        self.assertEqual(self.state(),'published')
        self.assertEqual((self.dest/'final').read_bytes(),b'original')

    def test_retained_output_changed_bytes_are_not_accepted(self):
        self.interrupted()
        (self.dest/'final').write_bytes(b'changed!')
        with self.assertRaises((ImportDenied,SourceDenied)):self.reconcile()
        self.assertEqual(self.state(),'publishing')
        self.assertEqual((self.dest/'final').read_bytes(),b'changed!')

    def test_other_inode_matches_bytes_but_is_not_accepted(self):
        self.interrupted()
        (self.dest/'final').rename(self.dest/'retained')
        (self.dest/'final').write_bytes(b'original')
        with self.assertRaises((ImportDenied,SourceDenied)):self.reconcile()
        self.assertEqual(self.state(),'publishing')
        self.assertEqual((self.dest/'retained').read_bytes(),b'original')

    def test_source_has_changed(self):
        self.interrupted()
        self.source.write_bytes(b'changed!')
        with self.assertRaises((ImportDenied,SourceDenied)):self.reconcile()
        self.assertEqual(self.state(),'publishing')

    def test_unexpected_remaining_stage_is_not_deleted(self):
        self.interrupted()
        self.stagefile.write_bytes(b'other')
        with self.assertRaises((ImportDenied,SourceDenied)):self.reconcile()
        self.assertEqual(self.stagefile.read_bytes(),b'other')
        self.assertEqual(self.state(),'publishing')

    def test_revoked_after_reopen(self):
        self.interrupted()
        def revoke():
            if self.opens==2:self.allowed=False
        self.hook=revoke
        with self.assertRaises((ImportDenied,SourceDenied)):self.reconcile()
        self.allowed=True
        self.assertEqual(self.state(),'publishing')
