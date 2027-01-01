"""Balanced comparisons of verified transfers with generated 48 MiB inputs.

R5_BASELINE points to the preceding release's managed_usb.py. The control
loads that same file again. Every ordering appears equally often.
"""
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import itertools
import json
import os
from pathlib import Path
import random
from statistics import median
import tempfile
import time

from xel_importer import managed_usb


def previous(tag):
    spec = spec_from_file_location('xel_importer.' + tag, os.environ['R5_BASELINE'])
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def trial(work, engine, src, digest, action, size):
    row = dict(action=action, job='a'*32, total=size, done=0)
    with tempfile.TemporaryDirectory(dir=work) as dest:
        fd = os.open(dest, os.O_DIRECTORY)
        try:
            def read(pos, count):
                return os.pread(src.fileno(), count, pos)
            cpu = time.process_time()
            start = time.monotonic()
            engine.verified_file(fd, 'disk.img', size, read, row, lambda: None)
            elapsed = time.monotonic()-start
            cpu = time.process_time()-cpu
        finally:
            os.close(fd)
        assert row['digest'] == digest
        assert Path(dest, 'disk.img').stat().st_size == size
        return elapsed, cpu, row['timings']


def main():
    engines = dict(before=previous('before'), after=managed_usb, control=previous('control'))
    orders = list(itertools.permutations(engines))*4
    random.Random(23).shuffle(orders)
    actions = ('image','copy','recover')
    with tempfile.TemporaryDirectory() as work:
        source = Path(work)/'source'
        digest = hashlib.sha256()
        with source.open('wb') as f:
            for i in range(48):
                block = bytes([i])*managed_usb.CHUNK
                f.write(block)
                digest.update(block)
        size = source.stat().st_size
        times = {(a,k):[] for a in actions for k in engines}
        with source.open('rb') as src:
            for i, order in enumerate(orders):
                for action in actions:
                    for label in order:
                        record = trial(work, engines[label], src, digest.hexdigest(), action, size)
                        print('TRIAL', json.dumps([i,action,label,*record]), flush=True)
                        times[action,label].append(record[0])
        for action in actions:
            for label in engines:
                values = times[action,label]
                assert len(values)==24
                print('MEDIAN', action, label, round(median(size/2**20/t for t in values),2), 'MiB/s')
            old,new,control = (times[action,k] for k in engines)
            ratios = [(a+c)/(2*b) for a,b,c in zip(old,new,control)]
            print('PAIR', action, round(median(ratios),4), 'median throughput ratio to paired baseline')


if __name__ == '__main__':
    main()
