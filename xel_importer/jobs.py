"""One durable queue, one dispatcher. No physical source access is introduced."""
import contextlib
import os
import csv
import io
import json
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from concurrent.futures import ThreadPoolExecutor

from . import performance, storage, telemetry
from .importer import ImportDenied, decode

def schedule_time(local, zone):
    if local is None and zone is None:return None
    if not local or not zone:raise ImportDenied("Scheduled time and IANA timezone are both required")
    try:
        dt=datetime.fromisoformat(local)
        if dt.tzinfo is None:raise ValueError()
        actual=dt.astimezone(ZoneInfo(zone))
        if actual.replace(tzinfo=None)!=dt.replace(tzinfo=None) or actual.utcoffset()!=dt.utcoffset():raise ValueError()
        ts=dt.timestamp()
    except (ValueError,ZoneInfoNotFoundError,OverflowError):
        raise ImportDenied("Use an explicit local time, UTC offset and matching IANA timezone (including DST)")
    if ts<=time.time():raise ImportDenied("Scheduled start must be in the future")
    return ts

def quarantine_source(db,cid,reason):
    """Retain a source lock across service restarts after unconfirmed release."""
    with db.connect() as conn:
        conn.execute("""INSERT OR IGNORE INTO source_quarantine(device_id,reason,created)
            SELECT device_id,?,? FROM connection_details WHERE connection_id=?""",(reason,time.time(),cid))

def source_release_unconfirmed(conn,device):
    # Older D+ observations shared a single device key. Never bypass an
    # unresolved legacy lease when switching to per-port scheduling.
    if device and device.startswith('c-reader-'):
        import hashlib
        legacy='c-reader-'+hashlib.sha256(b'dynamic-host-rule').hexdigest()[:32]
        if device!=legacy and _unconfirmed(conn,legacy):return True
    return _unconfirmed(conn,device)

def _unconfirmed(conn,device):
    return conn.execute("""SELECT 1 FROM source_quarantine WHERE device_id=?
        UNION ALL SELECT 1 FROM source_events e JOIN connection_details cd ON cd.connection_id=e.connection_id
        WHERE cd.device_id=? AND e.kind='reviewed-preflight-start' AND NOT EXISTS (
            SELECT 1 FROM source_events closed WHERE closed.connection_id=e.connection_id
            AND closed.user_id=e.user_id AND closed.detail=e.detail AND closed.id>e.id
            AND closed.kind='reviewed-preflight-released') LIMIT 1""",(device,device)).fetchone() is not None

def require_source_clear(conn,device):
    if source_release_unconfirmed(conn,device):
        raise ImportDenied("Source release unconfirmed; independent review required")

def checkpoint(db,j):
    with db.connect() as conn:
        row=conn.execute("SELECT request FROM job_controls WHERE job_id=?",(j,)).fetchone()
    if row and row[0]:raise ImportDenied("Operator "+row[0]+" requested; stopped at a checkpoint")

def finish_state(conn,j,state,detail):
    row=conn.execute("SELECT request FROM job_controls WHERE job_id=?",(j,)).fetchone()
    from .db import mounted_pending
    if mounted_pending(conn,j):
        conn.execute("""INSERT OR IGNORE INTO source_quarantine(device_id,reason,created)
            SELECT cd.device_id,'Unconfirmed mounted exit',? FROM jobs j
            JOIN connection_details cd ON cd.connection_id=j.connection_id WHERE j.id=?""",(time.time(),j))
        state,detail="interrupted","Mounted release unconfirmed. Reservation retained for independent review."
    elif state=="interrupted" and row and row[0]=="cancel":
        state,detail="cancelled","Cancelled at a safe checkpoint; partial output retained"
    conn.execute("UPDATE job_controls SET finished=?,stage=?,speed=NULL,request=NULL,queue_reason=NULL WHERE job_id=?",(time.time(),state,j))
    return state,detail

