"""Local manager requests and ownership-preserving endpoint cleanup."""
from pathlib import Path
from unittest.mock import Mock
import socket
import tempfile
import unittest

from xel_importer.devices import SourceDenied
from xel_importer.generation_control import _dispatch,_retire


class ControlTests(unittest.TestCase):
    def test_one_total_deadline_for_fragmented_preference(self):
        from xel_importer.generation_control import _read_request
        from unittest.mock import patch
        peer=Mock()
        peer.recv.side_effect=[b'{"op":',b'"status"}',b'\n']
        with patch('xel_importer.generation_control.time.monotonic',side_effect=[0,0,1.5,3.01]):
            with self.assertRaises(TimeoutError):_read_request(peer)
        self.assertEqual(peer.recv.call_count,2)
        self.assertEqual([x.args[0] for x in peer.settimeout.call_args_list],[3,1.5])

    def test_late_last_fragment_never_reaches_preference_dispatch(self):
        from xel_importer.generation_control import _read_request
        from unittest.mock import patch
        peer=Mock()
        peer.recv.return_value=b'{"op":"status"}\n'
        with patch('xel_importer.generation_control.time.monotonic',side_effect=[0,0,3]):
            with self.assertRaises(TimeoutError):_read_request(peer)

    def test_socket_request_is_complete_and_bounded(self):
        from xel_importer.generation_control import _read_request
        for data in (b'{"op":"status"}\n',b'partial',b'x'*4097,b''):
            with self.subTest(length=len(data)):
                a,b=socket.socketpair()
                with a,b:
                    a.sendall(data)
                    a.shutdown(socket.SHUT_WR)
                    if data.endswith(b'\n'):self.assertEqual(_read_request(b),data)
                    else:
                        with self.assertRaises(ValueError):_read_request(b)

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
