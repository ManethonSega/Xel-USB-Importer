"""D+ transport experiment: only sealed synthetic memfds, no hardware permissions."""
import array
import fcntl
import os
import socket
import subprocess
import sys

PAYLOAD = b"XEL synthetic probe\n" * 2048

def pass_fixture(helper, worker, approved_id):
    """Fixed command and fixture id. A private socketpair is the trust boundary."""
    if approved_id != "fixture":
        raise PermissionError("Unknown fixture")
    fd = os.memfd_create("xel-fixture", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        os.write(fd, PAYLOAD)
        # Some CPython builds omit the Linux constants. Values from linux/fcntl.h.
        seals = 0x0001 | 0x0002 | 0x0004 | 0x0008
        fcntl.fcntl(fd, getattr(fcntl, "F_ADD_SEALS", 1033), seals)
        if fcntl.fcntl(fd, getattr(fcntl, "F_GET_SEALS", 1034)) & seals != seals:
            raise RuntimeError("Kernel did not seal fixture")
        ro = os.open(f"/proc/self/fd/{fd}", os.O_RDONLY | os.O_CLOEXEC)
        try:
            helper.sendmsg([b"R"], [(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",[ro]))])
        finally:
            os.close(ro)
        msg, ancillary, flags, _ = worker.recvmsg(1,socket.CMSG_SPACE(array.array("i").itemsize),socket.MSG_CMSG_CLOEXEC)
        if msg!=b"R" or flags & socket.MSG_CTRUNC:
            raise RuntimeError("Descriptor transfer failed")
        for level,kind,data in ancillary:
            if level==socket.SOL_SOCKET and kind==socket.SCM_RIGHTS:
                got=array.array("i")
                got.frombytes(data)
                if len(got)==1:
                    return got[0]
                for descriptor in got:
                    os.close(descriptor)
        raise RuntimeError("No descriptor received")
    finally:
        os.close(fd)

def run_probe():
    helper,worker=socket.socketpair(socket.AF_UNIX,socket.SOCK_DGRAM)
    with helper,worker:
        fd=pass_fixture(helper,worker,"fixture")
        try:
            assert os.pread(fd,9,4)==PAYLOAD[4:13]
            try:
                os.write(fd,b"x")
            except OSError:
                pass
            else:
                raise RuntimeError("Write unexpectedly succeeded")
            child=subprocess.Popen([sys.executable,"-c",
                 "import os,sys,time; fd=int(sys.argv[1]); os.lseek(fd,4,0); assert os.read(fd,9)=="+repr(PAYLOAD[4:13])+"; print('seek OK',flush=True); input(); assert os.pread(fd,9,4)=="+repr(PAYLOAD[4:13])+"; print('still readable',flush=True); time.sleep(120)",str(fd)],
                 pass_fds=(fd,),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            try:
                assert child.stdout.readline().strip()=="seek OK"
                # A child still owns its descriptor after the parent's close.
                os.close(fd)
                fd=None
                assert child.poll() is None
                child.stdin.write("\n");child.stdin.flush()
                assert child.stdout.readline().strip()=="still readable"
            finally:
                child.terminate()
                child.wait(timeout=5)
                child.stdout.close();child.stdin.close()
            return "PASS: SCM_RIGHTS, inherited read-only seekable fd, worker termination"
        finally:
            if fd is not None:
                os.close(fd)
if __name__=="__main__":
    print(run_probe())
