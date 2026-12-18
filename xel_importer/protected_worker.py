"""Supervised raw read process for a preprotected, already authorized descriptor.

Internal isolated-authority prototype, not an HTTP endpoint or physical
deployment. The parent must independently validate target/controller/port,
source grant and destination on every read. This module never sets block
flags, mounts, accepts browser paths, or changes the live-gate decision.
"""
import os
import selectors
import signal
import struct
import subprocess
import sys
import threading
import time

from .c_source import BlockIdentity, LeaseChecks, read_only_open, verify_fd
from .devices import SourceDenied

REQUEST=struct.Struct("!QI")
REPLY=struct.Struct("!I")
MAX_READ=1024*1024

def _read_exact(stream,n):
    result=bytearray()
    while len(result)<n:
        chunk=stream.read(n-len(result))
        if not chunk:raise EOFError
        result.extend(chunk)
    return bytes(result)

def _child(args):
    """Fixed binary protocol on inherited pipe/descriptor, no filesystem paths."""
    fd,major,minor,seq,size,sector=map(int,args)
    record=BlockIdentity("", "", (major,minor),seq,size,sector,"","","",(),True,True,"WORKER_ONLY")
    try:
        verify_fd(fd,record)
        while True:
            request=_read_exact(sys.stdin.buffer,REQUEST.size)
            offset,length=REQUEST.unpack(request)
            if length>MAX_READ or offset+length>size:raise SourceDenied("Invalid source read")
            verify_fd(fd,record)
            data=os.pread(fd,length,offset)
            verify_fd(fd,record)
            if len(data)!=length:raise SourceDenied("Unexpected block read length")
            sys.stdout.buffer.write(REPLY.pack(len(data))+data);sys.stdout.buffer.flush()
    except EOFError:return 0
    except (OSError,ValueError,SourceDenied):return 2
    finally:os.close(fd)

class ProtectedWorker:
    """One bounded, serial, independently revalidated source-only worker.
    The caller owns its original FD. The worker's duplicate must be reaped
    before confirming release. Disappearance and denial invalidate all reads.
    """
    @classmethod
    def open(cls,record,authorized,timeout=30):
        if not _allowed(authorized,record):raise SourceDenied("Independent source and destination approval required")
        fd=read_only_open(record)
        try:return cls(fd,record,authorized,timeout)
        finally:os.close(fd)

    def __init__(self,fd,record,authorized,timeout=30):
        self.record=record;self.authorized=authorized;self.timeout=timeout
        self.lock=threading.RLock();self.stop=threading.Event();self.process=None
        if not record.eligible or not record.read_only or not _allowed(authorized,record):raise SourceDenied("Unqualified source or authorization")
        verify_fd(fd,record)
        self.process=subprocess.Popen([sys.executable,"-m","xel_importer.protected_worker",str(fd),
            *map(str,(*record.dev,record.diskseq,record.size,record.sector))],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,pass_fds=(fd,),start_new_session=True,bufsize=0)
        if not self._active():
            self.close()
            raise SourceDenied("Source grant changed while worker started")

    def _active(self):
        return not self.stop.is_set() and self.process is not None and self.process.poll() is None and _allowed(self.authorized,self.record)

    @property
    def released(self):
        return self.process is None or self.process.poll() is not None

    def _receive(self,n,deadline):
        out=bytearray()
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout,selectors.EVENT_READ)
            while len(out)<n:
                if not self._active() or time.monotonic()>deadline:raise SourceDenied("Source authorization, worker or read deadline lost")
                if not selector.select(.1):continue
                data=os.read(self.process.stdout.fileno(),min(65536,n-len(out)))
                if not data:raise SourceDenied("Source worker terminated")
                out.extend(data)
        return bytes(out)

    def read(self,offset,length):
        if type(offset) is not int or type(length) is not int or offset<0 or not 0<=length<=MAX_READ or offset+length>self.record.size:
            raise SourceDenied("Invalid source read range")
        with self.lock:
            try:
                if not self._active():raise SourceDenied("Worker authorization revoked")
                request=REQUEST.pack(offset,length)
                if self.process.stdin.write(request)!=len(request):raise SourceDenied("Worker request interrupted")
                deadline=time.monotonic()+self.timeout
                size,=REPLY.unpack(self._receive(REPLY.size,deadline))
                if size!=length:raise SourceDenied("Unexpected worker response")
                payload=self._receive(size,deadline)
                if not self._active():raise SourceDenied("Worker authorization revoked")
                return payload
            except (OSError,SourceDenied):
                self.close()
                raise SourceDenied("Source interrupted; worker stopped or release unconfirmed")

    def close(self):
        self.stop.set()
        with self.lock:
            p=self.process
            if p is None:return
            if p.poll() is None:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired as exc:raise SourceDenied("Worker release cannot be confirmed") from exc
            p.stdin.close();p.stdout.close();self.process=None

def _allowed(callback,record):
    try:
        result=callback(record)
        return isinstance(result,LeaseChecks) and result.allowed()
    except Exception:return False

if __name__=="__main__":
    if len(sys.argv)!=7:raise SystemExit(2)
    raise SystemExit(_child(sys.argv[1:]))
