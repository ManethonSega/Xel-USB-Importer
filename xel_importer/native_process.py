"""Bounded subprocess supervision for fixed, trusted fixture CLIs.

Not a sandbox for hostile parsers. Arbitrary image traversal uses the seccomp
TSK reader instead. Parent-death protection and process-group reaping are
additional lifecycle controls, not physical-device authorization.
"""
import ctypes
import os
import resource
import selectors
import signal
import stat
import subprocess
import sys
import time

from .devices import SourceDenied
from . import telemetry

class NativeReleaseUnconfirmed(SourceDenied):
    """Native process may still own inherited descriptors."""

def _launch():
    parent=int(sys.argv[1]);file_limit=int(sys.argv[2])
    libc=ctypes.CDLL(None,use_errno=True)
    # Linux PR_SET_PDEATHSIG. Recheck parent to close fork/exec race.
    if libc.prctl(1,signal.SIGKILL,0,0,0) or os.getppid()!=parent:
        os._exit(125)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_FSIZE,(file_limit,)*2)
    os.execv(sys.argv[3],sys.argv[3:])

def run(argv,fds,work,authorized,timeout=90,limit=32*1024**2,graceful=False,file_limit=256*1024**2,*,broker=None,broker_child=None):
    """Stop when permission or deadline fails, return only after child exit.
    SIGINT for ddrescue offers a bounded opportunity to write its map.
    """
    if type(file_limit) is not int or not 0<file_limit<=8*1024**3:raise SourceDenied("Native file limit outside qualification")
    large_map=None
    if file_limit>256*1024**2:
        # A higher ceiling is for the reviewed, pre-sized positional output
        # only. Preserve the general subprocess limit for all other tools.
        from .tool_engines import tool
        if (os.path.basename(argv[0])!="ddrescue" or argv[0]!=tool("ddrescue") or
                len(fds)!=2 or argv[-3:-1]!=[f"/proc/self/fd/{fd}" for fd in fds] or
                not stat.S_ISREG(os.fstat(fds[1]).st_mode) or os.fstat(fds[1]).st_size<file_limit):
            raise SourceDenied("Larger native file limit requires reviewed ddrescue output")
        large_map=argv[-1]
    if not authorized():raise SourceDenied("Native operation not authorized")
    env={"LC_ALL":"C","TZ":"UTC","HOME":str(work),"TERM":"xterm","PATH":"/usr/bin:/bin"}
    cmd=[sys.executable,"-m","xel_importer.native_process",str(os.getpid()),str(file_limit),*argv]
    # The module must be available from private work directories as well.
    env["PYTHONPATH"]=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p=subprocess.Popen(cmd,cwd=work,env=env,stdin=broker_child if broker_child is not None else subprocess.DEVNULL,stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE,pass_fds=tuple(fds),start_new_session=True)
    data={1:bytearray(),2:bytearray()}
    deadline=time.monotonic()+timeout
    def stop(sig):
        try:os.killpg(p.pid,sig)
        except ProcessLookupError:pass
    try:
        if broker_child is not None:broker_child.close()
        telemetry.attach(p)
        with selectors.DefaultSelector() as sel:
            sel.register(p.stdout,selectors.EVENT_READ,1)
            sel.register(p.stderr,selectors.EVENT_READ,2)
            if broker is not None:sel.register(broker.socket,selectors.EVENT_READ,"broker")
            read_calls=read_bytes=0
            def reserve(n):
                nonlocal read_calls,read_bytes
                read_calls+=1;read_bytes+=n
                if read_calls>1_000_000 or read_bytes>1024**3:
                    raise SourceDenied("Native broker read budget exceeded")
            while sel.get_map() or p.poll() is None:
                if not authorized() or time.monotonic()>deadline:
                    raise SourceDenied("Native process interrupted by authorization, checkpoint or deadline")
                if large_map:
                    map_stat=os.stat(large_map,follow_symlinks=False)
                    if not stat.S_ISREG(map_stat.st_mode) or map_stat.st_size>8*1024**2:
                        raise SourceDenied("Native map exceeds bound")
                for key,events in sel.select(.05):
                    if key.data=="broker":
                        broker.ready(sel,events,reserve);continue
                    chunk=os.read(key.fd,65536)
                    if not chunk:sel.unregister(key.fileobj);continue
                    data[key.data].extend(chunk)
                    if len(data[1])+len(data[2])>limit:raise SourceDenied("Native process exceeded output bound")
            if p.returncode!=0:raise SourceDenied("Native engine exited unsuccessfully")
        if not authorized():raise SourceDenied("Native operation authorization revoked")
        return bytes(data[1])
    finally:
        if p.poll() is None:
            if graceful:
                stop(signal.SIGINT)
                try:p.wait(timeout=2)
                except subprocess.TimeoutExpired:pass
            if p.poll() is None:
                stop(signal.SIGKILL)
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired as exc:raise NativeReleaseUnconfirmed("Native worker exit unconfirmed") from exc
        telemetry.detach(p)
        p.stdout.close();p.stderr.close()

if __name__=="__main__":
    _launch()
