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
from .reviewed_import import current_operator_intent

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
    def __init__(self,db,record,cid,operator,root,parts,name,attempt,expected_digest,*,source_current,lease_factory,registry=None,parent_pin=None,reviewed_retries=None):
        if (not record.eligible or not record.read_only or
                not re.fullmatch(r"[a-f0-9]{64}",expected_digest)):
            raise SourceDenied("Invalid reviewed disposable source")
        native.capture_scope(record.size,record.sector,attempt.domain)
        self.db=db;self.record=record;self.operator=operator;self.root=root
        self.parts=tuple(parts);self.name=storage.component(name);self.attempt=attempt
        self.expected_digest=expected_digest;self.source_current=source_current;self.lease_factory=lease_factory
        self.lock=threading.RLock();self.used=False;self.lease=None;self.quarantined=False
        self.registry=registry;self._intent_stamp=None;self._preview=False;self.preview_chain=None;self.reviewed_retries=reviewed_retries
        if registry is not None:
            from .c_adapter import CAdapter
            from .dplus_adapter import DplusReviewedRegistry
            approved=(type(registry) is CAdapter and record.reason=="LAB_ONLY" and re.fullmatch(r"loop[0-9]+",record.name)
                      or type(registry) is DplusReviewedRegistry and record.reason=="DOCKER_HOTPLUG_AUTHORIZED" and record.name=="sdz")
            if (not approved or registry.db is not db or type(cid) is not Connection
                    or cid.port!=record.port or cid.size!=record.size or not cid.read_only
                    or cid.protected_system_disk or cid.reliable or parent_pin is None
                    or type(reviewed_retries) is not int or reviewed_retries not in (0,1,2)):
                raise SourceDenied("Exact reviewed C loop observation and pinned destination required")
            self.connection=cid;self.parent,self.mount=parent_pin;self.grant=None
            with registry.lock:
                if cid not in registry.discover() or registry.active.get(cid.id)!=(cid,record):
                    raise SourceDenied("Exact current C observation required")
            return
        if type(cid) is not str or parent_pin is not None or reviewed_retries is not None:
            raise SourceDenied("Registry scope requires private C composition")
        self.connection=Connection(cid,"reviewed-"+cid,"Disposable imaging source",record.port,
                                   record.size,True,True,False,"reviewed-"+str(record.dev),record.model,None,
                                   record_token(record),False)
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

    def _registry_current(self):
        if self.registry is None:return True
        with self.registry.lock:
            return self.registry.active.get(self.connection.id)==(self.connection,self.record)

    def _db_scope(self,conn,stamp,grant):
        if not conn.execute("SELECT 1 FROM connections WHERE id=? AND attached=1",(self.connection.id,)).fetchone():return False
        if conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(self.connection.device,)).fetchone():return False
        if not conn.execute("SELECT 1 FROM source_grants WHERE user_id=? AND connection_id=?",(self.operator,self.connection.id)).fetchone():return False
        if conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(self.operator,self.connection.id)).fetchone():return False
        if self.registry is not None:
            return (stamp is not None and current_operator_intent(conn,self.operator,self.connection.id)==stamp
                    and storage.grant_snapshot(conn,self.operator,self.root)==grant)
        return True

    def _local(self,*,stamp=None,grant=None):
        try:
            expected_stamp=self._intent_stamp if stamp is None else stamp
            expected_grant=self.grant if grant is None else grant
            if self.quarantined or self.source_current(self.record) is not True or not self._registry_current():return False
            with self.db.connect() as conn:
                if not self._db_scope(conn,expected_stamp,expected_grant):return False
            with storage.directory(self.db,self.operator,self.root,self.parts) as (actual,fd):
                valid=actual==expected_grant and identity(fd)==self.parent and storage.mount_id(fd)==self.mount and os.access(f"/proc/self/fd/{fd}",os.W_OK|os.X_OK)
            if not valid or self.registry is None:return valid
            if self.source_current(self.record) is not True or not self._registry_current():return False
            with self.db.connect() as conn:
                conn.execute("BEGIN")
                return self._db_scope(conn,expected_stamp,expected_grant)
        except (OSError,ValueError,SourceDenied,storage.StorageDenied):return False

    def bind_preview_scope(self,cid,uid,root,parts,name,retries,domain):
        """Freeze the independently reviewed operator intent, never create it."""
        with self.lock:
            if (self.registry is None or (cid,uid,root,tuple(parts),name,retries,domain)!=
                    (self.connection.id,self.operator,self.root,self.parts,self.name,self.reviewed_retries,self.attempt.domain)):
                raise SourceDenied("Exact reviewed imaging scope required")
            if self._intent_stamp is not None:
                self._scope(cid,uid)
                return
            with self.db.connect() as conn:
                stamp=current_operator_intent(conn,uid,cid)
                grant=storage.grant_snapshot(conn,uid,root)
            if stamp is None or grant["kind"]!="cifs" or not self._local(stamp=stamp,grant=grant):
                raise SourceDenied("Current reviewed operator intent and CIFS destination required")
            self.grant=grant;self._intent_stamp=stamp

    def record_preview(self,retries,domain,chain=None):
        with self.lock:
            if (self.registry is None or retries!=self.reviewed_retries or domain!=self.attempt.domain
                    or self.attempt.receipt!=self.attempt.job or self.used or not self._local()):
                raise SourceDenied("Current reviewed preview required")
            if chain is not None and (chain!="metadata" or domain is not None):
                raise SourceDenied("Only complete images can start metadata recovery")
            self.preview_chain=chain
            self._preview=True

    def validate_destination_fd(self,grant,fd):
        # The opened writer/probe descriptor itself must match the independent
        # review; a separate path check cannot authorize a replacement inode.
        if grant!=self.grant or identity(fd)!=self.parent or storage.mount_id(fd)!=self.mount:
            raise SourceDenied("Reviewed destination descriptor changed")

    def authorize_admission(self,conn,retries,selection,*,resume=False):
        if self.registry is None:return
        if (self.used or retries!=self.reviewed_retries or selection!=self.attempt.domain
                or resume!=(self.attempt.receipt!=self.attempt.job)
                or not resume and not self._preview or not self._db_scope(conn,self._intent_stamp,self.grant)):
            raise SourceDenied("Reviewed intent, preview, scope or retry allowance changed")
        if not resume and conn.execute("SELECT 1 FROM jobs WHERE id=?",(self.attempt.job,)).fetchone():
            raise SourceDenied("Reviewed imaging job already allocated")

    def authorize_checkpoint(self,conn):
        if self.registry is not None and not self._db_scope(conn,self._intent_stamp,self.grant):
            raise SourceDenied("Reviewed imaging intent or destination changed")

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
            if self.registry is not None and (i["retries"]!=self.reviewed_retries or i["inode"] is None and not self._preview):
                raise SourceDenied("Reviewed retry allowance or preview changed")
            if i["inode"] is not None and (self.attempt.image_hash is None or self.attempt.receipt==self.attempt.job):
                raise SourceDenied("Resume requires independent retained digests and fresh receipt")
            if i["inode"] is None and (self.attempt.image_hash is not None or self.attempt.receipt!=self.attempt.job):
                raise SourceDenied("Initial capture requires matching reviewed job")
            self.used=True
            def allowed():return self._local() and destination() is True
            try:
                lease=self.lease_factory(self.attempt,allowed)
                try:
                    from .dplus_capture import DplusCaptureLease
                    expected= DplusCaptureLease if self.record.reason=="DOCKER_HOTPLUG_AUTHORIZED" else native.CaptureLease
                    if type(lease) is not expected or lease.record!=self.record or lease.expected_digest!=self.expected_digest or lease.domain!=self.attempt.domain or (self.registry is not None and lease.fixture):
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

