"""Constrained saved-image native engine candidate, Linux/amd64 only.

No device descriptors, runtime network, host mounts or privilege changes.
Requires an independently bounded dedicated private tmpfs and Landlock >=3.
Native outputs are never archive paths; callers receive bounded regular bytes.
No generic operator activation until isolated qualification is completed.
"""
import ctypes
import errno
import fcntl
import hashlib
import json
import mmap
from . import recovery_data
import os
from pathlib import Path
import platform
import resource
import re
import shutil
import socket
import stat
import sys
import tempfile
import time

from .devices import SourceDenied
from .native_process import run, NativeReleaseUnconfirmed
from .tool_engines import tool

# Pinned fork's Volume::fs_label tokens for independently recognized slices.
UNEARTH_LABELS={"ext2":"ext2/3/4","ext3":"ext2/3/4","hfs+":"HFS+","hfsx":"HFSX","ext4":"ext2/3/4","fat12":"Fat12","fat16":"Fat16",
                "fat32":"Fat32","exfat":"exFAT","ntfs":"NTFS"}
UNEARTH_COMMANDS=(*UNEARTH_LABELS,"ue_scan","ue_free","ue_lost","ue_image")
MAX_INPUT=128*1024**2
MAX_STAGE=256*1024**2
MAX_OUTPUT=16*1024**2
MAX_FILES=512
MAX_INODES=2048
STAGE=Path("/run/xel-recovery")
READ=1<<2
READ_DIR=1<<3
EXEC=1
WORK=sum(1<<n for n in (1,2,3,4,5,7,8,14))
class Ruleset(ctypes.Structure):
    _fields_=[("handled_access_fs",ctypes.c_uint64)]
class PathRule(ctypes.Structure):
    _pack_=1
    _fields_=[("allowed_access",ctypes.c_uint64),("parent_fd",ctypes.c_int32)]
class Compare(ctypes.Structure):
    _fields_=[("arg",ctypes.c_uint),("op",ctypes.c_uint),("a",ctypes.c_uint64),("b",ctypes.c_uint64)]

def _stage():
    if platform.machine()!="x86_64" or not STAGE.is_dir() or STAGE.is_symlink() or not os.path.ismount(STAGE):
        raise SourceDenied("Native recovery needs the dedicated bounded private tmpfs")
    st=STAGE.stat();v=os.statvfs(STAGE)
    # Require private ownership, restrictive mount flags and a direct tmpfs
    # mount (not an arbitrary bind or a larger shared application filesystem).
    mounts=Path("/proc/self/mountinfo").read_text().splitlines()
    found=[(line.split(" - ",1)[0].split()[3],line.split(" - ",1)[1].split()[0]) for line in mounts if line.split(" - ",1)[0].split()[4]==str(STAGE)]
    if (st.st_uid!=os.geteuid() or st.st_mode&0o077 or found!=[("/","tmpfs")] or
            not 0<v.f_blocks*v.f_frsize<=MAX_STAGE or not 0<v.f_files<=MAX_INODES or v.f_flag&14!=14):
        raise SourceDenied("Native recovery staging does not match the fixed private tmpfs contract")
    return STAGE

def available():
    try:
        _stage()
        libc=ctypes.CDLL(None,use_errno=True);libc.syscall.restype=ctypes.c_long
        return libc.syscall(444,None,0,1)>=3
    except (OSError,ValueError,SourceDenied):return False

def _landlock(inp,work,exe):
    if platform.machine()!="x86_64":raise SourceDenied("Unsupported native confinement architecture")
    libc=ctypes.CDLL(None,use_errno=True);libc.syscall.restype=ctypes.c_long
    abi=libc.syscall(444,None,0,1)
    if abi<3:raise SourceDenied("Native filesystem confinement unavailable (Landlock ABI >=3 required)")
    rules=Ruleset((1<<15)-1 | ((1<<15) if abi>=5 else 0))
    fd=libc.syscall(444,ctypes.byref(rules),ctypes.sizeof(rules),0)
    if fd<0:raise SourceDenied("Cannot establish native filesystem restrictions")
    def add(path,access):
        path=Path(path).resolve(strict=True)
        parent=os.open(path,os.O_PATH|os.O_CLOEXEC)
        try:
            if libc.syscall(445,fd,1,ctypes.byref(PathRule(access,parent)),0)<0:
                raise SourceDenied("Native filesystem rule refused")
        finally:os.close(parent)
    try:
        add(inp,READ);add(work,WORK)
        if exe:
            add(exe,READ|EXEC)
            for path in ("/usr/lib","/lib","/lib64","/usr/share/terminfo"):
                if Path(path).exists():add(path,READ|READ_DIR)
            loader=Path("/lib64/ld-linux-x86-64.so.2")
            if loader.exists():add(loader,READ|EXEC)
            if Path("/etc/ld.so.cache").exists():add("/etc/ld.so.cache",READ)
        if libc.prctl(38,1,0,0,0) or libc.syscall(446,fd,0)<0:
            raise SourceDenied("Native filesystem restriction could not be enforced")
    finally:os.close(fd)

