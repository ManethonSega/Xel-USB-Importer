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

    def test_upstream_media_versions_and_missing_metadata(self):
        import json
        import tempfile
        from unittest.mock import patch
        from xel_importer import diagnostics
        names = {name:True for name in ("ffmpeg","ffprobe","raw-identify","dcraw_emu","testdisk","photorec")}
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"inventory.json"
            with patch.object(diagnostics,"PACKAGE_INVENTORY",path):
                path.write_text(json.dumps({"os":[],"media":[{"name":"ffmpeg","version":"9.1"},
                                {"name":"libraw-bin","version":"0.22+snapshot.a8f6488f"},{"name":"testdisk","version":"7.2"}]}))
                versions=diagnostics.tool_versions(names)
                self.assertEqual(["9.1","9.1","0.22+snapshot.a8f6488f","0.22+snapshot.a8f6488f","7.2","7.2"],
                                 [versions[k] for k in names])
                path.write_text(json.dumps({"os":[],"media":[{"name":"ffmpeg","version":"/private/media"}]}))
                self.assertIsNone(diagnostics.tool_versions(names)["ffmpeg"])

    def test_upstream_commit_query_and_missing_component(self):
        from audit_run23_dependencies import upstream
        rows=[dict(name=name,properties=[dict(name="xel:source-commit",value=char*40)],
                   **{"bom-ref":"source-"+name}) for name,char in [("ffmpeg","a"),("libraw-bin","b"),("testdisk","c"),("ntfs-3g","d")]]
        replies=iter([[{"next_page_token":"two"}],[{"vulns":[{"id":"test"}]}],[{}],[{}],[{}]])
        versions,matches=upstream({"components":rows},lambda _:next(replies))
        self.assertEqual(len(versions),4)
        self.assertEqual(matches[0]["version"],"a"*40)
        with self.assertRaises(ValueError):
            upstream({"components":rows[:2]},lambda _:[])

    def test_hash_alone_does_not_match_commit(self):
        import hashlib
        import tarfile
        import tempfile
        from check_run23_media_sources import validate
        with tempfile.TemporaryDirectory() as root:
            archive=Path(root)/"media.tar.gz"
            with tarfile.open(archive,"w:gz",pax_headers={"comment":"a"*40}) as package:
                package.addfile(tarfile.TarInfo("copying"))
            row=dict(sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),commit="a"*40)
            validate(row,archive)
            for changed in (dict(row,commit="b"*40),dict(row,sha256="0"*64)):
                with self.assertRaises(ValueError):
                    validate(changed,archive)

    def test_supplement_never_inherits_a_different_build(self):
        from run23_distributor import grouped
        report=dict(image="image",revision="commit",matches=[],status="no advisory returned")
        self.assertEqual(grouped(report,"image","commit")["match_rows"],0)
        for override in (dict(image="wrong"),dict(revision="wrong"),dict(status="incomplete")):
            with self.assertRaises(ValueError):
                grouped(dict(report,**override),"image","commit")

    def test_assessment_rejects_different_image_and_missing_duplicate(self):
        import json
        import tempfile
        from run23_assessment import load_evidence
        expected = dict(revision="commit", manifest=dict(image_id="image"))
        shared = dict(revision="commit", image="image")
        query = dict(package=dict(name="component"), version="1", id="test")
        match = dict(source="component", version="1", advisory="test")
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder/"ratings.json").write_text("{}")
            (folder/"run23-advisories.json").write_text(json.dumps(
                dict(**shared, status="review required", matches=[query, query])))
            compare = folder/"distributor.json"
            compare.write_text(json.dumps(dict(**shared, matches=[match])))
            with self.assertRaises(ValueError):
                load_evidence(folder, expected)
            compare.write_text(json.dumps(dict(**shared, matches=[match, match])))
            self.assertEqual(len(load_evidence(folder, expected)[1]["matches"]), 2)
            with self.assertRaises(ValueError):
                load_evidence(folder, dict(expected, manifest=dict(image_id="changed")))

    def test_assessment_requires_an_explicit_score_or_null_for_each_debian_cve(self):
        import json
        import tempfile
        from run23_assessment import load_evidence
        expected = dict(revision="commit", manifest=dict(image_id="image"))
        shared = dict(revision="commit", image="image")
        cve = "CVE-2026-1234"
        query = dict(package=dict(name="component"), version="1", id="DEBIAN-"+cve)
        match = dict(source="component", version="1", advisory="DEBIAN-"+cve)
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            (folder/"run23-advisories.json").write_text(json.dumps(
                dict(**shared, status="review required", matches=[query])))
            (folder/"distributor.json").write_text(json.dumps(dict(**shared, matches=[match])))
            for scores in ({}, {cve: 8, "CVE-2026-5555": None}, {cve: True}, {cve: -1}, {cve: 11}):
                (folder/"ratings.json").write_text(json.dumps(scores))
                with self.assertRaises(ValueError):
                    load_evidence(folder, expected)
            for score in (None, 0, 7.4, 10):
                (folder/"ratings.json").write_text(json.dumps({cve:score}))
                self.assertEqual(load_evidence(folder, expected)[2][cve], score)
