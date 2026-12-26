"""NTFS eligibility on a leased slice. Only bounded reads reach the parser."""
import os
import re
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


def offline_command(image,size,scope):
    if (type(image) is not str or not re.fullmatch('sha256:[0-9a-f]{64}',image)
            or type(scope) is not Slice or not 0<=scope.start<scope.start+scope.length<=size):
        raise SourceDenied('Pinned image and bounded scope required')
    return ['/usr/bin/docker','run','--rm','-i','--pull','never','--network','none','--read-only',
            '--user','65534:65534','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--memory','512m','--cpus','2','--entrypoint','python',image,'-B','-m',
            'xel_importer.ntfs_probe','--stdio',str(size),str(scope.start),str(scope.length),str(scope.sector)]


def offline_marker(image,source,size,scope,authorized):
    # The pinned archive owns its native reader, shared libraries and manifest.
    # Its sole input is the same one-request-at-a-time bounded byte stream.
    command=offline_command(image,size,scope)
    if authorized() is not True:raise SourceDenied('NTFS probe withdrawn')
    parent,remote=socket.socketpair()
    with parent,remote,selectors.DefaultSelector() as sel:
        channel=ReadChannel(parent,source,scope)
        budget=BrokerBudget(*BROKER_FRAME_LIMITS)
        sel.register(parent,selectors.EVENT_READ)
        child=subprocess.Popen(command,stdin=remote,stdout=remote,stderr=subprocess.PIPE,
                               env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        remote.close()
        deadline=time.monotonic()+45
        try:
            while sel.get_map() or child.poll() is None:
                if authorized() is not True or time.monotonic()>=deadline:
                    raise SourceDenied('Offline NTFS probe withdrawn or timed out')
                for _,events in sel.select(.05):channel.ready(sel,events,budget.reserve)
            if (child.returncode!=0 or child.stderr.read(7)!=b'clean\n'
                    or budget.calls_left==BROKER_FRAME_LIMITS[1] or authorized() is not True):
                raise SourceDenied('Offline NTFS marker not confirmed')
            return 'clean'
        finally:
            parent.close()
            child.stderr.close()
            if child.poll() is None:
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired as exc:
                    child.kill()
                    child.wait(timeout=5)
                    raise NativeReleaseUnconfirmed('Offline inspector release unconfirmed') from exc


class StandardPipes:
    def sendall(self,data):
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()

    def recv(self,n):
        return sys.stdin.buffer.read(n)


def live_marker(fd, record, scope, authorized, *, image=None):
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

    if image is not None:
        result=offline_marker(image,Held(),record.size,scope,authorized)
        verify_fd(fd,record)
        return result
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
    if sys.argv[1]=='--stdio':
        if os.environ.get('XEL_REQUIRE_TOOL_MANIFEST')!='1':
            raise SourceDenied('Packaged native tool manifest required')
        stream=MarkerStream(StandardPipes(),int(sys.argv[2]))
        print(ntfs_mount_marker(stream,Slice(*map(int,sys.argv[3:6])),lambda:True),file=sys.stderr,flush=True)
        sys.exit(0)
    engine_identity.TOOL_HASHES = Path(sys.argv[6])
    with socket.socket(fileno=int(sys.argv[1])) as pipe:
        pipe.settimeout(35)
        stream = MarkerStream(pipe, int(sys.argv[2]))
        print(ntfs_mount_marker(stream, Slice(*map(int, sys.argv[3:6])), lambda: True), flush=True)
