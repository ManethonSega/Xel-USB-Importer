"""Option C guest-only acquisition candidate for disposable qualification.

Root owns the controller and local policy. The web service never receives an
open descriptor. This independent socket protocol is not wired to HTTP jobs.
No source paths, mount commands or writable operations are accepted over IPC.
"""
import base64
import hashlib
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import socket
import socketserver
import stat
import struct
import subprocess
import sys
import threading
import time

from . import storage
from .c_source import (GuestPolicy, LinuxInventory, ConnectionTracker, KernelMonitor,
                       LeaseChecks, protect_fd, verify_identity, NODE)
from .devices import SourceDenied
from .protected_worker import ProtectedWorker, MAX_READ

CONFIG = Path("/etc/xel-importer/c-authority-policy.json")
TICKET = Path("/etc/xel-importer/c-authority-ticket.json")
SOCKET = Path("/run/xel-importer-authority/control.sock")
TOKEN = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
CID = re.compile(r"[0-9a-f]{32}")
MAX_REQUEST = 4096
MAX_CLIENTS = 8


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
            return json.loads(file.read(32769))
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


def guest_guard():
    """Conservative guest-only prerequisite, not proof of host ownership.

    Normal administrative actions, including automount configuration, remain
    outside this service. No commands here change the OS or any controller.
    """
    if os.geteuid()!=0 or _command(["/usr/bin/systemd-detect-virt","--vm","--quiet"]).returncode:
        return False
    for service in ("udisks2.service","autofs.service"):
        result=_command(["/usr/bin/systemctl","is-enabled",service])
        if result.stdout.strip()!="masked":
            return False
        active=_command(["/usr/bin/systemctl","is-active",service])
        if active.stdout.strip()!="inactive":return False
    result=_command(["/usr/bin/systemctl","list-units","--type=automount","--state=active",
                     "--no-legend","--plain","--no-pager"])
    return result.returncode==0 and not result.stdout.strip()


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
                 clock=time.time, grant_broker=None):
        self.grant_broker=grant_broker
        self.config=config; self.inventory=inventory; self.monitor=monitor
        self.guard=guard; self.policy_current=policy_current; self.ticket=ticket
        self.destination=destination; self.protect=protect; self.worker_factory=worker_factory
        self.clock=clock; self.lock=threading.RLock(); self.tracker=ConnectionTracker()
        self.current={}; self.leases={}; self.lease_records={}; self.health="starting"; self.stopped=False
        self.failed_monitor=False; self.protection_attempts=set(); self.consumed=set()

    def refresh(self):
        with self.lock:
            records=[]
            try:
                if self.stopped or self.failed_monitor or self.monitor is None or not self.guard() or not self.policy_current():
                    raise SourceDenied("Authority prerequisites unavailable")
                try: changed=self.monitor.changed()
                except Exception:
                    self.failed_monitor=True
                    raise
                records=self.inventory.scan()
                for r in records:
                    if r.read_only:self.protection_attempts.add((r.path,r.diskseq))
                    if r.reason=="BLOCK_READ_ONLY_REQUIRED":
                        key=(r.path,r.diskseq)
                        if key in self.protection_attempts:continue
                        self.protection_attempts.add(key)
                        # Never restore protection behind an already issued lease.
                        if self._busy(r):continue
                        if not self.policy_current() or not self.guard():raise SourceDenied("Protection policy changed")
                        changed=True
                        try:self.protect(r,self.inventory)
                        except (OSError,ValueError,SourceDenied):pass
                records=self.inventory.scan()
                if len(self.protection_attempts)>4096:raise SourceDenied("Protection history exceeds bound; review and restart")
                try:
                    if self.monitor.changed():
                        changed=True
                        records=self.inventory.scan()
                        if self.monitor.changed():raise SourceDenied("Inventory changed during scan")
                except Exception:
                    self.failed_monitor=True
                    raise
                pairs,_=self.tracker.reconcile(records,invalidate=changed)
                self.current=dict(pairs)
                self.consumed={key for key in self.consumed if key[0] in self.current}
                if len(self.consumed)>4096:raise SourceDenied("Review history exceeds bound; restart")
                self.health="disposable-qualification"
            except Exception:
                self.tracker.reconcile([],invalidate=True)
                self.current={}
                self.health="blocked"

    def status(self):
        self.refresh()
        with self.lock:
            return {"state":self.health,"protected":sum(r.read_only and r.eligible for r in self.current.values()),
                    "candidates":len(self.current),"busy":len(self.leases),"qualified":False,
                    "sources":[{"connection":cid,"port":r.port,"model":r.model,"bytes":r.size,
                                "read_only":r.read_only,"reason":r.reason,"observation":record_token(r)} for cid,r in self.current.items()]}

    def _checks(self, cid, record, claim):
        self.refresh()
        with self.lock:
            present=self.current.get(cid)==record and self.health=="disposable-qualification"
            port=record.eligible and record.read_only
        try:
            approved,receipt=(self.grant_broker.checks(claim) if self.grant_broker else
                              (Ticket.parse(self.ticket(),self.clock())==claim,True))
            root=next((r for r in self.config.destinations if r.id==claim.destination and claim.operator in r.operators),None)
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
        return any(r.dev==record.dev or r.path==record.path or r.port==record.port
                   for r in self.lease_records.values())

    def acquire(self, cid, job, operator, destination):
        self.refresh()
        try: claim=(self.grant_broker.issue(cid,job,operator,destination,self.config.peer_uid)
                    if self.grant_broker else Ticket.parse(self.ticket(),self.clock()))
        except Exception as exc:raise SourceDenied("Independent local ticket required") from exc
        with self.lock:
            record=self.current.get(cid)
            if (record is None or not record.eligible or self._busy(record) or (cid,job) in self.consumed
                or (claim.connection,claim.job,claim.operator,claim.destination)!=(cid,job,operator,destination)):
                raise SourceDenied("Source or ticket unavailable")
            # Hold reservation before opening; no other holder can be issued.
            self.leases[cid]=None
            self.lease_records[cid]=record
            self.consumed.add((cid,job))
        opening=False
        try:
            authorized=lambda r:self._checks(cid,r,claim)
            if not authorized(record).allowed():raise SourceDenied("Independent authority gates denied")
            opening=True
            worker=self.worker_factory(record,authorized,timeout=10,
                                       worker_uid=self.config.worker_uid,worker_gid=self.config.worker_gid)
            with self.lock:self.leases[cid]=worker
            return worker
        except BaseException:
            # Factory failure after opening begins cannot prove that a
            # partially started worker has released its descriptor. Retain
            # the reservation until reviewed service shutdown/restart.
            if not opening:
                with self.lock:
                    self.leases.pop(cid,None);self.lease_records.pop(cid,None)
            raise

    def release(self,cid,worker):
        worker.close()
        if not worker.released:raise SourceDenied("Release unconfirmed")
        with self.lock:
            if self.leases.get(cid) is worker:
                self.leases.pop(cid,None);self.lease_records.pop(cid,None)

    def stop(self):
        with self.lock:
            self.stopped=True
            workers=list(self.leases.items())
        for cid,worker in workers:
            if worker is not None:
                try:self.release(cid,worker)
                except SourceDenied:pass


