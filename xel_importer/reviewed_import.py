"""Private, explicitly reviewed *disposable* native import adapter.

No HTTP constructor, path-based raw access, remembered media or live recovery.
A trusted lab supervisor supplies both one-use job IDs, a pinned independently
observed record and the authority socket identity. The same production queue
and verified writer run the job, but a real target is not qualified.
"""
from dataclasses import asdict
import json
import math
import os
import threading
import time

from . import storage
from .c_authority import record_token, TOKEN
from .c_client import QualificationReader
from .devices import Connection, SourceDenied
from .native_reader import ImageReader
from .native_process import NativeReleaseUnconfirmed
from .importer import decode, identity

class ReviewedImportAdapter:
    def __init__(self,db,record,connection,operator,root,parts,name,preflight_job,import_job,*,socket_path,authority_uid,source_current,require_expiring_intent=False):
        if (not record.eligible or not record.read_only or preflight_job==import_job
                or not TOKEN.fullmatch(preflight_job) or not TOKEN.fullmatch(import_job)):
            raise SourceDenied("Disposable reviewed source and distinct job IDs required")
        self.db=db;self.record=record;self.operator=operator;self.root=root
        self.parts=tuple(parts);self.name=storage.component(name)
        self.preflight_job=preflight_job;self.import_job=import_job
        self.socket_path=socket_path;self.authority_uid=authority_uid
        self.source_current=source_current
        # Private lab composition only, not a CLI, environment or HTTP option.
        # Existing independently reviewed harnesses retain their exact prior path.
        if type(require_expiring_intent) is not bool:raise SourceDenied("Invalid operator intent policy")
        self.require_expiring_intent=require_expiring_intent;self._intent_stamp=None
        self.connection=Connection(connection,"reviewed-"+connection,"Disposable authority source",record.port,
                                   record.size,True,True,False,"reviewed-"+str(record.dev),record.model,None,
                                   record_token(record),False)
        self.lock=threading.RLock();self.volumes=None;self.reader=None;self.lease=None;self.preflight_used=False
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
        row=conn.execute("""SELECT e.expires,a.id FROM c_grant_expiry e JOIN source_grants g
                         ON e.user_id=g.user_id AND e.connection_id=g.connection_id
                         JOIN source_events a ON a.id=(SELECT MAX(id) FROM source_events
                             WHERE user_id=g.user_id AND connection_id=g.connection_id
                             AND kind IN ('once','revoke','block','unblock'))
                         WHERE g.user_id=? AND g.connection_id=? AND a.kind='once'""",(self.operator,self.connection.id)).fetchone()
        stamp=row[0] if row else None
        now=time.time()
        return (stamp,row[1]) if isinstance(stamp,(int,float)) and math.isfinite(stamp) and now<stamp<=now+900 else None

    def bind_operator_intent(self,cid,uid,root,parts,name):
        """One-time private binding; cannot recreate an expired/revoked review."""
        with self.lock:
            if (not self.require_expiring_intent or self._intent_stamp is not None
                    or (cid,uid,root,tuple(parts),name)!=(self.connection.id,self.operator,self.root,self.parts,self.name)):
                raise SourceDenied("Exact unbound reviewed operator scope required")
            with self.db.connect() as conn:stamp=self._intent(conn)
            if stamp is None or not self._local(intent_stamp=stamp):
                raise SourceDenied("Current source intent and destination grant required")
            self._intent_stamp=stamp

    def _local(self,*,intent_stamp=None):
        try:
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
                allowed=(grant==self.grant and identity(fd)==self.parent and storage.mount_id(fd)==self.mount
                         and os.access(f"/proc/self/fd/{fd}",os.W_OK|os.X_OK))
            if not self.require_expiring_intent or not allowed:return allowed
            # The mount/namespace check can block; recheck source intent before
            # authorizing any native operation. No adapter lock in this callback.
            with self.db.connect() as conn:
                return (self._intent(conn)==expected
                        and conn.execute("SELECT 1 FROM connections WHERE id=? AND attached=1",(self.connection.id,)).fetchone() is not None
                        and conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(self.connection.device,)).fetchone() is None
                        and conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(self.operator,self.connection.id)).fetchone() is None
                        and self.source_current(self.record) is True)
        except (OSError,ValueError,storage.StorageDenied,SourceDenied):
            return False

    def _scope(self,cid,uid):
        if (cid,uid)!=(self.connection.id,self.operator) or not self._local():
            raise SourceDenied("Reviewed connection or local permission unavailable")

    def allow_destination(self,cid,grant):
        return cid==self.connection.id and grant==self.grant and self._local()

    def validate_request(self,cid,uid,root,parts,name):
        self._scope(cid,uid)
        if (root,tuple(parts),name)!=(self.root,self.parts,self.name):
            raise SourceDenied("Destination differs from independently reviewed job")

    def reviewed_job_for(self,cid,uid,root,parts,name):
        """Resolve the supervisor-assigned job only after actual reviewed preflight.

        No caller-provided job identity, no replay, no new receipt. The queue
        still enforces the exact job ID and atomic destination reservation.
        """
        with self.lock:
            if not self.require_expiring_intent:raise SourceDenied("Reviewed operator scope required")
            self.validate_request(cid,uid,root,parts,name)
            if not self.preflight_used or self.volumes is None or self.lease is not None:
                raise SourceDenied("Completed independent preflight required")
            with self.db.connect() as conn:
                if conn.execute("SELECT 1 FROM jobs WHERE id=?",(self.import_job,)).fetchone():
                    raise SourceDenied("Reviewed job already allocated; fresh review required")
            return self.import_job

    def _open(self,job,allowed):
        client=QualificationReader(self.record,job,self.operator,self.root,lambda r:r==self.record and allowed(),
                                   path=self.socket_path,expected_uid=self.authority_uid)
        try:return ImageReader.authority(client,allowed)
        except BaseException:
            client.close()
            raise

    def inspect(self,cid,uid):
        with self.lock:
            self._scope(cid,uid)
            if self.volumes is None:
                if self.preflight_used:raise SourceDenied("Fresh independent preflight review required")
                self.preflight_used=True
                try:
                    with self._open(self.preflight_job,self._local) as reader:
                        inventory=reader.inventory()
                except NativeReleaseUnconfirmed:
                    from .jobs import quarantine_source
                    quarantine_source(self.db,cid,"Preflight native process release unconfirmed")
                    raise
                self.volumes=inventory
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
            def allowed():return self._local() and destination() is True
            reader=self._open(self.import_job,allowed)
            try:
                if reader.inventory()!=self.volumes:raise SourceDenied("Native inventory changed since preflight")
                self.lease=self.import_job;self.reader=reader
                return self.lease
            except BaseException:
                try:reader.close()
                except SourceDenied:
                    from .jobs import quarantine_source
                    quarantine_source(self.db,self.connection.id,"Reviewed import initialization release unconfirmed")
                    raise
                raise

    def assert_active(self,cid,lease):
        with self.lock:
            self._scope(cid,self.operator)
            if self.reader is None or self.lease!=lease:raise SourceDenied("Reviewed import lease unavailable")
            self.reader.fd.check()

    def read_file(self,cid,lease,volume,path,offset,length):
        with self.lock:
            self.assert_active(cid,lease)
            return self.reader.read(volume,path,offset,length)

    def close(self,cid,lease):
        with self.lock:
            if cid!=self.connection.id or self.lease!=lease:raise SourceDenied("Unknown reviewed import lease")
            reader=self.reader
            reader.close()
            self.reader=None;self.lease=None

    def confidence(self,c):
        # A reviewed attachment is not a trusted long-term medium fingerprint.
        return False

    def raw_info(self,*args):raise SourceDenied("Physical imaging not qualified")
    def open_readonly(self,*args):raise SourceDenied("Only exact reviewed import jobs may acquire this source")
