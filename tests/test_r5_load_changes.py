"""Observe the actual image pipeline with changing resources on a disposable file."""
import hashlib
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from xel_importer import managed_usb as usb, performance


class ChangingLimits(unittest.TestCase):
    def test_hash_lane_retires_recovers_and_stops_on_read_error(self):
        block = usb.CHUNK
        data = b''.join(bytes([n]) * block for n in range(13))
        row = dict(action='image', job='f'*32, total=len(data), done=0)
        current = dict(cpu=4, affinity=4, memory_bytes=1024**3, memory_used=1024**2)
        hashes = []
        order = []

        class Clock:
            now = 0

            @classmethod
            def monotonic(cls):
                return cls.now

            time = monotonic

        class ObservedPool(ThreadPoolExecutor):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.label = kwargs.get('thread_name_prefix')

            def submit(self, fn, *args, **kwargs):
                if self.label == 'xel-hash':
                    hashes.append(args[-1][0])
                return super().submit(fn, *args, **kwargs)

        def read(pos, size):
            n = pos // block
            order.append(n)
            Clock.now += 2
            if n == 1:
                current['cpu'] = 1
            if n == 3:
                current['cpu'] = 4
            if n == 5:
                current['memory_used'] = current['memory_bytes']
            if n == 7:
                current['memory_used'] = 1024**2
            if n == 10:
                row['read_errors'] = 1
            return data[pos:pos+size]

        with tempfile.TemporaryDirectory() as output, patch.object(
            usb, 'ThreadPoolExecutor', ObservedPool
        ), patch.object(usb, 'time', Clock), patch.object(performance, 'limits', return_value=current):
            folder = os.open(output, os.O_DIRECTORY)
            try:
                usb.verified_file(folder, 'disk.img', len(data), read, row, lambda: None)
            finally:
                os.close(folder)
            self.assertEqual(order, list(range(13)))
            self.assertEqual(hashes, [0, 1, 4, 5, 8, 9])
            self.assertEqual(Path(output, 'disk.img').read_bytes(), data)
            self.assertEqual(row['digest'], hashlib.sha256(data).hexdigest())
