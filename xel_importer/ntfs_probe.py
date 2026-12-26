"""NTFS eligibility on a leased slice. Only bounded reads reach the parser."""
import os
from pathlib import Path
import selectors
import socket
import subprocess
import sys
import time

from . import engine_identity
from .c_source import verify_fd
from .devices import SourceDenied
from .native_process import NativeReleaseUnconfirmed
from .native_reader import (BROKER_FRAME_LIMITS, BrokerBudget, ReadChannel, Slice,
                            MarkerStream, ntfs_mount_marker)


def live_marker(fd, record, scope, authorized):
    """The root supervisor holds the device. Both parser processes run without capabilities."""
    if os.geteuid() != 0 or authorized() is not True:
        raise SourceDenied('Independent NTFS supervisor required')
    verify_fd(fd, record)
    if (type(scope) is not Slice or scope.sector != record.sector or scope.start < 0
            or scope.length <= 0 or scope.start + scope.length > record.size):
        raise SourceDenied('Invalid NTFS scope')

    class Held:
        def read(self, offset, length):
            if authorized() is not True:
                raise SourceDenied('NTFS read revoked')
            verify_fd(fd, record)
            data = os.pread(fd, length, offset)
            verify_fd(fd, record)
            if authorized() is not True:
                raise SourceDenied('NTFS response revoked')
            return data

    executable = engine_identity.checked_tool('xel-fs-reader')
    if engine_identity.status('xel-fs-reader', executable) != 'matches':
        raise SourceDenied('NTFS parser identity required')
    env = {'LC_ALL': 'C', 'PATH': str(Path(executable).parent) + ':/usr/bin:/bin',
           'XEL_REQUIRE_TOOL_MANIFEST': '1'}
    parent, remote = socket.socketpair()
    with parent, remote, selectors.DefaultSelector() as sel:
        channel = ReadChannel(parent, Held(), scope)
        budget = BrokerBudget(*BROKER_FRAME_LIMITS)
        sel.register(parent, selectors.EVENT_READ)
        argv = ['/usr/bin/setpriv', '--bounding-set=-all', '--no-new-privs', '--inh-caps=-all',
                '--ambient-caps=-all', '--clear-groups', '--reuid=65534', '--regid=65534',
                '--pdeathsig', 'KILL', sys.executable, '-B', '-m', 'xel_importer.ntfs_probe',
                str(remote.fileno()), str(record.size), str(scope.start), str(scope.length),
                str(scope.sector), str(engine_identity.TOOL_HASHES)]
        child = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 pass_fds=(remote.fileno(),))
        try:
            remote.close()
            until = time.monotonic() + 40
            while sel.get_map() or child.poll() is None:
                if authorized() is not True or time.monotonic() >= until:
                    raise SourceDenied('NTFS inspection interrupted')
                for _, events in sel.select(.05):
                    channel.ready(sel, events, budget.reserve)
            verify_fd(fd, record)
            if (child.returncode != 0 or child.stdout.read(7) != b'clean\n'
                    or budget.calls_left == BROKER_FRAME_LIMITS[1] or authorized() is not True):
                raise SourceDenied('NTFS cleanliness or hibernation state unproved')
            return 'clean'
        finally:
            child.stdout.close()
            if child.poll() is None:
                child.kill()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired as exc:
                    raise NativeReleaseUnconfirmed('NTFS inspector release unconfirmed') from exc


if __name__ == '__main__':
    status = dict(s.split(':', 1) for s in Path('/proc/self/status').read_text().splitlines() if ':' in s)
    if (os.geteuid() != 65534 or status['NoNewPrivs'].strip() != '1' or
            any(int(status[k], 16) for k in ('CapEff', 'CapBnd', 'CapInh', 'CapPrm', 'CapAmb'))):
        raise SourceDenied('Isolated NTFS parser required')
    engine_identity.TOOL_HASHES = Path(sys.argv[6])
    with socket.socket(fileno=int(sys.argv[1])) as pipe:
        pipe.settimeout(35)
        stream = MarkerStream(pipe, int(sys.argv[2]))
        print(ntfs_mount_marker(stream, Slice(*map(int, sys.argv[3:6])), lambda: True), flush=True)
