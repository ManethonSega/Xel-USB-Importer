"""One local, matched pipeline sample per method, never a hardware benchmark.

Run from each source tree with the same fixture directory and native tools:
  PYTHONPATH=. python3 tests/r3_pipeline.py /tmp/xel-generated --baseline
  PYTHONPATH=. python3 tests/r3_pipeline.py /tmp/xel-generated
Requires Linux, mke2fs (fixture creation only), xel-fs-reader, ddrescue and
rescue_stream.so (set PACKAGE to an extracted code tree if built separately).
Only the regular-file fixture stands in for device discovery and protection.
Timings exclude scheduling, registration and the harness's independent hashes.
"""
import argparse
import fcntl
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import random
import socket
import stat
import subprocess
import tempfile
import threading
from time import monotonic as clock
from types import SimpleNamespace
from unittest.mock import patch

from deployment.truenas import usb_service
from xel_importer import c_authority, c_client, db, managed_rescue, managed_usb, native_reader, performance

MIB = 2**20
SIZE = 96 * MIB
CONNECTION = 'a' * 32
OBSERVATION = 'e' * 64
JOB = 'b' * 32


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fixture(root):
    inputs = root / 'input'
    image = root / 'image.ext4'
    sizes = {'big.dat': 64 * MIB, **{f'small{i:03}.dat': 16384 for i in range(128)}}
    if not root.exists():
        root.mkdir(mode=0o700)
        inputs.mkdir()
        rng = random.Random(23)
        for name, length in sizes.items():
            with (inputs / name).open('xb') as stream:
                for pos in range(0, length, MIB):
                    stream.write(rng.randbytes(min(length - pos, MIB)))
        with image.open('xb') as stream:
            stream.truncate(SIZE)
        subprocess.run(['mke2fs', '-q', '-t', 'ext4', '-d', inputs, image], check=True)
    for path, size in [(image, SIZE), *((inputs / name, n) for name, n in sizes.items())]:
        assert stat.S_ISREG(path.lstat().st_mode) and path.stat().st_size == size, path
    return image, {name: sha(inputs / name) for name in sizes}


class Media:
    managed = True
    config = SimpleNamespace(peer_uid=os.getuid())

    def __init__(self, path, method):
        self.path = path
        self.flag = path.parent / 'disabled'
        self.busy = set()
        self.receipts = {}
        self.lock = threading.Lock()
        self.state = 'disposable-qualification' if method == 'C' else 'docker-hotplug'
        self.row = dict(connection=CONNECTION, observation=OBSERVATION, read_only=True, bytes=SIZE)

    def status(self):
        return dict(ok=True, state=self.state, qualified=False, sources=[self.row])

    def acquire(self, key, *claim):
        assert key == CONNECTION and not self.busy
        self.busy.add(key)
        self.fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        return self if claim else (self.fd, self.path, self.row)

    def read(self, offset, length):
        return os.pread(self.fd, length, offset)

    def release(self, key, worker):
        assert worker is self
        os.close(self.fd)
        self.busy.remove(key)


class Replies(socket.socket):
    """Count complete server writes, including control messages and headers."""
    sent = 0
    text_blocks = 0

    def sendall(self, data, *args):
        super().sendall(data, *args)
        self.sent += len(data)
        if b'"data":' in data[:128]:
            self.text_blocks += 1


def serve(peer, client, image, method, stats):
    client.close()
    media = Media(image, method)
    server = SimpleNamespace(authority=media, pool=media, receipts=media.receipts, web_uid=os.getuid())
    handler = c_authority.Handler
    if method == 'D+':
        # The disposable regular file has neither sysfs identity nor BLKROGET.
        def same_file(fd, node):
            if not os.path.samestat(os.fstat(fd), node.stat()):
                raise OSError('fixture replaced')
        usb_service.check = same_file
        usb_service.read_only = lambda fd: fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
        handler = usb_service.Handler
    with Replies(fileno=peer.detach()) as channel:
        handler(channel, None, server)
        assert not media.busy
        stats[:] = channel.sent, channel.text_blocks


