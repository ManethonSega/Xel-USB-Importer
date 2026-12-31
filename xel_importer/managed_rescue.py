"""GNU ddrescue over the protected reader. The child never gets the USB device."""
import hashlib
import os
from pathlib import Path
import shutil
import signal
import socket
import time
import struct
import subprocess
from .devices import MediaReadError, SourceDenied

ADAPTER = Path(__file__).with_name('native')/'rescue_stream.so'
BLOCK = 1024**2


def ranges(path, size, complete):
    end = 0
    if not path.exists():
        if complete:
            raise SourceDenied('GNU ddrescue did not produce a map.')
        return
    with path.open() as stream:
        lines = (s.split() for s in stream if s.strip() and not s.startswith('#'))
        next(lines, None)
        for pos, length, status in lines:
            pos, length = int(pos, 0), int(length, 0)
            if pos != end or length <= 0 or pos+length > size or status not in ('+', '-', '?', '*', '/'):
                raise SourceDenied('Unexpected GNU ddrescue map. Partial image retained.')
            if complete and status not in ('+', '-'):
                raise SourceDenied('GNU ddrescue has unfinished ranges.')
            end = pos+length
            yield pos, length, status
    if end != size:
        raise SourceDenied('Incomplete GNU ddrescue map.')


def acquire(state, source, sector, target, row, check, pacer, meter):
    binary = shutil.which('ddrescue')
    if not binary or not ADAPTER.is_file():
        raise SourceDenied('GNU ddrescue is missing. Update Xel or select the Xel reader.')
    path = Path(state)/('rescue-'+row['job']+'.map')
    size = row['total']
    if path.exists() and not row.get('resuming'):
        raise SourceDenied('An image checkpoint already exists.')
    if row.get('resuming') and os.fstat(target).st_size and not path.is_file():
        raise SourceDenied('Missing GNU ddrescue map. Restore the original job map before resuming. Image kept.')
    done = 0
    for pos, n, status in ranges(path, size, False):
        if status == '+':
            if pos+n > os.fstat(target).st_size:
                raise SourceDenied('Partial image is shorter than its saved map.')
            done += n
    row.update(done=done, reused=done, read_errors=0, missing_bytes=0, unreadable=[])
    source_hashes = {}
    if done:
        # Never let ddrescue write into a different partial. The length of
        # its sparse output alone says nothing about successfully saved data.
        checked=0
        meter(row,'Checking saved image bytes',0,done)
        for pos,n,flag in ranges(path,size,False):
            if flag!='+':continue
            while n:
                check()
                length=min(BLOCK,n)
                previous=os.pread(target,length,pos)
                try:original=source.read(pos,length)
                except MediaReadError as exc:
                    raise SourceDenied('Cannot reread a saved range on the original drive. Partial retained.') from exc
                if len(previous)!=length or original!=previous:
                    raise SourceDenied('Saved image data differs from this drive. No bytes replaced.')
                if pos % BLOCK == 0 and length == min(BLOCK,size-pos):
                    source_hashes[pos] = hashlib.sha256(original).digest()
                pos+=length
                checked+=length
                n-=length
                meter(row,'Checking saved image bytes',checked,done)
    total = size-done
    stage = 'Creating disk image with GNU ddrescue'
    meter(row, stage, 0, total)
    received = 0
    timing=row.setdefault("timings",{})
    with os.fdopen(os.memfd_create('xel-read-stream'), 'w+b') as dummy:
        dummy.truncate(size)
        left, right = socket.socketpair()
        with left, right:
            env = dict(PATH=os.defpath, LC_ALL='C', LD_PRELOAD=str(ADAPTER),
                       XEL_RESCUE_INPUT=str(dummy.fileno()), XEL_RESCUE_CHANNEL=str(right.fileno()))
            argv = [binary, '-q', '-b', str(sector), '-c', str(BLOCK//sector),
                    '-s', str(size), '-x', str(size), '-r', str(row.get('retries', 1)),
                    '--mapfile-interval=1,5', '/proc/self/fd/'+str(dummy.fileno()),
                    '/proc/self/fd/'+str(target), str(path)]
            with subprocess.Popen(argv, env=env, pass_fds=(dummy.fileno(),right.fileno(),target),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as proc:
                right.close()
                try:
                    while True:
                        frame = left.recv(16, socket.MSG_WAITALL)
                        if not frame:
                            break
                        pos, n = struct.unpack('=QQ', frame)
                        check()
                        if not 0 < n <= BLOCK or pos+n > size:
                            raise SourceDenied('Invalid GNU ddrescue read range.')
                        try:
                            start=time.monotonic()
                            data = source.read(pos, n)
                        except MediaReadError:
                            source.check()
                            row['read_errors'] += 1
                            left.sendall(b'\0')
                            continue
                        finally:
                            timing['read']=timing.get('read',0)+time.monotonic()-start
                        if len(data) != n:
                            raise SourceDenied('Drive returned an incomplete block.')
                        if pacer:
                            pacer.wait(n, check)
                        # Let ddrescue write this requested extent while we hash it.
                        start=time.monotonic()
                        left.sendall(b'\1')
                        left.sendall(data)
                        timing['send']=timing.get('send',0)+time.monotonic()-start
                        start=time.monotonic()
                        if pos % BLOCK == 0 and n == min(BLOCK, size-pos):
                            source_hashes[pos] = hashlib.sha256(data).digest()
                        timing['hash']=timing.get('hash',0)+time.monotonic()-start
                        received = min(total, received+n)
                        row['sent_to_engine']=received
                        row['done'] = done+received
                        meter(row, stage, received, total)
                except BaseException:
                    proc.send_signal(signal.SIGINT)
                    try:
                        left.sendall(b'\0')
                        proc.wait(5)
                    except (OSError,subprocess.TimeoutExpired):
                        proc.kill()
                    raise
                if proc.wait():
                    raise SourceDenied('GNU ddrescue stopped. Its map and partial output are retained.')
    if not received and total and not row['read_errors']:
        raise SourceDenied('GNU ddrescue did not contact the protected reader.')
    for pos, n, status in ranges(path, size, True):
        if status == '-':
            row['unreadable'].append([pos,n])
            row['missing_bytes'] += n
    row['done'] = size
    row['map_engine'] = 'GNU ddrescue'
    # Recheck reused and fragmented areas against source bytes. Never reread
    # a confirmed bad sector just to verify the placeholder bytes.
    cursor = 0
    def verify(pos, data):
        nonlocal cursor
        if pos in source_hashes:
            return hashlib.sha256(data).digest() == source_hashes.pop(pos)
        end = pos+len(data)
        bad = row['unreadable']
        expected = bytearray()
        while pos < end:
            check()
            while cursor < len(bad) and sum(bad[cursor]) <= pos:
                cursor += 1
            if cursor < len(bad) and bad[cursor][0] <= pos:
                n = min(end, sum(bad[cursor]))-pos
                expected.extend(bytes(n))
            else:
                n = (min(end,bad[cursor][0]) if cursor<len(bad) else end)-pos
                expected.extend(source.read(pos,n))
            pos += n
        return expected == data
    return verify
