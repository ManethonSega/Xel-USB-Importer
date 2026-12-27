"""Private, explicitly reviewed *disposable* native import adapter.

No HTTP constructor, path-based raw access or remembered media. The separate
connected recovery job requires an independently approved output folder.
A trusted lab supervisor supplies both one-use job IDs, a pinned independently
observed record and the authority socket identity. The same production queue
and verified writer run the job, but a real target is not qualified.
"""
from contextlib import ExitStack
from dataclasses import asdict
import json
import math
import secrets
import os
import threading
import time

from . import storage
from .c_authority import record_token, TOKEN
from .c_client import QualificationReader, AuthorityReleaseUnconfirmed
from .devices import Connection, SourceDenied
from .native_reader import ImageReader
from .native_process import NativeReleaseUnconfirmed
from .importer import decode, identity

def current_operator_intent(conn,operator,cid,*,job=None,admitted=None):
    row=conn.execute("""SELECT e.expires,a.id FROM c_grant_expiry e JOIN source_grants g
                     ON e.user_id=g.user_id AND e.connection_id=g.connection_id
                     JOIN source_events a ON a.id=(SELECT MAX(id) FROM source_events
                         WHERE user_id=g.user_id AND connection_id=g.connection_id
                         AND kind IN ('once','revoke','block','unblock'))
                     WHERE g.user_id=? AND g.connection_id=? AND a.kind='once'""",(operator,cid)).fetchone()
    if not row and job:
        # A successor intent authorizes just this independent import receipt.
        # It never enables a new source grant, image or unrelated job.
        row=conn.execute("""SELECT created+900,id FROM source_events WHERE user_id=?
            AND connection_id=? AND kind='auto-continue' AND detail=? AND id=(
                SELECT MAX(id) FROM source_events WHERE user_id=? AND connection_id=?
                AND kind IN ('once','revoke','block','unblock','auto-continue'))""",
                (operator,cid,job,operator,cid)).fetchone()
    stamp=row[0] if row else None
    now=time.time()
    if not isinstance(stamp,(int,float)) or not math.isfinite(stamp) or not 0<stamp<=now+900:return None
    intent=(stamp,row[1])
    if now<stamp:return intent
    if not job:return None
    from .active_transfer import intent_running
    # The worker received the digest over the originally admitted event.
    # An expired stamp alone can never create a new worker or a ticket.
    if admitted==intent or intent_running(job,operator,cid,intent):return intent
    return None


