"""T05 exploratory kernel ABI test on a fresh generated file only.

Run only in an ephemeral GitHub-hosted Linux runner, as root inside a
private mount namespace. No caller-supplied path, physical disk or existing
mapping is accepted. A generated ext4 mount is isolated to the CI namespace;
there is no product integration.
The inner read-only loop is configured with the exact held source FD.
"""
import ctypes
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import select
import signal
import stat
import sys
import subprocess
import tempfile
import time
import traceback

from xel_importer.c_source import BlockIdentity, verify_fd
from xel_importer.filesystems import POLICIES
from xel_importer.volume_probe import classify_probe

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


def mount_record(mountpoint):
    rows = [line.split() for line in Path('/proc/self/mountinfo').read_text().splitlines()]
    paths = [row for row in rows if row[4] == str(mountpoint)]
    require(len(paths) <= 1, 'Multiple mounts at generated mountpoint')
    return paths[0] if paths else None


# Fixed independently generated fixture paths and bytes. A selected directory
# is never expanded by rsync: every permitted child must be explicitly listed.
RSYNC_FILES = {
    'sample.txt': b'Xel known mounted fixture bytes\n',
    'selected/keep.txt': b'kept bytes\n',
    'selected/other.txt': b'not selected\n',
    'outside/other.txt': b'outside selected directory\n',
    'selected/line\nbreak.txt': b'NUL-list delimiters only\n',
}
RSYNC_DIRS = ('selected', 'selected/empty', 'outside')
# Known whole-second values survive fixture formatting; this is not a
# nanosecond or SMB precision claim. Set directory times after children.
RSYNC_MTIMES = {p: (1700000000+i*2)*1000000000
                for i,p in enumerate((*RSYNC_FILES, *RSYNC_DIRS))}


def rsync_staging_lab(mountpoint):
    # Test-only fixed command. No runtime invocation, privilege grant or
    # archive destination. The unprivileged process can only populate the
    # new stage; mount/source bytes stay independently read-only.
    for name in ('whole', 'selected'):
        stage = mountpoint.parent / f'{mountpoint.name}-stage-{name}'
        stage.mkdir(mode=0o700)
        os.chown(stage, 65534, 65534)
        files = RSYNC_FILES if name == 'whole' else {
            k: RSYNC_FILES[k] for k in ('selected/keep.txt', 'selected/line\nbreak.txt')
        }
        dirs = RSYNC_DIRS if name == 'whole' else ('selected', 'selected/empty')
        listed = [*dirs, *files]
        for path in listed:
            require((mountpoint / path).stat().st_mtime_ns == RSYNC_MTIMES[path], 'Independent pre-format timestamp mismatch')
        command = [shutil.which('rsync'), '--dirs', '--relative', '--times',
                   '--no-links', '--no-specials', '--no-devices', '--no-perms',
                   '--no-owner', '--no-group', '--from0', '--files-from=-', '--',
                   str(mountpoint) + '/', str(stage) + '/']
        result = subprocess.run(command, input=b''.join(os.fsencode(p)+b'\0' for p in listed),
                                user=65534, group=65534, extra_groups=[], env={'LC_ALL': 'C'},
                                capture_output=True, timeout=20)
        require(result.returncode == 0, 'rsync staged transfer failed: ' + repr(result.stderr))
        actual_dirs = set(); actual_files = {}
        for entry in stage.rglob('*'):
            rel = entry.relative_to(stage).as_posix()
            st = entry.lstat()
            require(rel in listed and st.st_mtime_ns == RSYNC_MTIMES[rel], 'Staged timestamp or unexpected path mismatch')
            if stat.S_ISDIR(st.st_mode): actual_dirs.add(rel)
            elif stat.S_ISREG(st.st_mode):
                actual_files[rel] = hashlib.sha256(entry.read_bytes()).hexdigest()
            else: raise RuntimeError('Unexpected staged type')
        require(actual_dirs == set(dirs), f'{name} stage directory manifest mismatch')
        require(actual_files == {p: hashlib.sha256(b).hexdigest() for p,b in files.items()},
                f'{name} stage independent byte manifest mismatch')
        print(f'PASS: rsync {name} explicit NUL manifest, {len(files)} independent file hashes, {len(dirs)} directories, no sibling/link/special leakage, whole-second file and directory mtimes exact', flush=True)


