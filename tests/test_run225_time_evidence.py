"""Preparatory timestamp evidence, never automatic timezone selection."""
import unittest
from datetime import datetime, timezone

from xel_importer.source_times import wall_time_evidence, compare_readback


class SourceTimeEvidenceTests(unittest.TestCase):
    def test_explicit_zone_required_and_ordinary_time_reversible(self):
        stamp = datetime(2026, 12, 25, 10, 0, 0)
        unknown = wall_time_evidence(stamp)
        self.assertEqual((unknown.status, unknown.epochs_ns), ('unknown-zone', ()))
        self.assertEqual(unknown.wall, '2026-12-25T10:00:00')
        known = wall_time_evidence(stamp, zone='Europe/Berlin')
        self.assertEqual(known.status, 'unique')
        self.assertEqual(known.epochs_ns, (1798189200000000000,))
        self.assertEqual(known.zone, 'Europe/Berlin')
        self.assertEqual(known.wall, unknown.wall)

    def test_dst_fold_and_gap_do_not_choose_instant(self):
        fold = wall_time_evidence(datetime(2026, 10, 25, 2, 30), zone='Europe/Berlin')
        self.assertEqual(fold.status, 'ambiguous')
        self.assertEqual(len(fold.epochs_ns), 2)
        self.assertEqual(fold.epochs_ns[1] - fold.epochs_ns[0], 3600_000_000_000)
        gap = wall_time_evidence(datetime(2026, 3, 29, 2, 30), zone='Europe/Berlin')
        self.assertEqual((gap.status, gap.epochs_ns), ('nonexistent', ()))
        with self.assertRaises(ValueError):
            wall_time_evidence(datetime(2026, 12, 25, tzinfo=timezone.utc), zone='Europe/Berlin')

    def test_precision_is_explicit_and_never_treated_as_exact(self):
        self.assertEqual(compare_readback(1234567890, 1234567890).status, 'exact')
        self.assertEqual(compare_readback(1234567890, 1000000000).status, 'different')
        measured = compare_readback(1234567890, 1000000000, destination_quantum_ns=1000000000)
        self.assertEqual((measured.status, measured.delta_ns), ('within-measured-precision', -234567890))
        self.assertEqual(compare_readback(1234567890, 1000000001, destination_quantum_ns=1000000000).status, 'different')
        self.assertEqual(compare_readback(1234567890, 0, destination_quantum_ns=1000000000).status, 'different')
        with self.assertRaises(ValueError): compare_readback(0, 0, destination_quantum_ns=0)