def _send(stream, value):
    stream.write(json.dumps(value,separators=(",",":")).encode()+b"\n")
    stream.flush()


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(15)
        authority=self.server.authority
        _,uid,_=struct.unpack("3i",self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if uid not in (0,authority.config.peer_uid):return
        worker=None; cid=None
        try:
            while True:
                data=self.rfile.readline(MAX_REQUEST+1)
                if not data:return
                if len(data)>MAX_REQUEST or not data.endswith(b"\n"):raise SourceDenied("Invalid frame")
                req=json.loads(data); op=req.get("op") if isinstance(req,dict) else None
                if op=="status" and set(req)=={"op"}:
                    _send(self.wfile,{"ok":True,**authority.status()})
                elif uid==authority.config.peer_uid and op=="acquire" and set(req)=={"op","connection","job","operator","destination"} and worker is None:
                    if (not isinstance(req["connection"],str) or not CID.fullmatch(req["connection"])
                        or not isinstance(req["job"],str) or not TOKEN.fullmatch(req["job"])
                        or type(req["operator"]) is not int or req["operator"]<=0
                        or not isinstance(req["destination"],str) or not TOKEN.fullmatch(req["destination"])):
                        raise SourceDenied("Invalid acquisition claim")
                    cid=req["connection"]
                    worker=authority.acquire(cid,req["job"],req["operator"],req["destination"])
                    _send(self.wfile,{"ok":True})
                elif op=="read" and set(req)=={"op","offset","length"} and worker is not None:
                    if type(req["length"]) is not int or not 0<req["length"]<=MAX_READ:
                        raise SourceDenied("Read exceeds bound")
                    payload=worker.read(req["offset"],req["length"])
                    _send(self.wfile,{"ok":True,"data":base64.b64encode(payload).decode("ascii")})
                elif op=="check" and set(req)=={"op"} and worker is not None:
                    worker.read(0,0)
                    _send(self.wfile,{"ok":True})
                elif op=="release" and set(req)=={"op"} and worker is not None:
                    authority.release(cid,worker); worker=None; cid=None
                    _send(self.wfile,{"ok":True,"released":True})
                else:raise SourceDenied("Operation denied")
        except (OSError,ValueError,SourceDenied,TypeError,AttributeError):
            try:_send(self.wfile,{"ok":False,"error":"Authority denied or interrupted; retain partial output"})
            except OSError:pass
        finally:
            if worker is not None:
                try:authority.release(cid,worker)
                except SourceDenied:pass


class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
    daemon_threads=True
    request_queue_size=MAX_CLIENTS
    def __init__(self,path,authority):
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
            and data.get("state") in ("starting","blocked","disposable-qualification")
            and all(type(data.get(k)) is int and 0<=data[k]<=128 for k in ("candidates","protected","busy"))
            and data["protected"]<=data["candidates"]):
            result.update({k:data[k] for k in result})
    except (OSError,ValueError,TypeError,AttributeError):pass
    return result


