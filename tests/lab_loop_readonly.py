"""Opt-in disposable Linux runner check, not a physical USB test.

Invoke only on a dedicated ephemeral CI runner. Create a fresh private file,
attach one read-only loop and verify its exact backing path before opening or
detaching. Never accept device paths from arguments or inspect existing disks.
"""
import errno
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile

from xel_importer.c_source import BlockIdentity,verify_fd,SourceDenied


def main():
    if os.geteuid()!=0 or not shutil.which("losetup"):
        print("BLOCKED: disposable loop setup requires isolated runner privileges and losetup")
        return
    with tempfile.TemporaryDirectory(prefix="xel-loop-lab-") as directory:
        file=Path(directory)/"source.bin"
        payload=(b"Xel disposable loop fixture\n"*4096)[:131072].ljust(131072,b"\0")
        assert len(payload)%512==0
        file.write_bytes(payload)
        original=hashlib.sha256(payload).hexdigest()
        result=subprocess.run(["losetup","--find","--show","--read-only",str(file)],capture_output=True,text=True,timeout=10)
        if result.returncode:
            print("BLOCKED: runner cannot allocate a disposable read-only loop")
            return
        name=result.stdout.strip()
        if not re.fullmatch(r"/dev/loop[0-9]+",name):
            raise RuntimeError("Unexpected loop allocation; no device access or cleanup attempted")
        node=Path(name);sys=Path("/sys/class/block")/node.name
        def owned():
            return (sys/"loop/backing_file").read_text().strip()==str(file)
        if not owned():
            raise RuntimeError("Loop backing identity mismatch; no device access or cleanup attempted")
        fd=None
        try:
            seq=int((sys/"diskseq").read_text())
            major,minor=map(int,(sys/"dev").read_text().split(":"))
            size=int((sys/"size").read_text())*512
            sector=int((sys/"queue/logical_block_size").read_text())
            assert size==len(payload) and (sys/"ro").read_text().strip()=="1"
            record=BlockIdentity(node.name,str(sys.resolve()),(major,minor),seq,size,sector,
                                 "lab-only","Disposable loop","lab-only",(),True,True,"LAB_ONLY")
            st=node.lstat()
            assert stat.S_ISBLK(st.st_mode) and (os.major(st.st_rdev),os.minor(st.st_rdev))==(major,minor)
            fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
            verify_fd(fd,record)
            assert os.pread(fd,size,0)==payload
            try:os.write(fd,b"test")
            except OSError as exc:assert exc.errno==errno.EBADF
            else:raise AssertionError("Readonly FD permitted write")
            wrong=BlockIdentity(**{**record.__dict__,"diskseq":seq+1})
            try:verify_fd(fd,wrong)
            except SourceDenied:pass
            else:raise AssertionError("Incorrect diskseq accepted")
            assert hashlib.sha256(file.read_bytes()).hexdigest()==original
        finally:
            if fd is not None:os.close(fd)
            if owned():
                subprocess.run(["losetup","--detach",name],check=True,timeout=10)
            else:raise RuntimeError("Loop changed; refusing detach")
        print("PASS: actual disposable loop read-only kernel ioctls, bytes, denied write, stale generation and unchanged backing hash")


if __name__=="__main__":main()
