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

    def test_inactive_slot_cannot_create_or_serve(self):
        from contextlib import ExitStack
        from unittest.mock import Mock
        from xel_importer.devices import SourceDenied
        from xel_importer.dplus_peer import PeerBackend
        slot=Mock()
        slot.current.return_value=False
        with ExitStack() as cleanup:
            worker=PeerBackend(slot,None,1,1,cleanup)
            with self.assertRaises(SourceDenied):worker.create(slot.binding)
            with self.assertRaises(SourceDenied):worker.serve(None,None,None)

    def test_only_confirmed_stop_can_skip_probe_on_removal_retry(self):
        from contextlib import ExitStack
        from unittest.mock import Mock,patch
        from xel_importer.dplus_peer import PeerBackend
        slot=Mock()
        slot.current.return_value=False
        with ExitStack() as cleanup,patch('xel_importer.c_authority.probe') as probe:
            backend=PeerBackend(slot,None,1,1,cleanup)
            backend.process=Mock(returncode=0)
            backend.resources=Mock()
            probe.side_effect=OSError('missing socket')
            with self.assertRaises(OSError):backend.stop(slot.binding)
            self.assertFalse(backend.stopped)
            probe.side_effect=None
            probe.return_value=dict(state='blocked',protected=0,busy=0)
            backend.resources.close.side_effect=OSError('unconfirmed')
            with self.assertRaises(OSError):backend.stop(slot.binding)
            self.assertFalse(backend.stopped)
            backend.resources.close.side_effect=None
            backend.stop(slot.binding)
            probe.side_effect=AssertionError('already stopped')
            backend.stop(slot.binding)
            self.assertTrue(backend.stopped)
            self.assertEqual(probe.call_count,3)
            self.assertEqual(backend.resources.close.call_count,2)