class ReviewedImportAdapter:
    def __init__(self,db,record,connection,operator,root,parts,name,preflight_job,import_job,*,socket_path,authority_uid,source_current,require_expiring_intent=False,parent_pin=None,c_deployment_review=None,slot=None):
        self.automatic_owner=None
        self.automatic_parent=None
        self.slot=slot
        self.dplus_deployment_review=None if slot is None else slot[1]
        if (not record.eligible or not record.read_only or preflight_job==import_job
                or not TOKEN.fullmatch(preflight_job) or not TOKEN.fullmatch(import_job)):
            raise SourceDenied("Disposable reviewed source and distinct job IDs required")
        self.db=db;self.record=record;self.operator=operator;self.root=root
        self.parts=tuple(parts);self.name=storage.component(name)
        self.preflight_job=preflight_job;self.import_job=import_job
        self.socket_path=socket_path;self.authority_uid=authority_uid
        self.source_current=source_current
        self.c_deployment_review=c_deployment_review
        # Private lab composition only, not a CLI, environment or HTTP option.
        # Existing independently reviewed harnesses retain their exact prior path.
        if type(require_expiring_intent) is not bool:raise SourceDenied("Invalid operator intent policy")
        self.require_expiring_intent=require_expiring_intent;self._intent_stamp=None
        self._preview_selection=None
        self._preview_volumes=None
        self._preview_plan=None
        self.preview_start=(None,None)
        self._inventory_page=None
        self.uses_registry_observation=type(connection) is Connection
        self._renewal=ExitStack()
        self._native_review=None
        self.lock=threading.RLock();self.volumes=None;self.reader=None;self.lease=None;self.preflight_used=False
        if self.uses_registry_observation:
            from .dplus_authority import DYNAMIC_SOCKET, HELPER_UID
            from pathlib import Path
            from .c_authority import SOCKET
            from .c_profile import CDeploymentReview
            c_review=(type(c_deployment_review) is CDeploymentReview
                and record.reason=="TARGET_QUALIFICATION_REQUIRED" and Path(socket_path)==SOCKET and authority_uid==0
                and c_deployment_review.observation==record_token(record)
                and (c_deployment_review.operator,c_deployment_review.root,c_deployment_review.parts,
                     c_deployment_review.name,c_deployment_review.preflight,c_deployment_review.job)
                    ==(operator,root,self.parts,self.name,preflight_job,import_job)
                and parent_pin is not None and c_deployment_review.parent==parent_pin[0])
            approved=(c_review if c_deployment_review is not None else
                (record.reason=="LAB_ONLY" or (record.reason=="DOCKER_HOTPLUG_AUTHORIZED"
                and record.name=="sdz" and Path(socket_path)==DYNAMIC_SOCKET and authority_uid==HELPER_UID)))
            if slot is not None:
                from .dplus_generations import GenerationBinding
                from .dplus_profile import DeploymentReview
                b,review=slot
                approved=(type(b) is GenerationBinding and type(review) is DeploymentReview
                    and review.request==b.request and b.request.record()==record and c_deployment_review is None
                    and Path(socket_path)==b.socket_path and authority_uid==b.uid and parent_pin is not None
                    and (review.operator,review.root,review.parts,review.parent,review.import_review,review.image_review)
                    ==(operator,root,self.parts,parent_pin[0],(self.name,preflight_job,import_job),None))
            if (not require_expiring_intent or parent_pin is None or not approved
                    or connection.port!=record.port or connection.size!=record.size or not connection.read_only
                    or connection.reliable or connection.protected_system_disk):
                raise SourceDenied("Exact disposable observation and destination pin required")
            self.connection=connection
            self.parent,self.mount=parent_pin
            self.grant=None
            return
        if parent_pin is not None or c_deployment_review is not None or slot is not None:
            raise SourceDenied("Only an existing observation accepts a destination pin or C review")
        self.connection=Connection(connection,"reviewed-"+connection,"Disposable authority source",record.port,
                                   record.size,True,True,False,"reviewed-"+str(record.dev),record.model,None,
                                   record_token(record),False)
        with storage.directory(db,operator,root,self.parts) as (grant,fd):
            self.grant=grant;self.parent=identity(fd);self.mount=storage.mount_id(fd)
        # Registry grant is separate from the independent source and writer receipts.
        with db.connect() as conn:
            c=self.connection
            conn.execute("INSERT INTO media VALUES(?,?,?)",(c.medium,c.label,c.fingerprint))
            conn.execute("INSERT OR IGNORE INTO devices VALUES(?,?,?,?,?)",(c.device,c.label,c.model,None,c.port))
            conn.execute("INSERT INTO connections VALUES(?,?,?,1)",(c.id,c.medium,c.port))
            conn.execute("INSERT INTO connection_details VALUES(?,?,?,?,?)",(c.id,c.device,c.fingerprint,0,"[]"))

    def _intent(self,conn):
        if self.automatic_parent and conn.execute("""SELECT 1 FROM events WHERE job_id=?
                AND kind='resume-disabled'""",(self.automatic_parent,)).fetchone():
            return None
        return current_operator_intent(conn,self.operator,self.connection.id,job=self.import_job)

    def bind_operator_intent(self,cid,uid,root,parts,name):
        """One-time private binding; cannot recreate an expired/revoked review."""
        with self.lock:
            if (not self.require_expiring_intent or self._intent_stamp is not None
                    or (cid,uid,root,tuple(parts),name)!=(self.connection.id,self.operator,self.root,self.parts,self.name)):
                raise SourceDenied("Exact unbound reviewed operator scope required")
            with self.db.connect() as conn:stamp=self._intent(conn)
            if stamp is None or self.c_deployment_review is not None and not self.c_deployment_review.authority_current():
                raise SourceDenied("Current source intent and destination grant required")
            grant=self.grant
            if grant is None:
                grant=storage.granted_root(self.db,self.operator,self.root)
                if grant["kind"]!="cifs":raise SourceDenied("Reviewed SMB destination required")
            if not self._local(intent_stamp=stamp,expected_grant=grant):
                raise SourceDenied("Current source intent and destination grant required")
            self.grant=grant
            self._intent_stamp=stamp

    def _check_preview_owner(self):
        if self.automatic_parent and self.automatic_owner is not threading.current_thread():
            raise SourceDenied('This review is reserved for automatic continuation')

    def bind_preview_scope(self,cid,uid,root,parts,name):
        """Bind existing independent grants once at the exact operator preflight."""
        with self.lock:
            self._check_preview_owner()
            self.check_deployment_review()
            if self._intent_stamp is None:
                self.bind_operator_intent(cid,uid,root,parts,name)
            else:
                self.validate_request(cid,uid,root,parts,name)

    def _local(self,*,intent_stamp=None,expected_grant=None,job_check=None):
        try:
            pinned=self.grant if expected_grant is None else expected_grant
            if self.source_current(self.record) is not True:return False
            with self.db.connect() as conn:
                if not conn.execute("SELECT 1 FROM connections WHERE id=? AND attached=1",(self.connection.id,)).fetchone():return False
                if conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(self.connection.device,)).fetchone():return False
                if self.require_expiring_intent:
                    expected=self._intent_stamp if intent_stamp is None else intent_stamp
                    if expected is None or self._intent(conn)!=expected:return False
                elif not conn.execute("SELECT 1 FROM source_grants WHERE user_id=? AND connection_id=?",(self.operator,self.connection.id)).fetchone():return False
                if conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(self.operator,self.connection.id)).fetchone():return False
            with storage.directory(self.db,self.operator,self.root,self.parts) as (grant,fd):
                allowed=(grant==pinned and identity(fd)==self.parent and storage.mount_id(fd)==self.mount
                         and os.access(f"/proc/self/fd/{fd}",os.W_OK|os.X_OK))
                if allowed and job_check is not None:allowed=job_check(grant,fd) is True
            if not self.require_expiring_intent or not allowed:return allowed
            # The mount/namespace check can block; recheck source intent before
            # authorizing any native operation. No adapter lock in this callback.
            if self.source_current(self.record) is not True:return False
            with self.db.connect() as conn:
                conn.execute("BEGIN")
                if job_check is not None and not conn.execute(
                        "SELECT 1 FROM job_controls WHERE job_id=? AND request IS NULL",
                        (self.import_job,)).fetchone():return False
                return (self._intent(conn)==expected
                        and conn.execute("SELECT 1 FROM connections WHERE id=? AND attached=1",(self.connection.id,)).fetchone() is not None
                        and conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(self.connection.device,)).fetchone() is None
                        and conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(self.operator,self.connection.id)).fetchone() is None
                        and storage.grant_snapshot(conn,self.operator,self.root)==pinned)
        except (OSError,ValueError,storage.StorageDenied,SourceDenied):
            return False

    def _scope(self,cid,uid):
        if ((cid,uid)!=(self.connection.id,self.operator) or not self._local()
                or self.c_deployment_review is not None and self.lease is None
                and not self.c_deployment_review.authority_current()):
            raise SourceDenied("Reviewed connection or local permission unavailable")

    def allow_destination(self,cid,grant):
        return cid==self.connection.id and grant==self.grant and self._local()

    def validate_request(self,cid,uid,root,parts,name):
        self._scope(cid,uid)
        self.check_deployment_review()
        if (root,tuple(parts),name)!=(self.root,self.parts,self.name):
            raise SourceDenied("Destination differs from independently reviewed job")

    def check_start_time(self,due):
        if due is None:return
        review=self.c_deployment_review or self.dplus_deployment_review
        if not review or not self._intent_stamp or due>=min(self._intent_stamp[0],review.expires):
            raise SourceDenied('Choose a start before the current drive approval expires, or approve it closer to the start time.')

    def record_preview(self,selection):
        """Record a successful operator preview separately from source inventory."""
        with self.lock:
            if not self.preflight_used or self.volumes is None or self.lease is not None or not self._local():
                raise SourceDenied("Current reviewed preflight required")
            with self.db.connect() as conn:
                self._require_unused_job(conn)
            self.check_deployment_review()
            self.preview_start=(None,None)
            self._preview_selection=json.dumps(selection)
            self._preview_volumes=self.volumes
            self._preview_plan=(secrets.token_hex(32),time.monotonic()+300)
            return self._preview_plan[0]

    def require_plan(self,plan_id):
        # The token selects an existing preflight. It cannot grant access,
        # choose a job ID, or survive replacement of this reviewed adapter.
        with self.lock:
            self.check_deployment_review()
            if (self._preview_plan is None or (plan_id is not None and not secrets.compare_digest(plan_id,self._preview_plan[0]))
                    or time.monotonic()>=self._preview_plan[1]):
                raise SourceDenied('Preview expired or superseded. Preview this import again.')
            return self._preview_plan[0]

    def _require_unused_job(self,conn):
        if conn.execute("SELECT 1 FROM jobs WHERE id=?",(self.import_job,)).fetchone():
            raise SourceDenied("Reviewed job already allocated; fresh review required")

    def reviewed_job_for(self,cid,uid,root,parts,name,selection):
        """Resolve the supervisor-assigned job only after actual reviewed preflight.

        No caller-provided job identity, no replay, no new receipt. The queue
        still enforces the exact job ID and atomic destination reservation.
        """
        with self.lock:
            self._check_preview_owner()
            if not self.require_expiring_intent:raise SourceDenied("Reviewed operator scope required")
            self.validate_request(cid,uid,root,parts,name)
            self.require_plan(None)  # Legacy submissions also need a live preview.
            if self._preview_selection!=json.dumps(selection) or self.lease is not None:
                raise SourceDenied("Complete preflight for this exact selection")
            with self.db.connect() as conn:
                self._require_unused_job(conn)
            return self.import_job

    def authorize_admission(self,conn,selection):
        """Recheck approval on the same database transaction that reserves the job."""
        cid=self.connection.id
        self.require_plan(None)
        if (self._preview_selection!=json.dumps(selection) or self._intent_stamp is None
                or self._intent(conn)!=self._intent_stamp
                or not conn.execute("SELECT 1 FROM connections WHERE id=? AND attached=1",(cid,)).fetchone()
                or conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(self.operator,cid)).fetchone()
                or conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(self.connection.device,)).fetchone()):
            raise SourceDenied("Reviewed source intent or selection changed before admission")
        if storage.grant_snapshot(conn,self.operator,self.root)!=self.grant:
            raise SourceDenied("Reviewed destination grant changed before admission")
        self._require_unused_job(conn)

    def _read_live(self,running):
        """Check the live generation, intent, ACL and job control on every native read."""
        try:
            if self.source_current(self.record) is not True or self._intent_stamp is None:
                return False
            from .job_grant import current_writer
            if not current_writer(self.grant['path'],self.parts,self.parent,self.mount):
                return False
            cid=self.connection.id
            with self.db.connect() as conn:
                conn.execute("BEGIN")
                if running and not conn.execute("""SELECT 1 FROM job_controls c JOIN jobs j ON j.id=c.job_id
                        WHERE c.job_id=? AND c.request IS NULL AND j.state='running' AND j.connection_id=?
                        AND j.user_id=?""",(self.import_job,cid,self.operator)).fetchone():
                    return False
                return (self._intent(conn)==self._intent_stamp
                        and conn.execute("SELECT 1 FROM connections WHERE id=? AND attached=1",(cid,)).fetchone() is not None
                        and conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(self.connection.device,)).fetchone() is None
                        and conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(self.operator,cid)).fetchone() is None
                        and storage.grant_snapshot(conn,self.operator,self.root)==self.grant)
        except (OSError,ValueError,storage.StorageDenied,SourceDenied):
            return False

    def _read_grant(self,destination):
        from .job_grant import JobGrant
        def walk():return self._local(job_check=destination)
        if not self.require_expiring_intent or not self.uses_registry_observation:
            return walk
        return JobGrant(lambda:self._read_live(destination is not None),walk)

    def _open(self,job,allowed,*,scan=False):
        try:
            client=QualificationReader(self.record,job,self.operator,self.root,lambda r:r==self.record and allowed(),
                                       path=self.socket_path,expected_uid=self.authority_uid,**({"scan":True} if scan else {}),
                                       expected_connection=self.c_deployment_review.epoch if self.c_deployment_review else
                                       self.slot[1].epoch if self.slot else None)
        except AuthorityReleaseUnconfirmed as exc:
            raise NativeReleaseUnconfirmed("Authority acquisition release unconfirmed") from exc
        try:return ImageReader.authority(client,allowed)
        except BaseException:
            if not client.close():
                raise NativeReleaseUnconfirmed("Authority reader initialization release unconfirmed")
            raise

    def _preflight_event(self,kind):
        with self.db.connect() as conn:
            conn.execute("INSERT INTO source_events(connection_id,user_id,kind,detail,created) VALUES(?,?,?,?,?)",
                         (self.connection.id,self.operator,kind,self.preflight_job,time.time()))

    def check_deployment_review(self):
        # The registry can stay pinned while a peer job runs. Its observation
        # alone does not establish that this slot still has a current review.
        expected=self.dplus_deployment_review
        if expected is None:return
        from .dplus_profile import DeploymentReview
        from .dplus_multi import MultiReview
        try:
            profile=DeploymentReview.load()
        except (OSError,ValueError,TypeError,KeyError,storage.StorageDenied) as exc:
            raise SourceDenied('Current D+ import review unavailable') from exc
        current=(profile==expected if self.slot is None else
                 type(profile) is MultiReview and self.slot in profile.entries)
        if not current or not time.time()<expected.expires:
            raise SourceDenied('D+ import review changed or expired')

    def finish_inventory(self,cid,uid):
        self._scope(cid,uid)
        self.check_deployment_review()
        if not self._local() or (self.dplus_deployment_review is not None
                and not time.time()<self.dplus_deployment_review.expires):
            raise SourceDenied('Inventory permission changed during observation')

    def inventory_page(self,cid,uid,limit,cursor,window=None):
        """Page the immutable native listing. A cursor can never open a reader."""
        with self.lock:
            self._check_preview_owner()
            self._scope(cid,uid)
            self.check_deployment_review()
            if type(limit) is not int or not 1<=limit<=256 or self.lease is not None:
                raise SourceDenied('Invalid or busy inventory page')
            if window is not None:
                from .inventory_pages import browse
                prior=self._inventory_page
                if (prior is None or prior[0] is not self.volumes or self.volumes is None
                        or prior[1]!=limit or window.revision!=prior[2] or time.monotonic()>=prior[3]):
                    raise SourceDenied('Expired or superseded inventory. Reload the contents.')
                _,_,readable=self.inspect(cid,uid)
                result=browse(readable,window)
                self.finish_inventory(cid,uid)
                if self.volumes is not prior[0] or time.monotonic()>=prior[3]:
                    raise SourceDenied('Inventory changed. Reload the contents.')
                return result
            if cursor is None:
                offset=0
                revision=secrets.token_hex(16)
                expires=None
            else:
                prior=self._inventory_page
                if (prior is None or prior[0] is not self.volumes or self.volumes is None
                        or prior[1]!=limit or type(cursor) is not str
                        or cursor not in prior[4] or time.monotonic()>=prior[3]):
                    raise SourceDenied('Expired or superseded inventory. Reload the contents.')
                offset=prior[4][cursor]
                revision,expires=prior[2:4]
            connection,volumes,readable=self.inspect(cid,uid)
            if expires is None:expires=time.monotonic()+300
            total=sum(len(v.entries) for v in readable)
            for info,v in zip(volumes,self.volumes,strict=True):
                info.update(offset_bytes=v.slice.start,sector_bytes=v.slice.sector)
            entries=[]
            skip=offset
            for v in readable:
                if skip>=len(v.entries):
                    skip-=len(v.entries)
                    continue
                batch=v.entries[skip:skip+limit-len(entries)]
                for entry in batch:
                    entries.append(dict(id=offset+len(entries)+1,path=[v.id,*entry.path],
                                        kind=entry.kind,bytes=entry.size,mtime_ns=entry.mtime_ns))
                if len(entries)==limit:break
                skip=0
            next_offset=offset+len(entries)
            if next_offset>total or (not entries and offset):
                raise SourceDenied('Inconsistent reviewed inventory')
            token=secrets.token_hex(32) if next_offset<total else None
            # Retain only the current and next cursor, so a lost response
            # can be retried without retaining an unbounded page table.
            tokens={} if cursor is None else {cursor:offset}
            if token:tokens[token]=next_offset
            self.finish_inventory(cid,uid)
            if time.monotonic()>=expires:raise SourceDenied('Inventory expired during review')
            self._inventory_page=(self.volumes,limit,revision,expires,tokens)
            return dict(connection=connection.id,volumes=volumes,entries=entries,
                        inventory_revision=revision,entry_count=total,next_cursor=token,
                        selection_default='all readable volumes and entries')

    def confirmed_inventory(self,cid,uid,plan,selection):
        # Queue preparation only. Never open a reader here. When dispatched,
        # open_reviewed_import inventories again under the actual job lease.
        with self.lock:
            self.require_plan(plan)
            if (self.slot is None or not self.preflight_used or self.volumes is None
                    or self.volumes is not self._preview_volumes
                    or self.lease is not None or self._preview_selection!=json.dumps(selection)):
                raise SourceDenied('Exact cached D+ preflight required')
            self._scope(cid,uid)
            return self._inventory_snapshot()

    def inspect(self,cid,uid):
        with self.lock:
            self._check_preview_owner()
            self._scope(cid,uid)
            if self.volumes is None:
                if self.preflight_used:raise SourceDenied("Fresh independent preflight review required")
                self.preflight_used=True
                self._preflight_event("reviewed-preflight-start")
                try:
                    reader=self._open(self.preflight_job,self._read_grant(None))
                    try:
                        inventory=reader.inventory()
                        if not self._local():raise SourceDenied("Preflight permission changed during inventory")
                    finally:
                        try:reader.close()
                        except BaseException as exc:
                            raise NativeReleaseUnconfirmed("Preflight source release unconfirmed") from exc
                except NativeReleaseUnconfirmed:
                    from .jobs import quarantine_source
                    quarantine_source(self.db,cid,"Preflight native or authority release unconfirmed")
                    raise
                except SourceDenied:
                    # Known denial before acquiring, or an inventory failure after
                    # confirmed reader close. Never clear a quarantine.
                    self._preflight_event("reviewed-preflight-released")
                    raise
                except BaseException:
                    from .jobs import quarantine_source
                    quarantine_source(self.db,cid,"Preflight exited unexpectedly; release requires review")
                    raise
                self._preflight_event("reviewed-preflight-released")
                self.volumes=inventory
            return self._inventory_snapshot()

    def _inventory_snapshot(self):
        info=[{"id":v.id,"label":v.label,"filesystem":v.filesystem,"bytes":v.size,
               "status":v.status,"reason":v.reason,"read_only":True,
               "image_candidate":False,"image_available":False} for v in self.volumes]
        return self.connection,info,tuple(v for v in self.volumes if v.status=="readable")

    def validate_import_job(self,row):
        self.validate_request(row["connection_id"],row["user_id"],row["root_id"],decode(row["destination_parts"]),row["destination_name"])
        if row["id"]!=self.import_job or row["medium_id"]!=self.connection.medium or row["fingerprint"]!=self.connection.fingerprint:
            raise SourceDenied("Job identity differs from independent review")

    def open_reviewed_import(self,row,destination):
        with self.lock:
            self.validate_import_job(row)
            if self.lease is not None or self.volumes is None:raise SourceDenied("Busy or missing reviewed preflight")
            allowed=self._read_grant(destination)
            try:reader=self._open(self.import_job,allowed)
            except NativeReleaseUnconfirmed:
                from .jobs import quarantine_source
                quarantine_source(self.db,self.connection.id,"Reviewed import acquisition release unconfirmed")
                raise
            try:
                if reader.inventory()!=self.volumes or not self._local(job_check=destination):
                    raise SourceDenied("Native inventory or destination changed since preflight")
                from .native_reader import AuthorityStream
                review=self.c_deployment_review or self.dplus_deployment_review
                if (review and self.require_expiring_intent and self._intent_stamp
                        and isinstance(reader.fd,AuthorityStream) and not reader.fd.reader.mounted
                        and not getattr(review,'image_review',None)):
                    from .active_transfer import transfer_scope
                    intent=(self.operator,self.connection.id,self._intent_stamp)
                    self._renewal.enter_context(transfer_scope(review,intent))
                    self._native_review=review
                self.lease=self.import_job;self.reader=reader
                return self.lease
            except BaseException as exc:
                try:reader.close()
                except BaseException as close_exc:
                    from .jobs import quarantine_source
                    quarantine_source(self.db,self.connection.id,"Reviewed import initialization release unconfirmed")
                    raise NativeReleaseUnconfirmed("Reviewed import initialization release unconfirmed") from close_exc
                if isinstance(exc,NativeReleaseUnconfirmed):
                    from .jobs import quarantine_source
                    quarantine_source(self.db,self.connection.id,"Reviewed import initialization release unconfirmed")
                raise

    def assert_active(self,cid,lease):
        with self.lock:
            self._scope(cid,self.operator)
            if self.reader is None or self.lease!=lease:raise SourceDenied("Reviewed import lease unavailable")
            self.reader.fd.check()
            if self._native_review:
                from .active_transfer import pulse
                pulse(self._native_review)

    def mounted_transfer(self,row,lease):
        from .queue_mount import scope_digest, selected_routes, volume_mask
        from .native_reader import AuthorityStream, Slice
        with self.lock:
            self.assert_active(row["connection_id"],lease)
            fd=self.reader.fd
            if not isinstance(fd,AuthorityStream) or not fd.reader.mounted:return None
            if (not self.require_expiring_intent or not self.uses_registry_observation
                    or self._preview_selection!=row["selection"]):
                raise SourceDenied("Mounted runtime requires a current reviewed plan")
            mask=volume_mask(json.loads(row['selection']),len(self.volumes))
            for i,volume in enumerate(self.volumes):
                if not mask&(1<<i):continue
                scope=volume.slice
                if (volume.id!=f"volume-{i+1:02}" or volume.status!="readable" or type(scope) is not Slice
                        or scope.start<0 or scope.length<=0 or scope.start+scope.length>self.record.size
                        or scope.sector!=self.record.sector or scope.start%scope.sector or scope.length%scope.sector):
                    raise SourceDenied("Invalid reviewed partition")
            routes=selected_routes([(v.slice,v.filesystem) for v in self.volumes],mask)
            from .auto_resume import bind_partitions
            bind_partitions(self,row,routes,fd)
            digest=scope_digest(row,record_token(self.record),self._intent_stamp,routes)
            review=self.c_deployment_review or self.dplus_deployment_review
            def transfer():
                from .active_transfer import transfer_scope,pulse
                intent=(self.operator,self.connection.id,self._intent_stamp)
                # Final source and destination checks still belong to this lease.
                self._renewal.enter_context(transfer_scope(review,intent))
                fd.reader.mounted_import(digest,mask,renew=lambda:pulse(review))
            return transfer

    def read_file(self,cid,lease,volume,path,offset,length):
        with self.lock:
            self.assert_active(cid,lease)
            return self.reader.read(volume,path,offset,length)

    def close(self,cid,lease):
        with self.lock:
            if cid!=self.connection.id or self.lease!=lease:raise SourceDenied("Unknown reviewed import lease")
            reader=self.reader
            try:reader.close()
            finally:
                self._renewal.close()
                self._native_review=None
            self.reader=None;self.lease=None

    def confidence(self,c):
        # A reviewed attachment is not a trusted long-term medium fingerprint.
        return False

    def raw_info(self,*args):raise SourceDenied("Physical imaging not qualified")
    def open_readonly(self,*args):raise SourceDenied("Only exact reviewed import jobs may acquire this source")


class ReviewedImports:
    """Immutable connection routing. The selected adapter owns all lease state."""
    def __init__(self,adapters):
        from types import MappingProxyType
        self.operator=adapters[0].operator
        self.routes=MappingProxyType({a.connection.id:a for a in adapters})
        guest=all(a.c_deployment_review is not None and a.slot is None for a in adapters)
        if (len(self.routes)!=len(adapters) or any(type(a) is not ReviewedImportAdapter
                or a.operator!=self.operator or not guest and a.slot is None for a in adapters)):
            raise SourceDenied('Distinct reviewed routes for one installation required')

    def choose(self,cid):
        if cid not in self.routes:raise SourceDenied('No reviewed slot for this connection')
        return self.routes[cid]

    def bind_preview_scope(self,cid,*args):return self.choose(cid).bind_preview_scope(cid,*args)
    def reviewed_job_for(self,cid,*args):return self.choose(cid).reviewed_job_for(cid,*args)