def run_job(reader, job, dest, pacer, image_hash, files):
    def check():
        return True

    row = dict(job=JOB, action='image', done=0, total=SIZE, files=0, errors=[])
    metrics = {}
    with managed_usb.directory_fd(str(dest)) as folder:
        start = begin = clock()
        if job in ('reader', 'ddrescue'):
            def rescue(fd):
                return managed_rescue.acquire(dest, reader, 512, fd, row, check, pacer, managed_usb.meter)
            proof = managed_usb.verified_file(
                folder, 'disk.img', SIZE, managed_usb.capture_read(reader, row, check, 512),
                row, check, pacer, rescue=rescue if job == 'ddrescue' else None)
            end = clock()
            assert row['done'] == SIZE and not row['read_errors'] and not row['missing_bytes']
            assert proof[0] == image_hash == sha(dest / 'disk.img')
            if job == 'ddrescue':
                assert row['map_engine'] == 'GNU ddrescue'
                assert all(state == '+' for _, _, state in managed_rescue.ranges(
                    dest / f'rescue-{JOB}.map', SIZE, True))
            metrics.update(write_MBps=round(SIZE / (row['phase_start'] - start) / 1e6, 2),
                           verify_publish_s=round(end - row['phase_start'], 4))
        elif job == 'transport':
            digest = hashlib.sha256()
            for offset in range(0, SIZE, MIB):
                digest.update(reader.read(offset, MIB))
            end = clock()
            assert digest.hexdigest() == image_hash
            row['done'] = SIZE
        else:
            expected = {name: h for name, h in files.items() if (name == 'big.dat') == (job == 'large')}
            reports = []
            with native_reader.ImageReader.authority(reader, check) as parsed:
                volume, = parsed.inventory()
                assert volume.status == 'readable'
                row.update(action='copy', layout={'direct': True},
                           selection=[[volume.id, name] for name in expected])
                begin = clock()
                managed_usb.transfer(parsed, False, folder, row, check, pacer, reports.append)
                end = clock()
            assert not row['skipped'] and not row['errors']
            assert row['files'] == len(reports) == len(expected)
            assert row['done'] == row['verified_bytes'] == (64 if job == 'large' else 2) * MIB
            assert {r['path'][0]: r['sha256'] for r in reports} == expected
            assert {p.name: sha(p) for p in dest.iterdir()} == expected
            metrics.update(inventory_s=round(begin - start, 4), files=row['files'])
    metrics.update(MBps=round(row['done'] / (end - begin) / 1e6, 2),
                   total_s=round(end - start, 4), output_bytes=row['done'])
    return metrics


def sample(method, job, image, image_hash, files, pacer):
    ctx = multiprocessing.get_context('fork')
    stats = ctx.Array('q', 2)
    left, right = socket.socketpair()
    with tempfile.TemporaryDirectory() as temp, left, right:
        dest = Path(temp) / 'output'
        dest.mkdir()
        worker = ctx.Process(target=serve, args=(right, left, image, method, stats))
        worker.start()
        right.close()
        try:
            # socketpair works even in test runners without bind/listen permission.
            with patch.object(socket, 'socket', return_value=left), patch.object(
                    type(left), 'connect', lambda self, path: None):
                reader = c_client.QualificationReader(
                    c_client.ManagedObservation(SIZE, 512, OBSERVATION), JOB, 1, 'managed-read',
                    lambda record: True, path=Path(temp) / 'fixture.sock',
                    expected_uid=os.getuid(), expected_connection=CONNECTION)
            reads = []
            read = reader.read

            def counted(offset, n):
                reads.append(n)
                return read(offset, n)

            reader.read = counted
            try:
                result = run_job(reader, job, dest, pacer, image_hash, files)
            finally:
                released = reader.close()
            assert released
            worker.join(5)
            assert worker.exitcode == 0
        finally:
            if worker.is_alive():
                worker.terminate()
            worker.join()
    assert stats[0] >= sum(reads) > 0
    result.update(method=method, job=job, reads=len(reads), payload_bytes=sum(reads),
                  reply_bytes=stats[0], text_blocks=stats[1])
    print(json.dumps(result), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture', type=Path)
    parser.add_argument('--baseline', action='store_true', help='expect the old Base64 payloads')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run with assertions enabled')
    if 'PACKAGE' in os.environ:
        managed_rescue.ADAPTER = Path(os.environ['PACKAGE']) / 'xel_importer/native/rescue_stream.so'
    image, files = fixture(args.fixture)
    image_hash = sha(image)
    print(json.dumps(dict(image_sha256=image_hash, cpus=len(os.sched_getaffinity(0)),
                          load=os.getloadavg(), output=tempfile.gettempdir())), flush=True)
    with tempfile.TemporaryDirectory() as state:
        database = db.Database(Path(state))
        assert performance.settings(database)['rate_mib'] is None
        for method in ('C', 'D+'):
            for job in ('transport', 'reader', 'ddrescue', 'large', 'small'):
                result = sample(method, job, image, image_hash, files, performance.CopyPacer(database))
                if args.baseline:
                    assert result['text_blocks'] == result['reads']
                else:
                    assert result['text_blocks'] == 0
                    assert result['reply_bytes'] < result['payload_bytes'] * 1.05
    assert sha(image) == image_hash


if __name__ == '__main__':
    main()
