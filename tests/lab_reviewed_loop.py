"""CI-only: actual read-only loop -> C authority -> parser -> queued CIFS copy.

Invoked only by lab_smb.py with its freshly generated loopback share. Never
accept a source path or use a real NAS. Root owns the disposable authority;
the native parser and writer use the runner's unprivileged user.
"""
import hashlib
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from xel_importer import raw_fixture,storage
from xel_importer.c_authority import Authority,AuthorityConfig,Destination,Server
from xel_importer.c_source import BlockIdentity,verify_fd
from xel_importer.devices import SourceDenied
from xel_importer.import_grants import GrantBroker,Review,exact_writer_check
from xel_importer.protected_worker import ProtectedWorker

MULTI_PAYLOAD=bytes(range(256))*8192
BROWSER_FILES={".hidden":b"private fixture marker\n","DOCS/études.txt":b"generated browser payload\n"}
BROWSER_DIRS={"DOCS","EMPTY"}


def browser_fixture(base,image):
    tree=base/"source-tree";tree.mkdir()
    for folder in BROWSER_DIRS:(tree/folder).mkdir()
    for path,payload in BROWSER_FILES.items():(tree/path).write_bytes(payload)
    with image.open("xb") as file:file.truncate(16*1024*1024)
    subprocess.run(["mkfs.ext4","-q","-F","-d",str(tree),str(image)],check=True,timeout=20)
    subprocess.run(["debugfs","-w","-R","rmdir lost+found",str(image)],check=True,timeout=10,capture_output=True)


def browser_manifest(root,case):
    assert {item.name for item in root.iterdir()}=={"volume-01"}
    root=root/"volume-01"
    names={str(path.relative_to(root)) for path in root.rglob("*")}
    files=BROWSER_FILES if case=="full" else (
        {"DOCS/études.txt":BROWSER_FILES["DOCS/études.txt"]} if case=="selected" else {".hidden":BROWSER_FILES[".hidden"]}
    )
    folders={"DOCS"} if case=="selected" else BROWSER_DIRS
    assert names==set(files)|folders,names
    for path in folders:assert (root/path).is_dir() and not (root/path).is_symlink()
    for path,payload in files.items():
        item=root/path
        assert item.is_file() and not item.is_symlink()
        assert hashlib.sha256(item.read_bytes()).digest()==hashlib.sha256(payload).digest()


def independent_writer(path,fd):
    with socket.socket(fileno=fd) as peer:
        value=json.loads(Path(path).read_text())
        assert os.geteuid()==value["uid"] and os.getegid()==value["gid"] and not os.getgroups()
        review=Review(**{**value["review"],"parts":tuple(value["review"]["parts"])})
        identity=tuple(value["identity"])
        while peer.recv(1)==b"?":
            allowed=exact_writer_check(review,value["grant"],identity,identity)
            peer.sendall(b"1" if allowed else b"0")


@contextlib.contextmanager
def writer_scope(base,grant,identity,review,uid,gid,env):
    from dataclasses import asdict
    path=base/"writer.json"
    path.write_text(json.dumps({"grant":grant,"identity":identity,"review":asdict(review),"uid":uid,"gid":gid}))
    path.chmod(0o644)
    parent,child=socket.socketpair()
    with parent,child:
        parent.settimeout(5)
        worker=subprocess.Popen([sys.executable,"-B",__file__,"--writer",str(path),str(child.fileno())],
                                pass_fds=(child.fileno(),),env=env,user=uid,group=gid,extra_groups=[])
        child.close()
        def verify():
            parent.sendall(b"?")
            return parent.recv(1)==b"1"
        try:
            if not verify():raise RuntimeError("Independent non-root CIFS writer does not have exact access")
            yield verify
        finally:
            parent.close()
            try:worker.wait(timeout=5)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait(timeout=5)
            if worker.returncode:raise RuntimeError("Independent writer scope check failed")

def multi_fixture():
    """Generated disposable FAT16 copy with a 2 MiB allocated file."""
    image=bytearray(raw_fixture.whole_disk("fixture-a"))
    first=8;count=len(MULTI_PAYLOAD)//raw_fixture.SECTOR
    for copy in range(2):
        fat=(raw_fixture.START+1+copy*raw_fixture.FAT_SECTORS)*raw_fixture.SECTOR
        for n in range(first,first+count):
            struct.pack_into("<H",image,fat+n*2,n+1 if n<first+count-1 else 0xffff)
    start=raw_fixture.cluster(first)
    image[start:start+len(MULTI_PAYLOAD)]=MULTI_PAYLOAD
    entry=raw_fixture.entry("MULTI.BIN",0x20,first,len(MULTI_PAYLOAD))
    image[raw_fixture.ROOT+96:raw_fixture.ROOT+128]=entry
    return bytes(image)


