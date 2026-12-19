"""CI-only: two independently allocated read-only loops, supervised ddrescue,
one managed queue and actual scoped CIFS output. No USB, system disk or NAS.

A root supervisor owns grant policy and preopens exact exclusive descriptors.
Only its unprivileged private child receives the two FDs; the authority socket
supplies independently rechecked control receipts, never raw bytes or FDs.
"""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from xel_importer import raw_fixture,storage
from xel_importer.c_authority import Authority,AuthorityConfig,Destination,Server,record_token
from xel_importer.c_client import QualificationReader
from xel_importer.c_source import BlockIdentity,verify_fd
from xel_importer.devices import SourceDenied
from xel_importer.import_grants import GrantBroker,Review,exact_writer_check
from xel_importer.reviewed_imaging import CaptureAttempt,ReviewedImageAdapter
from xel_importer.reviewed_native_acquisition import CaptureLease

class ControlWorker:
    """Only for this lab, root preopened and transferred actual FDs separately."""
    def __init__(self,record,checks,**kw):
        self.record=record;self.checks=checks;self.released=False
    def read(self,offset,length):
        if self.released or (offset,length)!=(0,0) or not self.checks(self.record).allowed():
            raise SourceDenied("Independent control denied; raw bytes not available here")
        return b""
    def close(self):self.released=True

def child(path):
    from qualify_run14 import make_db
    from qualify_run15 import setup,wait
    x=json.loads(Path(path).read_text());root=Path(x["root"]);db=make_db(Path(x["state"]),root,"cifs","//127.0.0.1/archive")
    adapters=[];barrier=threading.Barrier(2)
    for row in x["sources"]:
        r=row["record"];r["dev"]=tuple(r["dev"]);r["partitions"]=();record=BlockIdentity(**r)
        def factory(a,allowed,row=row,r=record):
            if not allowed():raise SourceDenied("Local app permission lost")
            control=QualificationReader(r,a.receipt,1,"root",lambda _:allowed(),path=x["socket"],expected_uid=0)
            try:barrier.wait(30)
            except BaseException:control.close();raise
            return CaptureLease(row["fd"],r,control,row["sha"])
        a=ReviewedImageAdapter(db,record,row["cid"],1,"root",(),row["name"],
            CaptureAttempt(row["job"],row["job"]),row["sha"],source_current=lambda r:True,lease_factory=factory)
        with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(row["cid"],))
        adapters.append(a)
    imports,archives,manager=setup(db,adapters)
    try:
        for row in x["sources"]:
            archives.prepare(1,row["cid"],"root",[],row["name"],reviewed_job=row["job"])
        for row in x["sources"]:archives.submit(row["job"])
        ids=[r["job"] for r in x["sources"]]
        states,overlap,native_overlap,peak=wait(db,ids,manager)
        assert overlap==2 and set(states.values())=={"completed"},[archives.report(1,j) for j in ids]
        for row in x["sources"]:
            report=archives.report(1,row["job"])
            assert report["image"]["sha256"]==row["sha"] and report["image"]["coverage"]["readable_bytes"]==row["record"]["size"]
            assert archives.verify(1,row["job"])["map_matches"] is True
        print("PASS: actual GNU ddrescue, two distinct exclusive read-only loops, one managed queue and real CIFS verified output",flush=True)
        print(f"MEASURE: actual loop queue overlap {overlap}; observed native-child overlap {native_overlap}; sampled cgroup memory {peak}",flush=True)
    finally:manager.shutdown();imports.shutdown()

