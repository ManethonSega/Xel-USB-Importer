"""Private reviewed imaging queue adapters. No HTTP or deployment constructor.

Trusted supervisor transfers a single capture lease per attempt. New attempts
require a distinct receipt and explicit retained-file digest review. Connection
epochs are attachment identities, not portable media fingerprints.
"""
import hashlib
import json
import os
from dataclasses import dataclass
import re
import threading
import time
from .c_client import AuthorityReleaseUnconfirmed
from . import storage, reviewed_native_acquisition as native
from .c_authority import TOKEN, record_token
from .devices import Connection, SourceDenied
from .importer import identity, decode, publication_stamp

@dataclass(frozen=True)
class CaptureAttempt:
    job: str
    receipt: str
    image_hash: str | None=None
    map_hash: str | None=None
    domain: tuple[int,int] | None=None

    def __post_init__(self):
        if not TOKEN.fullmatch(self.job) or not TOKEN.fullmatch(self.receipt):
            raise ValueError("Invalid reviewed imaging identity")
        if (self.image_hash is None)!=(self.map_hash is None) or any(
                not re.fullmatch(r"[a-f0-9]{64}",v) for v in (self.image_hash,self.map_hash) if v is not None):
            raise ValueError("Both retained digests required")
        if self.domain is not None and (type(self.domain) is not tuple or len(self.domain)!=2 or
                any(type(n) is not int for n in self.domain)):
            raise ValueError("Immutable selected byte domain required")