def probe_private_filesystem(read_fd, mapping, node, mountpoint, expected, *, filesystem, crash_gate=None):
    # The independent test utility sees a read-only inherited FD for the
    # exact bounded mapping, never a path for the original source device.
    result = subprocess.run([shutil.which('blkid'), '--probe', '--offset', '0', '--size', str(mapping.size),
                             '--output', 'export', '--match-tag', 'TYPE', '--match-tag', 'VERSION', f'/proc/self/fd/{read_fd}'],
                            pass_fds=(read_fd,), capture_output=True, text=True, timeout=10, check=True,
                            env={'LC_ALL': 'C'})
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines())
    decision = classify_probe(result.returncode, fields.get('TYPE'), fields.get('VERSION'))
    require(decision.status == 'identified' and decision.filesystem == filesystem, 'Independent type mismatch')
    profile = POLICIES[filesystem]
    verify_fd(read_fd, mapping)
    require(mount_record(mountpoint) is None, 'Generated mountpoint already occupied')
    subprocess.run(['mount', '-t', profile.driver, '-o', ','.join(profile.options), '--', str(node), str(mountpoint)],
                   timeout=15, check=True)
    mounted = mount_record(mountpoint)
    try:
        require(mounted is not None, 'Private mount identity unavailable')
        sep = mounted.index('-')
        require(mounted[2] == f'{mapping.dev[0]}:{mapping.dev[1]}' and mounted[3] == '/',
                'Private mount backing identity mismatch')
        require({'ro', 'nodev', 'nosuid', 'noexec'} <= set(mounted[5].split(',')), 'Private mount flags mismatch')
        require(mounted[sep+1] == profile.driver and 'ro' in mounted[sep+3].split(','), 'Private superblock driver/read-only mismatch')
        require(not any(row.split()[4] == str(mountpoint) for row in Path('/proc/1/mountinfo').read_text().splitlines()),
                'Private mount visible in initial namespace')
        # Drop all supplementary groups, read the fixed known fixture only.
        child = subprocess.run([sys.executable, '-c', 'import sys; from pathlib import Path; sys.stdout.buffer.write(Path(sys.argv[1]).read_bytes())',
                                str(mountpoint / 'sample.txt')], user=65534, group=65534, extra_groups=[],
                               capture_output=True, timeout=10, check=True)
        require(child.stdout == expected, 'Unprivileged mounted file bytes differ')
        try:
            with (mountpoint / 'sample.txt').open('r+b') as out: out.write(b'X')
        except OSError as exc: require(exc.errno == errno.EROFS, 'Unexpected private mount write denial')
        else: raise RuntimeError('Disposable read-only mount accepted a write')
        verify_fd(read_fd, mapping)
        require(mount_record(mountpoint) == mounted, 'Private mount identity changed')
        print(f'PASS: independent scoped blkid and real private {filesystem} read-only mount; unprivileged bytes, write refusal, initial namespace hidden', flush=True)
        if filesystem == 'ext4' and crash_gate is None:
            rsync_staging_lab(mountpoint)
            verify_fd(read_fd, mapping)
            require(mount_record(mountpoint) == mounted, 'Source mount changed during staging')
        if crash_gate is not None:
            crash_gate(mapping, mountpoint)
            raise RuntimeError('Crash gate returned unexpectedly')
    finally:
        # Clean up only the exact identified mount, never a replacement.
        require(mounted is not None and mount_record(mountpoint) == mounted, 'Private mount identity uncertain; refusing unmount')
        subprocess.run(['umount', '--', str(mountpoint)], check=True, timeout=15)
        require(mount_record(mountpoint) is None, 'Private mount release unconfirmed')
        print('PASS: identified private mount released before mapping closure', flush=True)


def scope_mapping(source_fd, source, source_node, payload, offset, sector, *, mountpoint=None, expected=None, filesystem="ext4", crash_gate=None):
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
            if mountpoint is not None:
                probe_private_filesystem(read_fd, mapping, inner, mountpoint, expected, filesystem=filesystem, crash_gate=crash_gate)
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


