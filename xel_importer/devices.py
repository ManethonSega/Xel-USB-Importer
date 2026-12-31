"""Connection-based source policy. Physical block access remains disabled."""
from dataclasses import dataclass
from threading import RLock
from typing import Protocol
import json
import time
import uuid

from . import fixtures, raw_fixture
from .filesystems import access_decision

class SourceDenied(Exception):
    pass

class MediaReadError(SourceDenied):
    """EIO from a read on a still verified disk. A disconnect is different."""

@dataclass(frozen=True)
class Connection:
    id: str
    medium: str
    label: str
    port: str
    size: int
    usb: bool
    read_only: bool
    protected_system_disk: bool
    device: str
    model: str
    serial: str | None
    fingerprint: str
    reliable: bool

class Adapter(Protocol):
    def discover(self) -> list[Connection]: ...
    def approve(self, connection_id: str, user_id: int) -> None: ...
    def open_readonly(self, connection_id: str, user_id: int) -> str: ...
    def read(self, connection_id: str, lease: str, offset: int, length: int) -> bytes: ...
    def close(self, connection_id: str, lease: str) -> None: ...
    def revoke(self, connection_id: str, user_id: int) -> None: ...
    def status(self, connection_id: str) -> dict: ...
    def release(self, connection_id: str) -> None: ...
    def inspect(self, connection_id: str, user_id: int): ...
    def entries(self, connection_id: str, lease: str, volume: str): ...
    def read_file(self, connection_id: str, lease: str, volume: str, path: tuple[str,...], offset: int, length: int): ...