def _seccomp(lib,imager=False):
    # No socket, fork/clone, ptrace, signal-other-process, mount, device
    # management, namespace, io_uring, chmod/chown, link or arbitrary ioctl.
    # Landlock confines path opens and filesystem mutation. Dynamic-loader
    # read-only library paths are explicitly permitted, never application state.
    lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
    lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint]
    lib.seccomp_rule_add_array.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint,ctypes.POINTER(Compare)]
    lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_release.argtypes=[ctypes.c_void_p]
    allow=0x7fff0000;ctx=lib.seccomp_init(0x00050000|errno.EPERM)
    if not ctx:raise SourceDenied("Cannot create native syscall filter")
    names="""read write readv writev pread64 pwrite64 close lseek fstat newfstatat statx stat lstat access faccessat faccessat2
    open openat getdents getdents64 readlink readlinkat getcwd chdir fchdir fadvise64 restart_syscall
    mkdir mkdirat unlink unlinkat rmdir rename renameat renameat2 ftruncate fsync fdatasync statfs fstatfs
    brk mmap mprotect munmap mremap madvise msync arch_prctl set_tid_address set_robust_list rseq futex
    rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack exit exit_group
    getpid gettid getppid getuid geteuid getgid getegid getgroups getrandom clock_gettime clock_nanosleep nanosleep gettimeofday time
    uname sysinfo sched_getaffinity getrlimit fcntl dup dup2 dup3 poll ppoll select pselect6 execve""".split()
    try:
        for name in names:
            nr=lib.seccomp_syscall_resolve_name(name.encode())
            if nr<0 or lib.seccomp_rule_add(ctx,allow,nr,0)<0:raise SourceDenied("Native syscall filter rule unavailable")
        # Only own prlimit and harmless terminal attribute/window queries.
        conditions=[("prlimit64",0,0),("ioctl",1,0x5401),("ioctl",1,0x5413)]
        # Rust File::try_lock on the private output. Closing the descriptor
        # releases it. No waiting, shared locks, mode changes or new paths.
        if imager:conditions.append(("flock",1,fcntl.LOCK_EX|fcntl.LOCK_NB))
        for name,arg,value in conditions:
            nr=lib.seccomp_syscall_resolve_name(name.encode());cmp=Compare(arg,4,value,0)
            if nr<0 or lib.seccomp_rule_add_array(ctx,allow,nr,1,ctypes.byref(cmp))<0:
                raise SourceDenied("Native syscall filter condition unavailable")
        if lib.seccomp_load(ctx)<0:raise SourceDenied("Native syscall filter enforcement failed")
    finally:lib.seccomp_release(ctx)

def scan_options(types="",nested=False):
    if (type(types) is not str or (types and not re.fullmatch(r"[a-zA-Z0-9_+.-]+(?:,[a-zA-Z0-9_+.-]+)*",types))
            or types.startswith("-") or type(nested) is not bool):
        raise SourceDenied("Use comma-separated extensions or categories")
    return types,nested


def supports_mail(exe):
    # TestDisk 7.1 has no such parser. An unknown fileopt token silently
    # stops its command parser before it reaches "search".
    with open(exe,"rb") as binary:
        return b"dovecot\0" in binary.read()


