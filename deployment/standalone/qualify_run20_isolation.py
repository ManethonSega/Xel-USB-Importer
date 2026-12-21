"""Test-only Landlock filesystem capability diagnostic, never a runtime grant.

Execute inside the current detached package container with no capabilities,
network, host devices or mounts. No source media or native parser is passed.
ABI >= 3 is essential to control truncation. Per-process network/syscall and
total staging limits need separate qualification even if this probe succeeds.
"""
import ctypes
import errno
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

class Ruleset(ctypes.Structure):
    _fields_=[("handled_access_fs",ctypes.c_uint64)]

class PathRule(ctypes.Structure):
    _pack_=1
    _fields_=[("allowed_access",ctypes.c_uint64),("parent_fd",ctypes.c_int32)]

def probe(input_path,work,outside):
    if platform.machine()!="x86_64":
        return {"state":"blocked","detail":"Probe syscall contract is x86_64 only"}
    libc=ctypes.CDLL(None,use_errno=True)
    libc.syscall.restype=ctypes.c_long
    abi=libc.syscall(444,None,0,1)
    if abi<3:return {"state":"blocked","abi":abi,"errno":ctypes.get_errno(),"detail":"Landlock ABI >=3 required"}
    handled=(1<<15)-1
    rules=Ruleset(handled)
    fd=libc.syscall(444,ctypes.byref(rules),ctypes.sizeof(rules),0)
    if fd<0:return {"state":"blocked","abi":abi,"errno":ctypes.get_errno(),"detail":"Ruleset creation refused"}
    def add(path,access):
        parent=os.open(path,os.O_PATH|os.O_CLOEXEC)
        try:
            if libc.syscall(445,fd,1,ctypes.byref(PathRule(access,parent)),0)<0:
                raise OSError(ctypes.get_errno(),"Landlock rule refused")
        finally:os.close(parent)
    try:
        # READ_FILE only on input. Read/write/create regular directories and
        # files only under private work; no execute, link to outside or device.
        add(input_path,1<<2)
        allowed=sum(1<<n for n in (1,2,3,4,5,7,8,14))
        add(work,allowed)
        if libc.prctl(38,1,0,0,0) or libc.syscall(446,fd,0)<0:
            raise OSError(ctypes.get_errno(),"Landlock restriction refused")
    except OSError as exc:return {"state":"blocked","abi":abi,"errno":exc.errno,"detail":str(exc)}
    finally:os.close(fd)
    def denied(path,flags):
        try:
            f=os.open(path,flags);os.close(f)
            return False
        except OSError as exc:return exc.errno in (errno.EACCES,errno.EPERM)
    tests={"input_read":Path(input_path).read_bytes()==b"known",
           "input_write_denied":denied(input_path,os.O_WRONLY),
           "input_truncate_denied":denied(input_path,os.O_WRONLY|os.O_TRUNC),
           "outside_read_denied":denied(outside,os.O_RDONLY)}
    try:
        p=Path(work)/"candidate";p.write_bytes(b"candidate");tests["work_write"]=p.read_bytes()==b"candidate"
    except OSError:tests["work_write"]=False
    return {"state":"filesystem capability observed" if all(tests.values()) else "failed","abi":abi,"tests":tests,
            "note":"Not a qualified generic native parser sandbox"}

def main():
    if len(sys.argv)==5 and sys.argv[1]=="--child":
        print(json.dumps(probe(*sys.argv[2:])))
        return 0
    with tempfile.TemporaryDirectory(prefix="xel-landlock-probe-") as temp:
        t=Path(temp);inp=t/"input";outside=t/"outside";work=t/"work"
        inp.write_bytes(b"known");outside.write_bytes(b"known");work.mkdir()
        child=subprocess.run([sys.executable,__file__,"--child",str(inp),str(work),str(outside)],
                             capture_output=True,text=True,timeout=10)
        if child.returncode:
            print(json.dumps({"state":"blocked","detail":"Child probe did not complete","stderr":child.stderr[-2048:]}))
            return 0
        result=json.loads(child.stdout)
        result["input_unchanged"]=inp.read_bytes()==b"known"
        print(json.dumps(result))
        return 0 if result["input_unchanged"] else 2

if __name__=="__main__":
    raise SystemExit(main())
