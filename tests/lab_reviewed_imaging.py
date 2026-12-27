"""CI-only: two independently allocated read-only loops, supervised ddrescue,
one managed queue and actual scoped CIFS output. No USB, system disk or NAS.

A root supervisor owns grant policy and preopens exact exclusive descriptors.
Only its unprivileged private child receives the two FDs; the authority socket
supplies independently rechecked control receipts, never raw bytes or FDs.
"""
from dataclasses import asdict
import array
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from unittest.mock import patch

from xel_importer import raw_fixture,storage
from xel_importer.c_authority import Authority,AuthorityConfig,Destination,Server,record_token
from xel_importer.c_client import QualificationReader
from xel_importer.c_source import BlockIdentity,verify_fd
from xel_importer.devices import SourceDenied
from xel_importer.import_grants import GrantBroker,Review,exact_writer_check
from xel_importer.reviewed_imaging import CaptureAttempt,ReviewedImageAdapter
from xel_importer import reviewed_native_acquisition as native

def renewal_socketpair():
    """Private, message-bounded lab-only supervisor channel."""
    return socket.socketpair(type=socket.SOCK_SEQPACKET)

def send_renewal(channel,receipt,fd):
    payload=json.dumps(receipt).encode()
    sent=channel.sendmsg([payload],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",[fd]))])
    if sent!=len(payload):raise RuntimeError("Incomplete renewal packet")

def receive_renewal(channel):
    data,ancillary,flags,_=channel.recvmsg(1024,socket.CMSG_SPACE(array.array("i").itemsize),socket.MSG_CMSG_CLOEXEC)
    received=[]
    for level,kind,payload in ancillary:
        if level==socket.SOL_SOCKET and kind==socket.SCM_RIGHTS:
            fds=array.array("i");fds.frombytes(payload[:len(payload)//fds.itemsize*fds.itemsize]);received.extend(fds)
    try:
        if flags&(socket.MSG_CTRUNC|socket.MSG_TRUNC) or len(received)!=1:
            raise RuntimeError("Exact reviewed renewal FD required")
        receipt=json.loads(data)
        if (type(receipt) is not dict or set(receipt)!={"receipt","image_hash","map_hash"}
                or not all(type(v) is str for v in receipt.values())
                or not re.fullmatch(r"[a-f0-9]{32}",receipt["receipt"])
                or any(not re.fullmatch(r"[a-f0-9]{64}",receipt[k]) for k in ("image_hash","map_hash"))):
            raise RuntimeError("Invalid reviewed renewal receipt")
        return receipt,received.pop()
    finally:
        for fd in received:os.close(fd)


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
    x=json.loads(Path(path).read_text());root=Path(x["root"])
    if x.get("browser"):
        from lab_image_browser import browse
        return browse(x)
    db=make_db(Path(x["state"]),root,"cifs","//127.0.0.1/archive")
    adapters=[];barrier=threading.Barrier(2)
    for row in x["sources"]:
        r=row["record"];r["dev"]=tuple(r["dev"]);r["partitions"]=();record=BlockIdentity(**r)
        def factory(a,allowed,row=row,r=record):
            if not allowed():raise SourceDenied("Local app permission lost")
            control=QualificationReader(r,a.receipt,1,"root",lambda _:allowed(),path=x["socket"],expected_uid=0)
            try:barrier.wait(30)
            except BaseException:control.close();raise
            return native.CaptureLease(row["fd"],r,control,row["sha"],admission_check=allowed)
        a=ReviewedImageAdapter(db,record,row["cid"],1,"root",(),row["name"],
            CaptureAttempt(row["job"],row["job"]),row["sha"],source_current=lambda r:True,lease_factory=factory)
        with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(row["cid"],))
        adapters.append(a)
    imports,archives,manager=setup(db,adapters)
    argv=native.ddrescue_argv
    data_admitted=threading.Event()
    launches=threading.Barrier(2,action=data_admitted.set)
    assigned=threading.local()
    def paced_command(*args,**kwargs):
        command=argv(*args,**kwargs)
        if not getattr(assigned,"met",False):
            launches.wait(25)
            assigned.met=True
        return [command[0],"--max-read-rate=1048576",*command[1:]]
    revoked=False
    acquisition_overlap=False
    def observe(live):
        nonlocal revoked,acquisition_overlap
        if acquisition_overlap or not data_admitted.is_set() or not all(live.values()):return
        for row in x["sources"]:
            try:
                with (root/row["name"]/"disk.img").open("rb") as image:
                    if hashlib.sha256(image.read(512)).hexdigest()!=row["prefix_sha"]:return
            except FileNotFoundError:
                return
        acquisition_overlap=True
        if x["revoke_second"] and not revoked:
            with db.connect() as conn:
                conn.execute("DELETE FROM source_grants WHERE user_id=1 AND connection_id=?",(x["sources"][1]["cid"],))
            revoked=True
    try:
        for row in x["sources"]:
            archives.prepare(1,row["cid"],"root",[],row["name"],reviewed_job=row["job"])
        ids=[r["job"] for r in x["sources"]]
        with patch.object(native,"ddrescue_argv",side_effect=paced_command):
            for row in x["sources"]:archives.submit(row["job"])
            states,overlap,native_overlap,peak=wait(db,ids,manager,on_poll=observe)
        expected="interrupted" if x["revoke_second"] else "completed"
        assert overlap==native_overlap==2 and acquisition_overlap and states=={ids[0]:"completed",ids[1]:expected},[archives.report(1,j) for j in ids]
        completed=x["sources"][:1] if x["revoke_second"] else x["sources"]
        if x["revoke_second"]:
            interrupted=archives.report(1,ids[1])
            assert revoked and interrupted["image"]["status"]=="interrupted",interrupted
            assert interrupted["image"]["sha256"] is None and not interrupted["image"]["protected_mode"],interrupted
            if "release could not be confirmed" in interrupted["detail"]:
                with db.connect() as conn:
                    assert conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(adapters[1].connection.device,)).fetchone()
            else:
                assert any(reason in interrupted["detail"] for reason in (
                    "Reviewed source or destination unavailable","Independent review revoked",
                    "authorization","no longer authorized","revoked","control denied",
                    "Source or writer receipt lost")),interrupted
        for row in completed:
            report=archives.report(1,row["job"])
            assert report["image"]["sha256"]==row["sha"] and report["image"]["coverage"]["readable_bytes"]==row["record"]["size"]
            assert archives.verify(1,row["job"])["map_matches"] is True
        outcome=("independent interruption after source grant revoke and verified CIFS output for the other job"
                 if revoked else "verified CIFS output for both jobs")
        print("PASS: overlapping actual GNU ddrescue under exclusive read-only loops and a managed queue, with "+outcome,flush=True)
        print(f"MEASURE: actual loop queue overlap {overlap}; observed native-child overlap {native_overlap}; sampled cgroup memory {peak}",flush=True)
    finally:manager.shutdown();imports.shutdown()

def main(root,revoke_second=False,browser=None):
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
        if browser:
            for name in ("browser_smoke.py","lab_image_browser.py","lab_run23.py"):
                shutil.copyfile(repo/"tests"/name,modules/name)
        os.chdir(modules);os.environ["PYTHONPATH"]=str(modules)
        env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1","PATH":"/usr/local/bin:/usr/bin:/bin"}
        state=base/"state";state.mkdir(mode=0o700);os.chown(state,uid,gid)
        sources=[];fds=[];aliases=[];allocated=[];proc=None;server=None;broker=None;authority=None;thread=None;renew_pair=None;renew_thread=None;renew_errors=[]
        alias_ids={}
        def owned(node,image):
            try:return (Path("/sys/class/block")/node.name/"loop/backing_file").read_text().strip()==str(image)
            except FileNotFoundError:return False
        def drop_alias(alias):
            st=alias.lstat()
            if not stat.S_ISBLK(st.st_mode) or alias_ids[alias]!=(st.st_dev,st.st_ino,st.st_rdev):
                raise RuntimeError("Refuse to remove changed lab alias")
            alias.unlink()
            aliases.remove(alias)
        def current(r):
            for entry in sources:
                if entry["record"]==r:
                    sysfs=Path("/sys/class/block")/r.name
                    return owned(Path("/dev")/r.name,entry["image"]) and int((sysfs/"diskseq").read_text())==r.diskseq and (sysfs/"ro").read_text().strip()=="1"
            return False
        try:
            for n,medium in enumerate(("fixture-a",) if browser else ("fixture-a","fixture-b")):
                payload=raw_fixture.whole_disk(medium)
                if browser and browser[2]=="full":
                    import lab_run23
                    payload=lab_run23.disk()
                image=base/("source-"+str(n)+".img");image.write_bytes(payload);image.chmod(0o600)
                node=Path(subprocess.run(["losetup","--find","--show","--read-only",str(image)],capture_output=True,text=True,timeout=10,check=True).stdout.strip())
                if not re.fullmatch(r"/dev/loop[0-9]+",str(node)) or not owned(node,image):raise RuntimeError("Refuse to access unowned loop")
                allocated.append((node,image))
                if browser and browser[2]=="full":
                    import lab_reviewed_loop
                    try:
                        lab_reviewed_loop.main(root,(*browser[:2],"paired",browser[3]),paired=(node,image))
                    finally:
                        os.chdir(modules)
                        os.environ["PYTHONPATH"]=str(modules)
                    assert owned(node,image) and image.read_bytes()==payload
                sysfs=Path("/sys/class/block")/node.name;dev=tuple(map(int,(sysfs/"dev").read_text().split(":")))
                r=BlockIdentity(node.name,str(sysfs.resolve()),dev,int((sysfs/"diskseq").read_text()),int((sysfs/"size").read_text())*512,
                  int((sysfs/"queue/logical_block_size").read_text()),"lab-"+str(n),"Disposable loop","lab-only",(),True,True,"LAB_ONLY")
                assert r.size==len(payload) and (sysfs/"ro").read_text().strip()=="1"
                # Unique private alias on /dev tmpfs lets the unprivileged
                # ddrescue child reopen its inherited /proc/self/fd input.
                # Never alter a pre-existing /dev node or the kernel RO flag.
                alias=Path("/dev")/("xel-run15-"+uuid.uuid4().hex)
                os.mknod(alias,stat.S_IFBLK|0o400,os.makedev(*dev));aliases.append(alias)
                node_info=alias.lstat()
                alias_ids[alias]=(node_info.st_dev,node_info.st_ino,node_info.st_rdev)
                os.chown(alias,uid,gid);alias.chmod(0o400)
                fd=os.open(alias,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK);fds.append(fd);verify_fd(fd,r)
                sources.append(dict(record=r,image=image,fd=fd,alias=alias,sha=hashlib.sha256(payload).hexdigest(),
                                    prefix_sha=hashlib.sha256(payload[:512]).hexdigest(),
                                    job=uuid.uuid4().hex,name=("browser-image-"+browser[2] if browser else ("revoked-image-" if revoke_second else "reviewed-image-")+str(n))))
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
            if browser and browser[2]=="pause-resume":
                entry,=sources
                entry["renew_receipt"]=uuid.uuid4().hex;entry["conflict_preflight"]=uuid.uuid4().hex
                entry["conflict_job"]=uuid.uuid4().hex
                reviews.extend([
                    Review(entry["cid"],entry["renew_receipt"],1,"root",(),entry["name"],uid,time.time()+300),
                    Review(entry["cid"],entry["conflict_preflight"],1,"root",(),"browser-conflict",uid,time.time()+300),
                ])
            broker=GrantBroker(reviews,list(reviews),lambda review:any(e["cid"]==review.connection and current(e["record"]) for e in sources),
                lambda review:exact_writer_check(review,grant,ident,ident))
            authority.grant_broker=broker
            sock=base/"authority.sock";server=Server(sock,authority);os.chown(sock,0,gid);sock.chmod(0o660)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            params=base/"parameters.json"
            info=dict(root=str(root),state=str(state),socket=str(sock),revoke_second=revoke_second,
                sources=[{**{k:v for k,v in e.items() if k not in ("record","alias")},"image":str(e["image"]),"record":asdict(e["record"])} for e in sources])
            python=sys.executable
            if browser:
                python,cache,case,evidence=browser
                env["PLAYWRIGHT_BROWSERS_PATH"]=cache
                info["browser"]={"case":case,"evidence":evidence}
            pass_fds=tuple(fds)
            if browser and browser[2]=="pause-resume":
                # One predeclared lab-only renewal, over a private socketpair.
                # Root independently confirms release and retained server bytes
                # before passing precisely the freshly reopened owned loop FD.
                renew_pair=renewal_socketpair();parent,peer=renew_pair
                info["renew_fd"]=peer.fileno();pass_fds+= (peer.fileno(),)
                def review_retained():
                    reopened=None
                    try:
                        parent.settimeout(100)
                        if parent.recv(16)!=b"renew":raise RuntimeError("Invalid renewal request")
                        entry,=sources;r=entry["record"]
                        if authority.leases or not current(r):raise RuntimeError("Prior holder or observation not cleared")
                        reopened=os.open(entry["alias"],os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
                        verify_fd(reopened,r)
                        archive=root.parent/"exports"/"authorized-subtree"/entry["name"]
                        folder=storage.absolute_directory(archive)
                        try:
                            def bounded(name,limit):
                                fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=folder)
                                try:
                                    st=os.fstat(fd)
                                    assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=limit
                                    data=os.pread(fd,st.st_size,0);after=os.fstat(fd)
                                    assert len(data)==st.st_size and (st.st_size,st.st_mtime_ns,st.st_ctime_ns)==(after.st_size,after.st_mtime_ns,after.st_ctime_ns)
                                    return data
                                finally:os.close(fd)
                            data=bounded("disk.img",r.size);map_data=bounded("disk.map",8*1024**2)
                        finally:os.close(folder)
                        from xel_importer.tool_engines import parse_ddrescue_map
                        parsed=parse_ddrescue_map(map_data.decode("ascii"),r.size,sector=r.sector)
                        source=entry["image"].read_bytes()
                        assert len(data)==r.size and hashlib.sha256(source).hexdigest()==entry["sha"]
                        for start,length,status in parsed["extents"]:
                            if status=="+":assert data[start:start+length]==source[start:start+length]
                        receipt={"receipt":entry["renew_receipt"],"image_hash":hashlib.sha256(data).hexdigest(),
                                 "map_hash":hashlib.sha256(map_data).hexdigest()}
                        send_renewal(parent,receipt,reopened)
                    except BaseException as exc:renew_errors.append(str(exc))
                    finally:
                        if reopened is not None:os.close(reopened)
                        parent.close()
                renew_thread=threading.Thread(target=review_retained,daemon=True);renew_thread.start()
            if browser and browser[2]=="full":
                renew_pair=socket.socketpair()
                parent,peer=renew_pair
                info["release_fd"]=peer.fileno()
                pass_fds+=(peer.fileno(),)
                def disconnect():
                    try:
                        parent.settimeout(170)
                        if parent.recv(1)!=b"R":raise RuntimeError("No release handshake")
                        entry,=sources
                        record=entry["record"]
                        if authority.leases or not current(record):raise RuntimeError("Unsafe loop release")
                        node,image=allocated[0]
                        fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK)
                        try:verify_fd(fd,record)
                        finally:os.close(fd)
                        drop_alias(entry["alias"])
                        if not current(record):raise RuntimeError("Loop ownership changed")
                        subprocess.run(["losetup","--detach",str(node)],check=True,timeout=10)
                        allocated.clear()
                        if current(record):raise RuntimeError("Disposable source still attached")
                        parent.sendall(b"D")
                    except BaseException as exc:renew_errors.append(str(exc))
                    finally:parent.close()
                renew_thread=threading.Thread(target=disconnect,daemon=True)
                renew_thread.start()
            params.write_text(json.dumps(info))
            params.chmod(0o644)
            proc=subprocess.Popen([python,str(modules/"lab_reviewed_imaging.py"),"--child",str(params)],cwd=modules,env=env,
                user=uid,group=gid,extra_groups=[],pass_fds=pass_fds,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            if renew_pair:renew_pair[1].close()
            for fd in fds:os.close(fd)
            fds.clear()
            # The full case continues well past release to check the saved
            # image and four independent exports. Keep live lease deadlines.
            try:
                out,err=proc.communicate(timeout=480 if browser and browser[2]=="full" else 180)
            except subprocess.TimeoutExpired as exc:
                print("Browser supervisor timed out. Last checkpoints:",(exc.stdout or b"")[-2000:],flush=True)
                raise
            print(out,end="",flush=True)
            if proc.returncode:raise RuntimeError(err)
            if renew_thread:
                renew_thread.join(3);assert not renew_thread.is_alive() and not renew_errors,renew_errors
                entry,=sources
                if browser[2]=="pause-resume":
                    assert (entry["cid"],entry["renew_receipt"]) in authority.consumed
                    assert (entry["cid"],entry["conflict_preflight"]) not in authority.consumed
            assert all((e["cid"],e["job"]) in authority.consumed for e in sources)
            assert not authority.leases,"Reviewed control still held"
            for e in sources:
                r=e["record"]
                if browser and browser[2]=="full":
                    assert not allocated and not current(r)
                    assert hashlib.sha256(e["image"].read_bytes()).hexdigest()==e["sha"]
                    print("PASS: same C disk browsed, copied, captured and detached before recovery",e["sha"])
                    continue
                assert current(r)
                fd=os.open(Path("/dev")/r.name,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
                try:verify_fd(fd,r)
                finally:os.close(fd)
                assert hashlib.sha256(e["image"].read_bytes()).hexdigest()==e["sha"]
            print("PASS: disposable backing hashes unchanged; exclusive kernel reopen confirmed after ddrescue release")
        finally:
            if proc and proc.poll() is None:proc.kill();proc.wait(timeout=10)
            if renew_pair:
                for peer in renew_pair:peer.close()
            if renew_thread:renew_thread.join(2)
            for fd in fds:os.close(fd)
            if broker:broker.close()
            if authority:authority.stop()
            if server:server.shutdown();server.server_close();thread.join(2)
            for alias in list(aliases):drop_alias(alias)
            for node,image in allocated:
                if owned(node,image):subprocess.run(["losetup","--detach",str(node)],check=True,timeout=10)
                else:raise RuntimeError("Refuse to detach changed loop")
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--child":child(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[2]=="--revoke-second":main(Path(sys.argv[1]),revoke_second=True)
    elif len(sys.argv)==7 and sys.argv[2]=="--browser":
        root=Path(sys.argv[1]);browser=sys.argv[3:]
        if browser[2] not in ("full","selected","pause-resume","cancel") or Path(browser[3])!=root.parent/"reviewed-browser":
            raise SystemExit("Require the isolated browser evidence directory and known case")
        main(root,browser=browser)
    elif len(sys.argv)==2:main(Path(sys.argv[1]))
    else:raise SystemExit(2)
