"""Local manager requests and ownership-preserving endpoint cleanup."""
from pathlib import Path
from unittest.mock import Mock
import tempfile
import unittest

from xel_importer.devices import SourceDenied
from xel_importer.generation_control import _dispatch,_retire


class ControlTests(unittest.TestCase):
    def test_denial_before_dispatch_and_exact_peer(self):
        manager=Mock()
        peer=(70,10001,10001)
        status=b'{"op":"status"}\n'
        for actor in ((1,10001,10001),(70,0,10001),(70,10002,10001)):
            with self.assertRaises(SourceDenied):_dispatch(manager,10001,actor,status)
        for data in (status[:-1],status+status,b'x'*4096+b'\n',b'{"op":"status","op":"status"}\n',b'\xff\n'):
            with self.assertRaises((SourceDenied,ValueError)):_dispatch(manager,10001,peer,data)
        manager.control.assert_not_called()
        manager.control.return_value=dict(state='disabled')
        self.assertEqual(_dispatch(manager,10001,peer,status),dict(ok=True,state='disabled'))
        manager.control.assert_called_once_with(dict(op='status'))

    def test_never_retire_replaced_endpoint_or_regular_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'manager'
            path.mkdir()
            pin=path.lstat()
            path.rename(root/'prior')
            path.mkdir()
            with self.assertRaises(SourceDenied):_retire(path,pin)
            self.assertTrue(path.is_dir())
            _retire(path,path.lstat())
            path.write_bytes(b'preserve')
            with self.assertRaises(SourceDenied):_retire(path,path.lstat())
            self.assertEqual(path.read_bytes(),b'preserve')