def progress(conn,j,n,stage):
    row=conn.execute("SELECT progress_bytes,progress_at,started,speed,stage FROM job_controls WHERE job_id=?",(j,)).fetchone()
    if not row:return
    now=time.time();before=row["progress_at"] or row["started"] or now;dt=now-before
    if row["stage"]!=stage or n<row["progress_bytes"]:
        conn.execute("UPDATE job_controls SET progress_bytes=?,progress_at=?,speed=NULL,stage=? WHERE job_id=?",(n,now,stage,j));return
    # Keep a sample baseline until at least 250 ms has elapsed. Updating the
    # baseline at every fast chunk would starve the rate calculation forever.
    if row["progress_at"] is not None and 0<=dt<.25 and n>=row["progress_bytes"]:
        conn.execute("UPDATE job_controls SET stage=? WHERE job_id=?",(stage,j))
        return
    speed=(n-row["progress_bytes"])/dt if dt>=.25 and n>=row["progress_bytes"] else None
    conn.execute("UPDATE job_controls SET progress_bytes=?,progress_at=?,speed=?,stage=? WHERE job_id=?",
                 (n,now,speed,stage,j))

def stage(db,j,value):
    with db.connect() as conn:conn.execute("UPDATE job_controls SET stage=?,speed=NULL,progress_at=NULL WHERE job_id=? AND stage<>?",(value,j,value))

