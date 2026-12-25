"""T08 preparatory reversible name evidence, no database migration or mount."""
import os
import tempfile
import unittest
from xel_importer import storage
from xel_importer.devices import SourceDenied
from xel_importer.importer import portable_name
from xel_importer.source_names import fat_locale_options, preview_legacy_name, posix_name_evidence
from xel_importer.source_tree import DirectoryReader


class SourceNameEvidenceTests(unittest.TestCase):
    def test_explicit_codepage_and_utf8_option_are_independent(self):
        self.assertEqual(fat_locale_options(850), ('utf8', 'codepage=850'))
        for invalid in (None, 1252, '850', '850,force', True):
            with self.assertRaises(ValueError): fat_locale_options(invalid)
        raw = 'études'.encode('cp850')
        self.assertEqual(preview_legacy_name(raw).status, 'review')
        result = preview_legacy_name(raw, codepage=850)
        self.assertEqual((result.display, result.raw_hex, result.status), ('études', raw.hex(), 'explicit-codec'))
        raw = bytes((0x99, 0x9a))  # Arabic OEM presentation forms, no normalization
        arabic = preview_legacy_name(raw, codepage=864)
        self.assertEqual((arabic.status, arabic.raw_hex, arabic.display), ('explicit-codec', raw.hex(), raw.decode('cp864')))

    def test_utf8_raw_name_and_invalid_bytes_are_reversible(self):
        name = 'études-مرحبا-🌱'
        e = posix_name_evidence(name)
        self.assertEqual((e.display, e.raw_hex, e.status), (name, name.encode('utf-8').hex(), 'utf8'))
        invalid = os.fsdecode(b'raw-\xff.txt')
        e = posix_name_evidence(invalid)
        self.assertEqual(e.raw_hex, '7261772dff2e747874')
        self.assertEqual(e.status, 'review')
        self.assertNotIn('\ufffd', e.display)
        with self.assertRaises(storage.StorageDenied): portable_name(invalid, 255)

    def test_actual_directory_entries_preserve_raw_bytes_but_refuse_unreviewed_copy(self):
        with tempfile.TemporaryDirectory() as d:
            fd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
            try:
                for name in (b'raw-\xff.txt', b'good.txt'):
                    file_fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
                    try: os.write(file_fd, b'fixture')
                    finally: os.close(file_fd)
                reader = DirectoryReader(fd, fixture=True)
                try:
                    by_raw = {row['name_evidence']['raw_hex']: row for row in reader.inventory()}
                    good = by_raw[b'good.txt'.hex()]
                    self.assertEqual(good['kind'], 'file')
                    self.assertEqual(reader.read(good['path'], 0, 7), b'fixture')
                    bad = by_raw[b'raw-\xff.txt'.hex()]
                    self.assertEqual(bad['kind'], 'unreadable')
                    self.assertEqual(bad['source_bytes'], 7)
                    self.assertEqual(bad['name_evidence']['status'], 'review')
                    with self.assertRaises(SourceDenied): reader.read(bad['path'], 0, 7)
                finally: reader.close()
            finally: os.close(fd)
