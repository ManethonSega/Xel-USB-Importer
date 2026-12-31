"""Small regressions for shared live rates, binary frame identity and loss."""
import io
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from xel_importer import c_client, db, performance
from xel_importer.devices import SourceDenied


class RateTests(unittest.TestCase):
    def test_change_during_large_block_releases_both_workers(self):
        with tempfile.TemporaryDirectory() as state:
            database=db.Database(Path(state))
            limiter=performance.CopyPacer(database)
            def change(rate):
                with database.connect() as conn:
                    conn.execute('UPDATE performance SET rate_mib=?',(rate,))
            change(.01)
            ready=[threading.Event(),threading.Event()]
            stop=threading.Event()
            def worker(flag):
                def check():
                    if stop.is_set():raise ValueError('cancelled')
                    flag.set()
                with database.worker_connections():
                    limiter.wait(2**20,check)
                    for _ in range(10):limiter.wait(2**20,check)
            with ThreadPoolExecutor(2) as pool,patch.object(sqlite3,'connect',wraps=sqlite3.connect) as count:
                futures=[pool.submit(worker,e) for e in ready]
                try:
                    self.assertTrue(all(e.wait(2) for e in ready))
                    change(None)
                    for f in futures:f.result(timeout=2)
                    self.assertLessEqual(count.call_count,3)
                finally:stop.set()


class BinaryTests(unittest.TestCase):
    def reader(self,data,**extra):
        r=c_client.QualificationReader.__new__(c_client.QualificationReader)
        r.job='image1'
        r.connection='c'*32
        r.record=c_client.ManagedObservation(2**45,512,'a')
        r.binary=True
        r.authorized=lambda _:True
        r._release_only=False
        r.lock=threading.Lock()
        r.sock=None
        h=dict(ok=True,connection=r.connection,job=r.job,offset=2**42,length=512)
        h.update(extra)
        class Stream(io.BytesIO):
            def write(self,request):return len(request)
        r.stream=Stream(json.dumps(h).encode()+b'\n'+data)
        return r

    def test_exact_bytes_at_four_tib_and_real_read_error(self):
        data=bytes(range(256))*2
        self.assertEqual(self.reader(data).read(2**42,512),data)
        with self.assertRaises(c_client.MediaReadError):
            self.reader(b'',media_error=True).read(2**42,512)

    def test_truncation_and_wrong_source_are_never_bad_sectors(self):
        for changed in ({},{'job':'other'},{'connection':'d'*32},{'offset':0},{'length':511},
                        {'media_error':True,'job':'other'}):
            r=self.reader(b'x'*(512 if changed else 511),**changed)
            with self.assertRaisesRegex(SourceDenied,'interrupted'):
                r.read(2**42,512)
            self.assertIsNone(r.stream)
