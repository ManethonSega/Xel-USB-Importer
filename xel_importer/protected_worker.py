"""Supervised raw read process for a preprotected, already authorized descriptor.

Internal isolated-authority prototype, not an HTTP endpoint or physical
deployment. The parent must independently validate target/controller/port,
source grant and destination on every read. This module never sets block
flags, mounts, accepts browser paths, or changes the live-gate decision.
"""
import os
import errno
import ctypes
import socket
import resource
import selectors
import signal
import struct
import subprocess
import sys
import threading
import time

from .c_source import BlockIdentity, LeaseChecks, read_only_open, verify_fd
from .devices import SourceDenied, MediaReadError

REQUEST=struct.Struct("!QI")
REPLY=struct.Struct("!I")
MAX_READ=1024*1024

def _read_exact(stream,n):
    result=bytearray()
    while len(result)<n:
        chunk=stream.recv(n-len(result))
        if not chunk:raise EOFError
        result.extend(chunk)
    return bytes(result)

def _child(args):
    """Fixed binary protocol on inherited pipe/descriptor, no filesystem paths."""
    fd,channel_fd,parent,parent_uid,major,minor,seq,size,sector=map(int,args)
    record=BlockIdentity("", "", (major,minor),seq,size,sector,"","","",(),True,True,"WORKER_ONLY")
    channel=socket.socket(fileno=channel_fd)
    stage="peer"
    try:
        # Private inherited channel: no listening socket, no browser path,
        # no descriptor passing on the protocol. Linux SO_PEERCRED identifies
        # the socketpair creator; only the trusted launcher owns its peer.
        libc=ctypes.CDLL(None,use_errno=True)
        if libc.prctl(1,signal.SIGKILL,0,0,0) or os.getppid()!=parent:
            raise SourceDenied("Authority parent lost")
        pid,uid,gid=struct.unpack("3i",channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if (pid,uid)!=(parent,parent_uid) or libc.prctl(38,1,0,0,0) or libc.prctl(4,0,0,0,0):raise SourceDenied("Unauthorized authority peer")
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        stage="descriptor"
        verify_fd(fd,record)
        stage="read"
        while True:
            request=_read_exact(channel,REQUEST.size)
            offset,length=REQUEST.unpack(request)
            if length>MAX_READ or offset+length>size:raise SourceDenied("Invalid source read")
            verify_fd(fd,record)
            try:data=os.pread(fd,length,offset)
            except OSError as exc:
                if not length or exc.errno!=errno.EIO:raise
                verify_fd(fd,record)
                channel.sendall(REPLY.pack(0xffffffff))
                continue
            verify_fd(fd,record)
            if len(data)!=length:raise SourceDenied("Unexpected block read length")
            channel.sendall(REPLY.pack(len(data))+data)
    except EOFError:return 0
    except (OSError,ValueError,SourceDenied) as exc:
        print("Source worker refused at "+stage+" ("+type(exc).__name__+")",file=sys.stderr)
        return 2
    finally:channel.close();os.close(fd)

class ProtectedWorker:
    """One bounded, serial, independently revalidated source-only worker.
    The caller owns its original FD. The worker's duplicate must be reaped
    before confirming release. Disappearance and denial invalidate all reads.
    """
    @classmethod
    def open(cls,record,authorized,timeout=30,*,worker_uid=None,worker_gid=None):
        if not _allowed(authorized,record):raise SourceDenied("Independent source and destination approval required")
        fd=read_only_open(record)
        try:return cls(fd,record,authorized,timeout,worker_uid=worker_uid,worker_gid=worker_gid)
        finally:os.close(fd)

    def __init__(self,fd,record,authorized,timeout=30,*,worker_uid=None,worker_gid=None,lab_stderr=False):
        self.record=record;self.authorized=authorized;self.timeout=timeout
        self.lock=threading.RLock();self.stop=threading.Event();self.release_event=threading.Event();self.process=None;self.channel=None
        if not record.eligible or not record.read_only or not _allowed(authorized,record):raise SourceDenied("Unqualified source or authorization")
        verify_fd(fd,record)
        credentials={}
        if worker_uid is not None or worker_gid is not None:
            if type(worker_uid) is not int or type(worker_gid) is not int or min(worker_uid,worker_gid)<=0:
                raise SourceDenied("Unprivileged worker credentials required")
            credentials={"user":worker_uid,"group":worker_gid,"extra_groups":[]}
        parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
        self.channel=parent
        try:
            try:
                # The OS may clamp this hint below the maximum frame size.
                try:child.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,MAX_READ+REPLY.size)
                except OSError:pass  # Optional buffer hint, partial replies remain supported.
                self.process=subprocess.Popen([sys.executable,"-m","xel_importer.protected_worker",str(fd),str(child.fileno()),str(os.getpid()),str(os.getuid()),
                    *map(str,(*record.dev,record.diskseq,record.size,record.sector))],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                    stderr=None if lab_stderr else subprocess.DEVNULL,pass_fds=(fd,child.fileno()),start_new_session=True,**credentials)
                self.channel.settimeout(timeout)
            finally:child.close()
            if not self._active():raise SourceDenied("Source grant changed while worker started")
            # A revoked idle lease must not keep an exclusive block descriptor.
            # Reads already revalidate before/after bounded IPC. The watcher takes
            # the same lock so callbacks and channel ownership remain serialized.
            self.watchdog=threading.Thread(target=self._watch,name="xel-source-lease-watch",daemon=True)
            self.watchdog.start()
        except BaseException:
            self.close()
            raise

    def _watch(self):
        while not self.stop.wait(.1):
            with self.lock:
                if self.stop.is_set():return
                if not self._active():
                    try:self.close()
                    except SourceDenied:
                        # Release remains unconfirmed. Never report success
                        # merely because stop was requested.
                        pass
                    return

    def wait_released(self,timeout=5):
        """Actual child exit and channel closure, not caller FD ownership."""
        return self.release_event.wait(timeout)

    def _active(self):
        process=self.process
        return (not self.stop.is_set() and process is not None and process.poll() is None
                and _allowed(self.authorized,self.record) and self.process is process
                and process.poll() is None and not self.stop.is_set())

    @property
    def released(self):
        return self.release_event.is_set()

    def _receive(self,n,deadline,*,framed=False):
        # Drain available bytes of the exact frame. Every wait, partial
        # reply and final delivery still requires fresh authorization.
        if type(n) is not int or not 0<=n<=MAX_READ:raise SourceDenied("Invalid worker reply extent")
        # The child sends header and bytes in a single bounded write.
        # Never use a peer-declared length to allocate or read.
        header=REPLY.pack(n) if framed else b''
        total=n+len(header)
        out=bytearray()
        with selectors.DefaultSelector() as selector:
            selector.register(self.channel,selectors.EVENT_READ)
            while len(out)<total:
                if not self._active():raise SourceDenied("Source authorization or worker lost")
                remaining=deadline-time.monotonic()
                if remaining<=0:raise SourceDenied("Source read deadline lost")
                if not selector.select(min(.1,remaining)):continue
                if time.monotonic()>=deadline:raise SourceDenied("Source read deadline lost")
                data=self.channel.recv(total-len(out))
                if time.monotonic()>=deadline:raise SourceDenied("Source read deadline lost")
                if not data:raise SourceDenied("Source worker terminated")
                out.extend(data)
                if framed and n and out==REPLY.pack(0xffffffff) and self._active():
                    raise MediaReadError("Drive reported an unreadable range.")
                if len(out)>total or (framed and len(out)>=REPLY.size and not out.startswith(header)):
                    raise SourceDenied("Unexpected worker response")
        return bytes(memoryview(out)[len(header):])

    def read(self,offset,length):
        if type(offset) is not int or type(length) is not int or offset<0 or not 0<=length<=MAX_READ or offset+length>self.record.size:
            raise SourceDenied("Invalid source read range")
        with self.lock:
            try:
                if not self._active():raise SourceDenied("Worker authorization revoked")
                request=REQUEST.pack(offset,length)
                self.channel.sendall(request)
                deadline=time.monotonic()+self.timeout
                payload=self._receive(length,deadline,framed=True)
                if not self._active() or time.monotonic()>=deadline:raise SourceDenied("Worker authorization or deadline lost")
                return payload
            except MediaReadError:raise
            except (OSError,SourceDenied):
                self.close()
                raise SourceDenied("Source interrupted; worker stopped or release unconfirmed")

    def close(self):
        self.stop.set()
        with self.lock:
            p=self.process
            if p is None:
                if self.channel is not None:self.channel.close();self.channel=None
                self.release_event.set();return
            if p.poll() is None:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired as exc:raise SourceDenied("Worker release cannot be confirmed") from exc
            if self.channel is not None:self.channel.close();self.channel=None
            self.process=None
            self.release_event.set()

def _allowed(callback,record):
    try:
        result=callback(record)
        return isinstance(result,LeaseChecks) and result.allowed()
    except Exception:return False

if __name__=="__main__":
    if len(sys.argv)!=10:raise SystemExit(2)
    raise SystemExit(_child(sys.argv[1:]))
