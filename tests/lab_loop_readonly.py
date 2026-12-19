"""Opt-in disposable Linux runner check, not a physical USB test.

Invoke only on a dedicated ephemeral CI runner. Create a fresh private file,
attach one disposable loop and set its kernel read-only flag and verify its exact backing path before opening or
detaching. Never accept device paths from arguments or inspect existing disks.
"""
import errno
import json
import sys
import threading
import time
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import signal
import subprocess
import tempfile

from xel_importer.c_source import BlockIdentity,verify_fd,verify_identity,protect_fd,SourceDenied,LeaseChecks
from xel_importer.protected_worker import ProtectedWorker
from xel_importer.c_authority import Authority,AuthorityConfig,Destination,Server


def broker_lab(directory, path, record, payload):
    """Real Unix client UID, real worker UID, real exclusive loop FD.
    Only the inventory, guest prerequisite, local ticket and SMB hint are lab
    inputs. The device is the loop created and checked by main, never USB.
    """
    class Inventory:
        def scan(self):return [record]
    class Monitor:
        def changed(self):return False
    config=AuthorityConfig(65534,65534,65533,65533,(Destination("lab","/mnt/lab","//lab/archive",(1,)),))
    ticket={}
    def factory(r,checks,timeout,**credentials):
        if not checks(r).allowed():raise SourceDenied("Lab policy denied")
        fd=os.open(path,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        try:return ProtectedWorker(fd,r,checks,timeout,lab_stderr=True,**credentials)
        finally:os.close(fd)
    authority=Authority(config,Inventory(),Monitor(),guard=lambda:True,policy_current=lambda:True,
                        ticket=lambda:ticket,destination=lambda *args:True,worker_factory=factory)
    cid=authority.status()["sources"][0]["connection"]
    ticket.update(connection=cid,job="lab",operator=1,destination="lab",expires=time.time()+180)
    directory=Path(directory);directory.chmod(0o711)
    sock=directory/"authority.sock"
    server=Server(sock,authority)
    os.chown(sock,0,65534);sock.chmod(0o660)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    client_code=r"""
import base64, json, socket, sys, hashlib
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as c:
 c.settimeout(15);c.connect(sys.argv[1])
 with c.makefile("rwb") as s:
  def ask(req):
   s.write(json.dumps(req).encode()+b"\n");s.flush()
   return json.loads(s.readline())
  assert ask({"op":"acquire","connection":sys.argv[2],"job":"lab","operator":1,"destination":"lab"})["ok"]
  data=base64.b64decode(ask({"op":"read","offset":19,"length":4096})["data"],validate=True)
  print(hashlib.sha256(data).hexdigest(),flush=True)
  input()
  assert ask({"op":"read","offset":0,"length":512})["ok"] is False
"""
    client=None
    try:
        client=subprocess.Popen([sys.executable,"-c",client_code,str(sock),cid],user=65534,group=65534,extra_groups=[],
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        import select
        assert select.select([client.stdout],[],[],20)[0],"Authority client timed out"
        line=client.stdout.readline().strip()
        assert line==hashlib.sha256(payload[19:4115]).hexdigest(),line
        worker=authority.leases[cid]
        # All FD ownership is in the worker after factory returned.
        assert worker and not worker.released
        ticket.clear()
        assert worker.wait_released(5),"Idle revoke did not release broker worker"
        _,err=client.communicate("\n",timeout=20)
        assert client.returncode==0,err
        for _ in range(50):
            if not authority.leases:break
            time.sleep(.02)
        assert not authority.leases
        fd=os.open(path,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        try:verify_fd(fd,record)
        finally:os.close(fd)
        print("PASS: real peer-credential Unix broker, unprivileged worker, byte match, idle ticket revoke, exclusive FD reacquired")
    finally:
        if client is not None and client.poll() is None:client.kill();client.wait(timeout=5)
        authority.stop();server.shutdown();server.server_close();thread.join(2)
        sock.unlink(missing_ok=True)


def main():
    if os.geteuid()!=0 or not shutil.which("losetup"):
        print("BLOCKED: disposable loop setup requires isolated runner privileges and losetup")
        return
    with tempfile.TemporaryDirectory(prefix="xel-loop-lab-") as directory:
        file=Path(directory)/"source.bin"
        payload=(b"Xel disposable loop fixture\n"*4096)[:131072].ljust(131072,b"\0")
        assert len(payload)%512==0
        file.write_bytes(payload);file.chmod(0o600)
        original=hashlib.sha256(payload).hexdigest()
        result=subprocess.run(["losetup","--find","--show",str(file)],capture_output=True,text=True,timeout=10)
        if result.returncode:
            print("BLOCKED: runner cannot allocate a disposable loop")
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
            assert size==len(payload) and (sys/"ro").read_text().strip()=="0"
            record=BlockIdentity(node.name,str(sys.resolve()),(major,minor),seq,size,sector,
                                 "lab-only","Disposable loop","lab-only",(),True,True,"LAB_ONLY")
            st=node.lstat()
            assert stat.S_ISBLK(st.st_mode) and (os.major(st.st_rdev),os.minor(st.st_rdev))==(major,minor)
            fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
            verify_identity(fd,record)
            protect_fd(fd,record)
            verify_fd(fd,record)
            assert (sys/"ro").read_text().strip()=="1"
            print("PASS: one-way kernel BLKROSET on an exclusively held disposable loop; verified identity and read-only state")
            # A second independent O_EXCL opener must not acquire the exact
            # same disposable device while the first holder is active.
            try:duplicate=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
            except OSError as exc:assert exc.errno==errno.EBUSY
            else:
                os.close(duplicate)
                raise AssertionError("Independent exclusive holder unexpectedly acquired")
            assert os.pread(fd,size,0)==payload
            try:os.write(fd,b"test")
            except OSError as exc:assert exc.errno==errno.EBADF
            else:raise AssertionError("Readonly FD permitted write")
            wrong=BlockIdentity(**{**record.__dict__,"diskseq":seq+1})
            try:verify_fd(fd,wrong)
            except SourceDenied:pass
            else:raise AssertionError("Incorrect diskseq accepted")
            for i in range(5):
                gates=[True]*5;gates[i]=False
                try:ProtectedWorker(fd,record,lambda r:LeaseChecks(*gates))
                except SourceDenied:pass
                else:raise AssertionError("Independent worker gate ignored")
            gates=[True]*5
            worker=ProtectedWorker(fd,record,lambda r:LeaseChecks(*gates))
            # The controlled worker now independently owns its inherited read-only FD.
            try:
                assert worker.read(19,4096)==payload[19:4115]
                gates[3]=False
                try:worker.read(0,512)
                except SourceDenied:pass
                else:raise AssertionError("Revoked destination permitted read")
                assert worker.released
            finally:worker.close()
            calls=[0]
            def during_read(r):
                calls[0]+=1
                return LeaseChecks(True,True,True,calls[0]<5,True)
            worker=ProtectedWorker(fd,record,during_read)
            try:
                try:worker.read(0,512)
                except SourceDenied:pass
                else:raise AssertionError("In-flight process returned bytes after revoked authority")
                assert worker.released
            finally:worker.close()
            gates=[True]*5
            worker=ProtectedWorker(fd,record,lambda r:LeaseChecks(*gates))
            try:
                assert worker.read(0,512)==payload[:512]
                gates[2]=False
                assert worker.wait_released(5),"Idle revoke did not reap worker"
                assert worker.released
                try:worker.read(0,512)
                except SourceDenied:pass
                else:raise AssertionError("Idle-revoked lease returned bytes")
            finally:worker.close()
            worker=ProtectedWorker(fd,record,lambda r:LeaseChecks(True,True,True,True,True))
            try:
                worker.process.send_signal(signal.SIGKILL)
                assert worker.wait_released(5),"Unexpected worker death not observed/reaped"
                assert worker.released
            finally:worker.close()
            worker=ProtectedWorker(fd,record,lambda r:LeaseChecks(True,True,True,True,True),worker_uid=65534,worker_gid=65534,lab_stderr=True)
            try:
                assert worker.read(0,512)==payload[:512]
                assert (Path("/proc")/str(worker.process.pid)/"status").read_text().split("Uid:")[1].splitlines()[0].split()==["65534"]*4
            finally:worker.close()
            print("PASS: inherited read-only FD worker ran with unprivileged UID/GID")
            print("PASS: actual disposable loop through supervised process; independent gates, destination revocation and child reaped")
            print("PASS: duplicate exclusive open denied; idle grant revocation and unexpected worker death reaped; caller FD still separately owned")
            os.close(fd);fd=None
            broker_lab(directory,node,record,payload)
            assert hashlib.sha256(file.read_bytes()).hexdigest()==original
        finally:
            if fd is not None:os.close(fd)
            if owned():
                subprocess.run(["losetup","--detach",name],check=True,timeout=10)
            else:raise RuntimeError("Loop changed; refusing detach")
        print("PASS: actual disposable loop read-only kernel ioctls, bytes, denied write, stale generation and unchanged backing hash")


if __name__=="__main__":main()