def _child(kind,inp,work,mode,*broker_args):
    root=_stage()
    inp,work=Path(inp),Path(work)
    external=work.parent!=inp.parent
    if inp.parent.parent!=root or inp.name!="input.dd" or work.name!="out":
        raise SourceDenied("Invalid private recovery stage")
    if external:
        # The parent records its exact fresh output directory in the locked
        # private mount, outside the tool's allowlist. Check before Landlock.
        marker=inp.parent/"stage"
        if (kind not in ("photorec","unearth") or work.resolve()!=work or work!=Path.cwd()
                or marker.is_symlink() or marker.read_text()!=str(work)
                or work.stat().st_uid!=os.geteuid() or work.stat().st_mode&0o077):
            raise SourceDenied("Invalid private recovery output directory")
    mail=mode in ("whole-mail","free-mail","continuous-mail")
    if mail:
        if kind!="photorec":raise SourceDenied("Invalid compatibility scan")
        mode=mode.removesuffix("-mail")
    if mode=="continuous":
        if kind!="photorec" or not external:raise SourceDenied("Invalid continuous PhotoRec stage")
        inp=work.parent/"source.dd"
        if inp.stat().st_nlink!=1 or inp.stat().st_uid!=os.geteuid():
            raise SourceDenied("Unsafe private source")
        mode="whole"
    if inp.is_symlink() or work.is_symlink() or not stat.S_ISREG(inp.stat().st_mode) or not work.is_dir():
        raise SourceDenied("Invalid private recovery stage entry")
    if kind not in ("photorec","testdisk","probe","unearth") or mode not in ("whole","free","layout","probe",*UNEARTH_COMMANDS):
        raise SourceDenied("Invalid fixed native command")
    refs=();inspection=False;broker_size=None
    if kind=="unearth":
        from .unearth_recovery import pinned_tool, options
        if mode not in UNEARTH_COMMANDS or len(broker_args) not in (1,2):
            raise SourceDenied("Invalid fixed Unearth worker arguments")
        if len(broker_args[0])>65536:
            raise SourceDenied("Unearth options exceed bound")
        raw=json.loads(broker_args[0])
        if type(raw) is not list or len(raw) not in (2,4,6):
            raise SourceDenied("Invalid Unearth options")
        refs,inspection=options(*raw[:2])
        types,nested=scan_options(*raw[2:4])
        if mode!="ext4" and (refs or inspection):
            raise SourceDenied("Inspection and reference files require ext4")
        if len(broker_args)==2:
            broker_size=broker_args[1]
            if not broker_size.isascii() or not broker_size.isdecimal():
                raise SourceDenied("Invalid fixed recovery broker size")
        exe=pinned_tool()
    else:
        if broker_args:raise SourceDenied("Unexpected native worker arguments")
        exe=tool(kind) if kind!="probe" else None
    with_mail=kind=="photorec" and supports_mail(exe)
    lib=ctypes.CDLL("libseccomp.so.2")
    if not external:resource.setrlimit(resource.RLIMIT_CPU,(60,60))
    _landlock(inp,work,exe);_seccomp(lib,kind=="unearth" and mode=="ue_image")
    if kind=="probe":
        outside=inp.parent/"outside"
        def denied(f):
            try:f();return False
            except OSError as exc:return exc.errno in (errno.EACCES,errno.EPERM)
        def opening(path,flags):os.close(os.open(path,flags))
        def fork_probe():
            pid=os.fork()
            if pid==0:os._exit(3)
            os.waitpid(pid,0)
        checks={"read_input":inp.read_bytes()==b"known",
                "input_write_denied":denied(lambda:opening(inp,os.O_WRONLY)),
                "input_truncate_denied":denied(lambda:opening(inp,os.O_WRONLY|os.O_TRUNC)),
                "outside_read_denied":denied(lambda:opening(outside,os.O_RDONLY)),
                "socket_denied":denied(lambda:socket.socket()),
                "fork_denied":denied(fork_probe),
                "other_exec_denied":denied(lambda:os.execv("/usr/bin/true",["true"])),
                "outside_write_denied":denied(lambda:opening(outside,os.O_WRONLY))}
        p=work/"candidate";p.write_bytes(b"candidate");checks["staging_write"]=p.read_bytes()==b"candidate"
        print(json.dumps(checks),flush=True);return 0 if all(checks.values()) else 2
    if kind=="testdisk" and mode=="layout":
        args=[exe,"/debug","/log","/cmd",str(inp),"partition_i386,analyze,search"]
    elif kind=="photorec" and mode in ("whole","free"):
        options="options,keep_corrupted_file_no,fileopt,everything,enable"
        # Zero-filled regions trigger the weak Dovecot header and shadow
        # adjacent real headers. Never let it compete with other detectors.
        if with_mail:options+=",dovecot,disable"
        if mail:
            if not with_mail:raise SourceDenied("PhotoRec has no Dovecot detector")
            options="options,keep_corrupted_file_no,fileopt,everything,disable,dovecot,enable"
        fixed=("partition_none,"+options+",wholespace,search" if mode=="whole" else
               "partition_i386,"+options+",1,freespace,search")
        args=[exe,"/log","/d",str(work/"carved"),"/cmd",str(inp),fixed]
    elif kind=="unearth" and mode in ("ue_scan","ue_free","ue_lost","ue_image"):
        if not broker_size:raise SourceDenied("A supervised source is required")
        if mode=="ue_lost":
            args=[exe,"info","broker","--scan","--json"]
        elif mode=="ue_image":
            sector,retries=raw[4:]
            if sector not in (512,4096) or type(retries) is not int or retries<0:
                raise SourceDenied("Invalid imaging geometry or retries")
            args=[exe,"image","media",str(work/"copy.img"),"--quiet","--sector-size",str(sector),
                  "--retry-bad",str(retries)]
        else:
            args=[exe,"scan","broker","--dry-run","--quiet","--output",str(work/"named"),
                  "--report",str(work/"report.json")]
            if mode=="ue_free":args.append("--unallocated")
            if nested:args.append("--allow-nested")
            if types:args.extend(["--type",types])
        args.extend(["--broker-size",broker_size])
    elif kind=="unearth" and mode in UNEARTH_LABELS:
        args=[exe,"undelete","broker" if broker_size else str(inp),"--offset","0","--output",str(work/"named"),
              "--report",str(work/"report.json")]
        if refs:
            args.append("--correlate-missing-text")
            args.extend("--correlation-reference="+ref for ref in refs)
        if inspection:args.append("--export-unverified-ext4")
        if broker_size:args.extend(["--broker-size",broker_size])
    else:raise SourceDenied("Invalid native command and mode")
    os.execv(exe,args)

