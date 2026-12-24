"""Native D+ imaging worker and device-free acquisition lease.

Only the isolated, capability-free authority opens the exact read-only block
device. The web client sends *destination* descriptors and a cancellation
pipe, never receives a block descriptor. GNU ddrescue reads the original
source directly. Its sparse helper-owned temporary output is limited to one
small acquisition window; only newly rescued bytes are copied by descriptor
to the independently reserved destination. Retained good bytes are untouched.
"""
import array
import fcntl
import hashlib
import os
from pathlib import Path
import re
import select
import socket
import stat
import tempfile
import threading
import time

from .c_source import read_only_open, verify_fd
from .devices import SourceDenied
from .native_process import run, NativeReleaseUnconfirmed
from .tool_engines import ddrescue_argv, parse_ddrescue_map, tool, validate_rescue_domain

WINDOW = 4 * 1024**2
MAP_LIMIT = 8 * 1024**2
MAX_SOURCE = 8 * 1024**3


def send_fds(sock, fds):
    if len(fds) != 3:
        raise SourceDenied("Exactly three destination/control descriptors required")
    rights = array.array("i", fds)
    if sock.sendmsg([b"D"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)]) != 1:
        raise SourceDenied("Incomplete destination descriptor transfer")


def receive_fds(sock):
    rights = array.array("i")
    data, anc, flags, _ = sock.recvmsg(1, socket.CMSG_SPACE(3 * rights.itemsize), socket.MSG_CMSG_CLOEXEC)
    valid = data == b"D" and not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC)
    for level, kind, value in anc:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            if len(value) % rights.itemsize:
                valid = False
            rights.frombytes(value[:len(value) - len(value) % rights.itemsize])
        else:
            valid = False
    if not valid or len(rights) != 3:
        for fd in rights:
            os.close(fd)
        raise SourceDenied("Invalid destination descriptor transfer")
    return tuple(rights)


def newly_rescued(before, after):
    """Difference of two contiguous full maps; no previously rescued regression."""
    i = j = 0
    while i < len(before) and j < len(after):
        a, n, s = before[i]
        b, m, t = after[j]
        left, right = max(a, b), min(a+n, b+m)
        if right <= left:
            raise SourceDenied("Map coverage differs")
        if s == "+" and t != "+":
            raise SourceDenied("Previously rescued extent regressed")
        if s != "+" and t == "+":
            yield left, right-left
        if a+n == right:
            i += 1
        if b+m == right:
            j += 1
    if i != len(before) or j != len(after):
        raise SourceDenied("Map coverage differs")


def _regular_rw(fd, size=None, *, links=None):
    st = os.fstat(fd)
    if (not stat.S_ISREG(st.st_mode)
            or fcntl.fcntl(fd, fcntl.F_GETFL) & (os.O_ACCMODE | os.O_APPEND) != os.O_RDWR
            or size is not None and st.st_size != size
            or links is not None and st.st_nlink != links):
        raise SourceDenied("Expected writable regular destination descriptor")
    return st.st_dev, st.st_ino


def _write_at(fd, data, offset):
    while data:
        n = os.pwrite(fd, data, offset)
        if n <= 0:
            raise SourceDenied("Incomplete destination write")
        data = data[n:]
        offset += n


