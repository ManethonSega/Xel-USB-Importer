"""Private CI backing data may be removed only after positive teardown."""
from pathlib import Path
import tempfile
import os
import unittest

from lab_run225_c_browser import fixture_root


class CleanupTest(unittest.TestCase):
    def test_release_failure_keeps_backing_and_restores_cwd(self):
        before=Path.cwd()
        with tempfile.TemporaryDirectory() as parent:
            with self.assertRaisesRegex(RuntimeError,'uncertain'):
                with fixture_root(parent) as root:
                    os.chdir(root)
                    image=root/'disk.img'
                    image.write_bytes(b'generated')
                    raise RuntimeError('uncertain release')
            self.assertEqual(Path.cwd(),before)
            self.assertEqual(image.read_bytes(),b'generated')

    def test_normal_teardown_retires_generated_path(self):
        before=Path.cwd()
        with tempfile.TemporaryDirectory() as parent:
            with fixture_root(parent) as root:
                os.chdir(root)
            self.assertEqual(Path.cwd(),before)
            self.assertFalse(root.exists())
