"""C guest source-only Linux primitives. Not an authorization to access live media.

The web service uses metadata only. The separate guest authority can protect
a strictly eligible device in a disposable qualification environment. No
mounts, filesystem probes, writable opens or arbitrary paths.
"""
from dataclasses import dataclass
import array
import fcntl
import json
import os
from pathlib import Path
import re
import socket
import stat
import uuid

from .devices import SourceDenied

# Linux UAPI asm-generic/ioctls on the supported linux/amd64 runtime.
BLKROSET = 0x125d
BLKROGET = 0x125e
BLKSSZGET = 0x1268
BLKGETSIZE64 = 0x80081272
BLKGETDISKSEQ = 0x80081280
BDF = re.compile(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]")
PORT = re.compile(r"usb[1-9][0-9]{0,3}/[1-9][0-9]*(?:\.[1-9][0-9]*)*")
NODE = re.compile(r"sd[a-z]{1,6}")
MAX_DISKS = 128
POLICY_PATH = Path("/etc/xel-importer/c-source-policy.json")


@dataclass(frozen=True)
class GuestPolicy:
    controller: str
    ports: frozenset[str]

    def __post_init__(self):
        if not isinstance(self.controller,str) or not BDF.fullmatch(self.controller):
            raise ValueError("Invalid guest controller PCI address")
        if not isinstance(self.ports,frozenset) or not 1 <= len(self.ports) <= 64 or any(
            not isinstance(p,str) or len(p)>80 or not PORT.fullmatch(p) for p in self.ports
        ):
            raise ValueError("Invalid approved guest USB ports")

    @classmethod
    def load(cls):
        # Fixed path, root-owned non-writable configuration and ancestors.
        # This is local policy, not proof of actual host/controller isolation.
        for parent in POLICY_PATH.parents:
            st = parent.lstat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
                raise PermissionError("Untrusted policy directory")
        fd = os.open(POLICY_PATH, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022 or st.st_size > 8192:
                raise PermissionError("Untrusted guest policy")
            with os.fdopen(fd,"r",encoding="utf-8",closefd=False) as file:
                data = json.loads(file.read(8193))
            if not isinstance(data,dict) or set(data)!={"controller","ports"} or not isinstance(data["ports"],list):
                raise ValueError("Invalid guest policy")
            return cls(data["controller"],frozenset(data["ports"]))
        finally:
            os.close(fd)


@dataclass(frozen=True)
class Partition:
    number: int
    dev: tuple[int,int]
    size: int
    read_only: bool


@dataclass(frozen=True)
class BlockIdentity:
    name: str
    path: str
    dev: tuple[int,int]
    diskseq: int
    size: int
    sector: int
    port: str
    model: str
    reader_hint: str
    partitions: tuple[Partition,...]
    eligible: bool
    read_only: bool
    reason: str
    serial_hint: str | None = None


def _text(path, maximum=256):
    with path.open("r",encoding="utf-8",errors="strict") as file:
        value=file.read(maximum+1)
    if len(value)>maximum:
        raise ValueError("Oversized kernel metadata")
    return value.strip()


def _number(path, limit=(1<<63)-1):
    raw=_text(path,32)
    if not raw.isascii() or not raw.isdecimal() or int(raw)>limit:
        raise ValueError("Invalid kernel numeric metadata")
    return int(raw)


def _dev(path):
    raw=_text(path,48)
    if not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}",raw):
        raise ValueError("Invalid block device number")
    major,minor=map(int,raw.split(":"))
    return major,minor


def _safe_text(value):
    return "".join(c for c in value if c.isprintable())[:100]


