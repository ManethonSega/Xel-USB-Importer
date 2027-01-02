"""R6-11/12. Real adapter ingestion of generated, independently checked output trees."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from xel_importer import native_recovery, unearth_recovery
from xel_importer.devices import SourceDenied


class NativeReportLimits(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.stage = Path(temp.name)
        self.report = self.stage / "report.json"

    def stage_unearth(self, count, *, recovered=True, nested=False):
        root = self.stage / "named"
        root.mkdir(exist_ok=True)
        expected = {}
        rows = []
        for i in range(count):
            path = f"R{i}/child/f{i}" if nested else f"f{i}"
            data = f"sample {i}".encode()
            if recovered:
                item = root / path
                item.parent.mkdir(parents=True, exist_ok=True)
                item.write_bytes(data)
                expected[tuple(path.split("/"))] = data
            rows.append(dict(filesystem="NTFS", volume_offset=0, method="metadata",
                             status="recovered" if recovered else "skipped",
                             recovered=recovered, path=path, size=len(data),
                             sha256=hashlib.sha256(data).hexdigest() if recovered else ""))
        self.report.write_text(json.dumps(rows), encoding="utf-8")
        return expected

    def check_results(self, expected, skipped=0):
        found = unearth_recovery.outputs(self.stage, filesystem="ntfs")
        self.assertEqual(found.report_only, skipped)
        actual = [(path, data) for path, data, method in found if method == "metadata"]
        self.assertEqual(len(actual), len(expected))
        self.assertEqual(dict(actual), expected)

    def test_candidate_count(self):
        for count in (511, 512, 513):
            with self.subTest(count=count):
                self.check_results(self.stage_unearth(count))

    def test_report_only_rows(self):
        for count in (1023, 1024, 1025):
            with self.subTest(rows=count):
                self.check_results(self.stage_unearth(count, recovered=False), count)

    def test_valid_tree_with_more_than_1024_nodes_and_only_342_candidates(self):
        self.check_results(self.stage_unearth(342, nested=True))

    def test_large_valid_report(self):
        expected = self.stage_unearth(2)
        # Keep file and row counts tiny to isolate the byte limit. Legal JSON
        # whitespace also separates two rows across many input buffer boundaries.
        raw = self.report.read_bytes().replace(b"}, {", b"}," + b" \n" * 1048576 + b"{")
        self.assertGreater(len(raw), 2 * 1024**2)
        self.report.write_bytes(raw)
        self.check_results(expected)

    def test_reject_incomplete_or_ambiguous_end_of_report(self):
        self.stage_unearth(8)
        valid = self.report.read_bytes()
        for suffix in (b"", b",]", b", {", b"][]", b"] invalid", b"]\xff"):
            with self.subTest(suffix=suffix), self.assertRaises(SourceDenied):
                self.report.write_bytes(valid[:-1] + suffix)
                self.check_results({})

    def test_reject_link_in_unearth_tree(self):
        self.stage_unearth(5)
        (self.stage / "named" / "f4").unlink()
        (self.stage / "named" / "f4").symlink_to("f1")
        with self.assertRaises(SourceDenied):
            self.check_results({})

    def test_photorec_above_2048_entries(self):
        expected = []
        for i in range(2051):
            folder = self.stage / f"carved.{1+i//500}"
            folder.mkdir(exist_ok=True)
            data = f"%PDF-1.6\n% unique {i}\n%%EOF\n".encode()
            (folder / f"f{i}.pdf").write_bytes(data)
            expected.append((".pdf", data))
        actual = []
        tail = native_recovery._outputs(self.stage, "whole", on_batch=actual.extend)
        actual.extend(tail)
        self.assertCountEqual(actual, expected)

    def test_photorec_reject_link(self):
        folder = self.stage / "carved.1"
        folder.mkdir()
        (folder / "a.pdf").write_bytes(b"%PDF-1.6\n%%EOF\n")
        (folder / "b.pdf").hardlink_to(folder / "a.pdf")
        with self.assertRaises(SourceDenied):
            native_recovery._outputs(self.stage, "whole")
