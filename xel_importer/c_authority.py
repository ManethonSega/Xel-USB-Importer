"""Option C guest-only acquisition candidate for disposable qualification.

Root owns the controller and local policy. The web service never receives an
open descriptor. Only the reviewed peer may request a scoped import.
No source paths, mount commands or writable operations are accepted over IPC.
"""
import base64
import fcntl
import hashlib
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import signal
import socket
import select
import socketserver
import stat
import struct
import subprocess
import sys
import threading
import time
import uuid

from . import storage
from .c_source import (GuestPolicy, LinuxInventory, ConnectionTracker, KernelMonitor, finish_inventory,
                       LeaseChecks, protect_fd, verify_identity, NODE)
from .devices import SourceDenied
from .protected_worker import ProtectedWorker, MAX_READ
from .devices import MediaReadError

CONFIG = Path("/etc/xel-importer/c-authority-policy.json")
TICKET = Path("/etc/xel-importer/c-authority-ticket.json")
SOCKET = Path("/run/xel-importer-authority/control.sock")
STATE = Path("/var/lib/xel-importer-authority")
TOKEN = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
CID = re.compile(r"[0-9a-f]{32}")
MAX_REQUEST = 4096
MAX_CLIENTS = 8


def _state_directory():
    # The independent authority owns this fixed local state directory. No web
    # account, caller-supplied path, shared archive or volatile /run directory.
    if os.geteuid()!=0:raise SourceDenied("Authority state requires local administrator")
    for parent in STATE.parents:
        st=parent.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
            raise SourceDenied("Untrusted authority state parent")
    return os.open(STATE,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)


def managed_workers_exited():
    # The managed unit uses KillMode=control-group. A service restart
    # cannot retire any reservation until the old workers are gone.
    group=Path('/sys/fs/cgroup/system.slice/xel-c-authority.service')
    try:
        return ((group/'cgroup.procs').read_text().split()==[str(os.getpid())]
                and not any(p.is_dir() for p in group.iterdir()))
    except OSError:return False


class AuthorityJournal:
    """Independent local crash marker. Open nothing until its marker is durable.

    A missing, corrupt, replaced or unavailable journal is a denial, not an
    empty set. A prior-process marker blocks *all* source activity: neither
    kernel dev numbers nor USB port paths prove identity across a restart.
    The private lab can supply an already trusted directory FD; serve() uses
    only the fixed root-owned state directory. No IPC command clears markers.
    """
    DATA="holders.json"
    LOCK="authority.lock"
    MAX=128
    BYTES=1024*1024
    FILE_FLAGS=os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK

    @staticmethod
    def _private_directory(fd):
        st=os.fstat(fd)
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o077:
            raise SourceDenied("Untrusted private authority state directory")

    @staticmethod
    def _private_file(fd):
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o077 or st.st_nlink!=1:
            raise SourceDenied("Untrusted authority state file")

    @classmethod
    def initialize(cls,fd):
        # Explicit one-time administrator setup only. Never repair/reset a
        # previously initialized, incomplete or nonempty directory.
        cls._private_directory(fd)
        if os.listdir(fd):raise SourceDenied("Authority state already exists; independent review required")
        lock=os.open(cls.LOCK,os.O_CREAT|os.O_EXCL|os.O_RDWR|cls.FILE_FLAGS,0o600,dir_fd=fd)
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with os.fdopen(os.open(cls.DATA,os.O_CREAT|os.O_EXCL|os.O_WRONLY|cls.FILE_FLAGS,0o600,dir_fd=fd),"wb") as out:
                out.write(b'{"version":1,"holders":{}}\n');out.flush();os.fsync(out.fileno())
            os.fsync(lock);os.fsync(fd)
        finally:os.close(lock)

    def __init__(self,fd):
        self.fd=os.dup(fd);self.lockfd=None;self.failed=False
        try:
            self._private_directory(self.fd)
            self.lockfd=os.open(self.LOCK,os.O_RDWR|self.FILE_FLAGS,dir_fd=self.fd)
            self._private_file(self.lockfd)
            fcntl.flock(self.lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.holders=self._load()
            self.restart_blocked=bool(self.holders)
        except BaseException:
            self.close();raise

    def _load(self):
        self._private_directory(self.fd)
        # Refuse state if the lock path has been replaced/unlinked, even while
        # its previously opened inode is still locked in this process.
        self._private_file(self.lockfd)
        lock=os.stat(self.LOCK,dir_fd=self.fd,follow_symlinks=False)
        own=os.fstat(self.lockfd)
        if (lock.st_dev,lock.st_ino)!=(own.st_dev,own.st_ino):raise SourceDenied("Authority state lock changed")
        # A previous interrupted atomic write is also left for review. Do not
        # silently discard a temporary holder record after a crash.
        if set(os.listdir(self.fd))!={self.LOCK,self.DATA}:
            raise SourceDenied("Incomplete or unexpected authority state; review required")
        with os.fdopen(os.open(self.DATA,os.O_RDONLY|self.FILE_FLAGS,dir_fd=self.fd),"rb") as file:
            self._private_file(file.fileno())
            data=file.read(self.BYTES+1)
        if len(data)>self.BYTES:raise SourceDenied("Authority journal exceeds bound")
        def unique(pairs):
            result={}
            for key,value in pairs:
                if key in result:raise SourceDenied("Duplicate authority journal key")
                result[key]=value
            return result
        value=json.loads(data,object_pairs_hook=unique)
        if (not isinstance(value,dict) or set(value)!={"version","holders"} or type(value["version"]) is not int
            or value["version"]!=1 or not isinstance(value["holders"],dict) or len(value["holders"])>self.MAX):
            raise SourceDenied("Invalid authority journal")
        for cid,row in value["holders"].items():
            if (not CID.fullmatch(cid) or not isinstance(row,dict) or set(row)!={"path","port","dev","diskseq"}
                or not isinstance(row["path"],str) or not 1<=len(row["path"])<=4096 or not row["path"].startswith("/")
                or not isinstance(row["port"],str) or not 1<=len(row["port"])<=128
                or not isinstance(row["dev"],list) or len(row["dev"])!=2
                or any(type(n) is not int or n<0 or n>=2**32 for n in row["dev"])
                or type(row["diskseq"]) is not int or not 0<row["diskseq"]<2**64):
                raise SourceDenied("Invalid holder identity")
        return value["holders"]

    def healthy(self):
        if self.failed or self.fd is None:return False
        try:
            if self._load()!=self.holders:raise SourceDenied("Authority journal changed")
            return True
        except Exception:
            self.failed=True;return False

    def _save(self,holders):
        if self.restart_blocked or not self.healthy():raise SourceDenied("Independent holder-state review required")
        name="pending-"+uuid.uuid4().hex
        try:
            data=json.dumps({"version":1,"holders":holders},sort_keys=True,separators=(",",":")).encode()+b"\n"
            if len(data)>self.BYTES or len(holders)>self.MAX:raise SourceDenied("Authority journal exceeds bound")
            with os.fdopen(os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|self.FILE_FLAGS,0o600,dir_fd=self.fd),"wb") as out:
                out.write(data);out.flush();os.fsync(out.fileno())
            os.replace(name,self.DATA,src_dir_fd=self.fd,dst_dir_fd=self.fd)
            os.fsync(self.fd)
            self.holders=holders
            if not self.healthy():raise SourceDenied("Cannot verify persisted holder state")
        except BaseException:
            # Keep any pending file: neither this process nor its successor
            # may treat interrupted durable admission as an empty journal.
            self.failed=True;raise

    def reserve(self,cid,record):
        if cid in self.holders:raise SourceDenied("Holder already recorded")
        row={"path":record.path,"port":record.port,"dev":list(record.dev),"diskseq":record.diskseq}
        self._save({**self.holders,cid:row})

    def clear_confirmed(self,cid):
        if cid not in self.holders:raise SourceDenied("Holder record missing")
        self._save({k:v for k,v in self.holders.items() if k!=cid})

    def close(self):
        if self.lockfd is not None:os.close(self.lockfd);self.lockfd=None
        if self.fd is not None:os.close(self.fd);self.fd=None

    def __enter__(self):return self
    def __exit__(self,*args):self.close()


