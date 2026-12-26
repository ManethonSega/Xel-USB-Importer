"""Read-only archive audit using synthetic byte streams, never a device."""
import hashlib
import io
import tarfile
import unittest

from audit_run225_archive import inventory, verify_layer, check_receipt, verify_visible


def tar(entries):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode='w') as archive:
        for name, value in entries:
            item = tarfile.TarInfo(name)
            if value is None:
                item.type = tarfile.SYMTYPE
                item.linkname = 'elsewhere'
                archive.addfile(item)
            else:
                item.size = len(value)
                archive.addfile(item, io.BytesIO(value))
    return data.getvalue()


class OfflineAuditTests(unittest.TestCase):
    def setUp(self):
        self.path = 'opt/xel-importer/xel_importer/c_authority.py'
        self.expected = {self.path: hashlib.sha256(b'known').hexdigest()}

    def layer(self, rows, expected_digest=None):
        data = tar(rows)
        digest = expected_digest or 'sha256:' + hashlib.sha256(data).hexdigest()
        return verify_layer(io.BytesIO(data), digest, self.expected)

    def test_expands_exact_service_module_recipe(self):
        from audit_run225_archive import required_members
        for suffix in ('.c-config.tar.gz','.dplus-disabled.tar.gz'):
            names=required_members(suffix)
            self.assertIn('xel_importer/dplus_peer.py',names)
            self.assertFalse(any(name.startswith('-') for name in names))
            self.assertNotIn('deployment/standalone/import_service_modules.txt',names)

    def test_bad_path_option_and_duplicate_are_refused(self):
        from audit_run225_archive import required_members
        from unittest.mock import patch
        recipe=b'tar -czf "$archive.c-config.tar.gz" one --verbatim-files-from -T deployment/standalone/import_service_modules.txt'
        for data in (b'/etc/file',b'../file',b'-C foo',b'',b'xel_importer/a.py\nxel_importer/a.py'):
            with patch('audit_run225_archive.checkout',side_effect=[recipe,data]),self.assertRaises(ValueError):
                required_members('.c-config.tar.gz')

    def test_match_and_unrelated_paths(self):
        self.assertEqual(self.layer([('etc/example', b''), (self.path, b'known')]), self.expected)
        self.assertEqual(self.layer([('bin/unrelated', None)]), {})

    def test_reject_wrong_layer_or_application_bytes(self):
        with self.assertRaises(ValueError):
            self.layer([(self.path, b'known')], 'sha256:' + '0' * 64)
        with self.assertRaises(ValueError):
            verify_visible(self.layer([(self.path, b'other')]), self.expected)

    def test_only_final_regular_file_is_visible_after_layer_upgrade(self):
        old = self.layer([(self.path, b'base version')])
        new = self.layer([(self.path, b'known')])
        verify_visible(old | new, self.expected)
        with self.assertRaises(ValueError):
            verify_visible(new | old, self.expected)
        with self.assertRaises(ValueError):
            verify_visible({}, self.expected)

    def test_reject_ambiguous_or_hidden_protected_members(self):
        for rows in ([(self.path, None)], [('opt/xel-importer', None)],
                     [(self.path, b'known')] * 2, [('opt/.wh.xel-importer', b'')],
                     [('opt/xel-importer/.wh..wh..opq', b'')], [('../outside', b'')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.layer(rows)

    def test_config_uses_exact_checkout_without_extraction(self):
        for bad in ([('script.py', b'changed')], [('script.py', None)], [('/script.py', b'')],
                    [('script.py', b'ok')] * 2):
            with tarfile.open(fileobj=io.BytesIO(tar(bad))) as archive, self.assertRaises(ValueError):
                inventory(archive, lambda path: b'ok')
        with tarfile.open(fileobj=io.BytesIO(tar([('script.py', b'ok')]))) as archive:
            self.assertEqual(inventory(archive, lambda path:b'ok'), 1)

    def test_required_members_not_just_file_count(self):
        for required in ({'script.py','other.py'},{'different.py'}):
            with tarfile.open(fileobj=io.BytesIO(tar([('script.py', b'ok')]))) as archive, \
                    self.assertRaises(ValueError):
                inventory(archive, lambda path: b'ok', required)

    def test_reader_requires_a_unique_inventory_digest(self):
        from audit_run225_archive import reader_hash
        line = 'a' * 64 + '  /usr/local/bin/xel-fs-reader'
        self.assertEqual(reader_hash(line), 'a' * 64)
        for text in ('', line + '.copy', line + '\n' + line):
            with self.assertRaises(ValueError):
                reader_hash(text)

    def test_oci_identity_labels_must_match(self):
        from audit_run225_archive import verify_labels
        expected = dict(source_revision='rev', base_image='image', qualification='development-only')
        labels = {'org.opencontainers.image.revision': 'rev',
                  'org.opencontainers.image.base.name': 'image', 'org.xel.qualification': 'development-only'}
        verify_labels(labels, expected)
        for key in labels:
            with self.assertRaises(ValueError):
                verify_labels({**labels, key:'different'}, expected)

    def test_unmatched_independent_receipt_must_stop_before_tar_open(self):
        from unittest.mock import patch
        with patch('audit_run225_archive.bundle_metadata.receipt',return_value='b'*64), \
                self.assertRaises(ValueError):
            check_receipt('unused.tar','c'*40,'a'*64)
