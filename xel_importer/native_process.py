"""Bounded subprocess supervision for fixed, trusted fixture CLIs.

Not a sandbox for hostile parsers. Arbitrary image traversal uses the seccomp
TSK reader instead. Parent-death protection and process-group reaping are
additional lifecycle controls, not physical-device authorization.
"""
import ctypes
import errno
import os
import resource
import selectors
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

from .devices import SourceDenied
from . import telemetry

class NativeReleaseUnconfirmed(SourceDenied):
    """Native process may still own inherited descriptors."""

def _launch():
    parent=int(sys.argv[1]);file_limit=int(sys.argv[2]);memory_limit=int(sys.argv[3]);confined=int(sys.argv[4])
    libc=ctypes.CDLL(None,use_errno=True)
    # Linux PR_SET_PDEATHSIG. Recheck parent to close fork/exec race.
    if libc.prctl(1,signal.SIGKILL,0,0,0) or os.getppid()!=parent:
        os._exit(125)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_AS,(memory_limit,)*2)
    if file_limit:resource.setrlimit(resource.RLIMIT_FSIZE,(file_limit,)*2)
    if confined:
        from .native_recovery import _landlock
        _landlock(sys.argv[5],Path.cwd(),sys.argv[6]);_media_seccomp()
    os.execv(sys.argv[6],sys.argv[6:])

def _media_seccomp():
    """Deny new network and host-control syscalls; Landlock owns path access."""
    lib=ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
    lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint]
    lib.seccomp_rule_add_array.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint,ctypes.c_void_p]
    lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_release.argtypes=[ctypes.c_void_p]
    ctx=lib.seccomp_init(0x7fff0000)
    if not ctx:raise SourceDenied("Cannot create media syscall filter")
    denied="""socket socketpair connect bind listen accept accept4 sendto recvfrom sendmsg recvmsg
    getsockname getpeername setsockopt getsockopt shutdown ptrace mount umount2 pivot_root chroot
    setns unshare bpf perf_event_open keyctl add_key request_key process_vm_readv process_vm_writev
    kexec_load init_module finit_module delete_module reboot io_uring_setup io_uring_enter io_uring_register
    fork vfork open_by_handle_at name_to_handle_at pidfd_open pidfd_getfd pidfd_send_signal
    userfaultfd kill rt_sigqueueinfo rt_tgsigqueueinfo chmod fchmod fchmodat chown fchown fchownat lchown""".split()
    try:
        for name in denied:
            nr=lib.seccomp_syscall_resolve_name(name.encode())
            if nr>=0 and lib.seccomp_rule_add(ctx,0x00050000|1,nr,0)<0:raise SourceDenied("Media syscall filter rule unavailable")
        # glibc tries clone3 first and falls back to clone only for ENOSYS. Return
        # that exact error so thread creation reaches the filtered clone rule.
        clone3=lib.seccomp_syscall_resolve_name(b"clone3")
        if clone3>=0 and lib.seccomp_rule_add(ctx,0x00050000|errno.ENOSYS,clone3,0)<0:
            raise SourceDenied("Media clone3 compatibility rule unavailable")
        class Compare(ctypes.Structure):
            _fields_=[("arg",ctypes.c_uint),("op",ctypes.c_uint),("datum_a",ctypes.c_uint64),("datum_b",ctypes.c_uint64)]
        clone=lib.seccomp_syscall_resolve_name(b"clone");compare=Compare(0,7,0x10000,0)
        if clone>=0 and lib.seccomp_rule_add_array(ctx,0x00050000|1,clone,1,ctypes.byref(compare))<0:
            raise SourceDenied("Media thread-only clone filter unavailable")
        if lib.seccomp_load(ctx)<0:raise SourceDenied("Media syscall filter enforcement failed")
    finally:lib.seccomp_release(ctx)

def run(argv,fds,work,authorized,timeout=90,limit=32*1024**2,graceful=False,file_limit=256*1024**2,*,memory_limit=768*1024**2,confinement_path=None,broker=None,broker_child=None,preview_output=None):
    """Stop when permission or deadline fails, return only after child exit.
    SIGINT for ddrescue offers a bounded opportunity to write its map.
    """
    if preview_output is not None and (confinement_path is None or
            os.path.basename(argv[0]) not in ("dcraw_emu","ffmpeg")):
        raise SourceDenied("Streaming requires a confined picture decoder")
    recovery=file_limit is None
    if recovery:
        # Only the fixed, separately confined recovery child can inherit
        # the OS file size limit. No generic caller gets a larger allowance.
        if (len(argv)<8 or argv[:4]!=[sys.executable,"-m","xel_importer.native_recovery","--child"]
                or argv[4] not in ("photorec","unearth") or fds or str(work)!=argv[6]):
            raise SourceDenied("Expected a confined recovery worker")
    elif type(file_limit) is not int or not 0<file_limit<2**63:raise SourceDenied("Native file limit outside qualification")
    if type(memory_limit) is not int or not 256*1024**2<=memory_limit<=2*1024**3:
        raise SourceDenied("Native memory limit outside qualification")
    if confinement_path is not None:
        confinement_path=Path(confinement_path)
        if not confinement_path.is_absolute() or confinement_path.is_symlink() or not stat.S_ISREG(confinement_path.stat().st_mode):
            raise SourceDenied("Invalid native confinement input")
    large_map=None
    if not recovery and file_limit>256*1024**2:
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
    if confinement_path is not None:env["TMPDIR"]=str(work)
    cmd=[sys.executable,"-m","xel_importer.native_process",str(os.getpid()),str(file_limit or 0),str(memory_limit),
         "1" if confinement_path else "0",str(confinement_path or "-"),*argv]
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
                nonlocal read_calls,read_bytes,deadline
                if recovery:
                    # For a progressing verified stream, use an inactivity
                    # deadline instead of a cumulative byte or time quota.
                    deadline=time.monotonic()+timeout
                    return
                read_calls+=1;read_bytes+=n
                if read_calls>1_000_000 or read_bytes>1024**3:
                    raise SourceDenied("Native broker read budget exceeded")
            last_io=None
            while sel.get_map() or p.poll() is None:
                if recovery and time.monotonic()>=deadline:
                    # PhotoRec works in a private file, without broker callbacks.
                    # An advancing I/O counter renews the inactivity deadline.
                    try:
                        counts=Path(f"/proc/{p.pid}/io").read_bytes()
                    except OSError:counts=None
                    if counts and counts!=last_io:
                        last_io=counts
                        deadline=time.monotonic()+timeout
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
                    if key.data==1 and preview_output is not None:
                        # Keep image bytes out of the diagnostics buffer. The
                        # parent owns the private file and checks every write.
                        if preview_output.write(chunk)!=len(chunk):
                            raise SourceDenied("Incomplete private preview write")
                        continue
                    if recovery and argv[4]=="photorec":
                        deadline=time.monotonic()+timeout
                        # PhotoRec writes its catalog to the private stage.
                        # Terminal repainting is never part of that catalog.
                        continue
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