def crash_mapping(source_fd, source, source_node, payload, offset, sector, mountpoint, expected):
    """Independent observer retains original lease and kills nested mount namespace.

    No parent process opens the inner block device or mount. The child has
    exactly the same inherited source FD, not a second independently opened
    device. Confirm kernel release rather than running child cleanup code.
    """
    read_pipe, write_pipe = os.pipe2(os.O_CLOEXEC)
    parent_namespace = os.readlink('/proc/self/ns/mnt')
    pid = os.fork()
    if pid == 0:
        os.close(read_pipe)
        try:
            os.unshare(os.CLONE_NEWNS)
            require(os.readlink('/proc/self/ns/mnt') != parent_namespace, 'Nested private namespace unavailable')
            subprocess.run(['mount', '--make-rprivate', '/'], timeout=10, check=True)
            def gate(mapping, point):
                os.write(write_pipe, json.dumps({'name': mapping.name, 'dev': mapping.dev,
                    'diskseq': mapping.diskseq, 'point': str(point)}).encode('ascii') + b'\n')
                os.close(write_pipe)
                while True: signal.pause()
            scope_mapping(source_fd, source, source_node, payload, offset, sector,
                          mountpoint=mountpoint, expected=expected, crash_gate=gate)
        except BaseException:
            traceback.print_exc()
        finally:
            os._exit(2)
    os.close(write_pipe)
    observed = None
    try:
        require(bool(select.select([read_pipe], [], [], 45)[0]), 'Crash mount gate timed out')
        data = os.read(read_pipe, 4096)
        require(data.endswith(b'\n'), 'Crash child failed before verified gate')
        observed = json.loads(data)
        require(re.fullmatch(r'loop[0-9]+', observed['name']) is not None and observed['name'] != source_node.name,
                'Unexpected child mapping identity')
        require(observed['point'] == str(mountpoint), 'Crash child used another mountpoint')
        require(mount_record(mountpoint) is None, 'Child mount leaked to parent observer')
        child_rows = [line.split() for line in Path(f'/proc/{pid}/mountinfo').read_text().splitlines()]
        entries = [row for row in child_rows if row[4] == str(mountpoint)]
        require(len(entries) == 1 and entries[0][2] == ':'.join(map(str, observed['dev'])),
                'Observer could not verify child mount identity')
        mapped = read_record(Path('/dev') / observed['name'], 'Observed disposable nested mapping')
        require(mapped.dev == tuple(observed['dev']) and mapped.diskseq == observed['diskseq'],
                'Observer mapping generation mismatch')
        verify_fd(source_fd, source)
        denied_exclusive(source_node)
    finally:
        os.close(read_pipe)
        try: os.kill(pid, signal.SIGKILL)
        except ProcessLookupError: pass
        deadline = time.monotonic() + 10
        while True:
            waited, exit_status = os.waitpid(pid, os.WNOHANG)
            if waited == pid: break
            require(time.monotonic() < deadline, 'Crash child unreaped; release unconfirmed')
            time.sleep(.05)
    require(os.WIFSIGNALED(exit_status) and os.WTERMSIG(exit_status) == signal.SIGKILL, 'Mount child did not die by injected crash')
    require(observed is not None, 'Missing verified mapping proof')
    sys = Path('/sys/class/block') / observed['name'] / 'loop' / 'backing_file'
    deadline = time.monotonic() + 5
    while sys.exists() and time.monotonic() < deadline: time.sleep(.05)
    require(not sys.exists() and mount_record(mountpoint) is None, 'Crash cleanup uncertain; do not promote')
    verify_fd(source_fd, source)
    denied_exclusive(source_node)
    print(f'PASS: SIGKILL of genuine mounted private namespace, observed autoclear and retained original exclusive lease, sector={sector}', flush=True)