def fat16_layout(text,total):
    """Fixed TestDisk Intel/missing-table FAT16 candidate, no guessed CHS."""
    geometry={(int(h),int(s)) for h,s in re.findall(r"\bCHS\s+\d+\s+(\d+)\s+(\d+)",text)}
    if len(geometry)!=1:raise SourceDenied("TestDisk geometry unavailable or ambiguous")
    heads,sectors=next(iter(geometry))
    if not 1<=heads<=255 or not 1<=sectors<=63:raise SourceDenied("Invalid TestDisk geometry")
    candidates=set()
    for line in text.splitlines():
        m=re.fullmatch(r"\s*[>*PDL E-]*(?:\d+\s+[PDL E*]\s+)?FAT16(?:\s+(?:[<>]32M|LBA))?\s+([0-9 ]+)(?:\s*\[.*\])?\s*",line)
        if not m:continue
        fields=list(map(int,m[1].split()))
        if len(fields)==3 and (heads,sectors)==(1,1):start,end,count=fields
        elif len(fields)==7:
            c,h,s,c2,h2,s2,count=fields
            if h>=heads or h2>=heads or not 1<=s<=sectors or not 1<=s2<=sectors:continue
            start=(c*heads+h)*sectors+s-1;end=(c2*heads+h2)*sectors+s2-1
        else:continue
        if start>0 and count>0 and end-start+1==count and end<total:candidates.add((start,count))
    if len(candidates)!=1:raise SourceDenied("TestDisk FAT16 layout absent or ambiguous")
    return next(iter(candidates))

def candidate_suffix(ext):
    # A generated output name may only use a plain suffix. Never render
    # scripts or HTML as active content based on a carver's filename.
    return isinstance(ext,str) and re.fullmatch(r"\.[a-z0-9][a-z0-9_+-]*",ext) is not None

