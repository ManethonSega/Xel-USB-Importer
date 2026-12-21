"""Non-device focused test for the actual private lab renewal channel."""
import array
import fcntl
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path

from lab_reviewed_imaging import renewal_socketpair, send_renewal, receive_renewal

class RenewalIPCTests(unittest.TestCase):
    def test_exact_message_and_readonly_fd(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"source";path.write_bytes(b"generated fixture")
            original=os.open(path,os.O_RDONLY)
            try:
                payload={"receipt":"a"*32,"image_hash":"b"*64,"map_hash":"c"*64}
                parent,peer=renewal_socketpair()
                with parent,peer:
                    send_renewal(parent,payload,original)
                    receipt,received=receive_renewal(peer)
                    try:
                        self.assertEqual(receipt,payload)
                        self.assertEqual(os.pread(received,17,0),b"generated fixture")
                        self.assertEqual(fcntl.fcntl(received,fcntl.F_GETFL)&os.O_ACCMODE,os.O_RDONLY)
                        self.assertTrue(fcntl.fcntl(received,fcntl.F_GETFD)&fcntl.FD_CLOEXEC)
                    finally:os.close(received)
                    for invalid, fds in ((payload,[original,original]),({"receipt":"bad"},[original])):
                        parent.sendmsg([json.dumps(invalid).encode()],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",fds))])
                        with self.assertRaises(RuntimeError):receive_renewal(peer)
            finally:os.close(original)
