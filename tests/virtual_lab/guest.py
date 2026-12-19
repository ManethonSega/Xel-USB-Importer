"""Executed as root only inside the disposable QEMU guest from host.py."""
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import stat
import signal
import socket
import struct
import sys
import select
import threading
from dataclasses import asdict
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET

from xel_importer.c_source import BlockIdentity,Partition,GuestPolicy,LinuxInventory,KernelMonitor,read_only_open,verify_identity,verify_fd,NODE
from xel_importer.c_authority import Authority,AuthorityConfig,AuthorityJournal,Destination,Server,record_token,guest_guard,guest_guard_report,_unmounted_everywhere
from xel_importer.devices import SourceDenied
from xel_importer.c_client import QualificationReader
from xel_importer.import_grants import GrantBroker,Review
from xel_importer.raw_fixture import whole_disk

CONTROLLER="0000:00:06.0"
KNOWN={}
UDISKS_NAME="org.freedesktop.UDisks2"
UDISKS_ROOT="/org/freedesktop/UDisks2"
UDISKS_BLOCK=UDISKS_NAME+".Block"


def run(*args):
    subprocess.run(args,check=True,timeout=60)


def wait(fn, description, timeout=100):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        result=fn()
        if result:return result
        time.sleep(.2)
    raise RuntimeError("Timed out: "+description)


def marker(name):
    print("XEL:"+name,flush=True)


def network_down():
    interfaces=[p for p in Path("/sys/class/net").iterdir() if p.name!="lo"]
    if not interfaces:return True
    for p in interfaces:
        try:
            if (p/"carrier").read_text().strip()!="0":return False
        except OSError:
            # carrier is unreadable if interface is administratively down.
            if int((p/"flags").read_text().strip(),16)&1:return False
    return True


def find_devices(ports, expected):
    inv=LinuxInventory(GuestPolicy(CONTROLLER,frozenset(ports)))
    records=inv.scan()
    if len(records)!=len(expected):return None
    by_port={r.port.rsplit("/",1)[1]:r for r in records}
    if set(by_port)!=set(expected):return None
    for p,r in by_port.items():
        key=expected[p]
        assert r.size==KNOWN[key]["size"],(p,r)
        if not r.partitions:return None
    return inv,by_port


def source_hash(fd, size):
    h=hashlib.sha256()
    for off in range(0,size,1024*1024):
        n=min(1024*1024,size-off);data=os.pread(fd,n,off)
        assert len(data)==n
        h.update(data)
    return h.hexdigest()


def udisks_block(objects,path,record):
    """Absent object/interface means not yet exported; mismatches are unsafe."""
    props=objects.get(path,{}).get(UDISKS_BLOCK)
    if props is None:return None
    if ("Size" not in props or "DeviceNumber" not in props or
        int(props["Size"])!=record.size or int(props["DeviceNumber"])!=os.makedev(*record.dev)):
        raise ValueError("UDisks2 Block metadata mismatches the exact device")
    return props


def experimental_open(record,inventory,*,expect_busy=False):
    # ONLY for the generated, initially writable lab source. This helper is
    # not an authorization path and cannot perform a writable open or ioctl.
    if (record.read_only or record.reason!="BLOCK_READ_ONLY_REQUIRED" or
        not NODE.fullmatch(record.name) or record not in inventory.scan() or
        not _unmounted_everywhere(record)):
        raise SourceDenied("Experimental source changed or is mounted")
    node=Path("/dev")/record.name
    st=node.lstat()
    if not stat.S_ISBLK(st.st_mode) or (os.major(st.st_rdev),os.minor(st.st_rdev))!=record.dev:
        raise SourceDenied("Experimental block node mismatch")
    try:fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    except OSError as exc:
        if expect_busy and exc.errno==errno.EBUSY:return None
        raise
    if expect_busy:
        os.close(fd)
        raise AssertionError("UDisks2 did not enforce exclusive holder")
    try:verify_identity(fd,record)
    except BaseException:
        os.close(fd);raise
    return fd


