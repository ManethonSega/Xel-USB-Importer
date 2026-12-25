"""Run 22.5 detection evidence on generated regular images only."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from xel_importer.devices import SourceDenied
from xel_importer.native_reader import Slice, flagged_volume, partitions
from xel_importer.volume_probe import acquire_header_evidence, classify_probe, reconcile_header_evidence


class ProbeDecisionTests(unittest.TestCase):
    def test_type_dispositions_and_fat_geometry_evidence(self):
        for token, version, filesystem, status in (
            ("vfat", "FAT16", "fat16", "identified"),
            ("vfat", "FAT32", "fat32", "identified"),
            ("vfat", "FAT12", "fat12", "unsupported"),
            ("vfat", None, None, "inconclusive"),
            ("fat32", None, None, "unsupported"),
            ("ext2", None, "ext2", "unsupported"),
            ("ext3", None, "ext3", "unsupported"),
            ("ext4", None, "ext4", "identified"),
            ("ntfs", None, "ntfs", "identified"),
            ("exfat", None, "exfat", "identified"),
            ("ufs", None, "ufs", "unsupported"),
            ("crypto_LUKS", None, None, "locked"),
            ("BitLocker", None, None, "locked"),
            ("linux_raid_member", None, None, "unsupported"),
            (None, None, None, "inconclusive"),
        ):
            with self.subTest(token=token, version=version):
                decision = classify_probe(0, token, version)
                self.assertEqual((decision.filesystem, decision.status), (filesystem, status))

    def test_exit_error_ambiguity_and_independent_disagreement(self):
        for code, token, version, reference, expected in (
            (2, None, None, None, "inconclusive"),
            (2, "ntfs", None, None, "error"),
            (4, "ntfs", None, None, "error"),
            (8, None, None, None, "ambiguous"),
            (-9, None, None, None, "error"),
            (0, "vfat", "FAT32", "fat16", "ambiguous"),
            (0, "ext3", None, "ext4", "ambiguous"),
            (0, "vfat", None, "fat32", "inconclusive"),
            (0, "ntfs", None, "ntfs", "identified"),
            (0, "ntfs\nTYPE=ext4", None, None, "error"),
        ):
            with self.subTest(code=code, token=token, reference=reference):
                decision = classify_probe(code, token, version, reference_type=reference)
                self.assertEqual(decision.status, expected)
                if expected != "identified":
                    self.assertIsNone(decision.filesystem)


class GeneratedImageProbeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="xel-run225-probe-")
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        if not shutil.which("blkid"):
            self.skipTest("disposable image test requires util-linux blkid")

    def make_image(self, name, size_mib, *formatter):
        if formatter and not shutil.which(formatter[0]):
            self.skipTest(f"disposable image test requires {formatter[0]}")
        image = self.base / name
        with image.open("xb") as file:
            file.truncate(size_mib * 1024 * 1024)
        if formatter:
            subprocess.run([*formatter, str(image)], capture_output=True, check=True, timeout=30)
        return image

    def probe(self, image, scope):
        image.chmod(0o444)
        with image.open("rb") as source:
            before = hashlib.file_digest(source, "sha256").hexdigest()
            result = subprocess.run(
                [shutil.which("blkid"), "--probe", "--offset", str(scope.start),
                 "--size", str(scope.length), "--output", "export", "--match-tag", "TYPE",
                 "--match-tag", "VERSION", str(image)],
                env={"LC_ALL": "C"}, capture_output=True, timeout=10,
            )
            source.seek(0)
            self.assertEqual(hashlib.file_digest(source, "sha256").hexdigest(), before)
        fields = {}
        for line in result.stdout.decode("ascii").splitlines():
            name, value = line.split("=", 1)
            self.assertIn(name, ("DEVNAME", "TYPE", "VERSION"))
            self.assertNotIn(name, fields)
            fields[name] = value
        return classify_probe(result.returncode, fields.get("TYPE"), fields.get("VERSION"))

    def test_independent_formatter_matrix(self):
        for fs, size, command, status in (
            ("fat16", 64, ("mkfs.fat", "-F", "16"), "identified"),
            ("fat32", 64, ("mkfs.fat", "-F", "32"), "identified"),
            ("ext2", 16, ("mkfs.ext2", "-q", "-F"), "unsupported"),
            ("ext3", 16, ("mkfs.ext3", "-q", "-F"), "unsupported"),
            ("ext4", 16, ("mkfs.ext4", "-q", "-F"), "identified"),
            ("ntfs", 32, ("mkfs.ntfs", "-F", "-Q"), "identified"),
            ("exfat", 16, ("mkfs.exfat",), "identified"),
        ):
            with self.subTest(filesystem=fs):
                image = self.make_image(fs, size, *command)
                with image.open("rb") as source:
                    scope, = partitions(source.fileno())
                    self.assertEqual(scope, Slice(0, size * 1024 * 1024))
                decision = self.probe(image, scope)
                self.assertEqual((decision.filesystem, decision.status), (fs, status))
                with image.open('rb') as source:
                    header = acquire_header_evidence(
                        lambda offset, length: os.pread(source.fileno(), length, offset),
                        start=scope.start, length=scope.length, source_size=image.stat().st_size,
                        sector=scope.sector, authorized=lambda: True)
                self.assertEqual(header.geometry, 'consistent')
                self.assertEqual(reconcile_header_evidence(header, decision), decision)

    def test_dirty_ext4_has_a_type_but_is_still_flagged(self):
        if not shutil.which("debugfs"):
            self.skipTest("disposable ext4 test requires debugfs")
        image = self.make_image("dirty-ext4", 16, "mkfs.ext4", "-q", "-F")
        with image.open("rb") as source:
            scope, = partitions(source.fileno())
            self.assertIsNone(flagged_volume(source.fileno(), scope))
        subprocess.run(["debugfs", "-w", "-R", "set_super_value state 2", str(image)],
                       capture_output=True, check=True, timeout=10)
        self.assertEqual(self.probe(image, scope).filesystem, "ext4")
        with image.open("rb") as source:
            status, _ = flagged_volume(source.fileno(), scope)
        self.assertEqual(status, "dirty")

    def test_mbr_window_and_overlap_refusal(self):
        image = self.make_image("disk", 20)
        volume = self.make_image("ext-volume", 16, "mkfs.ext4", "-q", "-F")
        start, count = 2048, volume.stat().st_size // 512
        mbr = bytearray(512)
        struct.pack_into("<B3xB3xII", mbr, 446, 0, 0x83, start, count)
        mbr[510:] = b"\x55\xaa"
        with image.open("r+b") as target, volume.open("rb") as source:
            target.write(mbr)
            target.seek(start * 512)
            shutil.copyfileobj(source, target)
        with image.open("rb") as source:
            scope, = partitions(source.fileno())
        self.assertEqual(scope, Slice(start * 512, count * 512))
        self.assertEqual(self.probe(image, scope).filesystem, "ext4")
        self.assertEqual(self.probe(image, Slice(0, start * 512)).status, "inconclusive")

        overlap = self.make_image("overlap", 20)
        struct.pack_into("<B3xB3xII", mbr, 462, 0, 0x83, start + 1, 2)
        with overlap.open("r+b") as target:
            target.write(mbr)
        with overlap.open("rb") as source:
            with self.assertRaisesRegex(SourceDenied, "Overlapping partitions"):
                partitions(source.fileno())
    def test_independent_gpt_two_volumes_and_backup_checksum_refusal(self):
        if not shutil.which("sfdisk"):
            self.skipTest("disposable GPT test requires sfdisk")
        image = self.make_image("gpt-disk", 40)
        a = self.make_image("gpt-ext4", 16, "mkfs.ext4", "-q", "-F")
        b = self.make_image("gpt-exfat", 16, "mkfs.exfat")
        starts = (2048, 36864)
        count = 16 * 1024 * 1024 // 512
        layout = ("label: gpt\nunit: sectors\n\n"
                  f"start={starts[0]},size={count},type=linux\n"
                  f"start={starts[1]},size={count},type=linux\n")
        subprocess.run(["sfdisk", "--no-reread", "--no-tell-kernel", str(image)],
                       input=layout.encode("ascii"), capture_output=True, check=True, timeout=15)
        subprocess.run(["sfdisk", "--verify", str(image)], capture_output=True, check=True, timeout=10)
        with image.open("r+b") as target:
            for start, volume in zip(starts, (a, b)):
                target.seek(start*512)
                with volume.open("rb") as source: shutil.copyfileobj(source, target)
        expected = tuple(Slice(start*512, count*512) for start in starts)
        with image.open("rb") as source:
            self.assertEqual(tuple(partitions(source.fileno())), expected)
        for scope, fs in zip(expected, ("ext4", "exfat")):
            self.assertEqual(self.probe(image, scope).filesystem, fs)
            with image.open("rb") as source:
                header = acquire_header_evidence(
                    lambda offset, length: os.pread(source.fileno(), length, offset),
                    start=scope.start, length=scope.length, source_size=image.stat().st_size,
                    sector=scope.sector, authorized=lambda: True)
            self.assertEqual(header.geometry, "consistent")
        # Only corrupt a new generated copy; preserve the valid fixture.
        original = hashlib.sha256(image.read_bytes()).hexdigest()
        corrupt = self.base / "gpt-invalid-backup"
        shutil.copyfile(image, corrupt)
        with corrupt.open("r+b") as target:
            target.seek(-512+16, os.SEEK_END)
            old = target.read(1); target.seek(-512+16, os.SEEK_END)
            target.write(bytes((old[0]^0xff,)))
        with corrupt.open("rb") as source:
            with self.assertRaisesRegex(SourceDenied, "GPT header checksum mismatch"):
                partitions(source.fileno())
        self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), original)
