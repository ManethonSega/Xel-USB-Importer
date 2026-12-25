"""Bounded acquisition tests; synthetic headers do not qualify real media."""
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zipfile

from xel_importer.devices import SourceDenied
from xel_importer.native_reader import ImageReader, Slice
from xel_importer.volume_probe import acquire_header_evidence, classify_probe, reconcile_header_evidence


def put(data, offset, fmt, *values):
    struct.pack_into('<' + fmt, data, offset, *values)


def ext_header(*, blocks=16384, state=1):
    data = bytearray(2048)
    put(data, 1028, 'I', blocks)
    put(data, 1044, 'I', 1)
    put(data, 1048, 'I', 0)
    put(data, 1080, 'HH', 0xef53, state)
    return data


def fat_header(*, clusters=65526):
    data = bytearray(2048)
    data[0:3] = b'\xeb\x58\x90'
    data[82:90] = b'FAT32   '
    put(data, 11, 'HBHBH', 512, 1, 32, 2, 0)
    fat_sectors = 520
    put(data, 32, 'II', 32 + 2 * fat_sectors + clusters, fat_sectors)
    put(data, 44, 'I', 2)
    data[510:512] = b'\x55\xaa'
    return data


class HeaderEvidenceTests(unittest.TestCase):
    def acquire(self, content, length=64*1024*1024, *, start=4096, authorized=lambda: True):
        calls = []
        def read(offset, amount):
            calls.append((offset, amount))
            self.assertGreaterEqual(offset, start)
            self.assertLessEqual(offset+amount, start+length)
            base = offset-start
            return bytes(content[base:base+amount])
        evidence = acquire_header_evidence(read, start=start, length=length,
                                           source_size=start+length, sector=512,
                                           authorized=authorized)
        self.assertEqual(calls, [(start, min(length, 2048))])
        return evidence

    def test_ext_geometry_and_separate_state(self):
        clean = self.acquire(ext_header())
        self.assertEqual((clean.family, clean.geometry, clean.cleanliness, clean.health),
                         ('ext', 'consistent', 'unknown', 'unknown'))
        self.assertEqual(self.acquire(ext_header(state=2)).cleanliness, 'dirty')
        self.assertEqual(self.acquire(ext_header(blocks=2**31)).geometry, 'invalid')
        self.assertEqual(reconcile_header_evidence(clean, classify_probe(0, 'ext4')).filesystem, 'ext4')
        self.assertEqual(reconcile_header_evidence(clean, classify_probe(0, 'ntfs')).status, 'ambiguous')

    def test_fat_geometry_not_label(self):
        header = fat_header()
        good = self.acquire(header)
        self.assertEqual((good.family, good.geometry), ('fat32', 'consistent'))
        # A conflicting cluster count must not be rescued by the FAT32 label.
        self.assertEqual(self.acquire(fat_header(clusters=10000)).geometry, 'invalid')
        self.assertEqual(reconcile_header_evidence(good, classify_probe(0, 'vfat', 'FAT16')).status, 'ambiguous')

    def test_exfat_ntfs_and_fat16_geometry_and_state(self):
        data = bytearray(2048)
        data[3:11] = b'EXFAT   '
        data[510:512] = b'\x55\xaa'
        put(data, 72, 'QIIIII', 65536, 24, 64, 128, 8176, 2)
        data[108:111] = bytes((9, 3, 1))
        result = self.acquire(data)
        self.assertEqual((result.family, result.geometry), ('exfat', 'consistent'))
        put(data, 106, 'H', 2)
        self.assertEqual(self.acquire(data).cleanliness, 'dirty')
        put(data, 84, 'I', 1)
        self.assertEqual(self.acquire(data).geometry, 'invalid')

        data = bytearray(2048)
        data[3:11] = b'NTFS    '
        data[510:512] = b'\x55\xaa'
        put(data, 11, 'HB', 512, 8)
        put(data, 40, 'QQQ', 65535, 4, 4096)
        result = self.acquire(data)
        self.assertEqual((result.family, result.geometry, result.cleanliness),
                         ('ntfs', 'consistent', 'unknown'))
        put(data, 48, 'Q', 100000)
        self.assertEqual(self.acquire(data).geometry, 'invalid')

        data = bytearray(2048)
        data[54:62] = b'FAT16   '
        data[510:512] = b'\x55\xaa'
        put(data, 11, 'HBHBH', 512, 2, 1, 2, 512)
        put(data, 19, 'H', 60000)
        put(data, 22, 'H', 128)
        result = self.acquire(data)
        self.assertEqual((result.family, result.geometry, result.cleanliness),
                         ('fat16', 'consistent', 'unknown'))

    def test_encrypted_and_conflicting_clues(self):
        content = ext_header()
        content[0:6] = b'LUKS\xba\xbe'
        self.assertEqual(self.acquire(content).geometry, 'ambiguous')
        locked = self.acquire(content[:1024]+bytes(1024))
        self.assertEqual(locked.family, 'locked')
        self.assertEqual(reconcile_header_evidence(locked, classify_probe(0, 'ext4')).status, 'ambiguous')
        self.assertEqual(reconcile_header_evidence(locked, classify_probe(0, 'crypto_LUKS')).status, 'locked')
        self.assertEqual(reconcile_header_evidence(self.acquire(bytes(2048)), classify_probe(0, 'ext4')).status, 'inconclusive')
        self.assertEqual(reconcile_header_evidence(self.acquire(bytes(2048)), classify_probe(0, 'linux_raid_member')).status, 'unsupported')

    def test_invalid_scope_revocation_and_short_read_fail_closed(self):
        with self.assertRaises(SourceDenied):
            acquire_header_evidence(lambda *_: self.fail('unexpected read'), start=1,
                                    length=4096, source_size=8192, sector=512,
                                    authorized=lambda: True)
        with self.assertRaises(SourceDenied):
            self.acquire(bytes(2048), authorized=lambda: False)
        with self.assertRaises(SourceDenied):
            self.acquire(bytes(512))
        checks = iter((True, False))
        with self.assertRaises(SourceDenied):
            self.acquire(bytes(2048), authorized=lambda: next(checks))

    def test_partition_reader_uses_existing_validated_scope(self):
        data = bytearray(8192)
        data[510:512] = b'\x55\xaa'
        put(data, 446, 'B3xB3xII', 0, 0x83, 8, 8)
        data[4096:6144] = ext_header(blocks=4)
        with ImageReader(bytes(data)) as reader:
            evidence, = reader.probe_evidence()
            self.assertEqual(evidence[0], Slice(4096, 4096))
            self.assertEqual((evidence[1].family, evidence[1].geometry), ('ext', 'consistent'))
            self.assertEqual(reader.volumes, ())  # Never confers import eligibility.
            reader.authorized = lambda: False
            with self.assertRaises(SourceDenied): reader.probe_evidence()