def udisks_trial(record,inventory):
    # Explicit experiment only: no mounts, no writes, not an authority grant.
    # Import locally; dbus-python is a guest-only package, not an app dependency.
    import dbus
    bus=dbus.SystemBus(private=True)
    stage="name-owner"
    path=UDISKS_ROOT+"/block_devices/"+record.name
    def owner():
        return str(bus.call_blocking("org.freedesktop.DBus","/org/freedesktop/DBus",
            "org.freedesktop.DBus","GetNameOwner","s",(UDISKS_NAME,),timeout=4))
    try:
        unique=owner()
        assert unique.startswith(":"),"Invalid D-Bus service owner"
        stage="object-manager"
        deadline=time.monotonic()+25
        while time.monotonic()<deadline:
            objects=bus.call_blocking(unique,UDISKS_ROOT,"org.freedesktop.DBus.ObjectManager",
                "GetManagedObjects","",(),timeout=4)
            if udisks_block(objects,path,record) is not None:break
            time.sleep(.25)
        else:
            print("LIMIT: UDisks2 stage=object-manager exact Block object not exported in 25s",flush=True)
            return False
        print("PASS: UDisks2 exact Block exported, size and device number matched",flush=True)
        stage="introspection"
        xml=str(bus.call_blocking(unique,path,"org.freedesktop.DBus.Introspectable",
            "Introspect","",(),timeout=4))
        if len(xml)>262144:raise ValueError("Oversized UDisks2 introspection")
        methods=ET.fromstring(xml).findall(f"./interface[@name='{UDISKS_BLOCK}']/method[@name='OpenDevice']")
        if len(methods)!=1:
            print("LIMIT: UDisks2 stage=introspection OpenDevice not advertised",flush=True)
            return False
        args=methods[0].findall("arg")
        assert [x.get("type") for x in args if x.get("direction","in")=="in"]==["s","a{sv}"]
        assert [x.get("type") for x in args if x.get("direction")=="out"]==["h"]
        assert owner()==unique,"D-Bus service owner changed"
        stage="preflight-exclusive"
        fd=experimental_open(record,inventory)
        try:assert source_hash(fd,record.size)==KNOWN["a"]["sha256"]
        finally:os.close(fd)
        stage="open-device"
        opts=dbus.Dictionary({"flags":dbus.Int32(os.O_EXCL|os.O_CLOEXEC)},signature="sv")
        # Bypass proxy introspection signature inference; pinned unique owner.
        handle=bus.call_blocking(unique,path,UDISKS_BLOCK,"OpenDevice","sa{sv}",("r",opts),timeout=20)
        fd=handle.take()
        try:
            stage="verify-fd"
            os.set_inheritable(fd,False)
            assert not os.get_inheritable(fd)
            assert owner()==unique,"D-Bus service owner changed"
            verify_identity(fd,record)
            assert record in inventory.scan() and _unmounted_everywhere(record)
            assert os.lseek(fd,0,os.SEEK_END)==record.size
            assert os.lseek(fd,0,os.SEEK_SET)==0
            try:os.write(fd,b"forbidden")
            except OSError as exc:assert exc.errno==errno.EBADF
            else:raise AssertionError("UDisks2 FD allowed a write")
            assert experimental_open(record,inventory,expect_busy=True) is None
            assert source_hash(fd,record.size)==KNOWN["a"]["sha256"]
            verify_identity(fd,record)
        finally:os.close(fd)
        stage="reopen-after-release"
        fd=experimental_open(record,inventory)
        try:assert source_hash(fd,record.size)==KNOWN["a"]["sha256"]
        finally:os.close(fd)
        print("PASS: UDisks2 root-only experimental RO FD, seek, exact bytes, independent exclusivity and reopen; not kernel RO or authorization",flush=True)
        return True
    except dbus.DBusException as exc:
        # API/visibility failure is not proof of unsupported method; capture
        # stage and error, run separate C checks, host qualification still fails.
        print(f"LIMIT: UDisks2 stage={stage} error={exc.get_dbus_name()}",flush=True)
        return False
    finally:bus.close()


def show_guest_guard(stage):
    report=guest_guard_report()
    print("GUARD:"+json.dumps({"stage":stage,**report},sort_keys=True),flush=True)
    return report


def legacy_guard_observations():
    # Observe the exact old guard commands in the same post-mask stage; the
    # actual return codes and outputs distinguish the previously competing hypotheses.
    for unit in ("udisks2.service","autofs.service"):
        for action in ("is-enabled","is-active"):
            result=subprocess.run(["systemctl",action,unit],capture_output=True,text=True,timeout=10)
            print("GUARD:"+json.dumps({"stage":"legacy-post-mask","unit":unit,"action":action,
                "returncode":result.returncode,"stdout":result.stdout.strip(),"stderr":result.stderr.strip()}),flush=True)
    result=subprocess.run(["systemctl","list-units","--type=automount","--state=active",
        "--no-legend","--plain","--no-pager"],capture_output=True,text=True,timeout=10)
    print("GUARD:"+json.dumps({"stage":"legacy-post-mask","action":"active-automounts",
        "returncode":result.returncode,"stdout":result.stdout.strip()}),flush=True)


