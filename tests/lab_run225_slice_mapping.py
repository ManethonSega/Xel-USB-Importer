"""T05 exploratory kernel ABI test on a fresh generated file only.

Run only in an ephemeral GitHub-hosted Linux runner, as root inside a
private mount namespace. No caller-supplied path, physical disk or existing
mapping is accepted. No filesystem mount and no product integration yet.
The inner read-only loop is configured with the exact held source FD.
"""
import ctypes
import errno
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

from xel_importer.c_source import BlockIdentity, verify_fd

LOOP_GET_STATUS64 = 0x4C05
LOOP_CONFIGURE = 0x4C0A
LOOP_CTL_GET_FREE = 0x4C82
LO_FLAGS_READ_ONLY = 1
LO_FLAGS_AUTOCLEAR = 4
# Linux include/uapi/linux/loop.h, native AMD64 ABI.


class LoopInfo64(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ('device', 'inode', 'rdevice', 'offset', 'sizelimit')] + [
        (name, ctypes.c_uint32) for name in ('number', 'encrypt_type', 'encrypt_key_size', 'flags')] + [
        ('file_name', ctypes.c_uint8 * 64), ('crypt_name', ctypes.c_uint8 * 64),
        ('encrypt_key', ctypes.c_uint8 * 32), ('init', ctypes.c_uint64 * 2)]


class LoopConfig(ctypes.Structure):
    _fields_ = [('fd', ctypes.c_uint32), ('block_size', ctypes.c_uint32),
                ('info', LoopInfo64), ('reserved', ctypes.c_uint64 * 8)]


def require(condition, detail):
    if not condition: raise RuntimeError(detail)


def status(fd):
    buf = bytearray(ctypes.sizeof(LoopInfo64))
    fcntl.ioctl(fd, LOOP_GET_STATUS64, buf, True)
    return LoopInfo64.from_buffer_copy(buf)


def read_record(node, name):
    sys = Path('/sys/class/block') / node.name
    dev = tuple(map(int, (sys / 'dev').read_text().split(':')))
    st = node.lstat()
    require(stat.S_ISBLK(st.st_mode) and (os.major(st.st_rdev), os.minor(st.st_rdev)) == dev,
            'Unexpected loop block node identity')
    require((sys / 'ro').read_text().strip() == '1', 'Loop read-only flag missing')
    return BlockIdentity(node.name, str(sys.resolve()), dev, int((sys / 'diskseq').read_text()),
                         int((sys / 'size').read_text()) * 512,
                         int((sys / 'queue/logical_block_size').read_text()), 'lab-only',
                         name, 'lab-only', (), True, True, 'LAB_ONLY')


