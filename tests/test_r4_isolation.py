"""Managed readers, including the two providers used by Combined. No attached disks."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deployment.truenas import usb_service
from test_c_authority import record
import test_c_authority
from xel_importer.devices import SourceDenied


class CardIsolation(unittest.TestCase):
    def setUp(self):
        test_c_authority.CAuthorityTests.setUp(self)
        self.authority.managed = True
        tree = tempfile.TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.inventory.sysfs = Path(tree.name)
        self.first = record(path=tree.name + '/devices/test/block/sda', port='usb3/3')
        self.second = record(path=tree.name + '/devices/test/block/sdb', port='usb3/4',
                             name='sdb', dev=(8, 16), diskseq=13)
        self.inventory.scan.return_value = [self.first]
        self.authority.refresh()
        self.key = next(iter(self.authority.current))
        self.worker = self.authority.acquire(self.key, 'image', 1, 'managed-read')
        self.assertEqual(self.worker.read(0, 512), b'x' * 512)

    def event(self, path, kind):
        self.monitor.changed.side_effect = [frozenset({('/devices/test/block/' + path, kind)}), False]
        self.authority.refresh()
        self.monitor.changed.side_effect = None

    def unplug_second(self):
        self.inventory.scan.return_value = [self.first, self.second]
        self.event('sdb', 'disk')
        self.assertEqual(self.worker.read(512, 512), b'x' * 512)
        self.inventory.scan.return_value = [self.first]
        self.event('sdb', 'disk')
        self.assertEqual(self.worker.read(1024, 512), b'x' * 512)

    def test_late_sibling_disk_removal(self):
        self.unplug_second()
        self.event('sdb', 'disk')
        self.assertEqual(self.authority.current.get(self.key), self.first)
        self.assertEqual(self.worker.read(1536, 512), b'x' * 512)

    def test_late_sibling_partition_removal(self):
        self.unplug_second()
        self.event('sdb/sdb1', 'partition')
        self.assertEqual(self.authority.current.get(self.key), self.first)
        self.assertEqual(self.worker.read(1536, 512), b'x' * 512)

    def test_cleanup_protects_live_reader_and_allows_closed_worker(self):
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.key, 'busy', 1, 'managed-read')
        self.assertEqual(self.worker.read(512, 512), b'x' * 512)
        self.worker.close()  # watchdog finished, handler never ran release()
        fresh = self.authority.acquire(self.key, 'afterclose', 1, 'managed-read')
        self.assertEqual(fresh.read(0, 512), b'x' * 512)
        self.authority.release(self.key, self.worker)
        self.assertIs(self.authority.leases[self.key], fresh)

    def test_failed_open_waits_for_confirmed_exit(self):
        self.authority.release(self.key,self.worker)
        with patch.object(self.authority, 'worker_factory', side_effect=SourceDenied('open failed')):
            with self.assertRaisesRegex(SourceDenied,'open failed'):
                self.authority.acquire(self.key, 'failed', 1, 'managed-read')
        with patch('xel_importer.c_authority.managed_workers_exited',return_value=False), patch(
                'xel_importer.c_source.read_only_open',side_effect=SourceDenied('busy')):
            with self.assertRaises(SourceDenied):
                self.authority.acquire(self.key, 'blocked', 1, 'managed-read')
        with patch('xel_importer.c_authority.managed_workers_exited',return_value=True):
            fresh = self.authority.acquire(self.key, 'recovered', 1, 'managed-read')
            self.assertEqual(fresh.read(0, 512), b'x' * 512)

    def test_same_path_replacement_requires_new_reader(self):
        self.unplug_second()
        other = replace(self.first, diskseq=25)
        self.inventory.scan.return_value = [other]
        self.event('sda', 'disk')
        self.assertNotIn(self.key, self.authority.current)
        with self.assertRaises(SourceDenied):
            self.worker.read(1536, 512)
        self.authority.release(self.key, self.worker)
        key = next(iter(self.authority.current))
        fresh = self.authority.acquire(key, 'next', 1, 'managed-read')
        self.assertEqual(fresh.record, other)
        self.assertEqual(fresh.read(0, 512), b'x' * 512)


class StandardIsolation(unittest.TestCase):
    def test_sibling_disappears_during_standard_inventory_refresh(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            first, second = folder / 'sda', folder / 'sdb'
            first.write_bytes(b'A' * 1024)
            second.write_bytes(b'B' * 1024)
            drives = usb_service.Inventory(folder, lambda: {'sda', 'sdb'})

            def inspect(node, allowed):
                if node in (first, second) and node.name in allowed:
                    return dict(connection=node.name, bytes=node.stat().st_size, read_only=True)

            def open_reader(node):
                if node == second:
                    raise FileNotFoundError('disconnected during scan')
                return os.open(node, os.O_RDONLY)

            with patch.object(usb_service, 'BLOCK', folder), patch.object(
                    usb_service, 'inspect', inspect), patch.object(
                    usb_service, 'protected', lambda node: os.open(node, os.O_RDONLY)):
                drives.refresh()
                self.assertEqual(len(drives.status()['sources']), 2)
                fd, node, source = drives.acquire('sda')
                try:
                    self.assertEqual(os.pread(fd, 512, 0), b'A' * 512)
                    with patch.object(usb_service, 'protected', open_reader):
                        drives.refresh()
                    self.assertEqual(drives.status()['sources'], [source])
                    self.assertEqual(drives.status()['busy'], 1)
                    self.assertEqual(os.pread(fd, 512, 512), b'A' * 512)
                    second.unlink()
                    drives.refresh()
                    self.assertEqual(drives.status()['sources'], [source])
                finally:
                    os.close(fd)
                    drives.busy.discard('sda')