def unit_properties(unit,names):
    result=subprocess.run(["systemctl","--system","--no-pager","show","--all",
        "--property="+",".join(names),unit],capture_output=True,text=True,check=True,timeout=10)
    fields={}
    for line in result.stdout.splitlines():
        key,sep,value=line.partition("=")
        assert sep and key in names and key not in fields
        fields[key]=value
    assert set(fields)==set(names)
    return fields


def mask_guest_services():
    # No production counterpart: only this generated offline guest performs
    # these administrator actions. First prove an active masked unit denies.
    run("systemctl","mask","udisks2.service")
    masked_running=show_guest_guard("masked-udisks-still-running")
    udisks=masked_running["services"]["udisks2.service"]
    assert udisks["properties"]["UnitFileState"]=="masked" and udisks["properties"]["ActiveState"]=="active"
    assert udisks["properties"]["Id"]=="udisks2.service" and "ActiveState" in udisks["mismatch"]
    assert not udisks["ok"] and not masked_running["ok"]
    run("systemctl","mask","--now","udisks2.service")
    run("systemctl","mask","autofs.service")
    legacy_guard_observations()
    first=show_guest_guard("post-original-masks")
    for service,check in first["services"].items():
        values=check.get("properties",{})
        assert values.get("Id")==service and values.get("NeedDaemonReload")=="no"
        assert values.get("UnitFileState")=="masked" and values.get("ActiveState") in (
            "inactive","failed","active","activating","deactivating")
        if values["ActiveState"]=="failed":
            assert values["MainPID"]==values["ControlPID"]=="0"
            run("systemctl","reset-failed",service)
        elif service=="autofs.service" and values.get("ActiveState") in ("active","activating","deactivating"):
            run("systemctl","stop",service)
    name="proc-sys-fs-binfmt_misc.automount"
    if any(row["unit"]==name and row["active"]!="inactive" for row in first["automounts"]["units"]):
        props=unit_properties(name,("Id","Where","FragmentPath","DropInPaths"))
        assert props["Id"]==name and props["Where"]=="/proc/sys/fs/binfmt_misc"
        assert props["FragmentPath"] in ("/lib/systemd/system/"+name,"/usr/lib/systemd/system/"+name) and not props["DropInPaths"]
        mount=unit_properties("proc-sys-fs-binfmt_misc.mount",("Id","Where","What","Type"))
        assert mount=={"Id":"proc-sys-fs-binfmt_misc.mount","Where":"/proc/sys/fs/binfmt_misc","What":"binfmt_misc","Type":"binfmt_misc"}
        print("GUARD:"+json.dumps({"stage":"lab-only-binfmt-stop","automount":props,"mount":mount}),flush=True)
        run("systemctl","mask","--now",name)
    assert show_guest_guard("after-guest-configuration")["ok"],"Guest automount/virtualization guard failed"
    # Isolate a real negative after all other conditions pass; synthetic tmpfs
    # only, never touch the mountpoint while active or any USB filesystem.
    testpoint=tempfile.mkdtemp(prefix="xel-guard-",dir="/run")
    unit=subprocess.check_output(["systemd-escape","--path","--suffix=automount",testpoint],text=True,timeout=10).strip()
    try:
        run("systemd-mount","--automount=yes","--type=tmpfs","--fsck=no","tmpfs",testpoint)
        denial=show_guest_guard("negative-tmpfs-automount")
        assert all(x["ok"] for x in denial["services"].values()) and denial["vm"] and denial["root"]
        assert any(row["unit"]==unit and row["active"]=="active" for row in denial["automounts"]["units"])
        assert not denial["ok"] and denial["automounts"]["error"]=="unsafe-automount-state"
        assert all(row["load"] in ("loaded","masked","not-found") and row["active"]=="inactive" and row["sub"]=="dead"
                   for row in denial["automounts"]["units"] if row["unit"]!=unit)
    finally:
        run("systemd-mount","--umount",testpoint)
        os.rmdir(testpoint)
    assert show_guest_guard("after-negative-automount")["ok"]
    print("PASS: actual independently denied active masked service and synthetic automount, then guard recovered",flush=True)