def record_token(record):
    """Match independently observed device generations without passing /dev paths."""
    return hashlib.sha256(json.dumps(asdict(record),sort_keys=True,separators=(",",":")).encode()).hexdigest()


def trusted_json(path):
    """Fixed root-owned file, all ancestors trusted, no symlinks."""
    path = Path(path)
    for parent in path.parents:
        st = parent.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
            raise SourceDenied("Untrusted authority directory")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022 or st.st_size > 32768:
            raise SourceDenied("Untrusted authority file")
        with os.fdopen(fd, "r", encoding="utf-8", closefd=False) as file:
            raw=file.read(32769)
            if len(raw)>32768:raise SourceDenied("Oversized authority file")
            def unique(pairs):
                result={}
                for key,value in pairs:
                    if key in result:raise SourceDenied("Duplicate authority field")
                    result[key]=value
                return result
            try:return json.loads(raw,object_pairs_hook=unique)
            except RecursionError as exc:raise ValueError('Authority JSON nesting exceeds bound') from exc
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Destination:
    id: str
    path: str
    source: str
    operators: tuple[int, ...]

    @classmethod
    def parse(cls, row):
        if not isinstance(row, dict) or set(row) != {"id", "path", "source", "operators"}:
            raise ValueError("Invalid authority destination")
        i, p, s, users = (row[k] for k in ("id", "path", "source", "operators"))
        if (not isinstance(i,str) or not TOKEN.fullmatch(i) or not isinstance(p,str)
            or not p.startswith("/mnt/") or str(Path(p)) != p or ".." in Path(p).parts or "\x00" in p
            or not isinstance(s,str) or not s.startswith("//") or len(s)>400
            or not isinstance(users,list) or not 1<=len(users)<=64
            or any(type(u) is not int or u<=0 for u in users)):
            raise ValueError("Invalid authority destination scope")
        return cls(i,p,s,tuple(sorted(set(users))))


@dataclass(frozen=True)
class AuthorityConfig:
    peer_uid: int
    peer_gid: int
    worker_uid: int
    worker_gid: int
    destinations: tuple[Destination, ...]

    @classmethod
    def parse(cls, data):
        if (not isinstance(data,dict) or set(data)!={"purpose","peer_uid","peer_gid","worker_uid","worker_gid","destinations"}
            or data["purpose"]!="disposable-guest-qualification"
            or any(type(data[k]) is not int or not 0<data[k]<2**31 for k in ("peer_uid","peer_gid","worker_uid","worker_gid"))
            or data["worker_uid"]==data["peer_uid"] or data["worker_gid"]==data["peer_gid"]
            or not isinstance(data["destinations"],list) or len(data["destinations"])>32):
            raise ValueError("Authority is restricted to explicit disposable guest qualification")
        roots=tuple(Destination.parse(r) for r in data["destinations"])
        if len({r.id for r in roots})!=len(roots):raise ValueError("Duplicate authority destination")
        return cls(data["peer_uid"],data["peer_gid"],data["worker_uid"],data["worker_gid"],roots)

    @classmethod
    def load(cls):
        return cls.parse(trusted_json(CONFIG))


