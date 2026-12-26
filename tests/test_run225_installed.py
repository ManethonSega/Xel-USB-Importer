"""Installation checks are restricted to verified, generated lab inputs."""
import tempfile
from pathlib import Path
import unittest

from lab_run225_installed import install_files, sandbox


class CompanionInstall(unittest.TestCase):
    def test_refuse_wrong_member_before_install(self):
        for name,value in [('extra',b'x'),('../test',b'x'),('a.py',b'wrong')]:
            with tempfile.TemporaryDirectory() as t:
                dest=Path(t)/'app'
                with self.assertRaises(ValueError):
                    install_files(dest,{name:value},{'a.py':b'x'})
                self.assertFalse(dest.exists())

    def test_exact_files_once(self):
        with tempfile.TemporaryDirectory() as t:
            dest=Path(t)/'app'
            source={'modules/a.py':b'x'}
            install_files(dest,source,source)
            self.assertEqual((dest/'modules/a.py').read_bytes(),b'x')
            with self.assertRaises(FileExistsError):install_files(dest,source,source)

    def test_offline_capability_free(self):
        args=sandbox(Path('/stage'))
        for flag in ('--cap-drop=ALL','--network=none','--read-only','--pull=never','--user=0:10001'):
            self.assertIn(flag,args)
        self.assertFalse(any('device' in x or '/dev/' in x or 'docker.sock' in x for x in args))
        self.assertTrue(any(x.endswith('dst=/sys,readonly') for x in args))