class JobManager:
    def __init__(self,db,imports,archives):
        self.db=db;self.imports=imports;self.archives=archives
        self.lock=threading.RLock();self.preview_drained=threading.Condition(self.lock);self.wake=threading.Event();self.stopping=False
        self.usb_active=set()
        self.active={}
        self.preview_images={}  # image -> whether this reservation runs a deep scan
        self.preview_source=None
        self.scanning=0
        self.pool=ThreadPoolExecutor(max_workers=(2**31-1 if os.environ.get("XEL_MANAGED_USB")=="1" else performance.MAX_SLOTS),thread_name_prefix="xel-job")
        self.thread=threading.Thread(target=self._loop,name="xel-dispatch",daemon=True)
        self.thread.start()

    def submit(self,j,*,not_before=None,local_time=None,timezone=None,retry_of=None):
        with self.lock,self.db.connect() as conn:
            if self.stopping:raise RuntimeError("Service is stopping")
            conn.execute("BEGIN IMMEDIATE")
            self._register(conn,j,not_before=not_before,local_time=local_time,timezone=timezone,retry_of=retry_of)
        self.wake.set()
        return j

    def _register(self,conn,j,*,not_before=None,local_time=None,timezone=None,retry_of=None):
        # Caller holds the queue lock and a write transaction. New reviewed
        # submissions also create the job, reservation and receipt in it.
        if self.stopping or not conn.in_transaction:raise ImportDenied("Queue unavailable")
        row=conn.execute("SELECT state FROM jobs WHERE id=?",(j,)).fetchone()
        if not row or row[0]!="queued":raise ImportDenied("Only queued jobs may be submitted")
        prefs_data=performance.settings(self.db)
        rank=conn.execute("SELECT COALESCE(MAX(queue_order),0)+1 FROM job_controls").fetchone()[0]
        if prefs_data["priority"]!="background":
            edge=conn.execute("""SELECT MIN(queue_order) FROM job_controls JOIN jobs ON jobs.id=job_id
                WHERE state='queued' AND ( ?='high' OR json_extract(settings,'$.priority')='background')""",
                (prefs_data["priority"],)).fetchone()[0]
            if edge is not None:
                rank=edge
                conn.execute("UPDATE job_controls SET queue_order=queue_order+1 WHERE queue_order>=?",(rank,))
        prefs=json.dumps(prefs_data)
        conn.execute("""INSERT INTO job_controls(job_id,queue_order,not_before,local_time,timezone,settings,retry_of)
                        VALUES(?,?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET queue_order=excluded.queue_order,
                        not_before=excluded.not_before,local_time=excluded.local_time,timezone=excluded.timezone,
                        settings=excluded.settings,started=NULL,finished=NULL,request=NULL,speed=NULL,
                        progress_at=NULL,queue_reason=NULL,stage='queued'""",(j,rank,not_before,local_time,timezone,prefs,retry_of))

    def _loop(self):
        while not self.stopping:
            try:self.dispatch()
            except Exception:
                # A DB/transient dispatch error must not kill the queue; surface through diagnostics.
                import logging
                logging.exception("Queue dispatch failed")
            self.wake.wait(.1);self.wake.clear()

    def dispatch(self):
        with self.lock:
            if self.stopping:return
            prefs=performance.settings(self.db)
            kernel=performance.limits()
            pressure=performance.memory_pressure(kernel)
            with self.db.connect() as conn:
                # Immutable physical device identity, not partition/connection ID.
                rows=[dict(r) for r in conn.execute("""SELECT jobs.*,job_controls.*,cd.device_id,
                    archive_tasks.mode,archive_tasks.image_id AS saved_id FROM jobs JOIN job_controls ON job_controls.job_id=jobs.id
                    LEFT JOIN connection_details cd ON cd.connection_id=jobs.connection_id
                    LEFT JOIN archive_tasks ON archive_tasks.job_id=jobs.id
                    WHERE jobs.state='queued' ORDER BY queue_order""")]
                for row in rows:
                    j=row["id"]
                    if j in self.active:continue
                    device=row["device_id"];deep=row["mode"]=="deep" or row["operation"]=="direct";saved=row["saved_id"]
                    reason=None
                    if row["not_before"] is not None and row["not_before"]>time.time():reason="Scheduled start"
                    elif device and (device==self.preview_source or any(a[0]==device for a in self.active.values())):reason="Waiting for physical source"
                    elif device and source_release_unconfirmed(conn,device):reason="Source release unconfirmed; independent review required"
                    elif deep and int(self.scanning)+sum(a[1] for a in self.active.values())>=prefs["deep_slots"]:reason="Waiting for deep-scan slot"
                    elif saved and (saved in self.preview_images or any(a[2]==saved for a in self.active.values())):reason="Waiting for saved image"
                    elif len(self.active)+len(self.usb_active)+self.preview_count>=prefs["slots"]:reason="Waiting for job slot"
                    elif pressure:reason="Waiting: aggregate memory pressure"
                    if reason:
                        conn.execute("UPDATE job_controls SET queue_reason=? WHERE job_id=?",(reason,j));continue
                    # If the service was asleep across a scheduled start, require explicit review.
                    if row["not_before"] is not None and time.time()-row["not_before"]>60:
                        self._queued_stop(conn,j,"interrupted","Missed scheduled start; review and resume explicitly");continue
                    conn.execute("UPDATE job_controls SET started=?,queue_reason=NULL,stage='validating',settings=? WHERE job_id=?",
                                 (time.time(),json.dumps(prefs),j))
                    conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,?)",(j,"dispatch","Job slot and source assigned",time.time()))
                    self.active[j]=(device,deep,saved)
                    # Commit visibility before worker reads/updates its row.
                    conn.commit()
                    self.pool.submit(self._run,j,row["operation"])

    @property
    def preview_image(self):
        # Compatibility for the reviewed-session state checks that need any owner.
        return next(iter(self.preview_images),None)

    @property
    def preview_count(self):
        return len(self.preview_images)+int(self.preview_source is not None)

    @property
    def preview_active(self):
        return self.preview_count>0

    def require_idle_source(self,device):
        # Caller holds the queue lock. Pure admission of an already
        # reviewed immutable inventory does not acquire a worker.
        kernel=performance.limits()
        if (not device or self.stopping or self.preview_active or
                any(a[0]==device for a in self.active.values()) or
                performance.memory_pressure(kernel)):
            raise ImportDenied("Wait for a free source preview slot and source release")

    @contextlib.contextmanager
    def source_preview(self,device):
        # A reviewed native source inventory owns the same physical key and
        # shared admission slot as an asynchronous import/image job.
        with self.lock:
            self.require_idle_source(device)
            if len(self.active)+len(self.usb_active)>=performance.settings(self.db)["slots"]:
                raise ImportDenied("Wait for a free source preview slot and source release")
            with self.db.connect() as conn:require_source_clear(conn,device)
            self.preview_source=device
        try:yield
        finally:
            with self.preview_drained:
                self.preview_source=None;self.preview_drained.notify_all()
            self.wake.set()

    def _preview_wait(self,image,scanning):
        """Under the queue lock, return the actual constraint on this request."""
        if self.stopping:
            raise ImportDenied("Service is stopping")
        if image in self.preview_images or any(a[2]==image for a in self.active.values()):
            return "Waiting for another operation on this image to finish."
        if self.preview_source is not None:
            return "Waiting for the physical source review to finish."
        prefs=performance.settings(self.db)
        if len(self.active)+len(self.usb_active)+self.preview_count>=prefs["slots"]:
            return "Waiting for a transfer slot to open."
        if scanning and self.scanning+sum(a[1] for a in self.active.values())>=prefs["deep_slots"]:
            return "Waiting for a deep scan to finish."
        if performance.memory_pressure(performance.limits()):
            return "Waiting for more available memory."
        return None

    @contextlib.contextmanager
    def large_preview(self,image,scanning=False,*,on_wait=None):
        """Reserve independent images concurrently. Never park an HTTP worker.

        Background coordinators may supply a callback for queue status and
        cancellation. Run it outside our lock so a workspace can stop a job.
        """
        while True:
            with self.lock:
                reason=self._preview_wait(image,scanning)
                if reason is None:
                    self.preview_images[image]=scanning
                    self.scanning+=int(scanning)
                    break
            if on_wait is None:
                raise ImportDenied(reason)
            if on_wait(reason) is False:
                raise ImportDenied("Preview cancelled while waiting.")
            with self.preview_drained:
                self.preview_drained.wait(.25)
        try:
            yield
        finally:
            with self.preview_drained:
                self.scanning-=int(self.preview_images.pop(image))
                self.preview_drained.notify_all()
            self.wake.set()

    def _run(self,j,operation):
        try:
            with telemetry.worker_scope(j):
                if operation=="import":self.imports.run(j)
                elif operation=="direct":
                    from .direct_recovery import run
                    run(self.imports,j)
                elif operation=="image":self.archives.run_image(j)
                elif operation in ("register","verify"):self.archives.run_catalog(j)
                else:self.archives.run_recovery(j)
        except Exception as exc:
            with self.db.connect() as conn:
                row=conn.execute("SELECT state FROM jobs WHERE id=?",(j,)).fetchone()
                if row and row[0] in ("queued","running"):
                    self._queued_stop(conn,j,"interrupted","Worker exited unexpectedly ("+type(exc).__name__+"); review retained output")
        finally:
            with self.lock:self.active.pop(j,None)
            self.wake.set()

    @staticmethod
    def _queued_stop(conn,j,state,detail):
        state,detail=finish_state(conn,j,state,detail)
        conn.execute("UPDATE jobs SET state=?,detail=? WHERE id=?",(state,detail,j))
        conn.execute("UPDATE images SET status=?,chain_state=CASE WHEN chain IS NULL THEN NULL ELSE ? END WHERE job_id=?",(state,"review required",j))
        conn.execute("UPDATE images SET chain_state=? WHERE chain_job=?",("recovery "+state,j))
        conn.execute("UPDATE images SET status='index interrupted' WHERE status='indexing' AND id IN (SELECT image_id FROM archive_tasks WHERE job_id=? AND mode='register')",(j,))
        from .db import release_reservations
        release_reservations(conn,j)
        conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,?)",(j,state,detail,time.time()))

    def action(self,uid,j,action):
        with self.lock,self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row=conn.execute("SELECT jobs.*,job_controls.request FROM jobs JOIN job_controls ON job_controls.job_id=jobs.id WHERE id=? AND user_id=?",(j,uid)).fetchone()
            if not row:raise ImportDenied("Unknown or unauthorized job")
            if not conn.execute("SELECT 1 FROM root_grants WHERE root_id=? AND user_id=?",(row["root_id"],uid)).fetchone():raise ImportDenied("Destination is not authorized")
            state=row["state"]
            if action=='stop-auto' and state=='interrupted' and row['operation'] in ('import','direct'):
                from .auto_resume import waiting
                if not waiting(conn,j):raise ImportDenied('Refresh History to check the current attempt')
                conn.execute("""INSERT INTO events(job_id,kind,detail,created)
                    VALUES(?,'resume-disabled','Operator stopped automatic continuation',?)""",(j,time.time()))
                return {'state':state}
            if action in ("pause","cancel"):
                target="cancelled" if action=="cancel" else "interrupted"
                if state==target:return {"state":state}
                if state not in ("queued","running"):raise ImportDenied("Job is not active")
                if state=="queued" and j not in self.active:
                    self._queued_stop(conn,j,target,"Operator "+action+"; retained output")
                else:
                    if row["request"]=="cancel" and action=="pause":raise ImportDenied("Cancellation already requested")
                    conn.execute("UPDATE job_controls SET request=? WHERE job_id=?",(action,j))
                    conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,?)",(j,"control",action+" requested",time.time()))
                self.wake.set();return {"state":target if state=="queued" and j not in self.active else state,"requested":action}
            if action not in ("first","last") or state!="queued" or j in self.active:
                raise ImportDenied("Only waiting jobs may be reordered")
            # Move within the queue, including priority bands, by making the explicit order authoritative.
            edge=conn.execute("SELECT "+("MIN" if action=="first" else "MAX")+"(queue_order) FROM job_controls").fetchone()[0]
            conn.execute("UPDATE job_controls SET queue_order=? WHERE job_id=?",(edge+(-1 if action=="first" else 1),j))
        self.wake.set();return {"state":"queued"}

    def shutdown(self):
        with self.lock:self.stopping=True
        self.wake.set();self.thread.join()
        # Keep queued work for recovery; ask active workers to checkpoint.
        with self.db.connect() as conn:
            conn.execute("UPDATE job_controls SET request=COALESCE(request,'pause') WHERE job_id IN (SELECT id FROM jobs WHERE state='running')")
            for j in tuple(self.active):conn.execute("UPDATE job_controls SET request=COALESCE(request,'pause') WHERE job_id=?",(j,))
        self.pool.shutdown(wait=True)
        with self.preview_drained:
            self.preview_drained.wait_for(lambda:not self.preview_active)