def serve():
    if not guest_guard():raise SourceDenied("Requires an isolated disposable VM with automount services masked")
    config=AuthorityConfig.load(); policy=GuestPolicy.load()
    inventory=LinuxInventory(policy,mountinfo=Path("/proc/1/mountinfo"))
    monitor=KernelMonitor()
    authority=Authority(config,inventory,monitor,guard=guest_guard,
        policy_current=lambda:AuthorityConfig.load()==config and GuestPolicy.load()==policy,
        ticket=lambda:trusted_json(TICKET),destination=destination_hint)
    # Never unlink a path we did not create. systemd owns the runtime directory.
    parent=SOCKET.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid!=0 or parent.st_mode&0o022:
        raise SourceDenied("Untrusted authority socket directory")
    os.umask(0o077)
    server=Server(SOCKET,authority)
    try:
        os.chown(SOCKET,0,config.peer_gid); os.chmod(SOCKET,0o660)
        stopped=threading.Event()
        def poll():
            while not stopped.is_set():
                authority.refresh()
                stopped.wait(.5)
        thread=threading.Thread(target=poll,daemon=True);thread.start()
        server.serve_forever(.25)
    finally:
        stopped.set();authority.stop();server.server_close();monitor.close()
        SOCKET.unlink(missing_ok=True)


def admin_status():
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(15);conn.connect(str(SOCKET))
        _,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if uid!=0:raise SourceDenied("Authority server is not root-owned")
        with conn.makefile("rwb") as stream:
            _send(stream,{"op":"status"})
            result=json.loads(stream.readline(65537))
    if result.get("ok") is not True:raise SourceDenied("Authority unavailable")
    return result


if __name__=="__main__":
    try:
        if sys.argv[1:]==["serve"]:serve()
        elif sys.argv[1:]==["status"]:print(json.dumps(admin_status(),indent=2))
        elif len(sys.argv)==4 and sys.argv[1]=="check-destination":
            raise SystemExit(0 if _check_destination(sys.argv[2],sys.argv[3]) else 2)
        else:raise SystemExit("Specify serve, status or check-destination (internal)")
    except (OSError,ValueError,SourceDenied,storage.StorageDenied,subprocess.SubprocessError):
        raise SystemExit("Authority prerequisites or destination check failed")