class ReviewedImageAdapter:
    def __init__(self,db,record,cid,operator,root,parts,name,attempt,expected_digest,*,source_current,lease_factory):
        if (not record.eligible or not record.read_only or
                not re.fullmatch(r"[a-f0-9]{64}",expected_digest)):
            raise SourceDenied("Invalid reviewed disposable source")
        native.capture_scope(record.size,record.sector,attempt.domain)
        self.db=db;self.record=record;self.operator=operator;self.root=root
        self.parts=tuple(parts);self.name=storage.component(name);self.attempt=attempt
        self.expected_digest=expected_digest;self.source_current=source_current;self.lease_factory=lease_factory
        self.connection=Connection(cid,"reviewed-"+cid,"Disposable imaging source",record.port,
                                   record.size,True,True,False,"reviewed-"+str(record.dev),record.model,None,
                                   record_token(record),False)
        self.lock=threading.RLock();self.used=False;self.lease=None;self.quarantined=False
        with storage.directory(db,operator,root,self.parts) as (grant,fd):
            self.grant=grant;self.parent=identity(fd);self.mount=storage.mount_id(fd)
        c=self.connection
        with db.connect() as conn:
            existing=conn.execute("SELECT connections.medium_id,connections.attached,connection_details.device_id,connection_details.fingerprint FROM connections JOIN connection_details ON connections.id=connection_id WHERE connections.id=?",(cid,)).fetchone()
            if existing:
                if (existing["medium_id"],existing["device_id"],existing["fingerprint"])!=(c.medium,c.device,c.fingerprint):
                    raise SourceDenied("Retained connection identity differs")
                if not existing["attached"]:
                    if attempt.image_hash is None or attempt.receipt==attempt.job or source_current(record) is not True:
                        raise SourceDenied("New independent same-attachment resume review required after restart")
                    conn.execute("UPDATE connections SET attached=1 WHERE id=?",(cid,))
            else:
                conn.execute("INSERT INTO media VALUES(?,?,?)",(c.medium,c.label,c.fingerprint))
                conn.execute("INSERT OR IGNORE INTO devices VALUES(?,?,?,?,?)",(c.device,c.label,c.model,None,c.port))
                conn.execute("INSERT INTO connections VALUES(?,?,?,1)",(cid,c.medium,c.port))
                conn.execute("INSERT INTO connection_details VALUES(?,?,?,?,?)",(cid,c.device,c.fingerprint,0,"[]"))

    def _local(self):
        try:
            if self.quarantined or self.source_current(self.record) is not True:return False
            with self.db.connect() as conn:
                if not conn.execute("SELECT 1 FROM connections WHERE id=? AND attached=1",(self.connection.id,)).fetchone():return False
                if conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(self.connection.device,)).fetchone():return False
                if not conn.execute("SELECT 1 FROM source_grants WHERE user_id=? AND connection_id=?",(self.operator,self.connection.id)).fetchone():return False
                if conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(self.operator,self.connection.id)).fetchone():return False
            with storage.directory(self.db,self.operator,self.root,self.parts) as (grant,fd):
                return grant==self.grant and identity(fd)==self.parent and storage.mount_id(fd)==self.mount and os.access(f"/proc/self/fd/{fd}",os.W_OK|os.X_OK)
        except (OSError,ValueError,SourceDenied,storage.StorageDenied):return False

    def _scope(self,cid,uid):
        if (cid,uid)!=(self.connection.id,self.operator) or not self._local():
            raise SourceDenied("Reviewed source or destination unavailable")

    def raw_info(self,cid,uid):
        self._scope(cid,uid)
        return self.connection,dict(unmounted=True,size=self.record.size,sector=self.record.sector,
                         fingerprint=self.expected_digest,engine=native.ENGINE,capture_domain=self.attempt.domain)

    def validate_image_request(self,cid,uid,root,parts,name,job):
        self._scope(cid,uid)
        if (root,tuple(parts),name,job)!=(self.root,self.parts,self.name,self.attempt.job):
            raise SourceDenied("Imaging job differs from reviewed destination or job")

    def _validate_domain(self,t):
        stored=json.loads(t["selection"] or "null")
        if stored!=(list(self.attempt.domain) if self.attempt.domain is not None else None):
            raise SourceDenied("Retained acquisition domain differs from independent review")

    def validate_resume(self,t,i,image,mp,check=lambda:None):
        self._validate_domain(t)
        self.validate_image_request(t["connection_id"],t["user_id"],t["root_id"],decode(t["parent_parts"]),t["name"],t["id"])
        if (self.used and self.lease is None) or self.attempt.receipt==self.attempt.job or self.attempt.image_hash is None:
            raise SourceDenied("Fresh exact resume review required")
        def digest(fd):
            h=hashlib.sha256();size=os.fstat(fd).st_size
            last_check=0.0
            def check_scope():
                check()
                self.validate_image_request(t["connection_id"],t["user_id"],t["root_id"],decode(t["parent_parts"]),t["name"],t["id"])
                if self.lease is not None:self.lease.check()
            for off in range(0,size,1048576):
                now=time.monotonic()
                if now-last_check>=.05:
                    check_scope();last_check=now
                length=min(1048576,size-off);block=os.pread(fd,length,off)
                if len(block)!=length:raise SourceDenied("Retained reviewed file truncated")
                h.update(block)
            check_scope()
            if os.fstat(fd).st_size!=size:raise SourceDenied("Retained reviewed file changed length")
            return h.hexdigest()
        stamps=(publication_stamp(image),publication_stamp(mp))
        if (digest(image),digest(mp))!=(self.attempt.image_hash,self.attempt.map_hash):
            raise SourceDenied("Retained image/map differ from independent resume review")
        if (publication_stamp(image),publication_stamp(mp))!=stamps:
            raise SourceDenied("Retained reviewed image/map changed during review")

    def open_reviewed_image(self,t,i,destination):
        self._validate_domain(t)
        self.validate_image_request(t["connection_id"],t["user_id"],t["root_id"],decode(t["parent_parts"]),t["name"],t["id"])
        with self.lock:
            if self.used or self.lease is not None or not destination():
                raise SourceDenied("Reviewed attempt used or destination unavailable")
            if i["inode"] is not None and (self.attempt.image_hash is None or self.attempt.receipt==self.attempt.job):
                raise SourceDenied("Resume requires independent retained digests and fresh receipt")
            if i["inode"] is None and (self.attempt.image_hash is not None or self.attempt.receipt!=self.attempt.job):
                raise SourceDenied("Initial capture requires matching reviewed job")
            self.used=True
            def allowed():return self._local() and destination() is True
            try:
                lease=self.lease_factory(self.attempt,allowed)
                try:
                    if type(lease) is not native.CaptureLease or lease.record!=self.record or lease.expected_digest!=self.expected_digest or lease.domain!=self.attempt.domain:
                        raise SourceDenied("Unexpected reviewed lease")
                    if not allowed():raise SourceDenied("Reviewed capture admission revoked")
                except BaseException:
                    lease.close()
                    raise
            except (native.ReleaseUnconfirmed,AuthorityReleaseUnconfirmed):
                from .jobs import quarantine_source
                self.quarantined=True
                quarantine_source(self.db,self.connection.id,"Source release unconfirmed during admission")
                raise
            self.lease=lease
            return self.attempt.receipt

    def assert_active(self,cid,lease):
        self._scope(cid,self.operator)
        if self.lease is None or lease!=self.attempt.receipt or self.lease.domain!=self.attempt.domain:raise SourceDenied("No exact reviewed capture lease")
        self.lease.check()

    def capture_native(self,cid,lease,i,output,current_map,previous,authorized,claim_retry,claim_copy):
        self.assert_active(cid,lease)
        yield from native.capture(self.lease,i,output,current_map,previous,authorized,claim_retry,claim_copy)

    def close(self,cid,lease):
        if cid!=self.connection.id or lease!=self.attempt.receipt or self.lease is None:
            raise SourceDenied("Unknown reviewed capture lease")
        try:self.lease.close()
        except BaseException:
            self.quarantined=True
            raise
        finally:self.lease=None

class ReviewedImageRouter:
    """One archive engine may address several independently reviewed sources."""
    def __init__(self,adapters):
        adapters=tuple(adapters)
        self.adapters={a.connection.id:a for a in adapters}
        if len(self.adapters)!=len(adapters):raise ValueError("Duplicate reviewed connection")
    def for_connection(self,cid):
        try:return self.adapters[cid]
        except KeyError:raise SourceDenied("Unreviewed imaging connection")
    def raw_info(self,cid,uid):return self.for_connection(cid).raw_info(cid,uid)
    def validate_image_request(self,cid,*args):return self.for_connection(cid).validate_image_request(cid,*args)
    def open_reviewed_image(self,t,i,destination):return self.for_connection(t["connection_id"]).open_reviewed_image(t,i,destination)
    def validate_resume(self,t,i,image,mp,**kwargs):return self.for_connection(t["connection_id"]).validate_resume(t,i,image,mp,**kwargs)
    def assert_active(self,cid,lease):return self.for_connection(cid).assert_active(cid,lease)
    def capture_native(self,cid,*args):yield from self.for_connection(cid).capture_native(cid,*args)
    def close(self,cid,lease):return self.for_connection(cid).close(cid,lease)
