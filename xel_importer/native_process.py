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
import subprocess
import sys
import time

from .devices import SourceDenied
from . import telemetry

class NativeReleaseUnconfirmed(SourceDenied):
    """Native process may still own inherited descriptors."""

def _launch():
    parent=int(sys.argv[1])
    libc=ctypes.CDLL(None,use_errno=True)
    # Linux PR_SET_PDEATHSIG. Recheck parent to close fork/exec race.
    if libc.prctl(1,signal.SIGKILL,0,0,0) or os.getppid()!=parent:
        os._exit(125)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_AS,(768*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_FSIZE,(256*1024**2,)*2)
    os.execv(sys.argv[2],sys.argv[2:])

def run(argv,fds,work,authorized,timeout=90,limit=32*1024**2,graceful=False):
    """Stop when permission or deadline fails, return only after child exit.
    SIGINT for ddrescue offers a bounded opportunity to write its map.
    """
    if not authorized():raise SourceDenied("Native operation not authorized")
    env={"LC_ALL":"C","TZ":"UTC","HOME":str(work),"TERM":"xterm","PATH":"/usr/bin:/bin"}
    cmd=[sys.executable,"-m","xel_importer.native_process",str(os.getpid()),*argv]
    # The module must be available from private work directories as well.
    env["PYTHONPATH"]=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p=subprocess.Popen(cmd,cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE,pass_fds=tuple(fds),start_new_session=True)
    telemetry.attach(p)
    data={1:bytearray(),2:bytearray()}
    deadline=time.monotonic()+timeout
    def stop(sig):
        try:os.killpg(p.pid,sig)
        except ProcessLookupError:pass
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(p.stdout,selectors.EVENT_READ,1)
            sel.register(p.stderr,selectors.EVENT_READ,2)
            while sel.get_map() or p.poll() is None:
                if not authorized() or time.monotonic()>deadline:
                    raise SourceDenied("Native process interrupted by authorization, checkpoint or deadline")
                for key,_ in sel.select(.05):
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