def csv_report(report,*,section="all"):
    """Fixed schema; every potentially formula-like text cell is escaped."""
    def safe(x):
        if not isinstance(x,str):return x
        if x.lstrip().startswith(("=","+","-","@")) or x.startswith(("\t","\r","\n")):return "'"+x
        return x
    out=io.StringIO(newline="");w=csv.writer(out)
    if section in ("all","header"):
        w.writerow(["kind","path_or_offset","bytes","sha256","status","detail"])
        w.writerow(["summary",safe(report["id"]),"","",safe(report["state"]),safe(report["detail"])])
        if section=="header":return out.getvalue()
    for e in report.get("entries",[]):
        w.writerow(["entry",safe("/".join(e["path"])),e["bytes"],safe(e.get("sha256") or e.get("expected_hash") or ""),safe(e.get("status",e.get("kind"))),safe(e.get("detail",e.get("note","")))])
        if e.get("publication"):
            proof=e["publication"]
            w.writerow(["publication",safe("/".join(e["path"])),e["bytes"],safe(proof["sha256"]),
                        "published","Historical receipt for revision "+str(proof["revision"])+". Recheck before reuse."])
    for e in report.get("issues",[]):
        w.writerow(["issue",safe("/".join(e["path"])),"","",safe(e["severity"]),safe(e["detail"])])
    for d in report.get("duplicates",[]):
        w.writerow(["duplicate",safe("/".join(d["path"])),d["bytes"],safe(d["sha256"]),"retained",safe(d["job_id"]+" / "+"/".join(d["other_path"]))])
    for r in report.get("ranges",[]):
        w.writerow(["range",r["offset"],r["bytes"],safe(r.get("hash") or ""),safe(r["status"]),r["attempts"]])
    for e in report.get("events",[]):w.writerow(["event",e["created"],"","",safe(e["kind"]),safe(e["detail"])])
    if section=="rows":return out.getvalue()
    w.writerow(["provenance","","","","",safe(json.dumps({k:v for k,v in report.items() if k not in ("entries","issues","ranges","events","duplicates")},ensure_ascii=False))])
    return out.getvalue()
