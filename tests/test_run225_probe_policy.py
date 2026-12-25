"""Pure T04 volume policy: type evidence is not permission or cleanliness."""
import unittest
from xel_importer.filesystems import POLICIES, probe_access_decision
from xel_importer.volume_probe import HeaderEvidence, ProbeDecision


class ProbePolicyTests(unittest.TestCase):
    def assess(self, *, fs='fat16', header=None, decision=None, **changes):
        evidence = dict(authorized=True, block_read_only=True, cleanliness='clean',
                        drive_health='reported-pass', readable=True, driver_qualified=True)
        evidence.update(changes)
        if decision is None: decision = ProbeDecision('identified', fs)
        if header is None: header = HeaderEvidence('ext' if fs == 'ext4' else fs, 'consistent')
        return probe_access_decision(decision, header, **evidence)[0]

    def test_supported_filesystems_only_with_independent_clean_evidence(self):
        for fs in ('fat16', 'fat32', 'ntfs', 'exfat', 'ext4'):
            with self.subTest(fs=fs):
                self.assertEqual(self.assess(fs=fs), 'readable')
                self.assertEqual(self.assess(fs=fs, cleanliness='unknown'), 'dirty')
                self.assertEqual(self.assess(fs=fs, driver_qualified=False), 'unqualified')
                self.assertTrue({'ro', 'nodev', 'nosuid', 'noexec'} <= set(POLICIES[fs].options))
        self.assertIn('noload', POLICIES['ext4'].options)
        self.assertEqual(POLICIES['fat16'], POLICIES['fat32'])

    def test_absence_of_authorization_and_read_only_protection_dominates(self):
        for field in ('authorized', 'block_read_only'):
            for value in (False, None, 'true', 1):
                self.assertEqual(self.assess(**{field: value}), 'unsafe')
        self.assertEqual(self.assess(readable=False), 'unreadable')

    def test_bad_evidence_never_upgrades_to_readable(self):
        for status in ('locked', 'ambiguous', 'unsupported', 'error', 'inconclusive'):
            with self.subTest(status=status):
                self.assertEqual(self.assess(decision=ProbeDecision(status)), status)
        self.assertEqual(self.assess(header=HeaderEvidence('ntfs', 'consistent')), 'ambiguous')
        self.assertEqual(self.assess(header=HeaderEvidence('fat16', 'invalid')), 'inconclusive')
        self.assertEqual(self.assess(header=HeaderEvidence('fat16', 'consistent', 'dirty')), 'dirty')
        self.assertEqual(self.assess(cleanliness='hibernated'), 'dirty')
        self.assertEqual(self.assess(drive_health='alert'), 'image-first')
        self.assertEqual(self.assess(drive_health='unknown'), 'readable')
        self.assertEqual(self.assess(drive_health='unexpected'), 'inconclusive')