def child(path):
    x=json.loads(Path(path).read_text());r=x["record"];r["dev"]=tuple(r["dev"]);r["partitions"]=()
    record=BlockIdentity(**r);root=Path(x["root"])
    if "case" in x:
        from lab_operator_browser import browse
        browse(x,record)
        return
    from qualify_run14 import drive_job,make_db
    db=make_db(Path(x["state"]),root,"cifs","//127.0.0.1/archive")
    workers=[]
    def observe(db,j,adapter,engine):
        original=adapter.read_file
        def read(cid,lease,volume,path,offset,length):
            data=original(cid,lease,volume,path,offset,length)
            if tuple(path)==("MULTI.BIN",) and offset<len(MULTI_PAYLOAD):
                workers.append(adapter.reader.session)
            return data
        adapter.read_file=read
    report=drive_job(db,record,x["cid"],root,"authority-import",x["preflight"],x["job"],x["socket"],0,fault=observe)
    assert report["state"]=="completed",report
    assert (root/"authority-import"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
    assert (root/"authority-import"/"volume-01"/"EMPTY").is_dir()
    assert hashlib.sha256((root/"authority-import"/"volume-01"/"MULTI.BIN").read_bytes()).digest()==hashlib.sha256(MULTI_PAYLOAD).digest()
    assert len(workers)==2 and workers[0] is not None and workers[0] is workers[1] and workers[0].process is None,workers
    print("PASS: actual authority stream reused one parser across two 1 MiB frames, exact independent CIFS hash and reaped worker",flush=True)
    print("PASS: actual peer-checked C session, native parser, managed queue and CIFS verified writer",flush=True)

def main(root,browser=None,*,paired=None):
    uid=int(os.environ["SUDO_UID"]);gid=int(os.environ["SUDO_GID"])
    if os.geteuid()!=0 or uid<=0 or gid<=0 or root.name!="mnt" or not root.parent.name.startswith("xel-smb-lab-") or root.parent.parent!=Path("/tmp"):
        raise RuntimeError("Run only within isolated loopback Samba lab")
    grant={"kind":"cifs","path":str(root),"source":"//127.0.0.1/archive"}
    fd=storage.absolute_directory(root)
    try:storage.validate_root(fd,grant);st=os.fstat(fd);ident=(st.st_dev,st.st_ino)
    finally:os.close(fd)
    with tempfile.TemporaryDirectory(prefix="xel-run14-loop-") as directory:
        base=Path(directory);base.chmod(0o711)
        modules=base/"code";modules.mkdir(mode=0o755)
        # Drop-UID workers need a traversable fixed trusted module location.
        shutil.copytree(Path(__file__).resolve().parents[1]/"xel_importer",modules/"xel_importer",ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(Path(__file__).resolve().parents[1]/"deployment/standalone/qualify_run14.py",modules/"qualify_run14.py")
        shutil.copyfile(__file__,modules/"lab_reviewed_loop.py")
        if browser:
            for name in ("browser_smoke.py","lab_operator_browser.py","lab_run23.py"):
                shutil.copyfile(Path(__file__).with_name(name),modules/name)
        os.chdir(modules)  # inherited worker cwd must be traversable after UID drop
        os.environ["PYTHONPATH"]=str(modules)
        env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1","PATH":"/usr/local/bin:/usr/bin:/bin"}
        state=base/"state";state.mkdir(mode=0o700);os.chown(state,uid,gid)
        image=base/"fresh-source.img"
        if paired is not None:
            # Supplied in-process only by the imaging lab that just allocated it.
            node,image=paired
            assert browser[2]=="paired" and image.lstat().st_uid==0
        else:
            if browser:browser_fixture(base,image)
            else:image.write_bytes(multi_fixture())
            image.chmod(0o600)
            result=subprocess.run(["losetup","--find","--show","--read-only",str(image)],capture_output=True,text=True,timeout=10,check=True)
            node=Path(result.stdout.strip())
        digest=hashlib.sha256(image.read_bytes()).hexdigest()
        if not re.fullmatch(r"/dev/loop[0-9]+",str(node)):raise RuntimeError("Unexpected loop allocation")
        sysfs=Path("/sys/class/block")/node.name
        def owned():return (sysfs/"loop/backing_file").read_text().strip()==str(image)
        if not owned():raise RuntimeError("Refuse to access unowned loop")
        try:
            dev=tuple(map(int,(sysfs/"dev").read_text().split(":")))
            record=BlockIdentity(node.name,str(sysfs.resolve()),dev,int((sysfs/"diskseq").read_text()),
                                 int((sysfs/"size").read_text())*512,int((sysfs/"queue/logical_block_size").read_text()),
                                 "lab-only","Disposable loop","lab-only",(),True,True,"LAB_ONLY")
            assert record.size==image.stat().st_size and (sysfs/"ro").read_text().strip()=="1"
            def current():
                return (owned() and int((sysfs/"diskseq").read_text())==record.diskseq
                        and (sysfs/"ro").read_text().strip()=="1")
            class Inventory:
                def scan(self):return [record] if current() else []
            class Monitor:
                def changed(self):return False
            config=AuthorityConfig(uid,gid,65533,65533,(Destination("root",str(root),"//127.0.0.1/archive",(1,)),))
            def factory(r,checks,timeout,**credentials):
                if not current() or not checks(r).allowed():raise SourceDenied("Lab authority denied")
                fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
                try:verify_fd(fd,r);return ProtectedWorker(fd,r,checks,timeout,lab_stderr=True,**credentials)
                finally:os.close(fd)
            authority=Authority(config,Inventory(),Monitor(),guard=current,policy_current=current,ticket=lambda:{},
                                destination=lambda *a:True,worker_factory=factory)
            cid=authority.status()["sources"][0]["connection"];preflight,job=uuid.uuid4().hex,uuid.uuid4().hex
            name="browser-"+browser[2] if browser else "authority-import"
            reviews=[Review(cid,j,1,"root",(),name,uid,time.time()+300) for j in (preflight,job)]
            scope=writer_scope(base,grant,ident,reviews[0],uid,gid,env) if browser else contextlib.nullcontext(None)
            with scope as verify:
                def destination(review):
                    return verify() if verify else exact_writer_check(review,grant,ident,ident)
                broker=GrantBroker(reviews,list(reviews),lambda review:current(),destination)
                authority.grant_broker=broker
                sock=base/"authority.sock";server=Server(sock,authority)
                os.chown(sock,0,gid);sock.chmod(0o660)
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                params=base/"parameters.json";from dataclasses import asdict
                parameters=dict(record=asdict(record),cid=cid,preflight=preflight,job=job,root=str(root),state=str(state),socket=str(sock))
                python=sys.executable
                if browser:
                    python,cache,case,evidence=browser
                    parameters.update(case=case,evidence=evidence,owned_image=str(image))
                    env["PLAYWRIGHT_BROWSERS_PATH"]=cache
                params.write_text(json.dumps(parameters))
                params.chmod(0o644)
                try:
                    result=subprocess.run([python,str(modules/"lab_reviewed_loop.py"),"--child",str(params)],cwd=modules,
                        env=env,user=uid,group=gid,extra_groups=[],capture_output=True,text=True,timeout=230 if browser else 180)
                    print(result.stdout,end="")
                    if result.returncode:raise RuntimeError(result.stderr)
                    assert not authority.leases,"Reviewed source still held"
                    if browser:assert {(cid,preflight),(cid,job)}<=authority.consumed,"Native browser job did not acquire both source leases"
                    fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
                    try:verify_fd(fd,record)
                    finally:os.close(fd)
                    assert hashlib.sha256(image.read_bytes()).hexdigest()==digest
                    print("PASS: exact read-only loop source unchanged and exclusive FD released after real CIFS import")
                finally:
                    broker.close();authority.stop();server.shutdown();server.server_close();thread.join(2)
        finally:
            if paired is None:
                if owned():subprocess.run(["losetup","--detach",str(node)],check=True,timeout=10)
                else:raise RuntimeError("Refuse to detach changed loop")
        # Child-owned state directory is removed by root in this disposable lab.
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--child":child(sys.argv[2])
    elif len(sys.argv)==4 and sys.argv[1]=="--writer":independent_writer(sys.argv[2],int(sys.argv[3]))
    elif len(sys.argv)==7 and sys.argv[2]=="--browser":
        root=Path(sys.argv[1]);browser=sys.argv[3:]
        if browser[2] not in ("full","selected","revoked","acl") or Path(browser[3])!=root.parent/"reviewed-browser":
            raise SystemExit("Require the isolated browser evidence directory and known case")
        main(root,browser)
    elif len(sys.argv)==2:main(Path(sys.argv[1]))
    else:raise SystemExit(2)
