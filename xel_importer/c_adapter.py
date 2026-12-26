"""Option C guest metadata adapter; source I/O remains independently gated.

The web service never opens a physical block device. A dedicated worker must
use c_source.SourceLease after target and destination qualification in later
runs. Discovered devices are not qualified sources.
"""
from dataclasses import asdict
import hashlib
import json
from threading import RLock, Event, Thread
import time

from .devices import Connection, DisabledAdapter, SourceDenied
from .smart_health import unavailable_health
from .c_source import GuestPolicy, LinuxInventory, ConnectionTracker, KernelMonitor, merge_events
from .c_authority import probe
from .c_client import QualificationReader
from . import storage
import os
from pathlib import Path


class CAdapter(DisabledAdapter):
    def __init__(self,db,inventory=None,monitor=None,*,monitor_required=False):
        super().__init__("C")
        self.db=db
        self.inventory=inventory
        self.monitor=monitor
        self.monitor_required=monitor_required
        self.tracker=ConnectionTracker()
        self.lock=RLock()
        self.active={}
        self.health="POLICY_NOT_CONFIGURED" if inventory is None else "INVENTORY_PENDING"
        self.stop=Event()
        self.thread=None

    @classmethod
    def from_guest(cls,db):
        try:policy=GuestPolicy.load()
        except (OSError,ValueError,TypeError):
            return cls(db,monitor_required=True)
        inventory=LinuxInventory(policy)
        try:monitor=KernelMonitor()
        except OSError:monitor=None
        return cls(db,inventory,monitor,monitor_required=True)

    def _event(self,conn,cid,kind,detail,user=None):
        conn.execute("INSERT INTO source_events(connection_id,user_id,kind,detail,created) VALUES(?,?,?,?,?)",
                     (cid,user,kind,detail,time.time()))

    def _refresh(self):
        with self.lock:
            records=[]
            invalid=False
            try:
                if self.inventory is None:
                    self.health="POLICY_NOT_CONFIGURED"
                    invalid=True
                elif self.monitor is None and self.monitor_required:
                    self.health="KERNEL_MONITOR_UNAVAILABLE"
                    invalid=True
                else:
                    if self.monitor is not None:
                        invalid=self.monitor.changed()
                    records=self.inventory.scan()
                    # Merge events during scan and repeat the inventory; uncertainty invalidates all.
                    more=self.monitor.changed() if self.monitor is not None else False
                    if more:
                        invalid=merge_events(invalid,more)
                        records=self.inventory.scan()
                        if self.monitor.changed():
                            raise SourceDenied("Inventory changed during reconciliation")
                    self.health="METADATA_ONLY"
                pairs,removed=self.tracker.reconcile(records,events=invalid,sysfs=self.inventory.sysfs if invalid and invalid is not True else Path("/sys"))
            except (OSError,ValueError,SourceDenied,RuntimeError,TypeError,AttributeError):
                pairs,removed=self.tracker.reconcile([],invalidate=True)
                self.health="INVENTORY_UNAVAILABLE"
            if (not removed and len(pairs)==len(self.active)
                    and all(cid in self.active and self.active[cid][1]==r for cid,r in pairs)):
                return  # The fresh scan made no changes to persist.
            with self.db.connect() as conn:
                for cid in removed:
                    conn.execute("UPDATE connections SET attached=0 WHERE id=?",(cid,))
                    conn.execute("DELETE FROM source_grants WHERE connection_id=?",(cid,))
                    conn.execute("DELETE FROM c_grant_expiry WHERE connection_id=?",(cid,))
                    self._event(conn,cid,"disconnected","Physical observation invalidated")
                nextactive={}
                for cid,r in pairs:
                    # Model and descriptor are untrusted metadata. Reader hint is
                    # only a label grouping by physical port/type, not identity.
                    hint=r.reader_hint
                    if r.reason=='DOCKER_HOTPLUG_AUTHORIZED' and hint=='dynamic-host-rule':
                        # All LUNs on the same physical port share one scheduling lock.
                        hint+=':'+r.port
                    reader="c-reader-"+hashlib.sha256(hint.encode()).hexdigest()[:32]
                    medium="c-medium-"+cid
                    source=Connection(cid,medium,r.model,r.port,r.size,True,r.read_only,False,
                                      reader,r.model,r.serial_hint,"observation-"+cid,False)
                    nextactive[cid]=(source,r)
                    if cid in self.active:continue
                    conn.execute("INSERT OR IGNORE INTO media VALUES(?,?,?)",(medium,r.model,source.fingerprint))
                    conn.execute("""INSERT INTO devices VALUES(?,?,?,?,?)
                        ON CONFLICT(id) DO UPDATE SET last_port=excluded.last_port,model=excluded.model,serial=excluded.serial""",
                        (reader,r.model,r.model,r.serial_hint,r.port))
                    conn.execute("INSERT INTO connections VALUES(?,?,?,1)",(cid,medium,r.port))
                    conn.execute("INSERT INTO connection_details VALUES(?,?,?,?,?)",
                                 (cid,reader,source.fingerprint,0,json.dumps(self._volumes(r))))
                    self._event(conn,cid,"attached","Physical metadata candidate; no acquisition")
                self.active=nextactive

    @staticmethod
    def _volumes(r):
        return [{"id":str(p.number),"label":f"Partition {p.number}","bytes":p.size,
                 "filesystem":"Not inspected","status":"blocked","read_only":p.read_only,
                 "reason":"Filesystem inspection requires a qualified reader","image_candidate":False,
                 "image_available":False} for p in r.partitions]

    def qualification_reader(self,cid,user,root,parts,job):
        """Internal disposable-lab API. HTTP physical jobs remain disabled.

        The broker has its own root-owned ticket and destination policy. This
        side also checks the actual app grant and exact folder access as the
        app identity. Both can independently revoke the same read.
        """
        parts=tuple(parts)
        with self.lock:
            self._refresh()
            _,record=self._checked(cid)
        def allowed(current):
            try:
                with self.lock:
                    self._refresh()
                    _,r=self._checked(cid)
                    if current!=r or not r.eligible or not r.read_only:return False
                    with self.db.connect() as conn:
                        if self._auth(conn,cid,user)!="once":return False
                with storage.directory(self.db,user,root,parts) as (_,fd):
                    return os.access(f"/proc/self/fd/{fd}",os.W_OK|os.X_OK)
            except (SourceDenied,storage.StorageDenied,OSError,ValueError):
                return False
        if not allowed(record):raise SourceDenied("Independent application source and folder approval required")
        return QualificationReader(record,job,user,root,allowed)

    def discover(self):
        with self.lock:
            self._refresh()
            return [c for c,_ in self.active.values()]

    def _checked(self,cid):
        if cid not in self.active:raise SourceDenied("USB observation expired; refresh devices")
        return self.active[cid]

    def _auth(self,conn,cid,user):
        if conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(user,cid)).fetchone():
            return "blocked"
        expiry=conn.execute("SELECT expires FROM c_grant_expiry WHERE user_id=? AND connection_id=?",(user,cid)).fetchone()
        if expiry and expiry[0]>time.time() and conn.execute("SELECT 1 FROM source_grants WHERE user_id=? AND connection_id=?",(user,cid)).fetchone():
            return "once"
        from .active_transfer import preserve_intent
        if expiry and preserve_intent(user,cid,expiry[0]):return "ask"
        conn.execute("DELETE FROM source_grants WHERE user_id=? AND connection_id=?",(user,cid))
        conn.execute("DELETE FROM c_grant_expiry WHERE user_id=? AND connection_id=?",(user,cid))
        return "ask"

    def describe(self,cid,user):
        with self.lock:
            c,r=self._checked(cid)
            with self.db.connect() as conn:
                return {"authorization":self._auth(conn,cid,user),"recognition_reliable":False,
                        "busy":False,"volumes":self._volumes(r),"candidate_only":True,
                        "port_approved":r.port in self.inventory.policy.ports,
                        "source_eligible_hint":r.eligible,"reason_code":r.reason,
                        "safe_to_remove":False,"physical_access":False,"smart_health":unavailable_health()}

    def sources(self,user):
        with self.lock:
            return [{**asdict(c),**self.describe(c.id,user)} for c in self.discover()]

    def decide(self,cid,user,decision):
        with self.lock:
            self._refresh()
            c,r=self._checked(cid)
            with self.db.connect() as conn:
                if decision=="remember":
                    raise SourceDenied("Physical medium identity is not verified; remembered approval unavailable")
                if decision=="once":
                    if not r.eligible or self._auth(conn,cid,user)=="blocked":
                        raise SourceDenied("Source protection/port review or unblock required")
                    # An intent for this observation only. No raw read is enabled.
                    conn.execute("INSERT OR IGNORE INTO source_grants VALUES(?,?)",(user,cid))
                    conn.execute("INSERT OR REPLACE INTO c_grant_expiry VALUES(?,?,?)",(user,cid,time.time()+900))
                elif decision in ("block","revoke","unblock"):
                    conn.execute("DELETE FROM source_grants WHERE user_id=? AND connection_id=?",(user,cid))
                    conn.execute("DELETE FROM c_grant_expiry WHERE user_id=? AND connection_id=?",(user,cid))
                    if decision=="block":
                        conn.execute("INSERT OR IGNORE INTO connection_blocks VALUES(?,?)",(user,cid))
                    elif decision=="unblock":
                        conn.execute("DELETE FROM connection_blocks WHERE user_id=? AND connection_id=?",(user,cid))
                else:raise SourceDenied("Unknown authorization decision")
                self._event(conn,cid,decision,"Connection permission intent; physical reads remain disabled",user)

    def approve(self,cid,user):
        self.decide(cid,user,"once")

    def revoke(self,cid,user):
        self.decide(cid,user,"revoke")

    def status(self,cid):
        with self.lock:
            self._refresh()
            c,r=self._checked(cid)
            return {"present":True,"read_only":r.read_only,"busy":False,"safe_to_remove":False,
                    "physical_access":False,"reason_code":r.reason}

    def start(self):
        if self.inventory is None:return
        def poll():
            while not self.stop.is_set():
                try:self._refresh()
                except Exception:
                    # No data access is allowed even if a durable registry write fails.
                    with self.lock:
                        self.active={}
                        self.tracker=ConnectionTracker()
                        self.health="INVENTORY_UNAVAILABLE"
                self.stop.wait(1)
        self.thread=Thread(target=poll,name="xel-c-inventory",daemon=True)
        self.thread.start()

    def summary(self,*,refresh=True):
        with self.lock:
            if refresh:self._refresh()
            return {"adapter":"linux guest metadata","state":self.health,"candidates":len(self.active),
                    "configured_ports":len(self.inventory.policy.ports) if self.inventory else 0,
                    "eligible_hints":sum(r.eligible for _,r in self.active.values()),"authority":probe()}

    def shutdown(self):
        self.stop.set()
        if self.thread is not None:self.thread.join(timeout=5)
        with self.lock:
            if self.monitor is not None:
                self.monitor.close()
                self.monitor=None
            self.inventory=None
            self._refresh()
