"""Connection-based source policy. Run 1 has no real-device open implementation."""
from dataclasses import dataclass
from threading import RLock
from typing import Protocol
import uuid

class SourceDenied(Exception):
    pass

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

class Adapter(Protocol):
    def discover(self) -> list[Connection]: ...
    def approve(self, connection_id: str, user_id: int) -> None: ...
    def open_readonly(self, connection_id: str, user_id: int) -> str: ...
    def read(self, connection_id: str, lease: str, offset: int, length: int) -> bytes: ...
    def close(self, connection_id: str, lease: str) -> None: ...
    def revoke(self, connection_id: str, user_id: int) -> None: ...
    def status(self, connection_id: str) -> dict: ...
    def release(self, connection_id: str) -> None: ...

class SyntheticAdapter:
    """Only serves built-in in-memory bytes. Cannot accept a filesystem/device path."""
    def __init__(self,db):
        self.db = db
        self.lock = RLock()
        self.connected = {}
        self.approved_ports = frozenset({"demo-1","demo-2"})
        self.leases = {}
        self.attach("demo-1", "fixture-a", "Sample USB A")
        self.attach("demo-2", "fixture-b", "Sample USB B")

    def attach(self, port, medium, label, *, usb=True, read_only=True, system=False):
        with self.lock:
            for c,_ in list(self.connected.values()):
                if c.port == port:
                    self.release(c.id)
            data = ("Xel synthetic fixture: " + medium + "\n").encode()
            c = Connection(uuid.uuid4().hex,medium,label,port,len(data),usb,read_only,system)
            with self.db.connect() as conn:
                conn.execute("INSERT OR IGNORE INTO media VALUES (?,?,?)",(medium,label,medium))
                conn.execute("INSERT INTO connections VALUES (?,?,?,1)",(c.id,medium,port))
            self.connected[c.id] = (c,data)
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

    def approve(self,connection_id,user_id):
        with self.lock:
            self._checked(connection_id)
            with self.db.connect() as conn:
                conn.execute("INSERT OR IGNORE INTO source_grants VALUES (?,?)",(user_id,connection_id))

    def open_readonly(self,connection_id,user_id):
        with self.lock:
            self._checked(connection_id)
            with self.db.connect() as conn:
                if not conn.execute("SELECT 1 FROM source_grants WHERE user_id=? AND connection_id=?",
                                    (user_id,connection_id)).fetchone():
                    raise SourceDenied("Source approval required")
            if connection_id in self.leases:
                raise SourceDenied("Source is busy")
            lease = uuid.uuid4().hex
            self.leases[connection_id] = (lease,user_id)
            return lease

    def read(self,connection_id,lease,offset,length):
        with self.lock:
            _,data = self._checked(connection_id)
            if self.leases.get(connection_id,(None,None))[0] != lease:
                raise SourceDenied("Read handle is invalid")
            if offset < 0 or not 0 <= length <= 1024*1024:
                raise SourceDenied("Invalid read range")
            return data[offset:offset+length]

    def close(self,connection_id,lease):
        with self.lock:
            if self.leases.get(connection_id,(None,None))[0] == lease:
                self.leases.pop(connection_id,None)

    def revoke(self,connection_id,user_id):
        with self.lock:
            with self.db.connect() as conn:
                conn.execute("DELETE FROM source_grants WHERE connection_id=? AND user_id=?",(connection_id,user_id))
            if self.leases.get(connection_id,(None,None))[1] == user_id:
                self.leases.pop(connection_id,None)

    def status(self,connection_id):
        with self.lock:
            self._checked(connection_id)
            return {"present":True,"read_only":True,"busy":connection_id in self.leases}

    def release(self,connection_id):
        with self.lock:
            self.leases.pop(connection_id,None)
            self.connected.pop(connection_id,None)
            with self.db.connect() as conn:
                conn.execute("UPDATE connections SET attached=0 WHERE id=?",(connection_id,))
                conn.execute("DELETE FROM source_grants WHERE connection_id=?",(connection_id,))

class DisabledAdapter:
    """Real modes fail closed. No code path in Run 1 opens a live block device."""
    def __init__(self,method):
        self.method = method
    def discover(self):
        return []
    def _deny(self,*args):
        raise SourceDenied(f"Option {self.method} has not passed physical qualification")

    approve = open_readonly = read = close = revoke = status = release = _deny
