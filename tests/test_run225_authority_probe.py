"""Disposable T04 probe lab. Not a runtime detector or a new source grant.

The fixture's complete 4 MiB partition is copied via the existing peer-checked
read authority into a sealed memfd for the independent, test-only blkid probe.
No device path, mount, production grant or new runtime dependency is used.
Do not generalize this size-limited diagnostic to a real disk snapshot.
"""
import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import uuid

from deployment.standalone.qualify_run14 import BytesWorker, Inventory, Monitor
from xel_importer.c_authority import Authority, AuthorityConfig, Destination, Server, record_token
from xel_importer.c_client import QualificationReader
from xel_importer.c_source import BlockIdentity
from xel_importer.devices import SourceDenied
from xel_importer.dplus_authority import DplusAuthority, DplusPolicy
from xel_importer.import_grants import GrantBroker, Review, exact_writer_check
from xel_importer.native_reader import ImageReader, seal_image
from xel_importer.raw_fixture import whole_disk
from xel_importer.volume_probe import classify_probe, reconcile_header_evidence


MAX_TEST_SNAPSHOT = 4 * 1024 * 1024


def independent_sealed_probe(blob):
    if len(blob) > MAX_TEST_SNAPSHOT:
        raise SourceDenied('Fixture exceeds independent test snapshot limit')
    fd = seal_image(blob)
    try:
        result = subprocess.run([shutil.which('blkid'), '--probe', '--offset', '0',
                                 '--size', str(len(blob)), '--output', 'export',
                                 '--match-tag', 'TYPE', '--match-tag', 'VERSION',
                                 f'/proc/self/fd/{fd}'],
                                pass_fds=(fd,), capture_output=True, timeout=10,
                                env={'LC_ALL': 'C'})
        fields = {}
        for line in result.stdout.decode('ascii').splitlines():
            name, value = line.split('=', 1)
            if name in fields or name not in ('DEVNAME', 'TYPE', 'VERSION'):
                raise AssertionError('Malformed independent fixture probe output')
            fields[name] = value
        if hashlib.sha256(os.pread(fd, len(blob), 0)).digest() != hashlib.sha256(blob).digest():
            raise AssertionError('Independent sealed fixture changed')
        return classify_probe(result.returncode, fields.get('TYPE'), fields.get('VERSION'))
    finally:
        os.close(fd)


class AuthorityProbeLabTests(unittest.TestCase):
    def setUp(self):
        if not shutil.which('blkid'):
            if os.environ.get('CI') == 'true': self.fail('CI must provide test-only blkid')
            self.skipTest('Test-only blkid not available')

    def test_independent_probe_inherits_exact_sealed_fixture(self):
        original = whole_disk('fixture-a')
        with ImageReader(original) as reader:
            scope, header = reader.probe_evidence()[0]
            self.assertEqual(scope.length, MAX_TEST_SNAPSHOT)
            result = independent_sealed_probe(os.pread(reader.fd, scope.length, scope.start))
            self.assertEqual((result.filesystem, result.status), ('fat16', 'identified'))
            self.assertEqual(reconcile_header_evidence(header, result), result)
        with self.assertRaises(SourceDenied): independent_sealed_probe(original)

    def test_c_and_dplus_scoped_probe_via_real_peer_checked_transport(self):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM): pass
        except OSError:
            if os.environ.get('CI') == 'true': self.fail('CI must support real peer-checked socket lab')
            self.skipTest('Executor does not allow AF_UNIX sockets')
        for mode in ('C', 'D+'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix='xel-p225-') as tmp:
                self._run_lab(Path(tmp), mode)

    def _run_lab(self, base, mode):
        payload = whole_disk('fixture-a')
        expected = hashlib.sha256(payload).hexdigest()
        uid, gid = os.getuid(), os.getgid()
        self.assertGreater(uid, 0, 'Generated transport must run unprivileged')
        root = base / 'output'; root.mkdir()
        original = BlockIdentity('sda', '/sys/devices/disposable', (8, 0), 12, len(payload), 512,
                                 'usb1/2', 'Probe fixture', 'reviewed', (), True, True, 'DISPOSABLE_ONLY')
        inventory = Inventory(original)
        reads = []
        class ProbeWorker(BytesWorker):
            def read(self, offset, length):
                reads.append((offset, length))
                return super().read(offset, length)
        common = dict(guard=lambda: True, policy_current=lambda: True, ticket=lambda: {},
                      worker_factory=lambda r, checks, **kw: ProbeWorker(r, checks, payload))
        if mode == 'C':
            config = AuthorityConfig(uid, gid, uid+1, gid+1, (Destination('root', '/mnt/lab', '//lab/archive', (1,)),))
            authority = Authority(config, inventory, Monitor(), destination=lambda *a: True, **common)
        else:
            config = DplusPolicy('0000:01:00.0', original.port, original.name, original.dev, original.diskseq,
                                 record_token(original), (('root', (1,)),), peer_uid=uid)
            authority = DplusAuthority(config, inventory, Monitor(), destination=lambda: {}, **common)
        cid = authority.status()['sources'][0]['connection']
        job = uuid.uuid4().hex
        review = Review(cid, job, 1, 'root', (), 'recovered', uid, time.time()+60)
        st = root.stat(); identity = (st.st_dev, st.st_ino)
        grant = {'kind': 'demo', 'path': str(root), 'device': st.st_dev, 'inode': st.st_ino}
        broker = GrantBroker([review], [review], lambda r: inventory.record == original,
                             lambda r: exact_writer_check(r, grant, identity, identity))
        authority.grant_broker = broker
        server = Server(base / 'broker.sock', authority)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        permitted = [True]
        try:
            client = QualificationReader(original, job, 1, 'root', lambda r: r == original and permitted[0],
                                         path=base / 'broker.sock', expected_uid=uid)
            with ImageReader.authority(client, lambda: permitted[0]) as reader:
                # Authority.acquire performs its pre-existing zero-byte worker
                # validation before admitting the lease. Count it explicitly,
                # then verify the exact two positive probe reads.
                self.assertEqual(reads, [(0, 0)])
                (scope, header), = reader.probe_evidence()
                self.assertEqual((scope.start, scope.length), (16384, MAX_TEST_SNAPSHOT))
                self.assertEqual(reads, [(0, 0), (0, 512), (scope.start, 2048)])
                # Test-only fixed bounded, complete snapshot (no invented sparse content).
                snapshot = b''.join(reader.fd.read(scope.start+pos, min(1024*1024, scope.length-pos))
                                    for pos in range(0, scope.length, 1024*1024))
                self.assertEqual(snapshot, payload[scope.start:scope.start+scope.length])
                result = independent_sealed_probe(snapshot)
                self.assertEqual(reconcile_header_evidence(header, result), classify_probe(0, 'vfat', 'FAT16'))
                permitted[0] = False
                read_count = len(reads)
                with self.assertRaises(SourceDenied): reader.probe_evidence()
                self.assertEqual(len(reads), read_count)
            self.assertFalse(authority.leases, 'Probe must confirm release before exit')
            self.assertEqual(hashlib.sha256(payload).hexdigest(), expected)
            self.assertFalse(list(root.iterdir()), 'Probe must not publish files')
        finally:
            broker.close(); authority.stop(); server.shutdown(); server.server_close(); thread.join(2)
