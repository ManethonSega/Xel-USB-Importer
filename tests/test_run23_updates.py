"""Regression cases for the Run 23 distributor comparison and intake pins."""
from pathlib import Path
import unittest

from run23_distributor import compare


class DistributorTests(unittest.TestCase):
    def test_patch_floor_for_installed_binaries(self):
        dockerfile = (Path(__file__).resolve().parents[1] / "deployment/standalone/Dockerfile").read_text()
        for names, version in [
            ("login passwd", "1:4.13.1+dfsg1-0+deb12u1"),
            ("libc6 libc-bin", "2.36-9+deb12u15"),
            ("libpam0g libpam-runtime libpam-modules libpam-modules-bin", "1.5.2-6+deb12u3"),
            ("zlib1g", "1:1.2.13.dfsg-1+deb12u1"),
            ("libzstd1", "1.5.4+dfsg2-5+deb12u1"),
        ]:
            for package in names.split():
                self.assertIn(package+"="+version, dockerfile)
        self.assertRegex(dockerfile, r"pip==26\.[2-9][.0-9]* --hash=sha256:[a-f0-9]{64}")

    def test_epoch_and_unresolved_are_not_confused(self):
        index = dict(match_rows=4, results=[dict(ecosystem="Debian:12", package="src",
                     version="1:2", ids=["DEBIAN-CVE-a", "DEBIAN-CVE-b", "DLA-x", "DEBIAN-CVE-c"])])
        tracker = {"src": {"CVE-"+letter: dict(releases=dict(bookworm=dict(status="resolved",fixed_version=v)))
                           for letter, v in zip("abc", ["3", "1:3", "0"])}}
        values = compare(index, "src\t1:2\tbin\t1:2+b1", tracker, {})
        self.assertEqual(["patched","update required","unknown","unaffected"],[v["status"] for v in values])
        self.assertEqual([["bin","1:2+b1"]], values[0]["binaries"])
        with self.assertRaises(KeyError):
            compare(index, "", tracker, {})
        with self.assertRaises(ValueError):
            compare(dict(index,match_rows=5), "src\t1:2\tbin\t1:2+b1", tracker, {})
