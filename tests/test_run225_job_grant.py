import unittest
from unittest.mock import Mock
from xel_importer.job_grant import JobGrant, before_write


class JobGrantTest(unittest.TestCase):
    def test_native_read_monitor_stops_when_intent_changes(self):
        from xel_importer.reviewed_import import ReviewedImportAdapter
        reader=Mock(require_expiring_intent=True,uses_registry_observation=True)
        reader._local.return_value=True
        reader._read_live.side_effect=[True,True,False,True]
        allowed=ReviewedImportAdapter._read_grant(reader,None)
        self.assertTrue(allowed())
        self.assertFalse(allowed())
        self.assertFalse(allowed())
        self.assertEqual(reader._local.call_count,1)

    def test_reads_share_only_the_expensive_walk(self):
        live=Mock(return_value=True)
        walk=Mock(return_value=True)
        t=[0.0]
        grant=JobGrant(live,walk,clock=lambda:t[0])
        for i in range(50):self.assertIs(grant(),True)
        self.assertEqual(walk.call_count,1)
        self.assertGreaterEqual(live.call_count,50)
        t[0]=0.051
        self.assertTrue(grant())
        self.assertEqual(walk.call_count,2)
        walk.return_value=False
        self.assertFalse(before_write(grant))
        walk.return_value=True
        self.assertFalse(grant())

    def test_revocation_is_immediate_and_permanent(self):
        active=Mock(return_value=True)
        grant=JobGrant(active,lambda:True,clock=lambda:0)
        self.assertTrue(grant())
        active.return_value=False
        self.assertFalse(grant())
        active.return_value=True
        self.assertFalse(before_write(grant))

    def test_revoked_during_walk(self):
        self.assertFalse(JobGrant(Mock(side_effect=[True,False]),lambda:True)())
        self.assertFalse(before_write(lambda:False))
        self.assertTrue(before_write(lambda:True))

    def test_exception_cannot_leave_live_grant(self):
        grant=JobGrant(lambda:True,Mock(side_effect=[True,OSError(),True]))
        self.assertTrue(grant())
        with self.assertRaises(OSError):before_write(grant)
        self.assertFalse(grant())