def _outputs(work,mode,*,on_batch=None):
    for p in work.iterdir():
        st=p.lstat()
        if stat.S_ISDIR(st.st_mode) and p.name.startswith("carved.") and mode!="layout":
            for child in p.iterdir():
                c=child.lstat()
                if not stat.S_ISREG(c.st_mode) or c.st_nlink!=1:raise SourceDenied("Unsafe nested native artifact")
        elif not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
            raise SourceDenied("Unsafe native staging entry")
    if mode=="layout":
        p=work/"testdisk.log"
        if not p.exists():raise SourceDenied("No bounded TestDisk discovery log")
        return _read_regular(p,2*1024**2).decode("utf-8","replace")
    results=[];total=0
    for folder in work.iterdir():
        if not folder.name.startswith("carved."):continue
        if folder.is_symlink() or not folder.is_dir():raise SourceDenied("Unsafe native staging folder")
        for p in folder.iterdir():
            # PhotoRec's own XML report is neither user data nor a candidate.
            # Count its inode, never parse or publish it.
            if p.name=="report.xml":continue
            ext=p.suffix.lower()
            if not candidate_suffix(ext):raise SourceDenied("Unsafe staged extension")
            # A working batch and a single file are different limits. Never
            # truncate a candidate to fill the previous batch. Validate its
            # descriptor again on open, even after the staging tree preflight.
            if len(results)>=MAX_FILES or total+p.lstat().st_size>MAX_OUTPUT:
                if results and on_batch is not None:
                    on_batch(results)
                    results=[];total=0

            data=_read_regular(p,None)
            # Pure padding (exactly 80 KiB of zeroes) fails Dovecot's
            # second header check even when PhotoRec emits a partial file.
            if ext==".dovecot" and not recovery_data.nonzero(data):continue
            headers={".pdf":b"%PDF-",".png":b"\x89PNG\r\n\x1a\n",".jpg":b"\xff\xd8\xff",".jpeg":b"\xff\xd8\xff"}
            if not data or (ext in headers and data[:len(headers[ext])]!=headers[ext]):raise SourceDenied("Native candidate signature does not match the allowed extension")
            total+=len(data);results.append((ext,data))
    return results