def main(root):
    uid=int(os.environ["SUDO_UID"]);gid=int(os.environ["SUDO_GID"])
    if os.geteuid()!=0 or uid<=0 or gid<=0 or root.name!="mnt" or not root.parent.name.startswith("xel-smb-lab-") or root.parent.parent!=Path("/tmp"):
        raise RuntimeError("Run only within isolated loopback Samba lab")
    grant={"kind":"cifs","path":str(root),"source":"//127.0.0.1/archive"}
    fd=storage.absolute_directory(root)
    try:storage.validate_root(fd,grant);st=os.fstat(fd);ident=(st.st_dev,st.st_ino)
    finally:os.close(fd)
    with tempfile.TemporaryDirectory(prefix="xel-run15-loop-") as directory:
        base=Path(directory);base.chmod(0o711);modules=base/"code";modules.mkdir(mode=0o755)
        repo=Path(__file__).resolve().parents[1]
        shutil.copytree(repo/"xel_importer",modules/"xel_importer",ignore=shutil.ignore_patterns("__pycache__"))
        for f in ("qualify_run14.py","qualify_run15.py"):
            shutil.copyfile(repo/"deployment/standalone"/f,modules/f)
        shutil.copyfile(__file__,modules/"lab_reviewed_imaging.py")
        os.chdir(modules);os.environ["PYTHONPATH"]=str(modules)
        env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1","PATH":"/usr/local/bin:/usr/bin:/bin"}
        state=base/"state";state.mkdir(mode=0o700);os.chown(state,uid,gid)
        sources=[];fds=[];aliases=[];allocated=[];proc=None;server=None;broker=None;authority=None;thread=None
        def owned(node,image):
            return (Path("/sys/class/block")/node.name/"loop/backing_file").read_text().strip()==str(image)
        def current(r):
            for entry in sources:
                if entry["record"]==r:
                    sysfs=Path("/sys/class/block")/r.name
                    return owned(Path("/dev")/r.name,entry["image"]) and int((sysfs/"diskseq").read_text())==r.diskseq and (sysfs/"ro").read_text().strip()=="1"
            return False
        try:
            for n,medium in enumerate(("fixture-a","fixture-b")):
                payload=raw_fixture.whole_disk(medium);image=base/("source-"+str(n)+".img");image.write_bytes(payload);image.chmod(0o600)
                node=Path(subprocess.run(["losetup","--find","--show","--read-only",str(image)],capture_output=True,text=True,timeout=10,check=True).stdout.strip())
                if not re.fullmatch(r"/dev/loop[0-9]+",str(node)) or not owned(node,image):raise RuntimeError("Refuse to access unowned loop")
                allocated.append((node,image))
                sysfs=Path("/sys/class/block")/node.name;dev=tuple(map(int,(sysfs/"dev").read_text().split(":")))
                r=BlockIdentity(node.name,str(sysfs.resolve()),dev,int((sysfs/"diskseq").read_text()),int((sysfs/"size").read_text())*512,
                  int((sysfs/"queue/logical_block_size").read_text()),"lab-"+str(n),"Disposable loop","lab-only",(),True,True,"LAB_ONLY")
                assert r.size==len(payload) and (sysfs/"ro").read_text().strip()=="1"
                # Unique private alias on /dev tmpfs lets the unprivileged
                # ddrescue child reopen its inherited /proc/self/fd input.
                # Never alter a pre-existing /dev node or the kernel RO flag.
                alias=Path("/dev")/("xel-run15-"+uuid.uuid4().hex)
                os.mknod(alias,stat.S_IFBLK|0o400,os.makedev(*dev));aliases.append(alias)
                os.chown(alias,uid,gid);alias.chmod(0o400)
                fd=os.open(alias,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK);fds.append(fd);verify_fd(fd,r)
                sources.append(dict(record=r,image=image,fd=fd,sha=hashlib.sha256(payload).hexdigest(),
                                    job=uuid.uuid4().hex,name="reviewed-image-"+str(n)))
            class Inventory:
                def scan(self):return [e["record"] for e in sources if current(e["record"])]
            class Monitor:
                def changed(self):return False
            config=AuthorityConfig(uid,gid,65533,65533,(Destination("root",str(root),"//127.0.0.1/archive",(1,)),))
            authority=Authority(config,Inventory(),Monitor(),guard=lambda:True,policy_current=lambda:True,ticket=lambda:{},
                                destination=lambda *a:True,worker_factory=ControlWorker)
            observed={v["observation"]:v["connection"] for v in authority.status()["sources"]}
            for entry in sources:entry["cid"]=observed[record_token(entry["record"])]
            reviews=[Review(e["cid"],e["job"],1,"root",(),e["name"],uid,time.time()+300) for e in sources]
            broker=GrantBroker(reviews,list(reviews),lambda review:any(e["cid"]==review.connection and current(e["record"]) for e in sources),
                lambda review:exact_writer_check(review,grant,ident,ident))
            authority.grant_broker=broker
            sock=base/"authority.sock";server=Server(sock,authority);os.chown(sock,0,gid);sock.chmod(0o660)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            params=base/"parameters.json"
            params.write_text(json.dumps(dict(root=str(root),state=str(state),socket=str(sock),
                sources=[{**{k:v for k,v in e.items() if k not in ("image","record")},"record":asdict(e["record"])} for e in sources])))
            params.chmod(0o644)
            proc=subprocess.Popen([sys.executable,str(modules/"lab_reviewed_imaging.py"),"--child",str(params)],cwd=modules,env=env,
                user=uid,group=gid,extra_groups=[],pass_fds=tuple(fds),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            for fd in fds:os.close(fd)
            fds.clear()
            out,err=proc.communicate(timeout=180);print(out,end="")
            if proc.returncode:raise RuntimeError(err)
            assert not authority.leases,"Reviewed control still held"
            for e in sources:
                r=e["record"];assert current(r)
                fd=os.open(Path("/dev")/r.name,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
                try:verify_fd(fd,r)
                finally:os.close(fd)
                assert hashlib.sha256(e["image"].read_bytes()).hexdigest()==e["sha"]
            print("PASS: both disposable backing hashes unchanged; exclusive kernel reopen confirmed after ddrescue release")
        finally:
            if proc and proc.poll() is None:proc.kill();proc.wait(timeout=10)
            for fd in fds:os.close(fd)
            if broker:broker.close()
            if authority:authority.stop()
            if server:server.shutdown();server.server_close();thread.join(2)
            for alias in aliases:alias.unlink()
            for node,image in allocated:
                if owned(node,image):subprocess.run(["losetup","--detach",str(node)],check=True,timeout=10)
                else:raise RuntimeError("Refuse to detach changed loop")
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--child":child(sys.argv[2])
    elif len(sys.argv)==2:main(Path(sys.argv[1]))
    else:raise SystemExit(2)
