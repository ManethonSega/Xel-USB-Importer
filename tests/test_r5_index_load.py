"""Saved-image indexing with a changing allowance in each managed mode."""
import concurrent.futures
import hashlib
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from test_r5_recovery import prepare, register, client, usb
from xel_importer import performance, verified_image


class IndexLoad(unittest.TestCase):
    def test_change_during_catalog_hash(self):
        for mode in ('C', 'D+', 'Combined'):
            with (self.subTest(mode=mode), tempfile.TemporaryDirectory() as work,
                  patch.dict(os.environ, XEL_MANAGED_USB='1'),
                  patch.object(usb, 'inventory', return_value=[])):
                if mode == 'Combined':
                    os.environ['XEL_COMBINED'] = '[4,4]'
                base = Path(work)
                app = prepare(base, 'C' if mode == 'C' else 'D+')
                size = verified_image.CHUNK
                data = b''.join(bytes([n])*size for n in range(6))
                (base/'output'/'sample.img').write_bytes(data)
                worker = threading.current_thread()
                reads, work_items = [], []
                real_read = os.pread
                default_limits = performance.limits
                default_settings = performance.settings

                class Pool(concurrent.futures.ThreadPoolExecutor):
                    def submit(self, fn, *args, **kwargs):
                        if self._thread_name_prefix == 'xel-index':
                            work_items.append(args[0][0])
                        return super().submit(fn, *args, **kwargs)

                def pread(fd, n, offset):
                    if threading.current_thread() is worker and n == size:
                        reads.append(offset)
                    return real_read(fd, n, offset)

                def limits():
                    if threading.current_thread() is not worker:
                        return default_limits()
                    return dict(cpu=1 if len(reads)==2 else 4,
                                affinity=1 if len(reads)==4 else 4,
                                memory_bytes=2**30, memory_used=2**30 if len(reads)==3 else 0)

                def settings(db):
                    return dict(default_settings(db), cpu=1 if len(reads)==5 else 4)

                with (client(app), patch('concurrent.futures.ThreadPoolExecutor', Pool),
                      patch.object(performance, 'limits', limits),
                      patch.object(performance, 'settings', settings),
                      patch.object(os, 'pread', pread)):
                    image = register(app)
                    info = app.state.archives.image(1, image)
                    self.assertEqual(info['hash'], hashlib.sha256(data).hexdigest())
                    with app.state.db.connect() as conn:
                        digests = conn.execute('SELECT digests FROM verified_chunks WHERE image_id=?', (image,)).fetchone()[0]
                    self.assertEqual(digests, b''.join(hashlib.sha256(data[n:n+size]).digest()
                                                       for n in range(0,len(data),size)))
                    self.assertEqual(work_items, [0,5])

    def test_slowdown_retests_parallel_and_respects_pressure(self):
        feedback = performance.Overlap()
        for duration in (1, 2):
            self.assertTrue(feedback.parallel)
            feedback.record(1000, duration)
        self.assertFalse(feedback.parallel)
        feedback.record(1000, 1)
        self.assertFalse(feedback.parallel)
        feedback.record(1000, 2)
        self.assertTrue(feedback.parallel)
        # An I/O stall common to both paths should allow parallel work again.
        feedback.record(1000, 3)
        self.assertFalse(feedback.parallel)
        feedback.record(1000, 4)
        self.assertTrue(feedback.parallel)

    def test_slow_verification_drains_then_reopens_without_reordering(self):
        from types import SimpleNamespace
        size = verified_image.CHUNK
        data = b''.join(bytes([n])*size for n in range(5))
        work = []
        clock = [0]
        elapsed = iter((1, 2, 1, 2, 1))

        class Pool(concurrent.futures.ThreadPoolExecutor):
            def submit(self, fn, *args, **kwargs):
                if self._thread_name_prefix == 'xel-chunk':
                    work.append(args[0][0])
                return super().submit(fn, *args, **kwargs)

        def read(stage, fn, *args):
            clock[0] += next(elapsed)
            return fn(*args)

        with (tempfile.TemporaryFile() as f, patch.object(usb, 'ThreadPoolExecutor', Pool),
              patch.object(usb, 'time', SimpleNamespace(monotonic=lambda: clock[0])),
              patch.object(usb, '_pipeline_width', return_value=3),
              patch.object(usb, 'meter') as meter):
            f.write(data)
            f.flush()
            digest, chunks = usb._readback(f.fileno(),len(data),lambda: None,
                                          dict(action='image'),None,read,None)
            self.assertEqual(work,[0,1,4])
            self.assertEqual(digest.digest(), hashlib.sha256(data).digest())
            self.assertEqual(chunks, b''.join(hashlib.sha256(data[n:n+size]).digest()
                                              for n in range(0,len(data),size)))
            self.assertEqual([call.args[2] for call in meter.call_args_list],
                             list(range(0,len(data)+1,size)))