class GroundTruthProbeTests(unittest.TestCase):
    def test_existing_dftt_reference_images_and_independent_blkid(self):
        if not shutil.which('blkid'):
            self.skipTest('Reference comparison requires existing blkid test tool')
        base = Path(__file__).parent / 'data/dftt'
        cases = (
            ('6-undel-fat.zip', '6-undel-fat/6-fat-undel.dd',
             'e6f1f3bc53d426ae6f81b2d7b75598bc95f7447853e38b8f9ca1d1b65f7b3512',
             'fat16', 'invalid', 'inconclusive'),
            ('7-undel-ntfs.zip', '7-undel-ntfs/7-ntfs-undel.dd',
             '4138cc42148e3381e3c66eb50090f4a30416ae8c20247c2b9bad27cf8c764d88',
             'ntfs', 'consistent', 'identified'),
        )
        for archive, name, digest, family, geometry, expected in cases:
            with self.subTest(archive=archive), zipfile.ZipFile(base / archive) as source:
                data = source.read(name)
                self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
                with ImageReader(data) as reader, tempfile.NamedTemporaryFile() as copy:
                    copy.write(data); copy.flush()
                    Path(copy.name).chmod(0o444)
                    scope, header = reader.probe_evidence()[0]
                    result = subprocess.run([shutil.which('blkid'), '--probe', '--offset', str(scope.start),
                                             '--size', str(scope.length), '--output', 'export',
                                             '--match-tag', 'TYPE', '--match-tag', 'VERSION', copy.name],
                                            capture_output=True, check=True, timeout=10, env={'LC_ALL': 'C'})
                    fields = dict(line.split('=', 1) for line in result.stdout.decode('ascii').splitlines())
                    independent = classify_probe(result.returncode, fields.get('TYPE'), fields.get('VERSION'))
                    self.assertEqual(independent.filesystem, family)
                    self.assertEqual(header.geometry, geometry)
                    # FAT reference declares one more sector than exists. Keep
                    # its valid historical recovery path but refuse a positive
                    # independent geometry match for the future mount route.
                    self.assertEqual(reconcile_header_evidence(header, independent).status, expected)
                    self.assertEqual(hashlib.sha256(Path(copy.name).read_bytes()).hexdigest(), digest)