@dataclass(frozen=True)
class Ticket:
    connection: str
    job: str
    operator: int
    destination: str
    expires: float

    @classmethod
    def parse(cls, data, now):
        if not isinstance(data,dict) or set(data)!={"connection","job","operator","destination","expires"}:
            raise ValueError("Invalid local ticket")
        c,j,u,d,e=(data[k] for k in ("connection","job","operator","destination","expires"))
        if (not isinstance(c,str) or not CID.fullmatch(c) or not isinstance(j,str) or not TOKEN.fullmatch(j)
            or type(u) is not int or u<=0 or not isinstance(d,str) or not TOKEN.fullmatch(d)
            or type(e) not in (int,float) or not now<e<=now+900):
            raise ValueError("Ticket expired or malformed")
        return cls(c,j,u,d,float(e))


def _command(argv, **kwargs):
    return subprocess.run(argv, capture_output=True, text=True, timeout=3, **kwargs)


# System manager only, fixed executable/environment; never apply configuration
# changes from this read-only guard. In particular a missing service is not a
# permanent mask and a stopped but unmasked service can be activated by D-Bus.
_GUARD_ENV={"PATH":"/usr/bin:/bin","LANG":"C","LC_ALL":"C","SYSTEMD_COLORS":"0"}
_GUARD_STATES={"LoadState":"masked","UnitFileState":"masked","ActiveState":"inactive",
               "SubState":"dead","MainPID":"0","ControlPID":"0","NeedDaemonReload":"no"}


def _guard_query(argv):
    try:
        result=_command(argv,env=_GUARD_ENV)
    except subprocess.TimeoutExpired:return None,"timeout"
    except (OSError,UnicodeError):return None,"unavailable"
    if result.returncode!=0:return result,"nonzero-exit"
    if len(result.stdout)>65536:return None,"oversized-output"
    return result,None


def _named_properties(stdout, names):
    values={}
    for line in stdout.splitlines():
        key,sep,value=line.partition("=")
        if not sep or key not in names or key in values or not value or len(value)>256:
            raise ValueError("Malformed systemd property output")
        values[key]=value
    if set(values)!=set(names):raise ValueError("Incomplete systemd property output")
    return values


def guest_guard_report():
    """Fixed, read-only security observations; VM detection is not isolation proof.

    Reports are for local disposable qualification diagnostics, not web API
    responses. Unknown/malformed/failed observations always deny access.
    """
    report={"ok":False,"root":os.geteuid()==0,"vm":False,"services":{},"automounts":{}}
    if not report["root"]:return report
    _,error=_guard_query(["/usr/bin/systemd-detect-virt","--vm","--quiet"])
    report["vm"]=error is None
    if error is not None:
        report["vm_error"]=error
        return report
    base=["/usr/bin/systemctl","--system","--no-pager"]
    for service in ("udisks2.service","autofs.service"):
        expected={"Id":service,**_GUARD_STATES}
        result,error=_guard_query(base+["show","--all","--property="+",".join(expected),service])
        check={"ok":False,"error":error}
        report["services"][service]=check
        if error is None:
            try:values=_named_properties(result.stdout,expected)
            except ValueError:check["error"]="malformed-properties"
            else:
                check["properties"]=values
                check["mismatch"]=[key for key,value in expected.items() if values[key]!=value]
                check["ok"]=not check["mismatch"]
                if not check["ok"]:check["error"]="unsafe-state"
    result,error=_guard_query(base+["list-units","--type=automount","--all","--no-legend","--plain"])
    check={"ok":False,"error":error,"units":[]};report["automounts"]=check
    if error is None:
        seen=set()
        for line in result.stdout.splitlines():
            if not line.strip():continue
            row=line.split(None,4)
            if len(row)<4 or not row[0].endswith(".automount") or len(row[0])>256 or row[0] in seen:
                check["error"]="malformed-unit-list";break
            name,load,active,sub=row[:4];seen.add(name)
            check["units"].append({"unit":name,"load":load,"active":active,"sub":sub})
            # Refuse *all* non-inactive automounts, including transient or
            # failed states. No special-case exemption for binfmt_misc.
            if load not in ("loaded","masked","not-found") or active!="inactive" or sub!="dead":
                check["error"]="unsafe-automount-state"
        check["ok"]=check["error"] is None
    report["ok"]=all(check["ok"] for check in report["services"].values()) and report["automounts"]["ok"]
    return report


def guest_guard():
    """Conservative guest-only prerequisite; never changes the OS/controller."""
    return guest_guard_report()["ok"]


def _unmounted_everywhere(record, proc=Path("/proc")):
    """Check all observable mount namespaces immediately before exclusive open.

    Unknown permissions/format fail closed. A disappearing task is harmless;
    the exclusive block open remains the independent kernel guard.
    """
    used={record.dev,*(p.dev for p in record.partitions)}
    seen=set()
    entries=[p for p in proc.iterdir() if p.name.isdecimal()]
    if len(entries)>8192:raise SourceDenied("Mount namespace inventory exceeds bound")
    for entry in entries:
        try:
            ns=(entry/"ns/mnt").stat().st_ino
            if ns in seen:continue
            for line in (entry/"mountinfo").read_text().splitlines():
                f=line.split()
                if len(f)<10 or not re.fullmatch(r"[0-9]+:[0-9]+",f[2]):
                    raise SourceDenied("Malformed mount namespace")
                if tuple(map(int,f[2].split(":"))) in used:return False
            seen.add(ns)
        except (FileNotFoundError,ProcessLookupError):
            continue
    return True


