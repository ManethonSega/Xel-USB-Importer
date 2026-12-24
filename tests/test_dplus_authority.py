"""Static D+ qualification contracts. Hardware mapping is tested separately in CI."""
import os
import socket
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from xel_importer.c_authority import Server, record_token, probe
from xel_importer.c_client import QualificationReader
from xel_importer.c_source import BlockIdentity, SourceDenied
from xel_importer.dplus_authority import DplusAuthority, DplusPolicy, runtime_guard
from xel_importer.dplus_adapter import DplusAdapter


def fixture():
    return BlockIdentity("sdz", "/sys/devices/disposable", (8, 240), 44, 1048576, 512,
                         "usb1/2", "Disposable", "reader", (), True, True, "TARGET_QUALIFICATION_REQUIRED")


def policy_row(record):
    return {"purpose": "disposable-static-device-qualification", "controller": "0000:01:00.0",
            "port": record.port, "node": record.name, "dev": list(record.dev),
            "diskseq": record.diskseq, "observation": record_token(record), "destinations": {"lab": [7]}}


class Worker:
    def __init__(self, record, checks, **kwargs):
        self.record = record
        self.checks = checks
        self.released = False
        if not checks(record).allowed():
            raise SourceDenied("Denied")

    def read(self, offset, length):
        if self.released or not self.checks(self.record).allowed():
            raise SourceDenied("Denied")
        if type(offset) is not int or offset < 0 or offset + length > self.record.size:
            raise SourceDenied("Bounds")
        return b"x" * length

    def close(self):
        self.released = True


class DplusAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.record = fixture()
        self.row = policy_row(self.record)
        self.policy = DplusPolicy.parse(self.row)
        self.inventory = Mock()
        self.inventory.scan.return_value = [self.record]
        self.monitor = Mock()
        self.monitor.changed.return_value = False
        self.guard = Mock(return_value=True)
        self.current = Mock(return_value=True)
        self.now = time.time()
        self.source = {}
        self.destination = {}
        self.authority = DplusAuthority(self.policy, self.inventory, self.monitor,
            guard=self.guard, policy_current=self.current, ticket=lambda: self.source,
            destination=lambda: self.destination, worker_factory=Worker, clock=lambda: self.now)
        self.addCleanup(self.authority.stop)

    def issue(self, job="job1", **changes):
        ticket = {"connection": self.authority.cid, "job": job, "operator": 7,
                  "destination": "lab", "expires": self.now + 300, **changes}
        self.source = ticket.copy()
        self.destination = ticket.copy()

    def acquire(self, job="job1"):
        return self.authority.acquire(self.authority.cid, job, 7, "lab")

    def test_strict_pin_and_purpose(self):
        self.assertTrue(self.policy.matches(self.record))
        for change in ({"purpose": "production"}, {"node": "/dev/sda"}, {"node": "nvme0n1"},
                       {"dev": [True, 1]}, {"dev": [0, 0]}, {"diskseq": 0}, {"observation": "../x"},
                       {"port": "any"}, {"destinations": {"../x": [7]}}, {"destinations": {"lab": [True]}},
                       {"allow_writes": True}):
            with self.subTest(change=change), self.assertRaises((ValueError, TypeError)):
                DplusPolicy.parse({**self.row, **change})
        for altered in (replace(self.record, diskseq=45), replace(self.record, dev=(8, 241)),
                        replace(self.record, port="usb1/3"), replace(self.record, read_only=False),
                        replace(self.record, eligible=False), replace(self.record, name="sda")):
            self.assertFalse(self.policy.matches(altered))

    def test_static_readonly_and_redacted_status(self):
        self.assertEqual(self.authority.status()["protected"], 1)
        self.assertFalse(self.authority.status()["qualified"])
        self.inventory.scan.return_value = [replace(self.record, read_only=False, eligible=False)]
        self.assertEqual(self.authority.status()["state"], "blocked")
        self.inventory.scan.return_value = [self.record]
        self.assertEqual(self.authority.status()["candidates"], 0)

    def test_wrong_device_and_removal_never_rebind(self):
        self.issue()
        self.inventory.scan.return_value = [replace(self.record, diskseq=self.record.diskseq + 1)]
        with self.assertRaises(SourceDenied):
            self.acquire()
        self.inventory.scan.return_value = [self.record]
        self.assertEqual(self.authority.status()["state"], "blocked")

    def test_monitor_lost_or_changed_retires(self):
        self.issue()
        w = self.acquire()
        self.monitor.changed.side_effect = OSError("lost events")
        with self.assertRaises(SourceDenied):
            w.read(0, 1)
        self.monitor.changed.side_effect = None
        self.monitor.changed.return_value = False
        self.assertEqual(self.authority.status()["state"], "blocked")
        self.authority.release(self.authority.cid, w)
        self.assertTrue(w.released)

    def test_removal_event_and_restart_new_connection(self):
        self.issue()
        self.monitor.changed.return_value = True
        self.assertEqual(self.authority.status()["state"], "blocked")
        self.monitor.changed.return_value = False
        restarted = DplusAuthority(self.policy, self.inventory, self.monitor, guard=self.guard,
            policy_current=self.current, ticket=lambda: self.source, destination=lambda: self.destination,
            worker_factory=Worker, clock=lambda: self.now)
        self.addCleanup(restarted.stop)
        self.assertNotEqual(restarted.cid, self.authority.cid)
        with self.assertRaises(SourceDenied):
            restarted.acquire(restarted.cid, "job1", 7, "lab")

    def test_missing_independent_destination_and_source(self):
        self.issue()
        self.destination = {}
        with self.assertRaises(SourceDenied):
            self.acquire()
        self.issue("job2")
        self.source = {}
        with self.assertRaises(SourceDenied):
            self.acquire("job2")
        self.issue("job3", destination="other")
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.authority.cid, "job3", 7, "other")

    def test_exclusive_single_use_revoke_and_expiry(self):
        self.issue()
        w = self.acquire()
        self.assertEqual(w.read(17, 8), b"x"*8)
        self.issue("job2")
        with self.assertRaises(SourceDenied):
            self.acquire("job2")
        with self.assertRaises(SourceDenied):
            w.read(0, 1)
        self.authority.release(self.authority.cid, w)
        self.issue(expires=self.now+100)
        with self.assertRaises(SourceDenied):
            self.acquire()
        self.issue("job2")
        w = self.acquire("job2")
        self.now += 301
        with self.assertRaises(SourceDenied):
            w.read(0, 1)
        self.authority.release(self.authority.cid, w)

    def test_revoked_destination_during_idle_or_read(self):
        self.issue()
        w = self.acquire()
        self.destination.clear()
        with self.assertRaises(SourceDenied):
            w.read(0, 1)
        self.authority.release(self.authority.cid, w)
        self.assertEqual(self.authority.status()["busy"], 0)

    def test_runtime_or_policy_loss_retires(self):
        self.issue()
        self.current.return_value = False
        with self.assertRaises(SourceDenied):
            self.acquire()
        self.current.return_value = True
        self.assertTrue(self.authority.retired)

    def test_unconfirmed_release_stays_busy(self):
        self.issue()
        w = self.acquire()
        w.close = lambda: None
        with self.assertRaises(SourceDenied):
            self.authority.release(self.authority.cid, w)
        self.assertEqual(self.authority.status()["busy"], 1)
        self.issue("job2")
        with self.assertRaises(SourceDenied):
            self.acquire("job2")
        w.released = True
        self.authority.release(self.authority.cid, w)

    def test_worker_factory_failure_during_open_quarantines_generation(self):
        self.issue()
        self.authority.worker_factory = Mock(side_effect=SourceDenied("startup release uncertain"))
        with self.assertRaises(SourceDenied):
            self.acquire()
        self.assertTrue(self.authority.retired)
        self.assertEqual(self.authority.status()["busy"], 1)
        with patch("xel_importer.dplus_authority.time.monotonic", side_effect=[0, 7]):
            with self.assertRaisesRegex(SourceDenied, "release unconfirmed"):
                self.authority.stop()
        # Test-only disposal of the modeled uncertain worker reservation.
        self.authority.leases.clear()

    def test_stop_refuses_success_until_worker_release_confirmed(self):
        self.issue()
        w = self.acquire()
        original_close = w.close
        w.close = lambda: None
        try:
            with self.assertRaises(SourceDenied):
                self.authority.stop()
            self.assertTrue(self.authority.retired)
            self.assertEqual(self.authority.status()["busy"], 1)
        finally:
            w.close = original_close
        self.authority.stop()
        self.assertTrue(w.released)
        self.assertEqual(self.authority.status()["busy"], 0)

    def test_web_adapter_remains_disabled_even_if_helper_healthy(self):
        with patch("xel_importer.dplus_adapter.helper_health", return_value={
            "state": "disposable-qualification", "protected": 1, "candidates": 1, "busy": 0, "qualified": False
        }):
            adapter = DplusAdapter()
            self.assertEqual(adapter.summary()["authority"]["protected"], 1)
            self.assertEqual(adapter.discover(), [])
            for method in (adapter.open_readonly, adapter.raw_info, adapter.read_raw, adapter.approve):
                with self.assertRaises(SourceDenied):
                    method("fixture")

    def test_no_root_or_capability_fallback(self):
        with patch("xel_importer.dplus_authority.os.getuid", return_value=0):
            self.assertFalse(runtime_guard(self.policy))

    def test_socket_protocol_and_client_peer_identity(self):
        # The real container lab separately proves different Unix UIDs.
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"sock"
            self.authority.config = replace(self.policy, peer_uid=os.getuid())
            self.issue()
            try:
                server = Server(path, self.authority)
            except PermissionError:
                if os.environ.get("XEL_REQUIRE_SOCKET_TEST") == "1":
                    raise
                self.skipTest("Executor does not allow Unix socket bind")
            t = threading.Thread(target=server.serve_forever, daemon=True); t.start()
            try:
                self.assertEqual(probe(path, expected_uid=os.getuid()+1)["state"], "unavailable")
                self.assertFalse(probe(path, expected_uid=os.getuid())["qualified"])
                reader = QualificationReader(self.record, "job1", 7, "lab", lambda r: True,
                                             path=path, expected_uid=os.getuid())
                self.assertEqual(reader.read(19, 17), b"x"*17)
                self.destination.clear()
                with self.assertRaises(SourceDenied):
                    reader.read(0, 1)
                reader.close()
            finally:
                server.shutdown(); server.server_close(); t.join(2)