def _read_regular(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
            raise SourceDenied("Unsafe native output. Expected a regular file with one link.")
        if limit is not None and not 0<=st.st_size<=limit:
            raise SourceDenied(f"Native output size {st.st_size} bytes exceeds the available {limit} bytes.")
        # Tools have exited and lost access before a read-only mapping is
        # opened. The mapping survives unlinking the private staging tree.
        if limit is None and st.st_size>recovery_data.UNIT and recovery_data.private_root() is not None:
            return mmap.mmap(fd,0,access=mmap.ACCESS_READ)
        chunks=bytearray()
        while len(chunks)<=st.st_size:
            b=os.read(fd,min(1048576,st.st_size+1-len(chunks)))
            if not b:break
            chunks.extend(b)
        end=os.fstat(fd)
        if len(chunks)!=st.st_size or (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_nlink)!=(end.st_dev,end.st_ino,end.st_size,end.st_mtime_ns,end.st_ctime_ns,end.st_nlink):
            raise SourceDenied("Native candidate changed during read")
        return bytes(chunks)
    finally:os.close(fd)

def execute(kind,data,mode,authorized=lambda:True,*,references=(),inspection=False,on_batch=None):
    """Fixed bounded detached staging, return validated bytes, not paths."""
    if type(data) is not bytes or not 0<len(data)<=MAX_INPUT or (kind!="probe" and len(data)%512):
        raise SourceDenied("Native detached recovery input exceeds supported size or geometry")
    return _execute(kind,data,mode,authorized,references=references,inspection=inspection,on_batch=on_batch)


def execute_unearth_stream(source,slice_,authorized,*,filesystem="ext4",references=(),inspection=False):
    """Supervise a verified image or active read-only drive. Never pass its descriptor."""
    from . import native_reader, verified_image
    if (type(source) not in (verified_image.VerifiedImage,native_reader.AuthorityStream) or type(slice_) is not native_reader.Slice
            or slice_.sector not in (512,4096) or slice_.start<0 or slice_.start%slice_.sector
            or slice_.length<=0 or slice_.length%slice_.sector or slice_.start+slice_.length>source.size):
        raise SourceDenied("Unearth broker requires an exact authorized source slice")
    source.check()
    class RelativeSource:
        def read(self,offset,length):
            if not authorized():raise SourceDenied("Recovery access revoked")
            return source.read(slice_.start+offset,length)
    parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
    try:
        channel=native_reader.ReadChannel(parent,RelativeSource(),native_reader.Slice(0,slice_.length,512))
        result=_execute("unearth",b"known",filesystem,authorized,(channel,child,slice_.length),references=references,inspection=inspection)
        source.check()
        return result
    finally:
        parent.close();child.close()


def supervised(read,size,mode,authorized,*,types="",nested=False,on_batch=None,sector=512,retries=1):
    """Pass only a checked read channel. The native process has no device access."""
    from . import native_reader
    if mode not in ("ue_scan","ue_free","ue_lost","ue_image") or size<=0 or size%512:
        raise SourceDenied("Unsupported supervised operation or geometry")
    class Relative:
        def read(self,offset,length):
            if not authorized():raise SourceDenied("Source permission changed")
            return read(offset,length)
    parent,child=socket.socketpair()
    try:
        channel=native_reader.ReadChannel(parent,Relative(),native_reader.Slice(0,size))
        channel.media=mode=="ue_image"
        return _execute("unearth",b"known",mode,authorized,(channel,child,size),on_batch=on_batch,
                        scan_args=(*scan_options(types,nested),sector,retries))
    finally:
        parent.close()
        child.close()


class StagingSpace(SourceDenied):
    pass


def stage_source(path,read,size,authorized):
    """Build a single seekable private view from grant-checked reads."""
    if size<=0 or size%512:raise SourceDenied("Invalid source geometry")
    if shutil.disk_usage(path.parent).free<size:
        raise StagingSpace("Continuous PhotoRec needs additional private storage")
    try:
        with path.open("xb") as f:
            os.fchmod(f.fileno(),0o400)
            for pos in range(0,size,1048576):
                if not authorized():raise SourceDenied("Source permission changed")
                n=min(size-pos,1048576)
                data=read(pos,n)
                if len(data)!=n:raise SourceDenied("Short source read")
                if data==bytes(n):f.seek(n,1)
                elif f.write(data)!=n:raise SourceDenied("Short private write")
            f.truncate(size)
            f.flush()
            os.fsync(f.fileno())
    except OSError as exc:
        if exc.errno in (errno.EDQUOT,errno.ENOSPC):
            raise StagingSpace("Insufficient private PhotoRec storage") from exc
        raise


def continuous_available():
    try:
        _stage()
        return recovery_data.private_root() is not None
    except (OSError,ValueError,SourceDenied):return False


def continuous(read,size,authorized,on_batch):
    return _execute("photorec",b"known","continuous",authorized,copy_source=(read,size),on_batch=on_batch)


def _execute(kind,data,mode,authorized,broker=None,*,references=(),inspection=False,on_batch=None,scan_args=(),copy_source=None):
    if not authorized():raise SourceDenied("Saved image authorization changed")
    if kind=="unearth":
        from . import unearth_recovery
        if mode not in UNEARTH_COMMANDS or not unearth_recovery.available():
            raise SourceDenied("Experimental pinned Unearth worker is unavailable")
        references,inspection=unearth_recovery.options(references,inspection)
    elif references or inspection is not False:
        raise SourceDenied("Unearth options only apply to Unearth")
    root=_stage()
    if kind not in ("probe","unearth"):tool(kind)  # parent-side packaged executable check too
    lock=os.open(root/"lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        st=os.fstat(lock)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:raise SourceDenied("Unsafe recovery stage lock")
        while True:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if not authorized():raise SourceDenied("Cancelled while waiting for the native worker")
                time.sleep(.1)
        # An active job owns a locked directory. A leftover directory without
        # an owner means a prior worker was interrupted before release.
        if (root/"quarantine").exists():
            raise SourceDenied("Prior native staging is retained for isolated runtime review")
        for prior in root.glob("job-*"):
            fd=os.open(prior,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
            try:
                try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:continue
                raise SourceDenied("Prior native staging is retained for isolated runtime review")
            finally:os.close(fd)
        job=Path(tempfile.mkdtemp(prefix="job-",dir=root))
        lease=os.open(job,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY|os.O_CLOEXEC)
        fcntl.flock(lease,fcntl.LOCK_EX)
        # Disk-backed jobs own separate private stages. Serialize only the
        # legacy, shared tmpfs-backed jobs to avoid competing for its space.
        if recovery_data.private_root() and kind in ("photorec","unearth"):
            fcntl.flock(lock,fcntl.LOCK_UN)
        release_confirmed=True
        disk=None
        try:
            inp=job/"input.dd"
            state=recovery_data.private_root()
            if state is not None and kind in ("photorec","unearth"):
                from .db import prepare_state
                disk=Path(tempfile.mkdtemp(prefix=".recovery-",dir=prepare_state(state))).resolve()
                (job/"stage").write_text(str(disk/"out"))
            work=(disk or job)/"out"
            work.mkdir(mode=0o700)
            output_limit=None if disk else MAX_STAGE
            if copy_source:
                if not disk or mode!="continuous":raise StagingSpace("Private staging unavailable")
                spool=disk/"source.dd"
                stage_source(spool,*copy_source,authorized)
                stamp=spool.stat()
            inp.write_bytes(data);inp.chmod(0o400)
            if kind=="probe":(job/"outside").write_bytes(b"outside")
            try:
                argv=[sys.executable,"-m","xel_importer.native_recovery","--child",kind,str(inp),str(work),mode]
                if kind=="unearth":argv.append(json.dumps([references,inspection,*scan_args],ensure_ascii=False))
                if broker:
                    channel,child,size=broker
                    argv.append(str(size))
                    out=run(argv,[],work,authorized,timeout=90,limit=2*1024**2,
                            file_limit=output_limit,broker=channel,broker_child=child)
                else:
                    out=run(argv,[],work,authorized,timeout=90,limit=2*1024**2,
                            file_limit=output_limit if kind in ("unearth","photorec") else MAX_OUTPUT)
            except NativeReleaseUnconfirmed:
                release_confirmed=False
                # Retain this stage and refuse all later work until isolated
                # runtime teardown/review; never recycle uncertain capacity.
                (root/"quarantine").touch(exist_ok=True)
                raise
            if copy_source:
                st=spool.stat(follow_symlinks=False)
                if not os.path.samestat(st,stamp) or (st.st_size,st.st_ctime_ns)!=(stamp.st_size,stamp.st_ctime_ns):
                    raise SourceDenied("Private PhotoRec source changed")
            if hashlib.sha256(_read_regular(inp,MAX_INPUT)).digest()!=hashlib.sha256(data).digest():
                raise SourceDenied("Native input changed")
            if not authorized():raise SourceDenied("Saved image authorization changed")
            if kind=="unearth":
                from . import unearth_recovery
                if mode=="ue_lost":
                    try:
                        return json.loads(out,object_pairs_hook=unearth_recovery._strict_object)["scan"]
                    except (ValueError,TypeError,KeyError) as exc:
                        raise SourceDenied("Unexpected lost-volume report") from exc
                if mode=="ue_image":
                    payload=_read_regular(work/"copy.img",size)
                    if len(payload)!=size:raise SourceDenied("Incomplete Unearth image segment")
                    return payload
                if mode in ("ue_scan","ue_free"):
                    return unearth_recovery.signatures(work/"report.json",size,channel.source.read,on_batch)
                return unearth_recovery.outputs(work,filesystem=mode,references=references,inspection=inspection)
            def publish(batch):
                if not authorized():raise SourceDenied("Saved image authorization changed")
                on_batch(batch)
            if kind=="probe":return json.loads(out)
            emit=publish if on_batch is not None else None
            results=_outputs(work,mode,on_batch=emit)
            if kind!="photorec" or not supports_mail(tool("photorec")):return results
            if not copy_source and bytes(81920) not in data:return results
            if not authorized():raise SourceDenied("PhotoRec source changed")
            # The first process has exited. Preserve the existing grant and
            # seekable input across the isolated second pass. Its candidates
            # cannot overwrite or interrupt any first-pass discovery.
            if emit and results:
                emit(results)
                results=[]
            shutil.rmtree(work)
            work.mkdir(mode=0o700)
            try:
                run([*argv[:-1],mode+"-mail"],[],work,authorized,timeout=90,limit=2*1024**2,file_limit=output_limit)
            except NativeReleaseUnconfirmed:
                release_confirmed=False
                (root/"quarantine").touch(exist_ok=True)
                raise
            if copy_source:
                after=spool.stat(follow_symlinks=False)
                if not os.path.samestat(after,stamp) or after.st_ctime_ns!=stamp.st_ctime_ns:
                    raise SourceDenied("Private PhotoRec source changed")
            if not authorized() or _read_regular(inp,MAX_INPUT)!=data:raise SourceDenied("PhotoRec source changed")
            return results+_outputs(work,mode,on_batch=emit)
        finally:
            try:
                if release_confirmed:
                    if disk:shutil.rmtree(disk)
                    fcntl.flock(lock,fcntl.LOCK_EX)
                    shutil.rmtree(job)
            finally:os.close(lease)
    finally:os.close(lock)

if __name__=="__main__":
    if len(sys.argv) not in (6,7,8) or sys.argv[1]!="--child":raise SystemExit(2)
    raise SystemExit(_child(*sys.argv[2:]))