def protect_record(record, inventory, dev_root=Path("/dev")):
    """Only invoked by the independent authority on its own fresh inventory.

    O_RDONLY + O_EXCL + diskseq, before the one-way BLKROSET. No operation
    clears protection, even at release or shutdown.
    """
    if record.read_only or record.reason!="BLOCK_READ_ONLY_REQUIRED" or not NODE.fullmatch(record.name):
        raise SourceDenied("Source is not eligible for automatic protection")
    if record not in inventory.scan() or not _unmounted_everywhere(record):
        raise SourceDenied("Source changed or is mounted")
    node=Path(dev_root)/record.name
    st=node.lstat()
    if not stat.S_ISBLK(st.st_mode) or (os.major(st.st_rdev),os.minor(st.st_rdev))!=record.dev:
        raise SourceDenied("Block node identity mismatch")
    fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        verify_identity(fd,record)
        if record not in inventory.scan() or not _unmounted_everywhere(record):
            raise SourceDenied("Source changed while protection was requested")
        protect_fd(fd,record)
    finally:
        os.close(fd)


def destination_hint(root, uid, gid):
    """Check exact CIFS identity and access under the unprivileged peer.

    A read/write accessibility hint cannot qualify real TrueNAS ACL or quotas.
    The client writer must revalidate its own grant and actual output as well.
    """
    result=_command([sys.executable,"-m","xel_importer.c_authority","check-destination",
                     root.path,root.source],user=uid,group=gid,extra_groups=[])
    return result.returncode==0


def _check_destination(path, source):
    fd=storage.absolute_directory(path)
    try:
        storage.validate_root(fd,{"kind":"cifs","path":path,"source":source})
        return os.access(f"/proc/self/fd/{fd}",os.W_OK|os.X_OK)
    finally:
        os.close(fd)