def denied_exclusive(node):
    try:
        fd = os.open(node, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    except OSError as exc:
        require(exc.errno == errno.EBUSY, 'Unexpected independent exclusive-open result')
    else:
        os.close(fd)
        raise RuntimeError('Second exclusive holder unexpectedly acquired')


def scope_mapping(source_fd, source, source_node, payload, offset, sector):
    st = os.fstat(source_fd)
    verify_fd(source_fd, source)
    require(source.sector == sector and offset % sector == 0 and len(payload) % sector == 0,
            'Invalid disposable mapping scope')
    require(offset > 0 and offset + len(payload) < source.size, 'Invalid bounded source window')
    require(ctypes.sizeof(LoopInfo64) == 232 and ctypes.sizeof(LoopConfig) == 304,
            'Unexpected loop UAPI layout')
    control = os.open('/dev/loop-control', os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        require(stat.S_ISCHR(os.fstat(control).st_mode), 'Unexpected loop-control identity')
        number = fcntl.ioctl(control, LOOP_CTL_GET_FREE, 0)
    finally: os.close(control)
    require(0 <= number < 65536, 'Invalid loop allocation result')
    inner = Path(f'/dev/loop{number}')
    require(inner != source_node, 'Wrong loop allocation')
    mapping_fd = os.open(inner, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    configured = False; mapping = None
    try:
        require(stat.S_ISBLK(os.fstat(mapping_fd).st_mode), 'Unexpected mapping descriptor type')
        try: status(mapping_fd)
        except OSError as exc: require(exc.errno == errno.ENXIO, 'Loop allocation was not unused')
        else: raise RuntimeError('Loop allocation is already in use')
        cfg = LoopConfig(); cfg.fd = source_fd; cfg.block_size = sector
        cfg.info.offset = offset; cfg.info.sizelimit = len(payload)
        cfg.info.flags = LO_FLAGS_READ_ONLY | LO_FLAGS_AUTOCLEAR
        fcntl.ioctl(mapping_fd, LOOP_CONFIGURE, bytes(cfg))
        configured = True
        observed = status(mapping_fd)
        require((observed.device, observed.inode, observed.rdevice) == (st.st_dev, st.st_ino, st.st_rdev),
                'Mapping backing descriptor identity mismatch')
        require((observed.offset, observed.sizelimit, observed.number) == (offset, len(payload), number),
                'Mapping offset or size mismatch')
        require(observed.flags == LO_FLAGS_READ_ONLY | LO_FLAGS_AUTOCLEAR, 'Unexpected effective loop flags')
        mapping = read_record(inner, 'Disposable partition mapping')
        require(mapping.size == len(payload) and mapping.sector == sector, 'Unexpected effective mapped geometry')
        read_fd = os.open(inner, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        try:
            verify_fd(read_fd, mapping)
            require(os.pread(read_fd, sector, 0) == payload[:sector], 'First partition edge differs')
            require(os.pread(read_fd, sector, len(payload)-sector) == payload[-sector:], 'Last partition edge differs')
            require(os.pread(read_fd, sector, len(payload)) == b'', 'Read outside scope returned bytes')
            require(os.pread(read_fd, sector*2, len(payload)-sector) == payload[-sector:],
                    'Cross-boundary read exposed a source suffix')
            try: os.pwrite(mapping_fd, bytes(sector), 0)
            except OSError as exc: require(exc.errno in (errno.EROFS, errno.EPERM, errno.EBADF, errno.EIO), 'Unexpected write refusal')
            else: raise RuntimeError('Disposable read-only mapping accepted a write')
            verify_fd(read_fd, mapping)
            verify_fd(source_fd, source)
            denied_exclusive(source_node)
        finally: os.close(read_fd)
        print(f'PASS: exact scoped read-only mapping, sector={sector}, source FD retained and independent exclusive acquisition denied', flush=True)
    finally:
        os.close(mapping_fd)
        if configured:
            # AUTOCLEAR must release the exactly identified mapping after the
            # last opener. Do not detach a possibly reused loop node.
            sys = Path('/sys/class/block') / inner.name / 'loop' / 'backing_file'
            deadline = time.monotonic() + 5
            while sys.exists() and time.monotonic() < deadline: time.sleep(.05)
            require(not sys.exists(), 'Scoped mapping cleanup unconfirmed; do not promote')
            verify_fd(source_fd, source)
            denied_exclusive(source_node)
            print('PASS: inner mapping autocleared while original exclusive FD remained held', flush=True)


def trial(base, sector):
    path = base / f'source-{sector}.bin'
    # Distinct guards and payload permit edge and range checks without a filesystem.
    prefix = b'P' * (sector*4); suffix = b'S' * (sector*4)
    payload = (b'Xel generated scope bytes\n' * (sector*64))[:sector*64]
    content = prefix + payload + suffix
    path.write_bytes(content); path.chmod(0o400)
    original = hashlib.sha256(content).hexdigest()
    result = subprocess.run(['losetup', '--find', '--show', '--read-only', '--sector-size', str(sector), str(path)],
                            capture_output=True, text=True, timeout=15, check=True)
    name = result.stdout.strip()
    require(re.fullmatch(r'/dev/loop[0-9]+', name) is not None, 'Unexpected source loop allocation')
    source_node = Path(name); sys = Path('/sys/class/block') / source_node.name
    def owned(): return (sys / 'loop' / 'backing_file').read_text().strip() == str(path)
    require(owned(), 'Unexpected backing source; refusing access or detach')
    source_fd = None
    try:
        source = read_record(source_node, 'Disposable parent source')
        require(source.size == len(content) and source.sector == sector, 'Source mapping geometry differs')
        source_fd = os.open(source_node, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        verify_fd(source_fd, source)
        require(os.pread(source_fd, len(content), 0) == content, 'Source bytes differ')
        scope_mapping(source_fd, source, source_node, payload, len(prefix), sector)
        os.close(source_fd); source_fd = None
        # Independent exact source release proof, not merely a closed child FD.
        source_fd = os.open(source_node, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        verify_fd(source_fd, source)
        require(hashlib.sha256(os.pread(source_fd, len(content), 0)).hexdigest() == original,
                'Original disposable source changed')
    finally:
        if source_fd is not None: os.close(source_fd)
        require(owned(), 'Source loop backing changed; refusing detach')
        subprocess.run(['losetup', '--detach', name], timeout=15, check=True)
    require(hashlib.sha256(path.read_bytes()).hexdigest() == original, 'Backing file changed')
    print(f'PASS: source exclusivity reacquired and original generated bytes unchanged, sector={sector}', flush=True)


def main():
    require(os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('CI') == 'true' and os.geteuid() == 0,
            'Run only in a dedicated ephemeral hosted lab, not on a user host')
    require(os.readlink('/proc/self/ns/mnt') != os.readlink('/proc/1/ns/mnt'), 'Private mount namespace required')
    with tempfile.TemporaryDirectory(prefix='xel-run225-map-') as tmp:
        for sector in (512, 4096): trial(Path(tmp), sector)


if __name__ == '__main__': main()
