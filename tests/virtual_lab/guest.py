"""Executed as root only inside the disposable QEMU guest from host.py."""
import dbus
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import uuid

from xel_importer.c_source import GuestPolicy,LinuxInventory,KernelMonitor,read_only_open,verify_identity,verify_fd
from xel_importer.c_authority import Authority,AuthorityConfig,AuthorityJournal,guest_guard
from xel_importer.devices import SourceDenied

CONTROLLER="0000:00:06.0"
KNOWN=json.loads(Path("/root/xel-lab-sources.json").read_text())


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


def udisks_trial(record):
    # Explicit experiment only: no mounts, no writes, not an authority grant.
    try:
        bus=dbus.SystemBus()
        path="/org/freedesktop/UDisks2/block_devices/"+record.name
        obj=bus.get_object("org.freedesktop.UDisks2",path)
        properties=dbus.Interface(obj,"org.freedesktop.DBus.Properties")
        assert int(properties.Get("org.freedesktop.UDisks2.Block","Size"))==record.size
        api=dbus.Interface(obj,"org.freedesktop.UDisks2.Block")
        handle=api.OpenDevice("r",{"flags":dbus.Int32(os.O_EXCL|os.O_CLOEXEC)},timeout=20)
        fd=handle.take()
        try:
            verify_identity(fd,record)
            assert fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE==os.O_RDONLY
            try:other=os.open("/dev/"+record.name,os.O_RDONLY|os.O_EXCL|os.O_CLOEXEC)
            except OSError as exc:assert exc.errno==errno.EBUSY
            else:
                os.close(other)
                raise AssertionError("UDisks2 did not enforce exclusive holder")
            assert source_hash(fd,record.size)==KNOWN["a"]["sha256"]
        finally:os.close(fd)
        print("PASS: UDisks2 metadata and read-only exclusive-request FD; not proof of kernel RO or authorization")
    except dbus.DBusException as exc:
        # A rejected/unavailable experimental interface does not bless the
        # candidate. Independent C path below must still pass.
        print("LIMIT: UDisks2 candidate rejected:",exc.get_dbus_name())


def main():
    assert os.geteuid()==0
    run("systemd-detect-virt","--vm","--quiet")
    run("uname","-a");run("dpkg-query","-W","udisks2","python3-dbus","cloud-init")
    # Guest starts with no USB disks. Host disconnects virtual NIC after apt.
    wait(network_down,"hypervisor link down")
    for p in Path("/sys/class/net").iterdir():
        if p.name!="lo":run("ip","link","set","dev",p.name,"down")
    assert network_down()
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
    udisks_trial(a)
    run("systemctl","mask","--now","udisks2.service")
    run("systemctl","mask","autofs.service")
    assert guest_guard(),"Guest automount/virtualization guard failed"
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


def source_hash_checked(inv,port):
    rec=next(r for r in inv.scan() if r.port==port)
    fd=read_only_open(rec)
    try:return source_hash(fd,rec.size)
    finally:os.close(fd)


if __name__=="__main__":main()