class Authority:
    """Independent gate and lease lifecycle. No raw FD is returned to a client."""
    def __init__(self, config, inventory, monitor, *, guard, policy_current, ticket,
                 destination, protect=protect_record, worker_factory=ProtectedWorker.open,
                 clock=time.time, grant_broker=None, journal=None, mounted_layout=None):
        self.mounted_layout=mounted_layout
        self.grant_broker=grant_broker
        self.journal=journal
        self.config=config; self.inventory=inventory; self.monitor=monitor
        self.guard=guard; self.policy_current=policy_current; self.ticket=ticket
        self.destination=destination; self.protect=protect; self.worker_factory=worker_factory
        self.clock=clock; self.lock=threading.RLock(); self.tracker=ConnectionTracker()
        self.current={}; self.leases={}; self.lease_records={}; self.health="starting"; self.stopped=False
        self.detail=""
        self.failed_monitor=False; self.protection_attempts=set(); self.consumed=set()
        self.mounted_releases={}
        self.scan_releases=set()
        self.managed=False
        self.last_scan=0.0
        self.retired={}
        self.open_failures=set()

    def reap_managed(self):
        # Never wait for a worker lock inside the inventory lock. A watchdog
        # publishes released only after the child has exited and its FD is gone.
        for cid,worker in list(self.leases.items()):
            if worker is not None and worker.released is True:
                self._forget(cid,worker)
        # A failed constructor has no handler to clean it up. Verify that
        # the service has no child left, or prove this exact device is free.
        from .c_source import read_only_open
        for cid in list(self.open_failures):
            record=self.lease_records[cid]
            if not managed_workers_exited():
                try:os.close(read_only_open(record))
                except (SourceDenied,OSError):continue
            if self.journal is not None:self.journal.clear_confirmed(cid)
            self.open_failures.remove(cid)
            self.lease_records.pop(cid)
            self.leases.pop(cid)

    def refresh(self):
        with self.lock:
            records=[]
            try:
                if self.managed and self.failed_monitor and not self.stopped:
                    replacement=KernelMonitor()
                    if self.monitor is not None:self.monitor.close()
                    self.monitor=replacement
                    self.failed_monitor=False
                if self.stopped or self.failed_monitor or self.monitor is None or not self.guard() or not self.policy_current():
                    raise SourceDenied("Authority prerequisites unavailable")
                if self.journal is not None and (self.journal.restart_blocked or not self.journal.healthy()):
                    raise SourceDenied("Independent holder-state review required")
                if self.managed:self.reap_managed()
                try: changed=self.monitor.changed()
                except Exception:
                    self.failed_monitor=True
                    raise
                records=self.inventory.scan()
                forced=self.tracker.changed_paths(records)
                for r in records:
                    if r.read_only:self.protection_attempts.add((r.path,r.diskseq))
                    if r.reason=="BLOCK_READ_ONLY_REQUIRED":
                        key=(r.path,r.diskseq)
                        if key in self.protection_attempts:continue
                        self.protection_attempts.add(key)
                        # Never restore protection behind an already issued lease.
                        if self._busy(r):continue
                        if not self.policy_current() or not self.guard():raise SourceDenied("Protection policy changed")
                        forced.add(r.path)
                        # The protection primitive itself temporarily owns an
                        # exclusive source FD. A crash or uncertain close in
                        # that operation is held to the same restart policy.
                        marker=uuid.uuid4().hex
                        if self.journal is not None:self.journal.reserve(marker,r)
                        try:self.protect(r,self.inventory)
                        except (OSError,ValueError,SourceDenied):
                            # protect_record owns a synchronous descriptor only,
                            # closed in its finally even if the device vanished.
                            if self.managed and self.protect is protect_record and self.journal is not None:
                                self.journal.clear_confirmed(marker)
                        else:
                            if self.journal is not None:self.journal.clear_confirmed(marker)
                records=self.inventory.scan()
                forced.update(self.tracker.changed_paths(records))
                if self.managed:
                    self.protection_attempts.intersection_update((r.path,r.diskseq) for r in records)
                if len(self.protection_attempts)>4096:raise SourceDenied("Protection history exceeds bound; review and restart")
                try:
                    records,changed=finish_inventory(self.inventory,self.monitor,records,changed,managed=self.managed)
                except Exception:
                    self.failed_monitor=True
                    raise
                if self.managed:
                    live={r.path for r in records}
                    for r in self.current.values():
                        if r.path not in live:self.retired[r.port]=r
                pairs,_=self.tracker.reconcile(records,events=changed,forced=forced,retired=self.retired.values(),sysfs=self.inventory.sysfs if changed and changed is not True else Path("/sys"))
                self.current=dict(pairs)
                self.last_scan=time.monotonic()
                self.consumed={key for key in self.consumed if key[0] in self.current}
                if len(self.consumed)>4096:raise SourceDenied("Review history exceeds bound; restart")
                self.health="disposable-qualification"
                self.detail=""
            except Exception as exc:
                self.detail=("USB event monitor disconnected" if self.failed_monitor else
                             str(exc) if isinstance(exc,SourceDenied) else type(exc).__name__)
                self.tracker.reconcile([],invalidate=True)
                self.current={}
                self.health="blocked"

    @staticmethod
    def link(record):
        for p in Path(record.path).parents:
            if (p/'busnum').is_file():
                try:speed=(p/'speed').read_text().strip()
                except OSError:speed=None
                driver=next((x.joinpath('driver').resolve().name for x in Path(record.path).parents
                             if x.joinpath('driver').resolve().name in ('usb-storage','uas')),None)
                return dict(link_mbps=speed,driver=driver)
        return {}

    def status(self):
        self.refresh()
        with self.lock:
            recorded=set(self.journal.holders) if self.journal is not None else set()
            return {"state":self.health,**({"detail":self.detail} if self.managed else {}),"protected":sum(r.read_only and r.eligible for r in self.current.values()),
                    "candidates":len(self.current),"busy":len(recorded|set(self.leases)),"qualified":False,
                    "sources":[{**(self.link(r) if self.managed else {}),"connection":cid,"port":r.port,"model":r.model,"bytes":r.size,
                                "medium":hashlib.sha256(str((getattr(r,"serial_hint",None),r.model,r.size,r.sector,r.port)).encode()).hexdigest(),"sector":r.sector,"eligible":r.eligible,"read_only":r.read_only,"reason":r.reason,"observation":record_token(r)} for cid,r in self.current.items()]}

    def _checks(self, cid, record, claim):
        if self.managed:
            # The worker checks disk sequence, geometry and kernel protection
            # around every read. Require a live independent inventory as well.
            # A read-only session can browse with no writable share mounted.
            with self.lock:
                present=(not self.stopped and self.health=="disposable-qualification"
                         and self.current.get(cid)==record and time.monotonic()-self.last_scan<4
                         and self.lease_records.get(cid)==record and (cid,claim.job) in self.consumed)
                return LeaseChecks(present,record.read_only and record.eligible,
                                   claim.operator==1,claim.destination=="managed-read",present)
        self.refresh()
        with self.lock:
            present=self.current.get(cid)==record and self.health=="disposable-qualification"
            port=record.eligible and record.read_only
        try:
            root=next((r for r in self.config.destinations if r.id==claim.destination and claim.operator in r.operators),None)
            if self.grant_broker and hasattr(self.grant_broker,"destination_allowed"):
                from .c_profile import CDeploymentGrantBroker
                # The exact deployment broker holds its lock across two fresh
                # receipt reads surrounding the independent writer rewalk.
                # A different broker cannot assert both permissions here.
                approved=destination=bool(type(self.grant_broker) is CDeploymentGrantBroker and root
                    and self.grant_broker.destination_allowed(claim,root,self.config.peer_uid,self.config.peer_gid) is True)
            else:
                approved,receipt=(self.grant_broker.checks(claim) if self.grant_broker else
                                  (Ticket.parse(self.ticket(),self.clock())==claim,True))
                destination=bool(receipt and root and self.destination(root,self.config.peer_uid,self.config.peer_gid))
                if self.grant_broker:
                    a,d=self.grant_broker.checks(claim);approved=approved and a;destination=destination and d
                else:approved=approved and Ticket.parse(self.ticket(),self.clock())==claim
        except Exception:
            approved=destination=False
        # The last check is for this explicitly configured disposable lab only.
        # Neither the web app nor this service can mark production qualified.
        self.refresh()
        with self.lock:
            present=present and self.current.get(cid)==record and self.health=="disposable-qualification"
        return LeaseChecks(present,port,approved,destination,present)

    def _busy(self,record):
        # A connection token rotates on events. The physical observation and
        # port remain reserved until the old worker confirms release.
        return (any(r.dev==record.dev or r.path==record.path or r.port==record.port
                   for r in self.lease_records.values()) or self.journal is not None and any(
                   r["dev"]==list(record.dev) or r["path"]==record.path or r["port"]==record.port
                   for r in self.journal.holders.values()))

    def acquire(self, cid, job, operator, destination):
        self.refresh()
        with self.lock:
            record=self.current.get(cid)
            # Check busy state before consuming a one-use receipt. Hold the
            # same lock across issue and reservation so a concurrent request
            # cannot consume its receipt merely by losing this race.
            if (self.stopped or record is None or not record.eligible
                or self._busy(record) or (cid,job) in self.consumed):
                raise SourceDenied("Source or ticket unavailable")
            try:
                if self.managed:
                    if operator!=1 or destination!="managed-read" or not record.read_only:
                        raise SourceDenied("Invalid managed read request")
                    claim=Ticket(cid,job,operator,destination,self.clock()+900)
                elif self.grant_broker and hasattr(self.grant_broker,"issue_record"):
                    claim=self.grant_broker.issue_record(cid,job,operator,destination,self.config.peer_uid,record)
                else:
                    claim=(self.grant_broker.issue(cid,job,operator,destination,self.config.peer_uid)
                           if self.grant_broker else Ticket.parse(self.ticket(),self.clock()))
            except Exception as exc:raise SourceDenied("Independent local ticket required") from exc
            if (claim.connection,claim.job,claim.operator,claim.destination)!=(cid,job,operator,destination):
                raise SourceDenied("Source or ticket unavailable")
            # Hold reservation before opening; no other holder can be issued.
            self.leases[cid]=None
            self.lease_records[cid]=record
            self.consumed.add((cid,job))
        opening=checking=recorded=False
        try:
            layout=self.mounted_layout
            def authorized(r):
                result=self._checks(cid,r,claim)
                if layout is not None:layout.verify()
                return result
            with self.lock:
                # The destination check can start a persistent peer process.
                # Journal its reservation before that process may exist, not
                # merely before the raw worker starts.
                if self.stopped or self.current.get(cid)!=record:raise SourceDenied("Source changed in admission")
                if self.journal is not None:
                    self.journal.reserve(cid,record);recorded=True
                checking=True
            if not authorized(record).allowed():raise SourceDenied("Independent authority gates denied")
            factory=self.worker_factory
            if layout is not None:
                factory=layout.reviewed_worker(self.grant_broker,claim,record,factory)
            with self.lock:
                if self.stopped or self.current.get(cid)!=record:raise SourceDenied("Source changed in admission")
                opening=True
            worker=factory(record,authorized,timeout=10,
                           worker_uid=self.config.worker_uid,worker_gid=self.config.worker_gid)
            with self.lock:self.leases[cid]=worker
            if not authorized(record).allowed():
                self.release(cid,worker)
                raise SourceDenied("Source changed during worker startup")
            return worker
        except BaseException:
            # Factory failure after opening begins cannot prove that a
            # partially started worker has released its descriptor. Retain
            # the reservation and durable marker through shutdown/restart.
            if opening and self.managed:
                with self.lock:
                    if cid in self.leases and self.leases[cid] is None:
                        self.open_failures.add(cid)
            if not opening:
                with self.lock:
                    # No raw worker opened, but the destination peer may be
                    # alive. If its exit or journal clear fails, leave both
                    # reservation and durable holder quarantined.
                    close_writer=getattr(self.grant_broker,'release_writer',None)
                    if checking and callable(close_writer):close_writer(cid)
                    if recorded:self.journal.clear_confirmed(cid)
                    self.leases.pop(cid,None);self.lease_records.pop(cid,None)
            raise

    def release(self,cid,worker):
        worker.close()
        if worker.released is not True:raise SourceDenied("Release unconfirmed")
        self._forget(cid,worker)

    def _forget(self,cid,worker):
        with self.lock:
            if self.leases.get(cid) is worker:
                close_writer=getattr(self.grant_broker,'release_writer',None)
                if callable(close_writer):close_writer(cid)
                if self.journal is not None:self.journal.clear_confirmed(cid)
                self.leases.pop(cid,None);self.lease_records.pop(cid,None)
                # Record only after exact worker, writer and journal teardown.
                if getattr(worker,'scan_receipt',None):
                    self.scan_releases.add(worker.scan_receipt)
                key=getattr(worker,'guest_release_key',None)
                if key and self.journal is not None:
                    self.mounted_releases[key]=cid
                    if len(self.mounted_releases)>4096:
                        self.mounted_releases.pop(next(iter(self.mounted_releases)))

    def stop(self):
        with self.lock:
            self.stopped=True
            workers=list(self.leases.items())
        for cid,worker in workers:
            if worker is not None:
                try:self.release(cid,worker)
                except (OSError,ValueError,SourceDenied):pass
        closer=getattr(self.grant_broker,'close',None)
        if callable(closer):closer()