def generate_filesystem(base, label, filesystem, *, as_path=False, pair=False):
    """Format a new regular fixture; exFAT population mounts only that test copy RW."""
    expected = b'Xel known mounted fixture bytes\n'
    tree = base / f'tree-{label}'; tree.mkdir(mode=0o755)
    if pair:
        expected = (filesystem + ' sample').encode()
        sibling = tree / 'skip.txt'
        sibling.write_bytes((filesystem + ' excluded').encode())
    sample = tree / 'sample.txt'; sample.write_bytes(expected)
    fs = base / f'filesystem-{label}.img'
    with fs.open('xb') as f: f.truncate((64 if filesystem in ('fat16', 'fat32') else 32)*1024*1024)
    if filesystem == 'ext4':
        for directory in RSYNC_DIRS: (tree / directory).mkdir(mode=0o755)
        for name, content in RSYNC_FILES.items(): (tree / name).write_bytes(content)
        (tree / 'selected' / 'link.txt').symlink_to('../outside/other.txt')
        os.mkfifo(tree / 'selected' / 'pipe', 0o644)
        for name in (*RSYNC_FILES, *reversed(RSYNC_DIRS)):
            value = RSYNC_MTIMES[name]
            os.utime(tree / name, ns=(value, value))
        subprocess.run(['mkfs.ext4', '-q', '-F', '-b', '4096', '-d', str(tree), str(fs)], timeout=30, check=True)
    elif filesystem in ('fat16', 'fat32'):
        subprocess.run(['mkfs.fat', '-F', filesystem[-2:], str(fs)], timeout=30, check=True)
        subprocess.run(['mcopy', '-i', str(fs), str(sample), '::sample.txt'], timeout=30, check=True)
        if pair: subprocess.run(['mcopy', '-i', str(fs), str(sibling), '::skip.txt'], timeout=30, check=True)
    elif filesystem == 'ntfs':
        subprocess.run(['mkfs.ntfs', '-F', '-Q', str(fs)], timeout=30, check=True)
        subprocess.run(['ntfscp', str(fs), str(sample), '/sample.txt'], timeout=30, check=True)
        if pair: subprocess.run(['ntfscp', str(fs), str(sibling), '/skip.txt'], timeout=30, check=True)
    elif filesystem == 'exfat':
        subprocess.run(['mkfs.exfat', str(fs)], timeout=30, check=True)
        prep = base / f'populate-{label}'; prep.mkdir()
        require(mount_record(prep) is None, 'Generated exFAT prep mountpoint occupied')
        subprocess.run(['mount', '-t', 'exfat', '-o', 'loop,rw,nodev,nosuid,noexec', '--', str(fs), str(prep)], timeout=15, check=True)
        record = mount_record(prep)
        backing_sys = None
        try:
            require(record is not None and record[record.index('-')+1] == 'exfat', 'Wrong exFAT population mount')
            backing_sys = (Path('/sys/dev/block') / record[2]).resolve(strict=True)
            require((backing_sys / 'loop' / 'backing_file').read_text().strip() == str(fs), 'Wrong loop backing for population')
            # A user file can legally share TSK's synthetic metadata name.
            (prep / ('$ALLOC_BITMAP' if pair else 'sample.txt')).write_bytes(expected)
            if pair: (prep / 'skip.txt').write_bytes(sibling.read_bytes())
        finally:
            require(record is not None and mount_record(prep) == record, 'ExFAT prep mount changed; refusing unmount')
            subprocess.run(['umount', '--', str(prep)], timeout=15, check=True)
            require(mount_record(prep) is None, 'ExFAT population mount release unconfirmed')
            if backing_sys is not None:
                deadline = time.monotonic() + 5
                while (backing_sys / 'loop' / 'backing_file').exists() and time.monotonic() < deadline: time.sleep(.05)
                require(not (backing_sys / 'loop' / 'backing_file').exists(), 'ExFAT population mapping release unconfirmed')
    else:
        raise RuntimeError('Unexpected fixture family')
    return (fs if as_path else fs.read_bytes()), expected


def trial(base, sector, *, ext4=False, crash=False, family=None):
    filesystem = 'ext4' if ext4 else family
    label = f'ext4-crash-{sector}' if crash else f'{filesystem}-{sector}' if filesystem else f'raw-{sector}'
    path = base / f'source-{label}.bin'
    # Distinct guards and payload permit exact edge and range checks.
    prefix = b'P' * (sector*4); suffix = b'S' * (sector*4)
    expected = None; mountpoint = None
    if filesystem:
        payload, expected = generate_filesystem(base, label, filesystem)
        mountpoint = base / f'mount-{label}'; mountpoint.mkdir(mode=0o755)
    else:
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
        if crash:
            require(ext4 and mountpoint is not None, 'Crash lab requires mounted fixture')
            crash_mapping(source_fd, source, source_node, payload, len(prefix), sector, mountpoint, expected)
        else:
            scope_mapping(source_fd, source, source_node, payload, len(prefix), sector, mountpoint=mountpoint, expected=expected, filesystem=filesystem or "ext4")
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
        base = Path(tmp); base.chmod(0o711)
        for sector in (512, 4096):
            trial(base, sector)
            trial(base, sector, ext4=True)
            trial(base, sector, ext4=True, crash=True)
        failures = []
        for family in ('fat16', 'fat32', 'exfat', 'ntfs'):
            try:
                trial(base, 512, family=family)
            except Exception as exc:
                traceback.print_exc()
                failures.append(f'{family}: {type(exc).__name__}: {exc}')
                print(f'BLOCKED: {failures[-1]}', flush=True)
        require(not failures, 'Filesystem feasibility gaps: ' + '; '.join(failures))


if __name__ == '__main__': main()
