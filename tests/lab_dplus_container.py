"""Isolated CI runner only. Allocates a NEW temporary read-only loop and maps
exactly that device into a nonroot OCI sidecar. Never accepts a device path,
never attaches a physical drive, never clears kernel protection.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import asdict


def run(argv, timeout=30, **kw):
    return subprocess.run(argv, check=True, capture_output=True, text=True, timeout=timeout, **kw).stdout.strip()


def write_json(path, value):
    tmp = path.with_suffix(".fresh")
    tmp.write_text(json.dumps(value))
    tmp.chmod(0o644)
    tmp.replace(path)


def request(sock, row):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(3)
        conn.connect(str(sock))
        _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        assert uid == 10002, uid
        with conn.makefile("rwb") as stream:
            stream.write(json.dumps(row).encode()+b"\n")
            stream.flush()
            return json.loads(stream.readline())


CLIENT = r"""
import base64, hashlib, json, socket, struct, sys
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
 conn.settimeout(15);conn.connect(sys.argv[1])
 assert struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]==10002
 with conn.makefile("rwb") as stream:
  def ask(row):
   stream.write(json.dumps(row).encode()+b"\n");stream.flush()
   data=stream.readline()
   return json.loads(data) if data else {}
  claim=json.loads(sys.argv[2]);claim.pop("expires")
  result=ask({"op":"acquire",**claim})
  if sys.argv[3]=="deny":
   assert result.get("ok") is False
  else:
   assert result["ok"],result
   data=base64.b64decode(ask({"op":"read","offset":19,"length":4096})["data"],validate=True)
   print(hashlib.sha256(data).hexdigest(),flush=True)
   input()
   if sys.argv[3]=="revoke":
    assert ask({"op":"read","offset":0,"length":1}).get("ok") is False