def _send(stream, value):
    stream.write(json.dumps(value,separators=(",",":")).encode()+b"\n")
    stream.flush()


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(180 if getattr(self.server.authority,"managed",False) else 15)
        authority=self.server.authority
        _,uid,_=struct.unpack("3i",self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if uid not in (0,authority.config.peer_uid):return
        from contextlib import ExitStack
        native=None
        renewal=ExitStack()
        worker=None; cid=None; mounted=False
        try:
            def release():
                nonlocal worker
                authority.release(cid,worker)
                worker=None
                if getattr(authority,'managed',False):
                    vars(self.server).setdefault('receipts',{})[cid,job]=True
            while True:
                data=self.rfile.readline(MAX_REQUEST+1)
                if not data:return
                if len(data)>MAX_REQUEST or not data.endswith(b"\n"):raise SourceDenied("Invalid frame")
                req=json.loads(data); op=req.get("op") if isinstance(req,dict) else None
                if op=="status" and set(req)=={"op"}:
                    _send(self.wfile,{"ok":True,"binary":1,**authority.status()})
                elif op=="released-v1" and worker is None:
                    _send(self.wfile,dict(ok=True,released=bool(req.get("job")) and
                          (req["connection"],req["job"]) in self.server.receipts))
                elif (uid==authority.config.peer_uid and type(authority) is Authority and worker is None
                      and op=='guest-released' and set(req)=={'op','key','epoch'}):
                    key,epoch=req['key'],req['epoch']
                    if not re.fullmatch('[a-f0-9]{64}',key) or not CID.fullmatch(epoch):
                        raise SourceDenied('Invalid guest release query')
                    with authority.lock:
                        released=(authority.mounted_releases.get(key)==epoch and epoch not in authority.leases
                                  and authority.journal is not None and authority.journal.healthy()
                                  and epoch not in authority.journal.holders)
                    _send(self.wfile,dict(ok=True,key=key,epoch=epoch,released=released))
                elif uid==authority.config.peer_uid and op in ("acquire","acquire-capture","acquire-scan") and set(req)=={"op","connection","job","operator","destination"} and worker is None:
                    if (not isinstance(req["connection"],str) or not CID.fullmatch(req["connection"])
                        or not isinstance(req["job"],str) or not TOKEN.fullmatch(req["job"])
                        or type(req["operator"]) is not int or req["operator"]<=0
                        or not isinstance(req["destination"],str) or not TOKEN.fullmatch(req["destination"])):
                        raise SourceDenied("Invalid acquisition claim")
                    cid=req["connection"]
                    factory=authority.acquire if op in ("acquire","acquire-scan") else getattr(authority,"acquire_capture",None)
                    if not callable(factory):raise SourceDenied("Acquisition operation denied")
                    job=req["job"]
                    try:worker=factory(cid,req["job"],req["operator"],req["destination"])
                    except (SourceDenied,OSError):
                        if getattr(authority,"managed",False):
                            with authority.lock:
                                unclaimed=(cid,job) not in authority.consumed
                            if unclaimed:
                                _send(self.wfile,dict(ok=False,not_acquired=True,job=job,connection=cid))
                                return
                        raise
                    mounted=False
                    if op=='acquire-scan':
                        from .active_transfer import native_review,transfer_scope,pulse
                        native=native_review(getattr(authority,'grant_broker',None),cid,req['job'],
                                             req['operator'],req['destination'],scan=True)
                        if not native or callable(getattr(worker,'transfer',None)):
                            raise SourceDenied('Independent recovery review required')
                        renewal.enter_context(transfer_scope(native,scan=True))
                        if type(authority) is Authority:
                            worker.scan_receipt=(cid,req['job'])
                        if hasattr(authority,'scan_notice'):
                            authority.scan_notice(b'start')
                            renewal.callback(authority.scan_notice,b'close')
                    elif op=="acquire" and callable(getattr(worker,"transfer",None)):
                        from .mounted_session import MountedProtectedWorker
                        if type(worker) is not MountedProtectedWorker or not worker.accepts(
                                cid,req["job"],req["operator"],req["destination"]):
                            raise SourceDenied("Unexpected mounted worker or review mismatch")
                        mounted=True
                        mounted_identity=(req['job'],req['operator'])
                    elif op=='acquire' and getattr(authority,'grant_broker',None) is not None:
                        from .active_transfer import native_review,transfer_scope,pulse
                        native=native_review(authority.grant_broker,cid,req['job'],req['operator'],req['destination'])
                        if native:renewal.enter_context(transfer_scope(native))
                    _send(self.wfile,{"ok":True,"mounted":True} if mounted else {"ok":True})
                elif op=="mounted-import" and set(req)=={"op","digest","mask"} and mounted and worker is not None:
                    mounted=False
                    if type(authority) is Authority:
                        from .generation_journal import release_key
                        worker.guest_release_key=release_key(*mounted_identity,req['digest'])
                    try:
                        worker.transfer(req["digest"],req["mask"],lambda:not select.select([self.request],[],[],0)[0])
                    except (SourceDenied,OSError,ValueError):
                        _send(self.wfile,{"ok":False})
                    else:_send(self.wfile,{"ok":True,"published":True})
                elif op=="capture-pass" and set(req)=={"op","offset","length","retry"} and worker is not None and callable(getattr(worker,"capture_pass",None)):
                    from .dplus_capture import receive_fds
                    _send(self.wfile,{"ok":True,"ready":True})
                    fds=receive_fds(self.request)
                    try:
                        version=worker.capture_pass(*fds,req["offset"],req["length"],req["retry"],
                            lambda:not select.select([self.request],[],[],0)[0])
                        _send(self.wfile,{"ok":True,"version":version})
                    except (OSError,ValueError,TypeError,RuntimeError,SourceDenied):
                        _send(self.wfile,{"ok":False,"error":"Native acquisition interrupted"})
                    finally:
                        for fd in fds:os.close(fd)
                elif op in ("read","read-v1") and set(req)=={"op","offset","length"} and worker is not None:
                    if type(req["length"]) is not int or not 0<req["length"]<=MAX_READ:
                        raise SourceDenied("Read exceeds bound")
                    try:payload=worker.read(req["offset"],req["length"])
                    except MediaReadError:
                        if not getattr(authority,"managed",False):raise
                        worker.read(0,0)
                        _send(self.wfile,dict(ok=True,media_error=True,job=job,connection=cid,
                                              offset=req['offset'],length=req['length']))
                        continue
                    if native:pulse(native)
                    if op=="read-v1":
                        _send(self.wfile,dict(ok=True,job=job,connection=cid,offset=req["offset"],length=len(payload)))
                        self.wfile.write(payload)
                    else:
                        _send(self.wfile,{"ok":True,"data":base64.b64encode(payload).decode("ascii")})
                elif op=="check" and set(req)=={"op"} and worker is not None:
                    worker.read(0,0)
                    if native:pulse(native)
                    _send(self.wfile,{"ok":True})
                elif op=="release" and set(req)=={"op"} and worker is not None:
                    release(); cid=None
                    renewal.close();native=None
                    _send(self.wfile,{"ok":True,"released":True})
                else:raise SourceDenied("Operation denied")
        except (OSError,ValueError,SourceDenied,TypeError,AttributeError):
            try:_send(self.wfile,{"ok":False,"error":"Authority denied or interrupted; retain partial output"})
            except OSError:pass
        finally:
            with renewal:
                if worker is not None:
                    try:release()
                    except SourceDenied:pass


class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
    daemon_threads=True
    request_queue_size=MAX_CLIENTS
    def __init__(self,path,authority):
        self.receipts={}
        self.authority=authority; self.clients=threading.BoundedSemaphore(MAX_CLIENTS)
        super().__init__(str(path),Handler)
    def process_request(self,request,address):
        if not self.clients.acquire(blocking=False):
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.clients.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.clients.release()


def probe(path=SOCKET, *, expected_uid=0):
    """Unprivileged read-only status consumer. No connection IDs or paths exported."""
    result={"state":"unavailable","candidates":0,"protected":0,"busy":0,"qualified":False}
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.settimeout(.75); conn.connect(str(path))
            _,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            if uid!=expected_uid:return result
            with conn.makefile("rwb") as stream:
                _send(stream,{"op":"status"})
                data=json.loads(stream.readline(65537))
        if (data.get("ok") is True and data.get("qualified") is False
            and data.get("state") in ("starting","blocked","disposable-qualification","docker-hotplug")
            and all(type(data.get(k)) is int and 0<=data[k]<=128 for k in ("candidates","protected","busy"))
            and data["protected"]<=data["candidates"]):
            result.update({k:data[k] for k in result})
    except (OSError,ValueError,TypeError,AttributeError):pass
    return result


def serve(*,admission_factory=None):
    if not guest_guard():raise SourceDenied("Requires an isolated disposable VM with automount services masked")
    config=AuthorityConfig.load(); policy=GuestPolicy.load()
    statefd=_state_directory()
    try:
        with AuthorityJournal(statefd) as journal:
            _serve(config,policy,journal,admission_factory=admission_factory)
    finally:os.close(statefd)


def _serve(config,policy,journal,*,admission_factory=None):
    inventory=LinuxInventory(policy,mountinfo=Path("/proc/1/mountinfo"))
    monitor=KernelMonitor()
    from .c_profile import PROFILE, CDeploymentGrantBroker, CMountedLayout
    # Administrator opts into this disposable workflow by provisioning the
    # trusted profile directory before service startup. Missing/invalid
    # profiles in this mode never fall back to a legacy ticket.
    profile_mode=os.path.lexists(PROFILE.parent)
    broker=CDeploymentGrantBroker(config) if profile_mode else None
    authority=Authority(config,inventory,monitor,guard=guest_guard,
        policy_current=lambda:AuthorityConfig.load()==config and GuestPolicy.load()==policy
            and (profile_mode or not os.path.lexists(PROFILE.parent)),
        ticket=lambda:trusted_json(TICKET),destination=destination_hint,journal=journal,grant_broker=broker,
        mounted_layout=CMountedLayout.load(config,profile_mode))
    if os.environ.get("XEL_MANAGED_CONTROLLER")=="1":
        if broker or admission_factory or authority.mounted_layout or config.peer_uid!=10001:
            raise SourceDenied("Managed USB conflicts with a lab configuration")
        authority.managed=True
        if journal.restart_blocked and managed_workers_exited() and journal.healthy():
            journal.restart_blocked=False
            journal._save({})
    # Never unlink a path we did not create. systemd owns the runtime directory.
    parent=SOCKET.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=0 or parent.st_mode&0o022:
        raise SourceDenied("Untrusted authority socket directory")
    os.umask(0o077)
    admission=admission_factory(authority) if admission_factory is not None else None
    if authority.managed and SOCKET.is_socket() and not SOCKET.is_symlink():
        # This process has the exclusive guest journal lock, and the socket
        # directory remains bound into the web container across restarts.
        with socket.socket(socket.AF_UNIX) as prior:
            try:prior.connect(str(SOCKET))
            except ConnectionRefusedError:SOCKET.unlink()
            else:raise SourceDenied("USB monitor is already running")
    server=Server(SOCKET,authority)
    stopped=threading.Event()
    previous={}
    def shutdown(signum,frame):
        if not stopped.is_set():
            stopped.set()
            threading.Thread(target=server.shutdown,daemon=True).start()
    try:
        for sig in (signal.SIGTERM,signal.SIGINT):previous[sig]=signal.signal(sig,shutdown)
        os.chown(SOCKET,0,config.peer_gid); os.chmod(SOCKET,0o660)
        def poll():
            while not stopped.is_set():
                authority.refresh()
                if admission is not None:
                    try:admission.refresh()
                    except Exception:
                        shutdown(None,None)
                        return
                stopped.wait(.5)
        thread=threading.Thread(target=poll,daemon=True);thread.start()
        server.serve_forever(.25)
    finally:
        stopped.set()
        try:
            if admission is not None:admission.close()
        finally:
            try:authority.stop()
            finally:server.server_close();authority.monitor.close()
            SOCKET.unlink(missing_ok=True)
            for sig,old in previous.items():signal.signal(sig,old)


def init_state():
    # One-time local setup. The service never initializes or resets a missing
    # journal on restart. A failed initialization is deliberately not retried.
    if not guest_guard():raise SourceDenied("Requires an isolated disposable VM")
    fd=_state_directory()
    try:AuthorityJournal.initialize(fd)
    finally:os.close(fd)


def admin_status(*,enabled=None,path=None):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(3 if path else 15);conn.connect(str(path or SOCKET))
        _,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if uid!=0:raise SourceDenied("Authority server is not root-owned")
        with conn.makefile("rwb") as stream:
            _send(stream,{"op":"status"} if enabled is None else {"op":"helper","enabled":enabled})
            result=json.loads(stream.readline())
    if result.get("ok") is not True:raise SourceDenied(result.get("detail") or "Authority unavailable")
    return result


if __name__=="__main__":
    try:
        if sys.argv[1:]==["serve"]:serve()
        elif sys.argv[1:]==["status"]:print(json.dumps(admin_status(),indent=2))
        elif sys.argv[1:]==["init-state"]:init_state()
        elif len(sys.argv)==4 and sys.argv[1]=="check-destination":
            raise SystemExit(0 if _check_destination(sys.argv[2],sys.argv[3]) else 2)
        else:raise SystemExit("Specify init-state, serve, status or check-destination (internal)")
    except (OSError,ValueError,SourceDenied,storage.StorageDenied,subprocess.SubprocessError):
        raise SystemExit("Authority prerequisites or destination check failed")