class LinuxInventory:
    """Discover actual USB/SCSI block ancestry below a configured guest PCI controller.

    Linux sysfs diskseq is monotonic per drive attachment (kernel ABI).
    USB descriptors/serials are only hints, never persistent medium proof.
    No data sectors or device nodes are opened here.
    """
    def __init__(self, policy, sysfs=Path("/sys"), mountinfo=Path("/proc/self/mountinfo"), swaps=Path("/proc/swaps")):
        self.policy=policy
        self.sysfs=Path(sysfs)
        self.mountinfo=Path(mountinfo)
        self.swaps=Path(swaps)

    def _in_use(self):
        used=set()
        # Even a read-only mount prevents exclusive acquisition. The dedicated
        # guest must also have automount disabled and no other mount namespaces
        # accessing the passed controller. O_EXCL is rechecked by the worker.
        for line in self.mountinfo.read_text().splitlines():
            fields=line.split()
            if len(fields)<10 or not re.fullmatch(r"\d+:\d+",fields[2]):
                raise ValueError("Invalid mount inventory")
            used.add(tuple(map(int,fields[2].split(":"))))
        lines=self.swaps.read_text().splitlines()
        if not lines or not lines[0].startswith("Filename"):
            raise ValueError("Invalid swap inventory")
        for line in lines[1:]:
            name=line.split()[0]
            # Swap files are covered by their mounted filesystem. Any unknown
            # path is an unsafe observation, not an excuse to skip the check.
            if "\\" in name:
                raise ValueError("Unrecognized swap path")
            st=os.stat(name)
            if stat.S_ISBLK(st.st_mode):
                used.add((os.major(st.st_rdev),os.minor(st.st_rdev)))
        return used

    def scan(self):
        used=self._in_use()
        root=(self.sysfs/"devices").resolve(strict=True)
        nodes=list((self.sysfs/"class/block").iterdir())
        if len(nodes)>2048:
            raise SourceDenied("Block inventory exceeds safe bounds")
        output=[]
        for node in sorted(nodes):
            if not NODE.fullmatch(node.name):
                continue
            try:
                path=node.resolve(strict=True)
                if not path.is_relative_to(root) or path.name!=node.name:
                    continue
                interface=next((x for x in path.parents if (x/"bInterfaceClass").exists()),None)
                if interface is None or _text(interface/"bInterfaceClass").lower()!="08":
                    continue
                controller=next((x for x in interface.parents if BDF.fullmatch(x.name)),None)
                if controller is None or controller.name!=self.policy.controller or not _text(controller/"class").startswith("0x0c03"):
                    continue
                usb=interface.parent
                hub=next((x for x in usb.parents if re.fullmatch(r"usb[1-9][0-9]{0,3}",x.name)),None)
                if hub is None or hub.parent!=controller:
                    continue
                if not all(re.fullmatch(r"[0-9a-fA-F]{4}",_text(usb/k)) for k in ("idVendor","idProduct")):
                    continue
                port=hub.name+"/"+_text(usb/"devpath")
                if not PORT.fullmatch(port):
                    continue
                number=_dev(path/"dev")
                seq=_number(path/"diskseq")
                size=_number(path/"size",((1<<63)-1)//512)*512
                sector=_number(path/"queue/logical_block_size",65536)
                ro=_number(path/"ro",1)==1
                if not seq or not size or sector not in (512,1024,2048,4096) or size%sector:
                    continue
                mounted=number in used or any((path/"holders").iterdir())
                parts=[]
                for entry in path.iterdir():
                    if not (entry/"partition").exists():
                        continue
                    pdev=_dev(entry/"dev")
                    pro=_number(entry/"ro",1)==1
                    psize=_number(entry/"size",size//512)*512
                    pnumber=_number(entry/"partition",65535)
                    if not pnumber or not psize:
                        raise ValueError("Invalid partition")
                    mounted=mounted or pdev in used or any((entry/"holders").iterdir())
                    parts.append(Partition(pnumber,pdev,psize,pro))
                if len(parts)>256 or len({p.number for p in parts})!=len(parts):
                    raise ValueError("Invalid partition table metadata")
                read_only=ro and all(p.read_only for p in parts)
                permitted=port in self.policy.ports
                reason=("PORT_NOT_APPROVED" if not permitted else "SOURCE_IN_USE" if mounted
                        else "BLOCK_READ_ONLY_REQUIRED" if not read_only else "TARGET_QUALIFICATION_REQUIRED")
                try: model=_safe_text(_text(path/"device/model"))
                except (OSError,ValueError): model="USB storage"
                hint=port+"/"+_text(usb/"idVendor")+":"+_text(usb/"idProduct")
                try: serial=_safe_text(_text(usb/"serial")) or None
                except (OSError,ValueError,UnicodeError): serial=None
                output.append(BlockIdentity(node.name,str(path),number,seq,size,sector,port,model or "USB storage",
                                           hint,tuple(sorted(parts,key=lambda p:p.number)),permitted and read_only and not mounted,
                                           read_only,reason,serial))
            except (OSError,ValueError,RuntimeError,UnicodeError):
                # Vanished/ambiguous/incomplete device: omit, invalidating any old lease.
                continue
            if len(output)>MAX_DISKS:
                raise SourceDenied("USB inventory exceeds safe bounds")
        return output


def merge_events(first, second):
    """Global/uncertain invalidation dominates a batch of identified events."""
    if first is True or second is True:
        return True
    if first is False: first=frozenset()
    if second is False: second=frozenset()
    if not isinstance(first,frozenset) or not isinstance(second,frozenset):
        raise SourceDenied("Unknown kernel event scope")
    return first|second


def _event_path(path):
    if not isinstance(path,str) or not path.startswith("/devices/") or len(path)>4096:
        return False
    return all(part not in ("",".","..") and part.isascii() and part.isprintable()
               for part in path.split("/")[1:])


def block_event(data):
    """Return one identified block event, None for nonblock, True if uncertain."""
    try:
        if not data.endswith(b"\0"):return True
        header,*fields=data[:-1].decode("ascii").split("\0")
        props={}
        for field in fields:
            key,sep,value=field.partition("=")
            if not sep or not key or key in props:return True
            props[key]=value
        action=props["ACTION"];path=props["DEVPATH"];subsystem=props["SUBSYSTEM"]
        if header!=action+"@"+path or not re.fullmatch(r"[a-zA-Z0-9_.-]+",subsystem):return True
        if subsystem!="block":return None
        kind=props.get("DEVTYPE")
        if action not in ("add","remove","change","bind","unbind") or kind not in ("disk","partition") or not _event_path(path):
            return True
        return path,kind
    except (UnicodeError,KeyError,ValueError):
        return True


def _independent_loop(path, kind, records):
    if kind != "disk" or not isinstance(path, str):
        return False
    loop = re.fullmatch(r"/devices/virtual/block/loop(0|[1-9][0-9]{0,4})", path)
    if not loop or int(loop[1]) >= 65536:
        return False
    dev = (7, int(loop[1]))
    return all(r.dev != dev and all(p.dev != dev for p in r.partitions) for r in records)


def finish_inventory(inventory, monitor, records, events, *, managed=False):
    """Require a quiet scan. Only disjoint broker loop events may extend the retry."""
    for attempt in range(5):
        more = monitor.changed()
        if more is False:
            return records, events
        events = merge_events(events, more)
        only_loops = isinstance(events, frozenset) and bool(events) and all(
            _independent_loop(path, kind, records) for path, kind in events)
        if attempt and not only_loops and not managed:
            raise SourceDenied("Inventory changed during reconciliation")
        if attempt == 4:
            break
        fresh = inventory.scan()
        if only_loops and fresh != records:
            raise SourceDenied("USB inventory changed during loop events")
        records = fresh
    raise SourceDenied("Inventory did not settle")


class ConnectionTracker:
    """Opaque per-observation ids; any state or epoch change invalidates approval."""
    def __init__(self):
        self.current={}

    def changed_paths(self, records):
        """Keep losses seen before protection or rescan even if a later scan matches."""
        observed = {r.path:r for r in records}
        return {path for path, (_, r) in self.current.items() if observed.get(path) != r}

    def reconcile(self, records, *, invalidate=False, events=False, sysfs=Path("/sys"), forced=(), retired=()):
        old=self.current
        records=list(records)
        invalid_paths=set(forced)
        known=[r for _,r in old.values()]+records
        # A late disk or child event can arrive several scans after removal.
        # Retired paths identify the affected port, never a new read grant.
        paths={r.path for r in known}
        known.extend(r for r in retired if r.path not in paths)
        if events is True:
            invalidate=True
        elif events is not False and not isinstance(events,frozenset):
            invalidate=True
        elif events:
            # Map only known old/new disk or direct partition paths. Never
            # resolve a removed event path or assume an unknown holder unrelated.
            try:root=Path(sysfs).resolve(strict=True)
            except (OSError,ValueError,TypeError,RuntimeError):
                invalidate=True
                events=frozenset()
            for event in events:
                if not isinstance(event,tuple) or len(event)!=2:
                    invalidate=True;break
                path,kind=event
                if not _event_path(path) or kind not in ("disk","partition"):
                    invalidate=True;break
                absolute=root/path.lstrip("/")
                matches=set()
                for r in known:
                    disk=Path(r.path)
                    if kind=="disk" and absolute==disk:
                        matches.add(r.path)
                    elif kind=="partition" and absolute.parent==disk and re.fullmatch(re.escape(r.name)+r"[1-9][0-9]*",absolute.name):
                        matches.add(r.path)
                # Each read-only broker slice creates a kernel virtual loop
                # disk. It is not a USB disk or a partition of one. Reconcile
                # the fresh inventory below, retaining only unchanged epochs.
                # Never exempt an observed device, alias, or an unknown path.
                if not matches and _independent_loop(path,kind,known):
                    continue
                if len(matches)!=1:
                    invalidate=True;break
                invalid_paths.update(matches)
        # Different LUNs on the same physical port are not independent readers.
        invalid_ports={r.port for r in known if r.path in invalid_paths}
        self.current={}
        for record in records:
            previous=old.get(record.path)
            cid=previous[0] if not invalidate and record.port not in invalid_ports and previous and previous[1]==record else uuid.uuid4().hex
            self.current[record.path]=(cid,record)
        active=list(self.current.values())
        removed={cid for cid,_ in old.values()}-{cid for cid,_ in active}
        return active,removed


class KernelMonitor:
    """Nonblocking kernel events are invalidation hints only, never grants.

    Rescan sysfs after startup and each event; lost events force a new epoch.
    The kernel netlink address (pid 0) is checked rather than trusting payload.
    """
    def __init__(self):
        self.sock=socket.socket(socket.AF_NETLINK,socket.SOCK_DGRAM|socket.SOCK_NONBLOCK,15)
        try:self.sock.bind((0,1))
        except BaseException:
            self.sock.close()
            raise

    def changed(self):
        changed=False
        for _ in range(256):
            try:
                data,_,flags,addr=self.sock.recvmsg(65536)
            except BlockingIOError:
                return changed
            except OSError as exc:
                raise SourceDenied("Kernel event monitor unavailable") from exc
            if flags & (socket.MSG_TRUNC|socket.MSG_CTRUNC):
                raise SourceDenied("Kernel event truncated")
            if addr[0]!=0:
                continue
            event=block_event(data)
            if event is not None:
                changed=merge_events(changed,True if event is True else frozenset({event}))
        # An event flood is not a trusted observation epoch.
        raise SourceDenied("Kernel event budget exceeded")

    def close(self):
        self.sock.close()


def _ioctl_number(fd, request, kind):
    result=array.array(kind,[0])
    fcntl.ioctl(fd,request,result,True)
    return int(result[0])


def verify_identity(fd, record):
    """Check actual opened descriptor and generation, independent of RO state."""
    st=os.fstat(fd)
    if not stat.S_ISBLK(st.st_mode) or (os.major(st.st_rdev),os.minor(st.st_rdev))!=record.dev:
        raise SourceDenied("Block node identity mismatch")
    if fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:
        raise SourceDenied("Source descriptor is not read-only")
    if (_ioctl_number(fd,BLKGETDISKSEQ,"Q")!=record.diskseq
        or _ioctl_number(fd,BLKGETSIZE64,"Q")!=record.size or _ioctl_number(fd,BLKSSZGET,"i")!=record.sector):
        raise SourceDenied("Kernel generation or geometry changed")


def verify_fd(fd, record):
    verify_identity(fd,record)
    if _ioctl_number(fd,BLKROGET,"i")!=1:
        raise SourceDenied("Kernel read-only protection changed")


def protect_fd(fd, record):
    """One-way kernel protection. Caller must hold a fresh exclusive eligible FD.

    No on-disk write; never clear the flag. Recheck identity before and after.
    The production gate stays closed until target qualification.
    """
    verify_identity(fd,record)
    if _ioctl_number(fd,BLKROGET,"i")!=1:
        fcntl.ioctl(fd,BLKROSET,array.array("i",[1]),True)
    verify_fd(fd,record)


def read_only_open(record, dev_root=Path("/dev")):
    """Low-level worker primitive; never called directly by HTTP routes.

    O_EXCL rejects busy block devices, O_NOFOLLOW rejects path substitution,
    diskseq and geometry reject reused major/minor. No ioctl mutates the disk.
    A writable kernel device is refused, not automatically changed.
    """
    if not record.eligible or not NODE.fullmatch(record.name):
        raise SourceDenied("Source not eligible")
    fd=None
    try:
        # lstat avoids opening character devices or regular files at all.
        node=Path(dev_root)/record.name
        st=node.lstat()
        if not stat.S_ISBLK(st.st_mode) or (os.major(st.st_rdev),os.minor(st.st_rdev))!=record.dev:
            raise SourceDenied("Block node identity mismatch")
        fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        verify_fd(fd,record)
        result=fd
        fd=None
        return result
    except OSError as exc:
        raise SourceDenied("Read-only exclusive block open refused") from exc
    finally:
        if fd is not None: os.close(fd)


@dataclass(frozen=True)
class LeaseChecks:
    connection: bool
    port: bool
    source_grant: bool
    destination: bool
    target_qualified: bool

    def allowed(self):
        return all(value is True for value in (self.connection,self.port,self.source_grant,self.destination,self.target_qualified))


class SourceLease:
    """Internal isolated-worker lease. Revalidate before and after each bounded read.

    Authority callback must atomically recheck connection, port, operator grant
    and destination; target gate is currently closed in the web adapter. Never
    export an FD from this object to an unmanaged process. A stalled kernel
    read needs worker-process supervision (Run 8/9); closing another FD is not
    revocation of a duplicated FD.
    """
    def __init__(self, record, authorized):
        self.record=record
        self.authorized=authorized
        self.fd=None
        if not self._authorized(): raise SourceDenied("Independent source and destination approval required")
        self.fd=read_only_open(record)
        try:self._validate()
        except BaseException:
            self.close()
            raise

    def _authorized(self):
        try:result=self.authorized(self.record)
        except Exception:return False
        return isinstance(result,LeaseChecks) and result.allowed()

    def _validate(self):
        if self.fd is None or not self._authorized():
            raise SourceDenied("Lease revoked or stale")
        try:verify_fd(self.fd,self.record)
        except OSError as exc:raise SourceDenied("Source protection check failed") from exc

    def read(self, offset, length):
        if type(offset) is not int or type(length) is not int or offset<0 or not 0<=length<=1048576 or offset+length>self.record.size:
            raise SourceDenied("Invalid source read range")
        try:
            self._validate()
            data=os.pread(self.fd,length,offset)
            self._validate()
            return data
        except (OSError,SourceDenied) as exc:
            self.close()
            raise SourceDenied("Source interrupted; preserve partial output") from exc

    def close(self):
        if self.fd is not None:
            fd,self.fd=self.fd,None
            os.close(fd)