# The service and peer below exist only within the provisioned offline QEMU
# guest. They use the actual Authority, protected worker and Unix peer protocol,
# not the production service path or a physical controller. The local writer
# fixture qualifies source-side dual review; the CIFS/ZFS lab separately tests
# real remote destination authority and writing.
PEER_UID=65534
PEER_GID=65534
WORKER_UID=65533
WORKER_GID=65533


def crash_rpc(sock,row):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(45);conn.connect(str(sock))
        _,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        assert uid==0,"Untrusted disposable authority server"
        with conn.makefile("rwb") as stream:
            stream.write(json.dumps(row).encode()+b"\n");stream.flush()
            return json.loads(stream.readline(65537))


def crash_authority(base,sock_name):
    assert os.geteuid()==0 and network_down() and guest_guard()
    # Restrict the harness to its QEMU-staged path and fresh root-owned lab
    # state, with both already-protected observations pinned by the main test.
    assert Path(__file__).resolve()==Path("/opt/xel-lab/guest.py")
    assert base.parent==Path("/var/tmp") and base.name.startswith("xel-crash-")
    st=base.lstat();assert stat.S_ISDIR(st.st_mode) and st.st_uid==0 and stat.S_IMODE(st.st_mode)==0o711
    st=(base/"service.json").lstat();assert stat.S_ISREG(st.st_mode) and st.st_uid==0 and stat.S_IMODE(st.st_mode)==0o600
    params=json.loads((base/"service.json").read_text())
    inv=LinuxInventory(GuestPolicy(CONTROLLER,frozenset(params["ports"])),mountinfo=Path("/proc/1/mountinfo"))
    def source_policy_current():
        records=inv.scan()
        return (network_down() and len(records)==2 and all(r.eligible and r.read_only for r in records)
                and sorted(record_token(r) for r in records)==params["observations"])
    assert source_policy_current()
    state=os.open(base/"state",os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
    monitor=KernelMonitor()
    writer=base/"writer"
    def writer_current():
        st=writer.lstat()
        return (stat.S_ISDIR(st.st_mode) and [st.st_dev,st.st_ino]==params["writer"]
                and (st.st_uid,st.st_gid,stat.S_IMODE(st.st_mode))==(PEER_UID,PEER_GID,0o700))
    root=Destination("lab-root",str(writer),"local-disposable-writer",(PEER_UID,))
    config=AuthorityConfig(PEER_UID,PEER_GID,WORKER_UID,WORKER_GID,(root,))
    broker=None
    try:
        with AuthorityJournal(state) as journal:
            auth=Authority(config,inv,monitor,guard=guest_guard,policy_current=source_policy_current,
                ticket=lambda:{},destination=lambda d,u,g:d==root and (u,g)==(PEER_UID,PEER_GID) and writer_current(),journal=journal)
            status=auth.status()
            if not journal.restart_blocked:
                match=[r for r in status["sources"] if r["port"]==params["target"] and r["read_only"]]
                assert len(match)==1 and status["state"]=="disposable-qualification"
                cid=match[0]["connection"]
                # Separate source and writer review sets. Only the exact good
                # pair matches; the source-only job deliberately lacks a writer.
                def review(job):return Review(cid,job,PEER_UID,"lab-root",(),job,PEER_UID,time.time()+300)
                good=review("approved-job")
                broker=GrantBroker([good,review("source-only")],[good],
                    lambda r:r.connection==cid and source_policy_current(),
                    lambda r:writer_current())
                auth.grant_broker=broker
            else:
                assert status["state"]=="blocked" and status["busy"]==1 and not status["sources"]
            sock=base/sock_name
            server=Server(sock,auth)
            os.chown(sock,0,PEER_GID);sock.chmod(0o660)
            signal.signal(signal.SIGTERM,lambda *_:threading.Thread(target=server.shutdown,daemon=True).start())
            try:server.serve_forever(.1)
            finally:server.server_close();auth.stop()
    finally:
        if broker is not None:broker.close()
        os.close(state);monitor.close()


def crash_peer(base,sock_name,mode,old_cid=""):
    assert os.geteuid()==PEER_UID and os.getegid()==PEER_GID
    assert os.access(base/"writer",os.W_OK|os.X_OK) and not os.access(base/"state",os.X_OK)
    r=json.loads((base/"observation.json").read_text())
    r["dev"]=tuple(r["dev"])
    r["partitions"]=tuple(Partition(**{**p,"dev":tuple(p["dev"])}) for p in r["partitions"])
    record=BlockIdentity(**r)
    if mode=="stale":
        # Read actual server reply, not a local client preflight failure.
        assert crash_rpc(base/sock_name,{"op":"acquire","connection":old_cid,"job":"approved-job",
            "operator":PEER_UID,"destination":"lab-root"})["ok"] is False
        return
    if mode=="source-only":
        try:QualificationReader(record,"source-only",PEER_UID,"lab-root",lambda r:r==record,path=base/sock_name)
        except SourceDenied:return
        raise AssertionError("Independent writer review was bypassed")
    reader=QualificationReader(record,"approved-job",PEER_UID,"lab-root",lambda r:r==record,path=base/sock_name)
    try:
        payload=reader.read(0,512)
        assert payload==whole_disk("fixture-b")[:512]
        if mode=="release":
            assert reader.close() is True
        else:
            assert mode=="hold"
            print("PEER:HOLDING",flush=True)
            assert input()=="CHECK-AFTER-CRASH"
            try:reader.read(0,512)
            except SourceDenied:pass
            else:raise AssertionError("Dead authority continued supplying data")
            assert reader.close() is False and reader.released is False
            print("PEER:UNCONFIRMED",flush=True)
    finally:reader.close()


def process_stop(proc,*,crash=False):
    if proc.poll() is None:
        (proc.kill if crash else proc.terminate)()
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
    if crash:assert proc.returncode==-signal.SIGKILL,"Unexpected authority exit"


def crash_trial(policy,inv,new_b):
    # The fixture directory is private while the app peer can traverse only the
    # socket parent and read the synthetic observation. State cannot be edited
    # by the peer. Keep each service socket distinct across process epochs.
    with tempfile.TemporaryDirectory(prefix="xel-crash-",dir="/var/tmp") as tmp:
        base=Path(tmp);base.chmod(0o711)
        state=base/"state";state.mkdir(mode=0o700)
        fd=os.open(state,os.O_DIRECTORY|os.O_RDONLY)
        try:AuthorityJournal.initialize(fd)
        finally:os.close(fd)
        writer=base/"writer";writer.mkdir(mode=0o700);os.chown(writer,PEER_UID,PEER_GID)
        st=writer.lstat()
        service=base/"service.json"
        service.write_text(json.dumps({"ports":sorted(policy.ports),"target":new_b.port,"writer":[st.st_dev,st.st_ino],
            "observations":sorted(record_token(r) for r in inv.scan())}));service.chmod(0o600)
        obs=base/"observation.json";obs.write_text(json.dumps(asdict(new_b)));obs.chmod(0o644)
        journal_path=state/AuthorityJournal.DATA
        processes=[]
        def start(sock):
            proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"--crash-authority",str(base),sock])
            processes.append(proc)
            def ready():
                assert proc.poll() is None,"Authority process exited during startup"
                if not (base/sock).exists():return None
                try:return crash_rpc(base/sock,{"op":"status"})
                except OSError:return None
            status=wait(ready,"Unix authority startup",90)
            assert status["ok"] is True
            return proc,status
        def peer(sock,mode,*args,hold=False):
            argv=[sys.executable,str(Path(__file__).resolve()),"--crash-peer",str(base),sock,mode,*args]
            proc=subprocess.Popen(argv,user=PEER_UID,group=PEER_GID,extra_groups=[],text=True,
                stdin=subprocess.PIPE if hold else subprocess.DEVNULL,stdout=subprocess.PIPE if hold else None)
            processes.append(proc)
            if not hold:assert proc.wait(timeout=90)==0
            return proc
        def connection(status):
            assert status["state"]=="disposable-qualification" and status["qualified"] is False
            match=[r for r in status["sources"] if r["port"]==new_b.port and r["read_only"]]
            assert len(match)==1
            return match[0]["connection"]
        try:
            first,status=start("first.sock");first_cid=connection(status)
            peer("first.sock","source-only")
            peer("first.sock","release")
            assert json.loads(journal_path.read_bytes())["holders"]=={}
            assert source_hash_checked(inv,new_b.port)==KNOWN["b"]["sha256"]
            print("PASS: actual peer-checked reviewed source + writer pair and explicit release cleared durable hold; missing writer review denied",flush=True)
            process_stop(first)
            assert first.returncode==0,"Released authority did not stop cleanly"
            second,status=start("second.sock");second_cid=connection(status)
            assert first_cid!=second_cid
            peer("second.sock","stale",first_cid)
            held=peer("second.sock","hold",hold=True)
            assert select.select([held.stdout],[],[],90)[0] and held.stdout.readline()=="PEER:HOLDING\n"
            durable=journal_path.read_bytes();holders=json.loads(durable)["holders"]
            assert set(holders)=={second_cid} and holders[second_cid]=={
                "path":new_b.path,"port":new_b.port,"dev":list(new_b.dev),"diskseq":new_b.diskseq}
            # This must be an actual kernel exclusivity refusal, not an arbitrary
            # application error while opening the second descriptor.
            try:duplicate=read_only_open(new_b)
            except SourceDenied as exc:assert isinstance(exc.__cause__,OSError) and exc.__cause__.errno==errno.EBUSY
            else:os.close(duplicate);raise AssertionError("Active worker failed kernel exclusivity")
            process_stop(second,crash=True)
            held.stdin.write("CHECK-AFTER-CRASH\n");held.stdin.flush()
            out,_=held.communicate(timeout=90)
            assert held.returncode==0 and out=="PEER:UNCONFIRMED\n",out
            assert journal_path.read_bytes()==durable,"Crash removed or changed uncertain hold"
            # Observe actual kernel FD release after parent/worker death; do not
            # clear the journal on that basis. Descriptor reopened only by lab
            # root for verification, never via blocked authority.
            def reopened():
                try:return source_hash_checked(inv,new_b.port)
                except SourceDenied:return None
            assert wait(reopened,"worker kernel release after authority death",30)==KNOWN["b"]["sha256"]
            third,status=start("third.sock")
            assert status["state"]=="blocked" and status["busy"]==1 and not status["sources"]
            peer("third.sock","stale",second_cid)
            assert journal_path.read_bytes()==durable
            process_stop(third)
            assert third.returncode==0,"Quarantined authority did not stop cleanly"
            assert journal_path.read_bytes()==durable
            print("PASS: actual authority SIGKILL while live worker exclusive FD held, uncertain release, stale epochs denied, restart quarantined exact durable holder, kernel released, no auto-clear",flush=True)
        finally:
            for proc in reversed(processes):process_stop(proc)