class ReviewedImageIntentPending(SourceDenied):
    """Exact stopped retained job exists but fresh independent intent is absent."""


def renew_reviewed_image(manager,previous,fresh):
    """Trusted in-process lab review only; never called by an HTTP handler.

    Keep the same registry observation and pinned output. The new review must
    be supplied independently with both retained digests and a fresh receipt,
    and separately approved by a fresh operator intent before installation.
    The actual resume path revalidates the files before admitting a worker.
    """
    from .jobs import require_source_clear
    if type(previous) is not ReviewedImageAdapter or type(fresh) is not ReviewedImageAdapter:
        raise SourceDenied("Exact disposable reviewed adapters required")
    with manager.lock,previous.lock,fresh.lock:
        if (manager.stopping or manager.archives.adapter is not previous or fresh is previous
                or previous.registry is None or fresh.registry is not previous.registry
                or fresh.db is not previous.db or manager.db is not previous.db
                or (fresh.connection,fresh.record,fresh.operator,fresh.root,fresh.parts,fresh.name,
                    fresh.parent,fresh.mount,fresh.expected_digest,fresh.attempt.job,fresh.attempt.domain)!=
                   (previous.connection,previous.record,previous.operator,previous.root,previous.parts,previous.name,
                    previous.parent,previous.mount,previous.expected_digest,previous.attempt.job,previous.attempt.domain)
                or fresh.attempt.receipt in (previous.attempt.job,previous.attempt.receipt)
                or fresh.attempt.image_hash is None or fresh.attempt.map_hash is None
                or not previous.used or previous.lease is not None or previous.quarantined
                or fresh.used or fresh.lease is not None or fresh.quarantined
                or manager.preview_source==previous.connection.device
                or any(state[0]==previous.connection.device for state in manager.active.values())):
            raise SourceDenied("Fresh exact independent retained image review required")
        with previous.db.connect() as conn:
            require_source_clear(conn,previous.connection.device)
            row=conn.execute("""SELECT jobs.state,images.status,images.inode,images.retries,jobs.connection_id
                    FROM jobs JOIN images ON images.job_id=jobs.id WHERE jobs.id=? AND jobs.user_id=?""",
                    (previous.attempt.job,previous.operator)).fetchone()
        if (row is None or row["state"]!="interrupted" or row["status"] not in ("interrupted","partial")
                or row["inode"] is None or row["connection_id"]!=previous.connection.id
                or fresh.reviewed_retries<row["retries"] or row["status"]=="partial" and fresh.reviewed_retries<=row["retries"]):
            raise SourceDenied("Retained stopped job and bounded cumulative retry review required")
        try:
            fresh.bind_preview_scope(fresh.connection.id,fresh.operator,fresh.root,fresh.parts,fresh.name,
                                     fresh.reviewed_retries,fresh.attempt.domain)
        except (SourceDenied,storage.StorageDenied) as exc:
            raise ReviewedImageIntentPending("Fresh operator intent and destination grant required") from exc
        if fresh.grant!=previous.grant:
            raise SourceDenied("Retained destination grant changed")
        if fresh._intent_stamp==previous._intent_stamp:
            raise ReviewedImageIntentPending("New operator intent for unchanged destination required")
        manager.archives.adapter=fresh
        return fresh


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