class SyntheticAdapter:
    """Immutable test data. No caller-supplied device or filesystem path can be opened."""
    def __init__(self,db):
        self.db = db
        self.lock = RLock()
        self.connected = {}
        self.trees = {}
        self.approved_ports = frozenset({"demo-1","demo-2"})
        self.leases = {}  # connection -> (lease, user, valid)
        self.attach("demo-1", "fixture-a", "Sample USB A")
        self.attach("demo-2", "fixture-b", "Sample USB B")

    def _event(self, conn, connection, kind, detail="", user=None):
        conn.execute("INSERT INTO source_events(connection_id,user_id,kind,detail,created) VALUES (?,?,?,?,?)",
                     (connection,user,kind,detail,time.time()))

    def attach(self, port, medium, label, *, usb=True, read_only=True, system=False,
               device=None, model="Synthetic USB reader", serial=None, reliable=True, volumes=None):
        with self.lock:
            for c,_ in list(self.connected.values()):
                if c.port == port:
                    self.disconnect(c.id)
            data = ("Xel synthetic fixture: " + medium + "\n").encode()
            volumes = fixtures.built_in(medium) if volumes is None else tuple(volumes)
            if len({v.id for v in volumes}) != len(volumes):
                raise ValueError("Duplicate fixture volume identity")
            device = device or "reader-"+port
            fp = fixtures.fingerprint(volumes)
            c = Connection(uuid.uuid4().hex,medium,label,port,sum(v.size for v in volumes),usb,read_only,system,
                           device,model,serial,fp,reliable)
            with self.db.connect() as conn:
                conn.execute("INSERT OR IGNORE INTO media VALUES (?,?,?)",(medium,label,medium))
                conn.execute("""INSERT INTO devices VALUES(?,?,?,?,?)
                             ON CONFLICT(id) DO UPDATE SET last_port=excluded.last_port""",(device,label,model,serial,port))
                conn.execute("INSERT INTO connections VALUES (?,?,?,1)",(c.id,medium,port))
                conn.execute("INSERT INTO connection_details VALUES(?,?,?,?,?)",
                             (c.id,device,fp,int(reliable),json.dumps(self.volume_info(c,volumes))))
                self._event(conn,c.id,"attached","Synthetic source")
            self.connected[c.id] = (c,data)
            self.trees[c.id] = volumes
            return c

    def eligible(self,c):
        return c.usb and c.read_only and not c.protected_system_disk and c.port in self.approved_ports

    def discover(self):
        with self.lock:
            return [c for c,_ in self.connected.values() if self.eligible(c)]

    def _checked(self,connection_id):
        entry = self.connected.get(connection_id)
        if entry is None or not self.eligible(entry[0]):
            raise SourceDenied("Unknown, stale, or excluded source")
        return entry

    def confidence(self,c):
        return c.reliable and sum(1 for other,_ in self.connected.values() if other.medium==c.medium)==1

    def volume_info(self,c,volumes):
        result=[]
        for v in volumes:
            status,reason=access_decision(v.filesystem,block_read_only=c.read_only and v.block_read_only,
                                         clean=v.clean,locked=v.locked,driver_qualified=False,fixture=True)
            result.append({"id":v.id,"label":v.label,"filesystem":v.filesystem,"bytes":v.size,
                           "status":status,"reason":reason,"read_only":c.read_only and v.block_read_only,
                           "image_candidate":c.read_only and v.block_read_only,"image_available":False})
        return result

    def _authorization(self,conn,c,user):
        blocked=conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(user,c.id)).fetchone()
        rule=conn.execute("SELECT * FROM medium_rules WHERE user_id=? AND medium_id=?",(user,c.medium)).fetchone()
        if blocked or (rule and rule["decision"]=="block"):
            return "blocked"
        if rule and rule["decision"]=="allow" and self.confidence(c) and rule["fingerprint"]==c.fingerprint:
            return "remembered"
        if conn.execute("SELECT 1 FROM source_grants WHERE user_id=? AND connection_id=?",(user,c.id)).fetchone():
            return "once"
        return "ask"

    def describe(self,connection_id,user):
        with self.lock:
            c,_=self._checked(connection_id)
            with self.db.connect() as conn:
                return {"authorization":self._authorization(conn,c,user),"recognition_reliable":self.confidence(c),
                        "busy":c.id in self.leases,"volumes":self.volume_info(c,self.trees[c.id])}

    def decide(self,connection_id,user,decision):
        with self.lock:
            c,_=self._checked(connection_id)
            with self.db.connect() as conn:
                if decision in ("once","remember"):
                    if self._authorization(conn,c,user)=="blocked":
                        raise SourceDenied("Unblock this source before approving it")
                    if decision=="remember":
                        if not self.confidence(c):
                            raise SourceDenied("Ambiguous source cannot be remembered")
                        conn.execute("INSERT OR REPLACE INTO medium_rules VALUES (?,?,?,'allow')",(user,c.medium,c.fingerprint))
                    else:
                        conn.execute("INSERT OR IGNORE INTO source_grants VALUES (?,?)",(user,c.id))
                elif decision in ("block","revoke","unblock"):
                    ids=[other.id for other,_ in self.connected.values() if other.medium==c.medium]
                    for current in ids:
                        conn.execute("DELETE FROM source_grants WHERE user_id=? AND connection_id=?",(user,current))
                        lease=self.leases.get(current)
                        if lease and lease[1]==user:
                            self.leases[current]=(lease[0],user,False)
                    if decision=="revoke":
                        # Revocation removes permission, never a persistent denial.
                        conn.execute("DELETE FROM medium_rules WHERE user_id=? AND medium_id=? AND decision='allow'",(user,c.medium))
                    elif decision=="unblock":
                        conn.execute("DELETE FROM medium_rules WHERE user_id=? AND medium_id=?",(user,c.medium))
                    else:
                        conn.execute("DELETE FROM medium_rules WHERE user_id=? AND medium_id=? AND decision='allow'",(user,c.medium))
                    if decision=="block":
                        conn.execute("INSERT OR IGNORE INTO connection_blocks VALUES (?,?)",(user,c.id))
                        if self.confidence(c):
                            conn.execute("INSERT OR REPLACE INTO medium_rules VALUES (?,?,?,'block')",(user,c.medium,c.fingerprint))
                    elif decision=="unblock":
                        for current in ids:
                            conn.execute("DELETE FROM connection_blocks WHERE user_id=? AND connection_id=?",(user,current))
                else:
                    raise SourceDenied("Unknown authorization decision")
                conn.execute("DELETE FROM review_approvals WHERE user_id=? AND medium_id=?",(user,c.medium))
                self._event(conn,c.id,decision,"Source permission changed",user)

    def approve(self,connection_id,user_id):
        self.decide(connection_id,user_id,"once")

    def inspect(self,connection_id,user_id):
        """Inventory is permitted only after an affirmative grant."""
        with self.lock:
            c,_=self._checked(connection_id)
            with self.db.connect() as conn:
                if self._authorization(conn,c,user_id) not in ("once","remembered"):
                    raise SourceDenied("Source approval required before inspecting contents")
            return c,self.volume_info(c,self.trees[c.id]),tuple(
                v for v in self.trees[c.id] if self._readable(c,v))

    def _readable(self,c,v):
        return self.volume_info(c,(v,))[0]["status"]=="readable"

    def open_readonly(self,connection_id,user_id):
        with self.lock:
            c,_=self._checked(connection_id)
            if connection_id in self.leases:
                raise SourceDenied("Source is busy")
            with self.db.connect() as conn:
                if self._authorization(conn,c,user_id) not in ("once","remembered"):
                    raise SourceDenied("Source approval required")
                conn.execute("DELETE FROM source_grants WHERE user_id=? AND connection_id=?",(user_id,c.id))
                self._event(conn,c.id,"lease-opened","Read-only test lease",user_id)
            lease=uuid.uuid4().hex
            self.leases[connection_id]=(lease,user_id,True)
            return lease

    def _leased(self,connection_id,lease):
        c,data=self._checked(connection_id)
        current=self.leases.get(connection_id)
        if not current or current[0]!=lease or not current[2]:
            raise SourceDenied("Read handle is invalid or revoked")
        return c,data

    def assert_active(self,connection_id,lease):
        with self.lock:
            self._leased(connection_id,lease)

    def read(self,connection_id,lease,offset,length):
        with self.lock:
            _,data=self._leased(connection_id,lease)
            self._range(offset,length)
            return data[offset:offset+length]

    def raw_info(self,connection_id,user):
        c,_,_=self.inspect(connection_id,user)
        if c.medium not in ("fixture-a","fixture-b") or not self.confidence(c):
            raise SourceDenied("No reliable whole-disk fixture")
        raw=raw_fixture.whole_disk(c.medium)
        return c,{"size":len(raw),"sector":raw_fixture.SECTOR,"fingerprint":raw_fixture.sha(raw),
                  "engine":"synthetic sector reader","healthy":True,"unmounted":True}

    def read_raw(self,connection_id,lease,offset,length):
        with self.lock:
            c,_=self._leased(connection_id,lease)
            self._range(offset,length)
            if c.medium not in ("fixture-a","fixture-b"):
                raise SourceDenied("No whole-disk fixture")
            return raw_fixture.whole_disk(c.medium)[offset:offset+length]

    @staticmethod
    def _range(offset,length):
        if offset<0 or not 0<=length<=1024*1024:
            raise SourceDenied("Invalid read range")

    def _volume(self,connection_id,lease,volume):
        c,_=self._leased(connection_id,lease)
        v=next((v for v in self.trees[c.id] if v.id==volume),None)
        if v is None or not self._readable(c,v):
            raise SourceDenied("Unknown, unsupported or unsafe volume")
        return v

    def entries(self,connection_id,lease,volume):
        with self.lock:
            return self._volume(connection_id,lease,volume).entries

    def read_file(self,connection_id,lease,volume,path,offset,length):
        with self.lock:
            self._range(offset,length)
            v=self._volume(connection_id,lease,volume)
            entry=next((e for e in v.entries if e.path==tuple(path)),None)
            if entry is None or entry.kind!="file":
                raise SourceDenied("Source entry is not a readable regular file")
            return entry.data[offset:offset+length]

    def close(self,connection_id,lease):
        with self.lock:
            current=self.leases.get(connection_id)
            if current and current[0]==lease:
                self.leases.pop(connection_id,None)
                with self.db.connect() as conn:
                    self._event(conn,connection_id,"lease-closed","All source handles released",current[1])

    def revoke(self,connection_id,user_id):
        self.decide(connection_id,user_id,"revoke")

    def status(self,connection_id):
        with self.lock:
            self._checked(connection_id)
            busy=connection_id in self.leases
            return {"present":True,"read_only":True,"busy":busy,"safe_to_remove":not busy}

    def disconnect(self,connection_id):
        """External unplug event; invalidate reads even when the worker still owns a lease."""
        with self.lock:
            self.connected.pop(connection_id,None)
            self.trees.pop(connection_id,None)
            lease=self.leases.get(connection_id)
            if lease:
                self.leases[connection_id]=(lease[0],lease[1],False)
            with self.db.connect() as conn:
                if conn.execute("SELECT 1 FROM connections WHERE id=?",(connection_id,)).fetchone():
                    conn.execute("UPDATE connections SET attached=0 WHERE id=?",(connection_id,))
                    conn.execute("DELETE FROM source_grants WHERE connection_id=?",(connection_id,))
                    self._event(conn,connection_id,"disconnected","Source removed")

    def release(self,connection_id):
        with self.lock:
            self._checked(connection_id)
            if connection_id in self.leases:
                raise SourceDenied("Source still has an active worker; removal is unsafe")
            self.disconnect(connection_id)

class DisabledAdapter:
    """Real modes fail closed. No code path in Run 2 opens a live block device."""
    def __init__(self,method):
        self.method=method
    def discover(self):
        return []
    def _deny(self,*args):
        raise SourceDenied(f"Option {self.method} has not passed physical qualification")
    approve=open_readonly=read=close=revoke=status=release=describe=decide=inspect=entries=read_file=assert_active=raw_info=read_raw=_deny