class NativeCaptureWorker:
    """One exclusive read-only source, owned only by the D+ authority."""
    def __init__(self, record, checks, timeout=10, *, capture_review):
        self.record = record
        self.checks = checks
        self.lock = threading.RLock()
        self.stopping = threading.Event()
        self.released = False
        self.tainted = False
        self.fd = None
        self.capture_review=capture_review
        self.review=None
        self.last_map=None
        self.seen={0:[],1:[],2:[]}
        if (record.reason != "DOCKER_HOTPLUG_AUTHORIZED" or record.name != "sdz"
                or record.sector not in (512,4096) or not 0 < record.size <= MAX_SOURCE
                or not checks(record).allowed()):
            raise SourceDenied("Exact reviewed dynamic source required")
        self.fd = read_only_open(record)
        try:
            self.check()
            def watch():
                while not self.stopping.wait(.2):
                    try:self.check()
                    except Exception:
                        try:self.close()
                        except SourceDenied:pass
                        return
            threading.Thread(target=watch,daemon=True,name="xel-dplus-capture-revoke").start()
        except BaseException:
            self.close()
            raise

    def check(self):
        if self.stopping.is_set() or self.tainted or self.fd is None or not self.checks(self.record).allowed():
            raise SourceDenied("D+ native source unavailable")
        verify_fd(self.fd, self.record)
        if self.review is not None and self.capture_review()!=self.review:
            raise SourceDenied("Independent native capture review revoked")
        return True

    def read(self, offset, length):
        # The shared authority check command uses read(0,0). Native sessions
        # never expose arbitrary source reads through the imaging protocol.
        if (offset,length) != (0,0):
            raise SourceDenied("Native capture lease is not a byte reader")
        with self.lock:
            self.check()
            return b""

    def capture_pass(self, output, mapping, cancel, offset, length, retry, peer_alive):
        rec = self.record
        if (type(offset) is not int or type(length) is not int or type(retry) is not int
                or retry not in (0,1,2) or offset < 0 or length <= 0
                or offset % rec.sector or length % rec.sector or offset+length > rec.size):
            raise SourceDenied("Invalid native acquisition range")
        output_id=_regular_rw(output,rec.size,links=1)
        if (output_id == _regular_rw(mapping,links=0)
                or not stat.S_ISFIFO(os.fstat(cancel).st_mode)
                or fcntl.fcntl(cancel,fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY):
            raise SourceDenied("Invalid distinct destination/map/cancel descriptors")
        with self.lock:
            # A deployed supervisor can inspect the newly allocated output
            # before issuing its independent inode/map pin. While it is absent
            # no native data is read, and a stopped or revoked lease exits.
            deadline=time.monotonic()+5
            while True:
                try:
                    review=self.capture_review()
                    break
                except FileNotFoundError:
                    if self.review is not None or not self.check() or peer_alive() is not True or select.select([cancel],[],[],0)[0] or time.monotonic()>=deadline:
                        raise SourceDenied("Independent capture pin unavailable")
                    time.sleep(.025)
            if (not isinstance(review,dict) or set(review) not in ({"output","domain","retries","map_sha256"},{"output","domain","retries","map_sha256","max_read_rate"})
                    or not isinstance(review["output"],list) or len(review["output"])!=2
                    or any(type(v) is not int for v in review["output"])
                    or tuple(review["output"])!=output_id
                    or type(review["retries"]) is not int or not 0<=retry<=review["retries"]<=2
                    or not isinstance(review["map_sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",review["map_sha256"])):
                raise SourceDenied("Independent native destination review required")
            rate=review.get("max_read_rate")
            if rate is not None and (type(rate) is not int or not 65536<=rate<=1024**3):
                raise SourceDenied("Independent native read rate invalid")
            from .reviewed_native_acquisition import capture_scope
            start,count=capture_scope(rec.size,rec.sector,review["domain"])
            if not start<=offset<offset+length<=start+count or (
                    self.review is not None and self.review!=review):
                raise SourceDenied("Native pass exceeds independent review")
            if any(offset<b and a<offset+length for a,b in self.seen[retry]):
                raise SourceDenied("Native pass replay denied")
            self.seen[retry].append((offset,offset+length))
            self.review=review
            def authorized():
                return (self.check() and self.capture_review()==self.review
                        and _regular_rw(output,rec.size,links=1)==output_id
                        and peer_alive() is True and not select.select([cancel],[],[],0)[0])
            if not authorized():
                raise SourceDenied("Native capture revoked")
            raw = os.pread(mapping, MAP_LIMIT+1, 0)
            if not raw or len(raw)>MAP_LIMIT:
                raise SourceDenied("Invalid input map size")
            if hashlib.sha256(raw).hexdigest()!=(self.last_map or review["map_sha256"]):
                raise SourceDenied("Native input map differs from independently reviewed checkpoint")
            prior = parse_ddrescue_map(raw.decode("ascii"),rec.size,sector=rec.sector)
            with tempfile.TemporaryDirectory(prefix="xel-dplus-native-") as directory:
                work = Path(directory)
                mp = work / "disk.map"
                mp.write_bytes(raw)
                scratch = os.open(work / "window.raw",os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC,0o600)
                try:
                    version = run([tool("ddrescue"),"--version"],[],work,authorized,limit=8192).decode("ascii").splitlines()[0]
                    if not version.startswith("GNU ddrescue "):
                        raise SourceDenied("Unexpected helper engine")
                    # Each scratch window is sparse, and only the active 4 MiB
                    # can receive writes. Native retries still read the actual
                    # failing source, not a copy or zero-filled emulation.
                    windows = [(p,min(WINDOW,offset+length-p)) for p in range(offset,offset+length,WINDOW)]
                    if retry == 2:
                        windows.reverse()
                    for pos,n in windows:
                        if not authorized():
                            raise SourceDenied("Native capture revoked")
                        os.ftruncate(scratch,0)
                        os.ftruncate(scratch,rec.size)
                        argv = ddrescue_argv(self.fd,scratch,mp,rec.sector,rec.size,
                             int(bool(retry)),retry==0,pos,n,reviewed_block=rec,dplus_dynamic=True,reverse=retry==2)
                        if rate is not None:argv.insert(1,f"--max-read-rate={rate}")
                        run(argv,[self.fd,scratch],work,authorized,graceful=True,
                            file_limit=max(256*1024**2,pos+n))
                        if not authorized() or mp.stat().st_size>MAP_LIMIT:
                            raise SourceDenied("Native map unavailable")
                        current = parse_ddrescue_map(mp.read_text(encoding="ascii"),rec.size,sector=rec.sector)
                        validate_rescue_domain(prior["extents"],current["extents"],pos,n)
                        changes = list(newly_rescued(prior["extents"],current["extents"]))
                        for start,count in changes:
                            for off in range(start,start+count,1024**2):
                                amount=min(1024**2,start+count-off)
                                if not authorized():
                                    raise SourceDenied("Native capture revoked")
                                block=os.pread(scratch,amount,off)
                                if len(block)!=amount:
                                    raise SourceDenied("Truncated native output")
                                _write_at(output,block,off)
                        prior=current
                    if not authorized():
                        raise SourceDenied("Native capture revoked")
                    os.fsync(output)
                    raw=mp.read_bytes()
                    if not raw or len(raw)>MAP_LIMIT:
                        raise SourceDenied("Native map outside bound")
                    _write_at(mapping,raw,0)
                    os.ftruncate(mapping,len(raw))
                    os.fsync(mapping)
                    if not authorized():
                        raise SourceDenied("Capture revoked during map transfer")
                    self.last_map=hashlib.sha256(raw).hexdigest()
                    return version
                except NativeReleaseUnconfirmed:
                    self.tainted=True
                    raise
                finally:
                    os.close(scratch)

    def close(self):
        self.stopping.set()
        if not self.lock.acquire(timeout=10):
            raise SourceDenied("Native worker release cannot be confirmed")
        try:
            if self.tainted:
                raise SourceDenied("Native subprocess release cannot be confirmed")
            if self.fd is not None:
                fd,self.fd=self.fd,None
                os.close(fd)
            self.released=True
        finally:
            self.lock.release()


class DplusCaptureLease:
    """Device-free app-side control lease; destination descriptors go inward."""
    def __init__(self,record,control,expected_digest,*,domain=None):
        from .reviewed_native_acquisition import capture_scope
        self.record=record
        self.control=control
        self.expected_digest=expected_digest
        self.domain=domain
        self.fixture=False
        self.tainted=False
        self.in_pass=False
        try:
            if record.reason!="DOCKER_HOTPLUG_AUTHORIZED" or record.name!="sdz":
                raise SourceDenied("Exact dynamic D+ capture required")
            if not re.fullmatch(r"[a-f0-9]{64}",expected_digest):
                raise SourceDenied("Reviewed capture digest required")
            capture_scope(record.size,record.sector,domain)
            self.check()
        except BaseException:
            self.close()
            raise

    def check(self):
        if self.tainted:
            raise SourceDenied("D+ native capture interrupted")
        if self.in_pass:
            # Never interleave ordinary check frames with a pending native
            # command; the helper independently checks the live source.
            self.control._check()
        else:
            self.control.check()
        return True

    def run_pass(self,output,current_map,offset,length,retry,authorized):
        self.check()
        self.in_pass=True
        try:
            with tempfile.TemporaryFile() as mapfile:
                mapfile.write(current_map)
                mapfile.flush()
                version=self.control.capture_pass(output,mapfile.fileno(),offset,length,retry,authorized)
                mapfile.seek(0)
                data=mapfile.read(MAP_LIMIT+1)
                if not data or len(data)>MAP_LIMIT:
                    raise SourceDenied("Returned map outside bound")
                return data,version
        finally:
            self.in_pass=False

    def close(self):
        from .reviewed_native_acquisition import ReleaseUnconfirmed
        try:
            confirmed=self.control.close() is True
        except Exception as exc:
            raise ReleaseUnconfirmed("D+ native worker release unconfirmed") from exc
        if self.tainted or not confirmed:
            raise ReleaseUnconfirmed("D+ native worker release unconfirmed")
        return True