def main():
    global KNOWN
    assert os.geteuid()==0
    KNOWN=json.loads(Path("/root/xel-lab-sources.json").read_text())
    run("systemd-detect-virt","--vm","--quiet")
    run("uname","-a");run("dpkg-query","-W","udisks2","python3-dbus","cloud-init")
    # Guest starts with no USB disks. Host disconnects virtual NIC after apt.
    wait(network_down,"hypervisor link down")
    for p in Path("/sys/class/net").iterdir():
        if p.name!="lo":run("ip","link","set","dev",p.name,"down")
    assert network_down()
    run("systemctl","start","udisks2.service")
    marker("OFFLINE")
    # Both root hubs can have the same port number, but controller is fixed.
    ports={f"usb{i}/{p}" for i in range(1,17) for p in (1,2)}
    inv,disks=wait(lambda:find_devices(ports,{"1":"a","2":"b"}),"two USB masses")
    a,b=disks["1"],disks["2"]
    assert a.port!=b.port and not a.read_only and not b.read_only
    assert a.reason==b.reason=="BLOCK_READ_ONLY_REQUIRED"
    # Denied sibling on the same controller, internal virtio OS disk excluded.
    one=LinuxInventory(GuestPolicy(CONTROLLER,frozenset({a.port})))
    r=next(r for r in one.scan() if r.port==b.port)
    assert r.reason=="PORT_NOT_APPROVED" and not r.eligible
    try:read_only_open(r)
    except SourceDenied:pass
    else:raise AssertionError("Denied port opened")
    assert Path("/sys/class/block/vda").exists()
    assert not any(r.name.startswith("vd") for r in inv.scan())
    print("PASS: actual guest USB ancestry, distinct ports, denied sibling port, internal disk excluded")
    initial=show_guest_guard("before-udisks-trial")
    assert not initial["services"]["udisks2.service"]["ok"] and not initial["ok"]
    candidate=udisks_trial(a,inv)
    print("UDISKS:PASS" if candidate else "UDISKS:LIMIT",flush=True)
    mask_guest_services()
    policy=GuestPolicy(CONTROLLER,frozenset({a.port,b.port}))
    inv=LinuxInventory(policy,mountinfo=Path("/proc/1/mountinfo"))
    config=AuthorityConfig(65534,65534,65533,65533,())
    monitor=KernelMonitor()
    def authority(journal):
        # No job approvals at all in this source-only authority lab.
        return Authority(config,inv,monitor,guard=guest_guard,policy_current=lambda:True,
                         ticket=lambda:{},destination=lambda *a:False,journal=journal)
    def protected(auth):
        status=auth.status()
        if status["state"]!="disposable-qualification" or status["protected"]!=2:return None
        assert status["qualified"] is False
        return {r.port:(cid,r) for cid,r in auth.current.items()}
    with tempfile.TemporaryDirectory(prefix="xel-journal-") as temp:
        state=os.open(temp,os.O_DIRECTORY|os.O_RDONLY)
        try:
            AuthorityJournal.initialize(state)
            with AuthorityJournal(state) as journal:
                auth=authority(journal)
                records=wait(lambda:protected(auth),"independent C RO protection")
                old_a_id,old_a=records[a.port];old_b_id,old_b=records[b.port]
                assert not journal.holders
                af=read_only_open(old_a);bf=None
                try:
                    bf=read_only_open(old_b)
                    for fd,rec,label in ((af,old_a,"a"),(bf,old_b,"b")):
                        verify_fd(fd,rec)
                        assert source_hash(fd,rec.size)==KNOWN[label]["sha256"]
                        try:os.write(fd,b"forbidden")
                        except OSError as exc:assert exc.errno==errno.EBADF
                        else:raise AssertionError("Source FD allowed write")
                        try:duplicate=read_only_open(rec)
                        except SourceDenied:pass
                        else:
                            os.close(duplicate);raise AssertionError("Duplicate exclusive FD opened")
                    print("PASS: both initially writable virtual sources protected, exclusive RO FD and exact bytes")
                finally:
                    if bf is not None:os.close(bf)
                    os.close(af)
                # Independent event observation, not generated sysfs fixture.
                event=KernelMonitor()
                try:
                    marker("UNPLUG")
                    wait(lambda:len(inv.scan())==1 and inv.scan()[0].port==a.port,"B disappeared")
                    wait(event.changed,"kernel removal event")
                    auth.status()
                    assert old_b_id not in auth.current
                    assert source_hash_checked(inv,a.port)==KNOWN["a"]["sha256"]
                    marker("REATTACH")
                    wait(lambda:len(inv.scan())==2,"B reappeared")
                    wait(event.changed,"kernel add event")
                    records=wait(lambda:protected(auth),"reattached B protected")
                    new_b_id,new_b=records[b.port]
                    assert old_b.diskseq!=new_b.diskseq and old_b_id!=new_b_id
                    try:read_only_open(old_b)
                    except SourceDenied:pass
                    else:raise AssertionError("Old attachment descriptor accepted")
                    assert source_hash_checked(inv,b.port)==KNOWN["b"]["sha256"]
                    print("PASS: QMP removal/reinsertion, kernel events, new diskseq and rejected stale source")
                finally:event.close()
                auth.stop()
                # Persist an unresolved marker representing uncertain admission.
                # This is an injected interruption, NOT an actual crash of service.
                journal.reserve(uuid.uuid4().hex,new_b)
            with AuthorityJournal(state) as journal:
                assert journal.restart_blocked
                restarted=authority(journal);status=restarted.status()
                assert status["state"]=="blocked" and status["busy"]==1 and not status["sources"]
                restarted.stop()
            print("PASS: actual guest record, unresolved journal survives reopen and blocks C; no auto-clear")
        finally:os.close(state);monitor.close()
    crash_trial(policy,inv,new_b)
    print("CRASH:PASS",flush=True)
    print("C:PASS",flush=True)


def source_hash_checked(inv,port):
    rec=next(r for r in inv.scan() if r.port==port)
    fd=read_only_open(rec)
    try:return source_hash(fd,rec.size)
    finally:os.close(fd)


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--crash-authority":crash_authority(Path(sys.argv[2]),sys.argv[3])
    elif len(sys.argv) in (5,6) and sys.argv[1]=="--crash-peer":crash_peer(Path(sys.argv[2]),*sys.argv[3:])
    elif len(sys.argv)==1:main()
    else:raise SystemExit("Internal disposable guest invocation only")