"""


def main(image):
    if os.getuid()!=0 or not shutil.which("docker") or not shutil.which("losetup"):
        raise RuntimeError("Dedicated privileged CI fixture allocator required")
    # No non-disposable block node on the command line.
    from xel_importer.c_source import BlockIdentity, verify_fd
    from xel_importer.c_authority import record_token
    with tempfile.TemporaryDirectory(prefix="xel-dplus-container-") as work:
        root=Path(work);root.chmod(0o755)
        backing=root/"source.bin"
        payload=(b"Xel restricted sidecar disposable bytes\n"*4096)[:131072].ljust(131072,b"\0")
        backing.write_bytes(payload);backing.chmod(0o600)
        digest=hashlib.sha256(payload).hexdigest()
        node=Path(run(["losetup","--find","--show","--read-only",str(backing)]))
        if not re.fullmatch(r"/dev/loop[0-9]+",str(node)):
            raise RuntimeError("Unexpected loop allocation, no cleanup attempted")
        sysfs=Path("/sys/class/block")/node.name
        def owned():
            return (sysfs/"loop/backing_file").read_text().strip()==str(backing)
        if not owned():
            raise RuntimeError("Unexpected loop backing, no device access or cleanup attempted")
        config=root/"config";config.mkdir(mode=0o755)
        runtime=root/"socket";runtime.mkdir(mode=0o750)
        os.chown(runtime,10002,10001)
        sock=runtime/"control.sock"
        fixture=root/"fixture.py";shutil.copyfile(Path(__file__).with_name("dplus_container_fixture.py"),fixture)
        fixture.chmod(0o644)
        active=None
        client=None
        def stop():
            nonlocal active
            if active is not None:
                subprocess.run(["docker","rm","-f",active],check=True,capture_output=True,timeout=30)
                active=None
            if sock.exists():
                # Exclusive test-owned directory; only after our container exits.
                assert stat.S_ISSOCK(sock.lstat().st_mode)
                sock.unlink()
        def start():
            nonlocal active
            name="xel-dplus-lab-"+uuid.uuid4().hex[:12]
            cmd=["docker","run","-d","--name",name,"--pull","never","--network","none",
                 "--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
                 "--pids-limit","32","--cpus","1","--memory","256m","--user","10002:10001",
                 "--group-add",str(node.stat().st_gid),
                 "--device",str(node)+":/dev/sdz:r",
                 "--mount",f"type=bind,src={config},dst=/etc/xel-dplus,readonly",
                 "--mount",f"type=bind,src={runtime},dst=/run/xel-dplus",
                 "--mount",f"type=bind,src={fixture},dst=/tmp/xel-dplus-fixture.py,readonly",
                 "--entrypoint","python",image,"/tmp/xel-dplus-fixture.py"]
            run(cmd,timeout=60)
            active=name
            settings=json.loads(run(["docker","inspect",name]))[0]
            host=settings["HostConfig"]
            assert settings["Config"]["User"]=="10002:10001" and not host["Privileged"] and host["ReadonlyRootfs"]
            assert host["NetworkMode"]=="none" and "ALL" in host["CapDrop"] and not host["CapAdd"]
            assert host["Devices"]==[{"PathOnHost":str(node),"PathInContainer":"/dev/sdz","CgroupPermissions":"r"}]
            assert not host.get("DeviceCgroupRules") and not host["PidMode"]
            for _ in range(120):
                try:
                    result=request(sock,{"op":"status"})
                    assert result["qualified"] is False
                    if result["state"]=="disposable-qualification" and result["protected"]==1:
                        print(run(["docker","logs",name]),flush=True)
                        return result["sources"][0]["connection"]
                    raise RuntimeError("Sidecar policy blocked: "+str(result))
                except (FileNotFoundError,ConnectionRefusedError):time.sleep(.1)
            logs=subprocess.run(["docker","logs",name],capture_output=True,text=True,timeout=10)
            raise RuntimeError("Sidecar unavailable: "+logs.stdout+" "+logs.stderr)
        def claim(cid, job):
            result={"connection":cid,"job":job,"operator":7,"destination":"lab","expires":time.time()+300}
            write_json(config/"source-ticket.json",result)
            write_json(config/"destination-ticket.json",result)
            return result
        def launch(ticket, mode):
            return subprocess.Popen([sys.executable,"-c",CLIENT,str(sock),json.dumps(ticket),mode],
                user=10001,group=10001,extra_groups=[],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        def read_digest(p):
            assert select.select([p.stdout],[],[],25)[0],"Sidecar client timed out"
            line=p.stdout.readline().strip()
            if line!=hashlib.sha256(payload[19:4115]).hexdigest():
                p.kill();_,err=p.communicate()
                raise RuntimeError(f"Sidecar byte check failed: {line!r} {err}")
        def exclusive_available():
            for _ in range(100):
                try:
                    f=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
                except OSError:
                    time.sleep(.05);continue
                try:verify_fd(f,record)
                finally:os.close(f)
                return
            raise RuntimeError("Sidecar exclusive FD not released")
        try:
            rdev=tuple(map(int,(sysfs/"dev").read_text().split(":")))
            record=BlockIdentity("sdz",str(sysfs.resolve()),rdev,int((sysfs/"diskseq").read_text()),
                int((sysfs/"size").read_text())*512,int((sysfs/"queue/logical_block_size").read_text()),
                "usb1/2","Disposable OCI loop","lab-only",(),True,True,"LAB_ONLY")
            assert owned() and record.size==len(payload) and (sysfs/"ro").read_text().strip()=="1"
            write_json(config/"policy.json",{"purpose":"disposable-static-device-qualification",
                "controller":"0000:01:00.0","port":record.port,"node":record.name,"dev":list(record.dev),
                "diskseq":record.diskseq,"observation":record_token(record),"destinations":{"lab":[7]}})
            write_json(config/"lab-record.json",asdict(record))
            write_json(config/"lab-monitor.json",{"state":"present"})
            cid=start()
            # Socket mode alone is insufficient; an untrusted UID with the shared
            # group must still receive no bytes due to SO_PEERCRED.
            denied=subprocess.run([sys.executable,"-c",
              "import socket,sys\nc=socket.socket(socket.AF_UNIX); c.settimeout(3); c.connect(sys.argv[1])\n"
              "try:\n c.sendall(b'{\"op\":\"status\"}\\n'); assert c.recv(1)==b''\n"
              "except (ConnectionResetError,BrokenPipeError): pass",str(sock)],
              user=10003,group=10001,extra_groups=[],capture_output=True,timeout=10)
            assert denied.returncode==0,denied.stderr
            ticket=claim(cid,"first")
            client=launch(ticket,"revoke");read_digest(client)
            try:
                fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NONBLOCK)
            except OSError:pass
            else:
                os.close(fd);raise RuntimeError("Second exclusive holder unexpectedly acquired")
            (config/"destination-ticket.json").unlink()
            exclusive_available()
            _,err=client.communicate("\n",timeout=10)
            assert client.returncode==0,err
            client=None
            print("PASS: distinct Unix peer, actual exclusive mapped loop, byte match, idle destination revoke and release",flush=True)
            ticket=claim(cid,"interrupted")
            client=launch(ticket,"kill");read_digest(client)
            stop()  # abrupt OCI teardown while the worker holds its FD
            client.kill();client.communicate(timeout=10);client=None
            exclusive_available()
            new=start()
            assert new!=cid
            client=launch(ticket,"deny")
            _,err=client.communicate(timeout=10)
            assert client.returncode==0,err
            client=None
            ticket=claim(new,"monitor-loss")
            client=launch(ticket,"revoke");read_digest(client)
            write_json(config/"lab-monitor.json",{"state":"lost"})
            exclusive_available()
            _,err=client.communicate("\n",timeout=10)
            assert client.returncode==0,err
            client=None
            assert request(sock,{"op":"status"})["state"]=="blocked"
            write_json(config/"lab-monitor.json",{"state":"present"})
            assert request(sock,{"op":"status"})["state"]=="blocked"
            print("PASS: forced helper teardown released FD; restart rejected stale ticket; injected monitor loss retired epoch",flush=True)
            assert hashlib.sha256(backing.read_bytes()).hexdigest()==digest
            print("PASS: exact static OCI read-only device boundary and unchanged backing hash (loop only; no USB or TrueNAS)",flush=True)
        finally:
            if client is not None and client.poll() is None:client.kill();client.communicate(timeout=10)
            try:stop()
            finally:
                if owned():run(["losetup","--detach",str(node)])
                else:raise RuntimeError("Loop backing changed; refusing detach")


if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("Supply exact local CI image only")
    main(sys.argv[1])
