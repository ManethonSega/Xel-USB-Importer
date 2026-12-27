"""Run 2: durable, verified file imports from an approved source adapter.

Physical sources cannot be opened in this release. The worker deliberately
publishes only from a new staging file using atomic no-replace semantics.
"""
import contextlib
import ctypes
import errno
import hashlib
import json
import os
import re
import stat
import time
import unicodedata
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import PurePosixPath

from . import storage
from .devices import SourceDenied

CHUNK = 1024 * 1024
FILE_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK

def review_receipt(plan_id,uid,connection,root,parts,name,selection,local_time=None,timezone=None):
    # Persist only a digest. A retry can recover a job identifier, never
    # recreate a reservation or independently authorize another transfer.
    scope=['reviewed-import-v1',plan_id,uid,connection,root,list(parts),name,selection]
    if local_time is not None or timezone is not None:scope.extend([local_time,timezone])
    return hashlib.sha256(json.dumps(scope,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()


class ImportDenied(Exception):
    pass

def encode(path):
    return json.dumps(list(path),ensure_ascii=False,separators=(",",":"))

def decode(path):
    return tuple(json.loads(path))

def identity(fd):
    st=os.fstat(fd)
    return st.st_dev,st.st_ino

def path_prefix(a,b):
    return len(a)<=len(b) and tuple(b[:len(a)])==tuple(a)

def portable_name(name,limit):
    storage.component(name)
    if any(0xd800<=ord(c)<=0xdfff for c in name):
        raise storage.StorageDenied("Undecodable source name requires reversible review")
    if len(os.fsencode(name))>limit:
        raise storage.StorageDenied("Component exceeds destination name limit")
    if any(ord(c)<32 or c in '<>:"|?*' for c in name) or name.endswith((" ",".")):
        raise storage.StorageDenied("Name cannot safely be represented on an unqualified SMB destination")
    stem=name.split(".",1)[0].upper()
    if stem in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}:
        raise storage.StorageDenied("Reserved destination name")
    return name

def path_key(name):
    return unicodedata.normalize("NFC",name).casefold()

@contextlib.contextmanager
def descend(fd,parts):
    """Walk relative to a pinned directory, without symlinks or nested mounts."""
    opened=os.dup(fd)
    mount=storage.mount_id(fd)
    try:
        for name in parts:
            child=os.open(storage.component(name),storage.DIR_FLAGS,dir_fd=opened)
            os.close(opened);opened=child
            if storage.mount_id(opened)!=mount:
                raise ImportDenied("Nested mount is outside the authorized destination")
        yield opened
    finally:
        os.close(opened)

def file_fd(parent,name):
    fd=os.open(storage.component(name),FILE_READ,dir_fd=parent)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode) or os.fstat(fd).st_nlink!=1 or storage.mount_id(fd)!=storage.mount_id(parent):
            raise ImportDenied("Destination entry is not a regular file on the same mount")
        return fd
    except BaseException:
        os.close(fd);raise

def rename_exclusive(srcdir,source,dstdir,dest):
    """Do not fall back to a replacing rename if the target lacks support."""
    fn=getattr(ctypes.CDLL(None,use_errno=True),"renameat2",None)
    if fn is None:
        raise ImportDenied("Atomic no-replace publication is unavailable")
    fn.argtypes=(ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
    fn.restype=ctypes.c_int
    if fn(srcdir,os.fsencode(storage.component(source)),dstdir,os.fsencode(storage.component(dest)),1)!=0:
        code=ctypes.get_errno()
        raise OSError(code,os.strerror(code),dest)

def publication_stamp(fd):
    """Snapshot observable file identity/content metadata, excluding read atime.

    A stamp is a tamper detector, not a substitute for exclusive writer ACLs.
    """
    st=os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
        raise ImportDenied("Published file is not an exclusively linked regular file")
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_mode,st.st_nlink)

def hash_fd(fd,check=lambda:None):
    h=hashlib.sha256();n=0
    while True:
        check()
        chunk=os.read(fd,CHUNK)
        if not chunk:break
        h.update(chunk);n+=len(chunk)
    return n,h.hexdigest()

def free_bytes(fd):
    st=os.fstatvfs(fd)
    return st.f_bavail*st.f_frsize

def estimate(entries,block_size):
    # Conservative allocation estimate for regular files and directory metadata.
    return sum(max(block_size,((e["bytes"]+block_size-1)//block_size)*block_size)
               for e in entries if e["status"]!="skipped")

class ImportEngine:
    def __init__(self,db,adapter):
        self.db=db
        self.adapter=adapter
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="xel-import")
        self.manager=None
        from .performance import CopyPacer
        self.pacer=CopyPacer(db)

    def shutdown(self):
        self.executor.shutdown(wait=True,cancel_futures=False)

    def _bound(self,connection):
        # Never change the shared engine's adapter while another job is active.
        import copy
        engine=copy.copy(self)
        engine.adapter=self.adapter.choose(connection)
        return engine

    def _source_preview(self,uid,connection):
        from .reviewed_import import ReviewedImportAdapter
        if not isinstance(self.adapter,ReviewedImportAdapter):
            return contextlib.nullcontext()
        if (connection,uid)!=(self.adapter.connection.id,self.adapter.operator):
            raise SourceDenied("Exact reviewed source required")
        if self.manager is None:raise ImportDenied("Managed preview required")
        return self.manager.source_preview(self.adapter.connection.device)

    def _plan(self,uid,connection,selection,name_limit,*,confirmed=None):
        from .reviewed_import import ReviewedImportAdapter
        if confirmed is not None and type(self.adapter) is ReviewedImportAdapter and self.adapter.slot is not None:
            if self.manager is None:raise ImportDenied("Managed preview required")
            with self.manager.lock:
                self.manager.require_idle_source(self.adapter.connection.device)
            data=self.adapter.confirmed_inventory(connection,uid,confirmed,selection)
            return self._plan_entries(uid,connection,selection,name_limit,inventory=data)
        with self._source_preview(uid,connection):
            return self._plan_entries(uid,connection,selection,name_limit)

    def _plan_entries(self,uid,connection,selection,name_limit,*,inventory=None):
        c,volumes,readable=self.adapter.inspect(connection,uid) if inventory is None else inventory
        from .inventory_pages import Pages,PlanRows
        by_volume={v.id:v for v in readable}
        info={v["id"]:v for v in volumes}
        selected=None if selection is None else [tuple(p) for p in selection]
        if selected is not None and not selected:
            raise ImportDenied("Select at least one folder, file or volume")
        if selected is not None:
            missing=set(selected)-{(v['id'],) for v in volumes}
            for v in readable:
                if isinstance(v.entries,Pages):
                    missing={p for p in missing if not p or p[0]!=v.id or v.entries.find(p[1:],None) is None}
                elif missing:missing.difference_update((v.id,*e.path) for e in v.entries)
            if missing:raise ImportDenied("Selection is unknown or changed; refresh the inventory")
        large=any(isinstance(v.entries,Pages) for v in readable)
        entries=PlanRows() if large else []
        issues=PlanRows() if large else []
        for vid,vinfo in info.items():
            relevant=[p for p in selected or [] if p and p[0]==vid]
            if selected is not None and not relevant:continue
            if vinfo["status"]!="readable":
                issues.append({"path":[vid],"severity":"error","detail":vinfo["reason"]+
                               ("; imaging candidate, unavailable until Run 3 and hardware qualification" if vinfo["image_candidate"] else "")})
                continue
            volume=by_volume[vid]
            if isinstance(volume.entries,Pages):
                try:portable_name(vid,name_limit)
                except storage.StorageDenied as exc:
                    issues.append({"path":[vid],"severity":"error","detail":str(exc)})
                    continue
                chosen={p[1:] for p in relevant}
                ancestors={p[:depth] for p in chosen for depth in range(1,len(p))}
                entries.append(dict(path=[vid],kind='dir',bytes=0,mtime_ns=None,atime_ns=None,status='pending',detail=''))
                # Parent-first BLOB order keeps only the current ancestry live.
                blocked=None
                warned=False
                for e,collision in volume.entries.planned(chosen):
                    path=e.path
                    if chosen and path not in ancestors and not any(path[:i] in chosen for i in range(len(path)+1)):
                        continue
                    reason=''
                    if blocked and path[:len(blocked)]==blocked:
                        reason='Ancestor cannot be reproduced safely'
                    else:
                        blocked=None
                        if collision:reason='Case or Unicode normalization collision; name preserved in report'
                        elif e.kind not in ('file','dir'):reason='Unsupported link or special entry; never followed'
                        else:
                            try:portable_name(path[-1],name_limit)
                            except (storage.StorageDenied,UnicodeError) as exc:reason=str(exc)
                        if reason and e.kind=='dir':blocked=path
                    target=[vid,*path]
                    entries.append(dict(path=target,kind=e.kind,bytes=e.size,mtime_ns=e.mtime_ns,
                                        atime_ns=e.atime_ns,status='skipped' if reason else 'pending',detail=reason))
                    if reason:issues.append(dict(path=target,severity='error',detail=reason))
                    if e.note and not warned:
                        issues.append(dict(path=[vid],severity='warning',detail=e.note))
                        warned=True
                continue
            rows={e.path:e for e in volume.entries}
            if len(rows)!=len(volume.entries):
                issues.append({"path":[vid],"severity":"error","detail":"Duplicate source paths; volume refused"})
                continue
            chosen={p[1:] for p in relevant}
            ancestors={p[:depth] for p in chosen for depth in range(1,len(p))}
            def included(path):
                return (selected is None or path in ancestors
                        or any(path[:depth] in chosen for depth in range(len(path)+1)))
            # Detect collisions among all source siblings, including those outside selection.
            groups={};collisions=set()
            for path in rows:
                if not path:continue
                previous=groups.setdefault((path[:-1],path_key(path[-1])),path)
                if previous!=path:collisions.update((previous,path))
            del groups
            bad={}
            ordered=sorted(rows,key=lambda x:(len(x),x))
            for path in ordered:
                e=rows[path]
                reason=None
                if not path or path[:-1] in bad:
                    reason="Ancestor cannot be reproduced safely"
                elif len(path)>1 and (path[:-1] not in rows or rows[path[:-1]].kind!="dir"):
                    reason="Source directory inventory is inconsistent"
                elif path in collisions:
                    reason="Case or Unicode normalization collision; name preserved in report"
                elif e.kind not in ("file","dir"):
                    reason="Unsupported link or special entry; never followed"
                else:
                    try:portable_name(path[-1],name_limit)
                    except (storage.StorageDenied,UnicodeError) as exc:reason=str(exc)
                if reason:bad[path]=reason
            try:portable_name(vid,name_limit)
            except storage.StorageDenied as exc:
                issues.append({"path":[vid],"severity":"error","detail":str(exc)})
                continue
            entries.append({"path":[vid],"kind":"dir","bytes":0,"mtime_ns":None,"atime_ns":None,"status":"pending","detail":""})
            for path in ordered:
                if not included(path):continue
                e=rows[path];reason=bad.get(path,"")
                entry={"path":[vid,*path],"kind":e.kind,"bytes":e.size,"mtime_ns":e.mtime_ns,
                       "atime_ns":e.atime_ns,"status":"skipped" if reason else "pending","detail":reason}
                entries.append(entry)
                if reason:issues.append({"path":entry["path"],"severity":"error","detail":reason})
                if e.note:issues.append({"path":entry["path"],"severity":"warning","detail":e.note})
        issues.append({"path":[],"severity":"warning","detail":"Ownership, ACLs, creation times, alternate streams and extended attributes are not reproduced by this reader. File access and modification times are attempted. Verification catches copy-path errors; it is not an independent ZFS scrub or a cache-bypassing disk check."})
        if large:
            entries.seal()
            issues.seal()
        return c,volumes,entries,issues

    def inventory_page(self,uid,connection,limit,cursor,window=None):
        from .reviewed_import import ReviewedImports,ReviewedImportAdapter
        engine=self._bound(connection) if isinstance(self.adapter,ReviewedImports) else self
        if not isinstance(engine.adapter,ReviewedImportAdapter):
            raise ImportDenied('Independent inventory review required')
        with engine._source_preview(uid,connection):
            return engine.adapter.inventory_page(connection,uid,limit,cursor,window)

    def inventory(self,uid,connection):
        from .reviewed_import import ReviewedImports
        if isinstance(self.adapter,ReviewedImports):
            return self._bound(connection).inventory(uid,connection)
        with self._source_preview(uid,connection):
            return self._inventory(uid,connection)

    def _inventory(self,uid,connection):
        from .reviewed_import import ReviewedImportAdapter
        reviewed=isinstance(self.adapter,ReviewedImportAdapter)
        if reviewed:self.adapter.check_deployment_review()
        c,volumes,readable=self.adapter.inspect(connection,uid)
        result=[]
        for v in readable:
            result.extend({"path":[v.id,*e.path],"kind":e.kind,"bytes":e.size,"mtime_ns":e.mtime_ns} for e in v.entries)
        if reviewed:self.adapter.finish_inventory(connection,uid)
        return {"connection":c.id,"volumes":volumes,"entries":result,
                "selection_default":"all readable volumes and entries"}

    def _capacity(self,conn,fd,exclude=None):
        floor=conn.execute("SELECT min_free_bytes FROM import_settings WHERE id=1").fetchone()[0]
        other=conn.execute("""SELECT COALESCE(SUM(bytes),0) FROM reservations
                             WHERE (? IS NULL OR job_id<>?)""",(exclude,exclude)).fetchone()[0]
        free=free_bytes(fd)
        return {"free_bytes":free,"reserved_bytes":other,"minimum_free_bytes":floor,
                "usable_bytes":max(0,free-floor-other),"quota":"Not independently known; filesystem available space and write errors enforced"}

    def _path_conflict(self,conn,root,parts,name,parent_id,exclude=None):
        single=None if type(exclude) is frozenset else exclude
        proposed=PurePosixPath(root["path"],*parts,name).parts
        for row in conn.execute("""SELECT jobs.relative_path,roots.path FROM jobs
                                    JOIN roots ON roots.id=jobs.root_id WHERE jobs.operation='direct'"""):
            existing=PurePosixPath(row['path'],*decode(row['relative_path'])).parts
            if path_prefix(existing,proposed) or path_prefix(proposed,existing):
                raise ImportDenied("Destination overlaps a connected-drive recovery")
        for row in conn.execute("""SELECT archive_tasks.*,roots.path AS root_path FROM archive_tasks
                                 JOIN jobs ON job_id=jobs.id JOIN roots ON root_id=roots.id
                                 WHERE (? IS NULL OR job_id<>?)""",(single,single)):
            existing=PurePosixPath(row["root_path"],*json.loads(row["parent_parts"]),row["name"]).parts
            if path_prefix(existing,proposed) or path_prefix(proposed,existing):
                raise ImportDenied("Destination overlaps an image or recovery output")
            if (row["parent_device"],row["parent_inode"])==parent_id and path_key(row["name"])==path_key(name):
                raise ImportDenied("Destination conflicts with an image or recovery output")
        for row in conn.execute("""SELECT imports.*,roots.path AS root_path FROM imports
                                 JOIN jobs ON job_id=jobs.id JOIN roots ON root_id=roots.id
                                 WHERE (? IS NULL OR job_id<>?)""",(single,single)):
            existing=PurePosixPath(row["root_path"],*json.loads(row["destination_parts"]),row["destination_name"]).parts
            stage=PurePosixPath(row["root_path"],*json.loads(row["destination_parts"]),row["stage_name"]).parts
            if type(exclude) is frozenset and row["job_id"] in exclude and proposed==existing:
                if path_prefix(stage,proposed) or path_prefix(proposed,stage):
                    raise ImportDenied("Continuation overlaps a retained staging folder")
                continue
            if any(path_prefix(a,b) or path_prefix(b,a) for a,b in [(existing,proposed),(stage,proposed)]):
                raise ImportDenied("Destination overlaps an existing import or retained staging folder")
            if (row["parent_device"],row["parent_inode"])==parent_id and path_key(row["destination_name"])==path_key(name):
                raise ImportDenied("Destination conflicts with an existing import")

    @staticmethod
    def _existing(fd,name):
        try:return os.stat(storage.component(name),dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:return None

    def _destination_allowed(self,connection,grant):
        if grant["kind"]=="demo":return
        policy=getattr(self.adapter,"allow_destination",None)
        if not policy or not policy(connection,grant):
            raise ImportDenied("Only the explicitly selected native development sample may test an approved SMB root")

    def preview(self,uid,connection,root,parts,name,selection):
        from .reviewed_import import ReviewedImports
        if isinstance(self.adapter,ReviewedImports):
            return self._bound(connection).preview(uid,connection,root,parts,name,selection)
        validate=getattr(self.adapter,"validate_request",None)
        if validate:validate(connection,uid,root,parts,name)
        with storage.directory(self.db,uid,root,parts) as (grant,fd):
            self._destination_allowed(connection,grant)
            storage.probe_write(fd)
            limit=os.fpathconf(fd,"PC_NAME_MAX")
            portable_name(name,limit)
            c,volumes,entries,issues=self._plan(uid,connection,selection,limit)
            required=estimate(entries,os.fstatvfs(fd).f_frsize)
            with self.db.connect() as conn:
                capacity=self._capacity(conn,fd)
                conflict=None
                previous=conn.execute("""SELECT jobs.id,jobs.state FROM imports JOIN jobs ON jobs.id=job_id
                    JOIN root_grants ON root_grants.root_id=jobs.root_id AND root_grants.user_id=jobs.user_id
                    WHERE jobs.user_id=? AND imports.medium_id=? AND imports.fingerprint=? ORDER BY jobs.created DESC LIMIT 50""",(uid,c.medium,c.fingerprint)).fetchall()
                prior=None
                try:
                    if getattr(self.adapter,"require_expiring_intent",False):
                        from .mounted_continuation import candidate
                        prior=candidate(conn,uid,grant,parts,name,selection,identity(fd),entries)
                    self._path_conflict(conn,grant,parts,name,identity(fd),prior['lineage'] if prior else None)
                    if prior:
                        required=max(0,required-prior['credit'])
                        with descend(fd,(name,)) as output:self._check_identity(prior,'output',output)
                    elif self._existing(fd,name):raise ImportDenied("Destination already exists; choose a new folder")
                except ImportDenied as exc:conflict=str(exc)
            can_start=required<=capacity["usable_bytes"] and not conflict and bool(entries)
            if hasattr(issues,"first_page"):
                issues=issues.first_page()
            plan=None
            if getattr(self.adapter,"require_expiring_intent",False):
                if can_start:plan=self.adapter.record_preview(selection)
                else:self.adapter.check_deployment_review()
            return {**({"continuation":prior["id"]} if prior else {}),**({"plan_id":plan} if plan else {}),"connection":c.id,"root":grant["label"],"destination":str(PurePosixPath(grant["path"],*parts,name)),
                    "selection":selection,"volumes":volumes,"files":sum(e["kind"]=="file" and e["status"]!="skipped" for e in entries),
                    "directories":sum(e["kind"]=="dir" and e["status"]!="skipped" for e in entries),
                    "bytes":sum(e["bytes"] for e in entries if e["status"]!="skipped"),
                    "estimated_allocation_bytes":required,"capacity":capacity,"conflict":conflict,
                    "issues":issues,"previous_imports":[dict(r) for r in previous],"can_start":can_start}

    def prepare(self,uid,connection,root,parts,name,selection,*,reviewed_job=None,reviewed_plan=None,start_options=None):
        from .reviewed_import import ReviewedImports
        if isinstance(self.adapter,ReviewedImports):
            return self._bound(connection).prepare(uid,connection,root,parts,name,selection,
                reviewed_job=reviewed_job,reviewed_plan=reviewed_plan,start_options=start_options)
        if reviewed_plan is not None:
            if self.manager is None or reviewed_job is None or not getattr(self.adapter,'require_expiring_intent',False):
                raise ImportDenied("No active reviewed plan")
            self.adapter.require_plan(reviewed_plan)
        validate=getattr(self.adapter,"validate_request",None)
        if validate:
            validate(connection,uid,root,parts,name)
            if reviewed_job!=self.adapter.import_job:raise ImportDenied("Exact reviewed job required")
        elif reviewed_job is not None:raise ImportDenied("Reviewed job is for private qualification only")
        job=reviewed_job or uuid.uuid4().hex
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",job):raise ImportDenied("Invalid reviewed job identity")
        stage=".xel-work-"+job
        with storage.directory(self.db,uid,root,parts) as (grant,fd):
            self._destination_allowed(connection,grant)
            storage.probe_write(fd)
            limit=os.fpathconf(fd,"PC_NAME_MAX");portable_name(name,limit);portable_name(stage,limit)
            queued_slot=reviewed_plan is not None and getattr(self.adapter,'slot',None) is not None
            if queued_slot:
                c,volumes,entries,issues=self._plan(uid,connection,selection,limit,confirmed=reviewed_plan)
            else:
                c,volumes,entries,issues=self._plan(uid,connection,selection,limit)
            if not entries:raise ImportDenied("No readable selected volume; review preflight instead")
            bytes_total=sum(e["bytes"] for e in entries if e["status"]!="skipped")
            required=estimate(entries,os.fstatvfs(fd).f_frsize)
            parent_id=identity(fd)
            reviewed=getattr(self.adapter,"require_expiring_intent",False)
            scope=self.adapter.lock if reviewed else contextlib.nullcontext()
            queue_lock=self.manager.lock if reviewed_plan is not None else contextlib.nullcontext()
            from .inventory_pages import PlanRows,stage_queue
            staged=isinstance(entries,PlanRows)
            resume=reviewed_plan is not None and (getattr(self.adapter,'c_deployment_review',None)
                                                 or getattr(self.adapter,'dplus_deployment_review',None))
            with queue_lock,scope,self.db.connect() as conn:
                if staged:stage_queue(conn,entries,issues)
                if resume:
                    from .auto_resume import mark_scope,inventory_digest
                    inventory_hash=inventory_digest(self.adapter,selection)
                conn.execute("BEGIN IMMEDIATE")
                prior=None
                if reviewed_plan is not None:
                    from .mounted_continuation import candidate, inherit
                    prior=candidate(conn,uid,grant,parts,name,selection,parent_id,entries,staged=staged)
                self._path_conflict(conn,grant,parts,name,parent_id,prior['lineage'] if prior else None)
                if prior:
                    required=max(0,required-prior['credit'])
                    with descend(fd,(name,)) as output:self._check_identity(prior,'output',output)
                if (not prior and self._existing(fd,name)) or self._existing(fd,stage):
                    raise ImportDenied("Destination or staging folder already exists")
                if required>self._capacity(conn,fd)["usable_bytes"]:
                    raise ImportDenied("Insufficient unreserved capacity or free-space floor")
                from .jobs import require_source_clear
                require_source_clear(conn,c.device)
                if not self.manager and conn.execute("""SELECT 1 FROM jobs JOIN connection_details cd ON jobs.connection_id=cd.connection_id
                                WHERE state IN ('queued','running') AND cd.device_id=?""",(c.device,)).fetchone():
                    raise ImportDenied("Another job already owns this device")
                if queued_slot:self.manager.require_idle_source(c.device)
                if reviewed:self.adapter.authorize_admission(conn,selection)
                if reviewed_plan is not None:self.adapter.require_plan(reviewed_plan)
                conn.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",(job,uid,connection,root,encode((*parts,name)),
                             "import","queued",time.time(),"Awaiting worker"))
                conn.execute("""INSERT INTO imports(job_id,medium_id,fingerprint,selection,destination_parts,destination_name,
                             stage_name,parent_device,parent_inode,root_identity,estimated_bytes,reserved_bytes)
                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                             (job,c.medium,c.fingerprint,json.dumps(selection),encode(parts),name,stage,*parent_id,
                              json.dumps(grant,sort_keys=True),bytes_total,required))
                conn.execute("INSERT INTO reservations VALUES(?,?,?)",(job,root,required))
                if staged:
                    conn.execute("""INSERT INTO import_entries(job_id,path,kind,bytes,mtime_ns,atime_ns,status,detail)
                                 SELECT ?,path,kind,bytes,mtime,atime,status,detail FROM admission.queue""",(job,))
                    conn.execute("""INSERT INTO import_issues(job_id,path,severity,detail)
                                 SELECT ?,path,severity,detail FROM admission.issues""",(job,))
                else:
                    for e in entries:
                        conn.execute("""INSERT INTO import_entries(job_id,path,kind,bytes,mtime_ns,atime_ns,status,detail)
                                     VALUES (?,?,?,?,?,?,?,?)""",(job,encode(e["path"]),e["kind"],e["bytes"],e["mtime_ns"],e["atime_ns"],e["status"],e["detail"]))
                    for issue in issues:self._issue(conn,job,issue["path"],issue["severity"],issue["detail"])
                if resume:mark_scope(conn,self,self.adapter,job,selection,prior,inventory_hash)
                if prior:
                    inherit(conn,job,prior)
                    self._event(conn,job,"continued-from",prior['id'])
                    self._event(conn,prior['id'],'continued-by',job)
                self._event(conn,job,"queued","Destination and source reservation accepted")
                if reviewed_job is not None:self._event(conn,job,"reviewed-import","One-use reviewed import admission")
                if reviewed_plan is not None:
                    opts=start_options or {}
                    stamp=(opts.get("local_time"),opts.get("timezone"))
                    if stamp!=self.adapter.preview_start:
                        raise ImportDenied("Scheduled start differs from the preview")
                    self.adapter.check_start_time(opts.get("not_before"))
                    self._event(conn,job,"reviewed-plan",review_receipt(reviewed_plan,uid,connection,root,parts,name,selection,*stamp))
                    self.manager._register(conn,job,**opts)
                    self.adapter.require_plan(reviewed_plan)
            if reviewed_plan is not None:self.manager.wake.set()
        return job

    @staticmethod
    def _event(conn,job,kind,detail):
        conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,?)",(job,kind,detail,time.time()))

    @staticmethod
    def _issue(conn,job,path,severity,detail):
        conn.execute("INSERT INTO import_issues(job_id,path,severity,detail) VALUES(?,?,?,?)",(job,encode(path),severity,detail))

    def _record(self,job):
        with self.db.connect() as conn:
            row=conn.execute("SELECT jobs.*,imports.* FROM jobs JOIN imports ON jobs.id=imports.job_id WHERE jobs.id=?",(job,)).fetchone()
            if row is None:raise ImportDenied("Unknown import job")
            return dict(row)

    def _owned(self,uid,job):
        row=self._record(job)
        if row["user_id"]!=uid:raise ImportDenied("Import job is not authorized")
        return row

    def _rows(self,job):
        with self.db.connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM import_entries WHERE job_id=?",(job,))]

    def _init_folders(self,row,lease):
        job=row["id"]
        with storage.directory(self.db,row["user_id"],row["root_id"],decode(row["destination_parts"])) as (grant,fd):
            self._parent_check(row,grant,fd)
            for name,prefix in [(row["destination_name"],"output"),(row["stage_name"],"stage")]:
                self.adapter.assert_active(row["connection_id"],lease)
                if row[prefix+"_inode"] is None:
                    # If the process died between mkdir and recording identity, never adopt an unknown folder.
                    os.mkdir(name,0o700,dir_fd=fd)
                    with descend(fd,(name,)) as child:
                        dev,ino=identity(child);os.fsync(fd)
                    with self.db.connect() as conn:
                        conn.execute(f"UPDATE imports SET {prefix}_device=?,{prefix}_inode=? WHERE job_id=?",(dev,ino,job))
                else:
                    with descend(fd,(name,)) as child:
                        self._check_identity(row,prefix,child)
        return self._record(job)

    @staticmethod
    def _parent_check(row,grant,fd):
        if json.dumps(grant,sort_keys=True)!=row["root_identity"] or identity(fd)!=(row["parent_device"],row["parent_inode"]):
            raise ImportDenied("Authorized destination or parent identity changed")

    @staticmethod
    def _check_identity(row,prefix,fd):
        if identity(fd)!=(row[prefix+"_device"],row[prefix+"_inode"]):
            raise ImportDenied("Retained "+prefix+" folder identity changed")

    @contextlib.contextmanager
    def _dirs(self,row):
        with storage.directory(self.db,row["user_id"],row["root_id"],decode(row["destination_parts"])) as (grant,parent):
            self._parent_check(row,grant,parent)
            with descend(parent,(row["destination_name"],)) as output, descend(parent,(row["stage_name"],)) as stage:
                self._check_identity(row,"output",output);self._check_identity(row,"stage",stage)
                yield output,stage

    @contextlib.contextmanager
    def _tracked_dir(self,row,output,path):
        with contextlib.ExitStack() as stack:
            fd=output
            if path:
                db_stat=self.db.path.lstat()
                if not stat.S_ISREG(db_stat.st_mode):raise ImportDenied("Destination state database unavailable")
                # One connection for this traversal, not one per ancestor.
                # Each lookup sees a fresh read snapshot; no cached identity
                # or long-lived read transaction across filesystem operations.
                with self.db.connect() as conn:
                    for n,name in enumerate(path,1):
                        child=os.open(name,storage.DIR_FLAGS,dir_fd=fd)
                        stack.callback(os.close,child)
                        with conn:
                            conn.execute("BEGIN")
                            entry=conn.execute("SELECT kind,device,inode FROM import_entries WHERE job_id=? AND path=?",(row["id"],encode(path[:n]))).fetchone()
                        if not os.path.samestat(db_stat,self.db.path.lstat()):
                            raise ImportDenied("Destination state database changed")
                        if not entry or entry["kind"]!="dir" or identity(child)!=(entry["device"],entry["inode"]) or storage.mount_id(child)!=storage.mount_id(output):
                            raise ImportDenied("Tracked directory changed: "+encode(path[:n]))
                        fd=child
            yield fd

    def _check(self,row,lease,needed=0):
        from .jobs import checkpoint
        checkpoint(self.db,row["id"])
        self.adapter.assert_active(row["connection_id"],lease)
        with self._dirs(row) as (_,stage):
            with self.db.connect() as conn:
                if self._capacity(conn,stage,row["id"])["usable_bytes"]<needed:
                    raise ImportDenied("Free-space floor or outstanding reservation reached")

    def _source_hash(self,row,lease,path,length):
        h=hashlib.sha256();offset=0
        while offset<length:
            self._check(row,lease)
            chunk=self.adapter.read_file(row["connection_id"],lease,path[0],path[1:],offset,min(CHUNK,length-offset))
            if not chunk or len(chunk)>length-offset:raise ImportDenied("Unexpected end or size change in source file")
            h.update(chunk);offset+=len(chunk)
        if self.adapter.read_file(row["connection_id"],lease,path[0],path[1:],offset,1):
            raise ImportDenied("Source file grew during import")
        return h.hexdigest()

    def _directory(self,row,entry,lease):
        path=decode(entry["path"]);self._check(row,lease,4096)
        with self._dirs(row) as (out,_),self._tracked_dir(row,out,path[:-1]) as parent:
            current=self._existing(parent,path[-1])
            if entry["inode"] is None:
                if current is not None:raise ImportDenied("Unrecognized destination directory")
                os.mkdir(path[-1],0o700,dir_fd=parent)
                with descend(parent,(path[-1],)) as child:dev,ino=identity(child)
                os.fsync(parent)
                with self.db.connect() as conn:
                    conn.execute("UPDATE import_entries SET status='created',device=?,inode=? WHERE job_id=? AND path=?",(dev,ino,row["id"],entry["path"]))
            elif current is None or (current.st_dev,current.st_ino)!=(entry["device"],entry["inode"]) or not stat.S_ISDIR(current.st_mode):
                raise ImportDenied("Retained directory changed or disappeared")

    def _hash_destination(self,fd,check=lambda:None):
        # Independent read after the write descriptor has been closed.
        return hash_fd(fd,check)

    def _verify_existing(self,row,entry,lease):
        path=decode(entry["path"])
        with self._dirs(row) as (out,stage),self._tracked_dir(row,out,path[:-1]) as parent:
            current=self._existing(parent,path[-1])
            if current is None:
                if entry["status"]=="verified":raise ImportDenied("Previously verified file is missing")
                return False
            if entry["status"] not in ("publishing","verified") or entry["inode"] is None or (current.st_dev,current.st_ino)!=(entry["device"],entry["inode"]):
                raise ImportDenied("Destination file already exists or was replaced; retained without overwrite")
            fd=file_fd(parent,path[-1])
            try:
                if identity(fd)!=(entry["device"],entry["inode"]):raise ImportDenied("Published file identity changed")
                self._times(row,entry,fd)
                stamp=publication_stamp(fd)
                length,digest=self._hash_destination(fd,lambda:self._check(row,lease))
                if (length,digest)!=(entry["bytes"],entry["expected_hash"]) or self._source_hash(row,lease,path,entry["bytes"])!=digest:
                    raise ImportDenied("Previously published file no longer matches source and manifest")
                if publication_stamp(fd)!=stamp:raise ImportDenied("Published file changed during verification")
            finally:os.close(fd)
            self._check(row,lease)
            # A prior rename may have succeeded before either directory sync.
            # Reopen the reachable file and independently persist timestamps and
            # both sides of that rename before advancing the durable manifest.
            with self._dirs(row) as (fresh_out,fresh_stage),self._tracked_dir(row,fresh_out,path[:-1]) as fresh_parent:
                if identity(fresh_parent)!=identity(parent) or identity(fresh_stage)!=identity(stage):
                    raise ImportDenied("Destination moved during reconciliation")
                fd=file_fd(fresh_parent,path[-1])
                try:
                    if publication_stamp(fd)!=stamp:raise ImportDenied("Published file changed during reconciliation")
                    os.fsync(fd)
                    os.fsync(fresh_stage);os.fsync(fresh_parent)
                    if publication_stamp(fd)!=stamp:raise ImportDenied("Published file changed during reconciliation")
                finally:os.close(fd)
            self._check(row,lease)
            self._verified(row,entry,digest)
            return True

    def _times(self,row,entry,fd):
        if entry["mtime_ns"] is None:return
        try:
            os.utime(fd,ns=(entry["atime_ns"],entry["mtime_ns"]))
            st=os.fstat(fd)
            if (st.st_atime_ns,st.st_mtime_ns)!=(entry["atime_ns"],entry["mtime_ns"]):
                raise OSError("Timestamp precision differs")
        except OSError as exc:
            with self.db.connect() as conn:
                self._issue(conn,row["id"],decode(entry["path"]),"warning","Timestamp preservation incomplete: "+str(exc))

    def _verified(self,row,entry,digest):
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            prior=conn.execute("SELECT status,bytes,expected_hash FROM import_entries WHERE job_id=? AND path=? AND kind='file'",
                               (row["id"],entry["path"])).fetchone()
            if (not prior or prior["status"] not in ("publishing","verified")
                    or (prior["bytes"],prior["expected_hash"])!=(entry["bytes"],digest)):
                raise ImportDenied("Publication record changed before verification")
            conn.execute("UPDATE import_entries SET status='verified',expected_hash=? WHERE job_id=? AND path=?",
                         (digest,row["id"],entry["path"]))
            conn.execute("INSERT OR REPLACE INTO manifests VALUES(?,?,?,?,1)",(row["id"],entry["path"],entry["bytes"],digest))
            if prior["status"]!="verified":
                conn.execute("UPDATE imports SET bytes_verified=bytes_verified+? WHERE job_id=?", (prior["bytes"],row["id"]))
            self._event(conn,row["id"],"verified",entry["path"])
            from .jobs import progress
            progress(conn,row["id"],conn.execute("SELECT bytes_verified FROM imports WHERE job_id=?",(row["id"],)).fetchone()[0],"copying and verifying")

    def _copy(self,row,entry,lease):
        job=row["id"];path=decode(entry["path"])
        self._check(row,lease)
        if self._verify_existing(row,entry,lease):return
        temp="partial-"+uuid.uuid4().hex
        with self._dirs(row) as (out,stage),self._tracked_dir(row,out,path[:-1]) as parent:
            if self._existing(parent,path[-1]):raise ImportDenied("Destination already exists")
            h=hashlib.sha256();offset=0
            raw=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=stage)
            with os.fdopen(raw,"wb",buffering=0) as target:
                while offset<entry["bytes"]:
                    amount=min(CHUNK,entry["bytes"]-offset)
                    self._check(row,lease,amount)
                    data=self.adapter.read_file(row["connection_id"],lease,path[0],path[1:],offset,amount)
                    if not data or len(data)>amount:raise ImportDenied("Unexpected end or size change in source")
                    self._check(row,lease,len(data))
                    self.pacer.wait(len(data),lambda:self._check(row,lease))
                    written=0
                    while written<len(data):
                        n=target.write(data[written:])
                        if not n:raise ImportDenied("Short destination write")
                        written+=n
                    h.update(data);offset+=len(data)
                    if self.manager:
                        from .jobs import progress
                        with self.db.connect() as conn:
                            verified=conn.execute("SELECT bytes_verified FROM imports WHERE job_id=?",(job,)).fetchone()[0]
                            progress(conn,job,verified+offset,"copying payload")
                self._check(row,lease)
                if self.adapter.read_file(row["connection_id"],lease,path[0],path[1:],offset,1):
                    raise ImportDenied("Source file grew during import")
                os.fsync(target.fileno())
                stage_id=identity(target.fileno())
            fd=file_fd(stage,temp)
            try:
                if identity(fd)!=stage_id:raise ImportDenied("Staging file identity changed")
                size,digest=self._hash_destination(fd,lambda:self._check(row,lease))
                if (size,digest)!=(entry["bytes"],h.hexdigest()):
                    raise ImportDenied("Checksum mismatch in separate destination read-back")
                self._times(row,entry,fd)
                os.fsync(fd)
            finally:os.close(fd)
            self._check(row,lease)
            # Verify the currently reachable destination directory still matches the pinned parent.
            with self._dirs(row) as (fresh_out,fresh_stage),self._tracked_dir(row,fresh_out,path[:-1]) as fresh_parent:
                if identity(fresh_parent)!=identity(parent) or identity(fresh_stage)!=identity(stage):
                    raise ImportDenied("Destination moved during transfer")
                st=self._existing(fresh_stage,temp)
                if st is None or st.st_nlink!=1 or (st.st_dev,st.st_ino)!=stage_id:
                    raise ImportDenied("Staged output changed before publication")
                with self.db.connect() as conn:
                    conn.execute("UPDATE import_entries SET status='publishing',expected_hash=?,device=?,inode=? WHERE job_id=? AND path=?",
                                 (digest,*stage_id,job,entry["path"]))
                self._check(row,lease)
                rename_exclusive(fresh_stage,temp,fresh_parent,path[-1])
                os.fsync(fresh_stage);os.fsync(fresh_parent)
            self._verified(row,entry,digest)

    def _finish_inventory(self,row,lease):
        from .inventory_pages import scratch
        with contextlib.closing(scratch()) as index:
            index.execute("""CREATE TABLE expected(path TEXT PRIMARY KEY, parent TEXT, depth INTEGER,
                directory INTEGER, entry TEXT, seen INTEGER DEFAULT 0, stamp TEXT)""")
            index.execute("CREATE INDEX children ON expected(parent)")
            with self.db.connect() as conn:
                for e in conn.execute("SELECT * FROM import_entries WHERE job_id=? AND status!='skipped'",(row["id"],)):
                    path=decode(e["path"])
                    index.execute("INSERT INTO expected(path,parent,depth,directory,entry) VALUES(?,?,?,?,?)",
                                  (encode(path),encode(path[:-1]),len(path),e['kind']=='dir',json.dumps(dict(e))))
            self._verify_tree(row,lease,index)

    def _verify_tree(self,row,lease,index):
        def check():
            from .jobs import checkpoint
            checkpoint(self.db,row["id"])
            if lease is not None:self.adapter.assert_active(row["connection_id"],lease)
            with self._dirs(row):pass
        with self._dirs(row) as (out,_):
            # Visit the root, then each directory already observed in its
            # parent. Never descend into a missing or unexpected directory.
            folders=index.execute("""SELECT '[]',0 UNION ALL
                SELECT path,depth FROM expected WHERE directory ORDER BY 2""")
            for raw,depth in folders:
                if depth and not index.execute('SELECT seen FROM expected WHERE path=?',(raw,)).fetchone()[0]:continue
                path=decode(raw)
                check()
                with self._tracked_dir(row,out,path) as fd, os.scandir(fd) as listing:
                    for item in listing:
                        name=item.name
                        sub=(*path,name)
                        saved=index.execute("UPDATE expected SET seen=1 WHERE path=? AND seen=0 RETURNING entry",
                                            (encode(sub),)).fetchone()
                        e=json.loads(saved[0]) if saved else None
                        if e is None:raise ImportDenied("Unexpected destination entry: "+encode(sub))
                        st=os.stat(name,dir_fd=fd,follow_symlinks=False)
                        if (st.st_dev,st.st_ino)!=(e["device"],e["inode"]):
                            raise ImportDenied("Destination entry identity differs: "+encode(sub))
                        if e["kind"]=="dir" and stat.S_ISDIR(st.st_mode):continue
                        elif e["kind"]=="file" and stat.S_ISREG(st.st_mode):
                            # Final recheck catches changes after publication, not a second source pass.
                            child=file_fd(fd,name)
                            try:
                                if identity(child)!=(e["device"],e["inode"]):raise ImportDenied("Final destination file identity differs: "+encode(sub))
                                # Finish metadata writes, sync and close before
                                # establishing the hash baseline. A remote server
                                # can finalize timestamp metadata on handle close.
                                self._times(row,e,child)
                                os.fsync(child)
                                preclose=publication_stamp(child)
                            finally:os.close(child)
                            child=file_fd(fd,name)
                            try:
                                before=publication_stamp(child)
                                # Only timestamp metadata may settle at close;
                                # identity, size, mode and link count must not.
                                if before[:3]+before[5:]!=preclose[:3]+preclose[5:]:
                                    raise ImportDenied("Final destination file identity or attributes changed across metadata close: "+encode(sub))
                                if before[:2]!=(e["device"],e["inode"]) or self._hash_destination(child,check)!=(e["bytes"],e["expected_hash"]) or publication_stamp(child)!=before:
                                    raise ImportDenied("Final destination checksum or identity mismatch: "+encode(sub))
                                index.execute("UPDATE expected SET stamp=? WHERE path=?",(json.dumps(before),encode(sub)))
                            finally:os.close(child)
                        else:raise ImportDenied("Destination entry type differs: "+encode(sub))
            missing=index.execute('SELECT path FROM expected WHERE seen=0 LIMIT 1').fetchone()
            if missing:raise ImportDenied("Missing destination entries: "+missing[0])
            for raw,entry in index.execute("SELECT path,entry FROM expected WHERE directory ORDER BY depth DESC"):
                with self._tracked_dir(row,out,decode(raw)) as child:
                    self._times(row,json.loads(entry),child)
                    os.fsync(child)
        # Reopen every named directory after hashing. Check membership in
        # both directions, including duplicate names from a changing listing.
        for raw, in index.execute("SELECT '[]' UNION ALL SELECT path FROM expected WHERE directory"):
            path=decode(raw)
            check()
            with self._dirs(row) as (fresh,_),self._tracked_dir(row,fresh,path) as folder,os.scandir(folder) as listing:
                for item in listing:
                    name=item.name
                    sub=(*path,name)
                    saved=index.execute("UPDATE expected SET seen=2 WHERE path=? AND seen=1 RETURNING stamp",
                                        (encode(sub),)).fetchone()
                    if not saved:raise ImportDenied("Final destination inventory changed")
                    if saved[0] is not None:
                        stamp=tuple(json.loads(saved[0]))
                        fd=file_fd(folder,name)
                        try:
                            current=publication_stamp(fd)
                            if current!=stamp:
                                fields=("device","inode","size","mtime","ctime","mode","nlink")
                                changed=", ".join(k for k,a,b in zip(fields,stamp,current) if a!=b)
                                raise ImportDenied("Final destination file changed: "+encode(sub)+" ("+changed+")")
                        finally:os.close(fd)
                    else:
                        with self._tracked_dir(row,fresh,sub):pass
                if index.execute("SELECT 1 FROM expected WHERE parent=? AND seen!=2 LIMIT 1",(raw,)).fetchone():
                    raise ImportDenied("Final destination inventory changed")
        check()
        with self.db.connect() as conn:
            conn.execute("UPDATE import_entries SET status='verified' WHERE job_id=? AND kind='dir' AND status='created'",(row["id"],))

    def run(self,job):
        import copy
        from .reviewed_import import ReviewedImports, ReviewedImportAdapter
        # A second USB arrival can replace the app's single route with a
        # router while the first job is reading. Keep its exact lease owner.
        route=self.adapter
        if isinstance(route,ReviewedImports):
            route=route.choose(self._record(job)["connection_id"])
        if isinstance(route,ReviewedImportAdapter):
            worker=copy.copy(self)
            worker.adapter=route
            with self.db.worker_connections():return worker._run(job)
        return self._run(job)

    def _run(self,job):
        lease=None;row=self._record(job);path=();mounted_open=False
        with self.db.connect() as conn:
            changed=conn.execute("UPDATE jobs SET state='running',detail='Checking approved source' WHERE id=? AND state='queued'",(job,)).rowcount
        if changed!=1:return
        state="interrupted";detail="Worker stopped before completing"
        try:
            from .jobs import checkpoint,stage
            checkpoint(self.db,job)
            validate=getattr(self.adapter,"validate_import_job",None)
            if validate:validate(row)
            if getattr(self.adapter,'automatic_parent',None):
                # validate_import_job above pins this job. The worker opens a
                # new lease and compares the inventory again before transfer.
                c=self.adapter.connection
            else:
                c,_,_=self.adapter.inspect(row["connection_id"],row["user_id"])
            from .jobs import require_source_clear
            with self.db.connect() as conn:require_source_clear(conn,c.device)
            if (c.medium,c.fingerprint)!=(row["medium_id"],row["fingerprint"]):
                raise ImportDenied("Source medium identity or content changed")
            with storage.directory(self.db,row["user_id"],row["root_id"],decode(row["destination_parts"])) as (grant,fd):
                self._parent_check(row,grant,fd)
                self._destination_allowed(c.id,grant)
                with self.db.connect() as conn:
                    reserved=conn.execute("SELECT bytes FROM reservations WHERE job_id=?",(job,)).fetchone()
                    if not reserved or self._capacity(conn,fd,job)["usable_bytes"]<reserved[0]:raise ImportDenied("Insufficient capacity at execution time")
            def reviewed_destination(grant,fd):
                # Compare the queued job to the same freshly re-walked parent
                # that passed the independent reviewed grant and mount checks.
                try:
                    self._parent_check(row,grant,fd)
                    checkpoint(self.db,job)
                    return True
                except Exception:return False
            def destination():
                try:
                    checkpoint(self.db,job)
                    with storage.directory(self.db,row["user_id"],row["root_id"],decode(row["destination_parts"])) as (grant,fd):
                        self._parent_check(row,grant,fd)
                    return True
                except Exception:return False
            opener=getattr(self.adapter,"open_for_import",None)
            reviewed=getattr(self.adapter,"open_reviewed_import",None)
            lease=reviewed(row,reviewed_destination) if reviewed else (opener(c.id,row["user_id"],destination) if opener else self.adapter.open_readonly(c.id,row["user_id"]))
            stage(self.db,job,"copying and verifying")
            row=self._init_folders(row,lease)
            mounted=getattr(self.adapter,"mounted_transfer",None)
            transfer=mounted(row,lease) if callable(mounted) else None
            if transfer is None and row['output_inode'] is not None:
                with self.db.connect() as conn:
                    if conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='continued-from'",(job,)).fetchone():
                        raise ImportDenied('Mounted continuation requires a fresh mounted worker')
            if transfer is not None:
                # The worker must compare the complete mounted inventory
                # with the reserved plan before any payload can be copied.
                with self.db.connect() as conn:
                    roots=[dict(e) for e in conn.execute("""SELECT * FROM import_entries WHERE job_id=?
                        AND kind='dir' AND json_array_length(path)=1 LIMIT 129""",(job,))]
                    unready=conn.execute("SELECT 1 FROM import_entries WHERE job_id=? AND status!='pending' LIMIT 1",(job,)).fetchone()
                if not 1<=len(roots)<=128 or unready:
                    raise ImportDenied("Fresh reviewed volume required for mounted transfer")
                for root in roots:
                    self._directory(row,root,lease)
                    if root['inode'] is not None:
                        with self.db.connect() as conn:
                            updated=conn.execute("""UPDATE import_entries SET status='created'
                                WHERE job_id=? AND path=? AND status='pending' AND device=? AND inode=?""",
                                (job,root['path'],root['device'],root['inode']))
                            if updated.rowcount!=1:raise ImportDenied('Retained volume changed')
                with self.db.connect() as conn:
                    self._event(conn,job,'mounted-open','Independent mounted worker admitted')
                mounted_open=True
                transfer()
                with self.db.connect() as conn:
                    if not conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='mounted-rsync'",(job,)).fetchone():
                        raise ImportDenied("Mounted verification receipt unavailable")
            else:
                for entry in sorted((e for e in self._rows(job) if e["status"]!="skipped"),
                                    key=lambda e:(e["kind"]!="dir",len(decode(e["path"])),decode(e["path"]))):
                    path=decode(entry["path"])
                    if entry["kind"]=="dir":self._directory(row,entry,lease)
                    else:self._copy(row,entry,lease)
            path=()
            self._check(row,lease)
            with self.db.connect() as conn:
                errors=conn.execute("SELECT COUNT(*) FROM import_issues WHERE job_id=? AND severity='error'",(job,)).fetchone()[0]
            state="failed" if errors else "completed"
            detail="Partial import: inaccessible entries listed in report" if errors else "Verified selected inventory and file contents"
        except Exception as exc:
            detail=str(exc) if isinstance(exc,(ImportDenied,SourceDenied,storage.StorageDenied,OSError)) else "Unexpected import failure ("+type(exc).__name__+")"
            state="interrupted"
            with self.db.connect() as conn:
                self._issue(conn,job,path,"attempt",detail)
        finally:
            try:
                if lease is not None:self.adapter.close(row["connection_id"],lease)
                if mounted_open:
                    with self.db.connect() as conn:
                        self._event(conn,job,'mounted-released','Independent release confirmed')
            except Exception:
                state="interrupted";detail="Worker source release could not be confirmed"
                from .jobs import quarantine_source
                quarantine_source(self.db,row["connection_id"],detail)
            if state in ("completed","failed"):
                try:
                    stage(self.db,job,"final inventory verification after source release")
                    self._finish_inventory(row,None)
                except Exception as exc:
                    state="interrupted";detail=str(exc)
                    with self.db.connect() as conn:self._issue(conn,job,(),"attempt",detail)
            with self.db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if state in ("completed","failed"):
                    control=conn.execute("SELECT request FROM job_controls WHERE job_id=?",(job,)).fetchone()
                    if control and control[0]:
                        state="interrupted";detail="Operator "+control[0]+" requested before terminal commit; retained output"
                    else:
                        try:storage.require_grant_snapshot(conn,row["user_id"],row["root_id"],row["root_identity"])
                        except storage.StorageDenied as exc:
                            state="interrupted";detail=str(exc)
                from .jobs import finish_state
                state,detail=finish_state(conn,job,state,detail)
                from .db import release_reservations
                release_reservations(conn,job)
                conn.execute("UPDATE jobs SET state=?,detail=? WHERE id=?",(state,detail,job))
                self._event(conn,job,state,detail)

    def submit(self,job,**options):
        if self.manager:return self.manager.submit(job,**options)
        self.executor.submit(self.run,job)
        return job

    def resume(self,uid,job,connection):
        row=self._owned(uid,job)
        if row["state"]!="interrupted":raise ImportDenied("Only interrupted imports can resume")
        from .db import mounted_pending, reviewed_import_history
        with self.db.connect() as conn:
            if mounted_pending(conn,job):raise ImportDenied("Mounted release unconfirmed. Independent review required.")
            if reviewed_import_history(conn,job):raise ImportDenied("Start a new import with a fresh review and destination")
        with self._source_preview(uid,connection):
            c,_,_=self.adapter.inspect(connection,uid)
        if not self.adapter.confidence(c) or (c.medium,c.fingerprint)!=(row["medium_id"],row["fingerprint"]):
            raise ImportDenied("Source identity is ambiguous or content has changed")
        with storage.directory(self.db,uid,row["root_id"],decode(row["destination_parts"])) as (grant,fd):
            self._parent_check(row,grant,fd)
            for prefix,name in [("output",row["destination_name"]),("stage",row["stage_name"])]:
                if row[prefix+"_inode"] is not None:
                    with descend(fd,(name,)) as child:self._check_identity(row,prefix,child)
                elif self._existing(fd,name):raise ImportDenied("Unrecognized retained folder; start a new import")
            needed=estimate([e for e in self._rows(job) if e["status"] not in ("verified","created")],os.fstatvfs(fd).f_frsize)
            with self.db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if conn.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()[0]!="interrupted":
                    raise ImportDenied("Job state changed")
                if mounted_pending(conn,job):raise ImportDenied("Mounted release unconfirmed. Independent review required.")
                if reviewed_import_history(conn,job):raise ImportDenied("Start a new import with a fresh review and destination")
                from .jobs import require_source_clear
                require_source_clear(conn,c.device)
                if not self.manager and conn.execute("""SELECT 1 FROM jobs JOIN connection_details cd ON jobs.connection_id=cd.connection_id
                                WHERE state IN ('running','queued') AND cd.device_id=?""",(c.device,)).fetchone():
                    raise ImportDenied("Another job already owns this device")
                if needed>self._capacity(conn,fd)["usable_bytes"]:raise ImportDenied("Insufficient capacity to resume")
                conn.execute("INSERT INTO reservations VALUES(?,?,?)",(job,row["root_id"],needed))
                conn.execute("UPDATE jobs SET connection_id=?,state='queued',detail='Resume requested' WHERE id=?",(connection,job))
                self._event(conn,job,"queued","Resume requested after identity checks")
        return job

    def report(self,uid,job,offset=0,*,export=None):
        from .inventory_pages import scratch,spool
        from .jobs import csv_report
        if type(offset) is not int or not 0<=offset<2**53:raise ImportDenied("Invalid report page")
        limit=1024
        with contextlib.ExitStack() as stack,self.db.connect() as conn:
            # One snapshot prevents mixing pre-crash counts with later
            # transfer or release receipts from the same job.
            conn.execute('BEGIN')
            row=conn.execute("SELECT jobs.*,imports.* FROM jobs JOIN imports ON jobs.id=imports.job_id WHERE jobs.id=? AND jobs.user_id=?",(job,uid)).fetchone()
            if row is None:raise ImportDenied("Import job is not authorized")
            grant=storage.grant_snapshot(conn,uid,row["root_id"])
            tables={"entries":("import_entries","*","rowid"),
                    "issues":("import_issues","path,severity,detail","id"),
                    "events":("events","kind,detail,created","id")}
            totals={k:conn.execute(f"SELECT COUNT(*) FROM {table} WHERE job_id=?",(job,)).fetchone()[0]
                    for k,(table,_,_) in tables.items()}
            largest=max(totals.values())
            stream=spool() if export and largest>limit else None
            history=None
            from .db import mounted_pending, reviewed_import_history
            reviewed=reviewed_import_history(conn,job)
            held=None
            if row["state"]=="interrupted" and mounted_pending(conn,job):
                reservation=conn.execute('SELECT bytes FROM reservations WHERE job_id=?',(job,)).fetchone()
                held=reservation[0] if reservation else 0
            retained=[dict(r) for r in conn.execute("""SELECT revision,status,kind,COUNT(*) AS entries,
                SUM(bytes) AS logical_bytes FROM import_plan_entries WHERE job_id=?
                GROUP BY revision,status,kind ORDER BY revision,status,kind""",(job,))]
            if retained and reviewed and row['state'] in ('interrupted','cancelled','failed'):
                # Historical evidence only. Do not mark the queue entry verified
                # or permit another reader to skip independent revalidation.
                from .manifest_store import canonical,DIGEST
                history=stack.enter_context(contextlib.closing(scratch()))
                history.execute("CREATE TABLE proofs(path TEXT, bytes INTEGER, revision INTEGER, digest TEXT, PRIMARY KEY(path,bytes))")
                for proof in conn.execute('''SELECT e.revision,e.dest_path,e.bytes,e.source_sha256
                    FROM import_plan_entries e JOIN import_plans p
                      ON e.job_id=p.job_id AND e.revision=p.revision
                    WHERE e.job_id=? AND p.state='sealed' AND e.kind='file' AND e.status='published'
                      AND e.source_sha256=e.staged_sha256 AND e.stage_dev=e.output_dev
                      AND e.stage_ino=e.output_ino AND e.output_ino>0
                      AND (p.source_generation,p.scope_digest)=(SELECT source_generation,scope_digest
                            FROM import_plans WHERE job_id=? ORDER BY revision DESC LIMIT 1)''',(job,job)):
                    digest=proof['source_sha256']
                    if type(digest) is str and DIGEST.fullmatch(digest):
                        history.execute("INSERT OR REPLACE INTO proofs VALUES (?,?,?,?)",
                                        (proof['dest_path'],proof['bytes'],proof['revision'],digest))
            verified=published=skipped=remaining=directories=failures=0
            payload={}
            # A single read snapshot serves all totals, the requested window,
            # and (for a download) every row. Never buffer the whole report.
            for field,(table,columns,order) in tables.items():
                page=payload[field]=[]
                if stream and export!="csv":stream.write(b',"' +field.encode()+b'":[')
                cursor=conn.execute(f"SELECT {columns} FROM {table} WHERE job_id=? ORDER BY {order}",(job,))
                count=0
                while batch:=cursor.fetchmany(256):
                    items=[]
                    for record in batch:
                        item=dict(record)
                        if field!="events":item["path"]=json.loads(item["path"])
                        if field=="entries":
                            state=item["status"]
                            skipped+=state=="skipped"
                            if item["kind"]=="file":
                                if history is not None:
                                    receipt=history.execute("SELECT revision,digest FROM proofs WHERE path=? AND bytes=?",
                                        (canonical(item["path"]),item["bytes"])).fetchone()
                                    if receipt:item["publication"]=dict(revision=receipt[0],sha256=receipt[1])
                                verified+=state=="verified"
                                published+=state!="verified" and "publication" in item
                                remaining+=state not in ("verified","skipped") and "publication" not in item
                            elif item["kind"]=="dir":directories+=state=="verified"
                        elif field=="issues":failures+=item["severity"]=="error"
                        if offset<=count<offset+limit:page.append(item)
                        if stream:items.append(item)
                        count+=1
                    if stream:
                        if export=="csv":stream.write(csv_report({field:items},section="rows").encode())
                        else:
                            if count>len(items):stream.write(b',')
                            stream.write(json.dumps(items,ensure_ascii=False).encode()[1:-1])
                if stream and export!="csv":stream.write(b']')
            events=conn.execute("""SELECT kind FROM events WHERE job_id=? AND kind IN
                ('mounted-open','mounted-released','mounted-rsync') ORDER BY id""",(job,)).fetchall()
        transfer=None
        for event in events:
            if event['kind']=='mounted-open':
                transfer=dict(attempt=1 if transfer is None else transfer['attempt']+1,
                              release='pending' if row['state'] in ('queued','running') else 'unconfirmed',
                              publication_verified=False)
            elif transfer is not None and event['kind']=='mounted-released':
                transfer['release']='confirmed'
            elif transfer is not None and event['kind']=='mounted-rsync' and transfer['release']!='confirmed':
                transfer['publication_verified']=True
        if storage.granted_root(self.db,uid,row["root_id"])!=grant:
            raise storage.StorageDenied("Destination permission changed while loading report")
        if stream:
            stream.seek(0)
            payload={"_export":(stream,grant)}
        elif largest>limit or offset:
            payload.update(offset=offset,report_counts=totals,
                           next_offset=offset+limit if offset+limit<largest else None)
        return {"transfer_summary":{"verified_files":verified,"retained_files":published,
                    "remaining_files":remaining,"skipped_entries":skipped,"errors":failures},
                "id":job,"state":row["state"],"detail":row["detail"],"medium":row["medium_id"],
                "source_connection":row["connection_id"],"selection":json.loads(row["selection"]),"destination_root":row["root_id"],
                "destination_parts":[*decode(row["destination_parts"]),row["destination_name"]],"retained_staging":row["stage_name"],
                "estimated_bytes":row["estimated_bytes"],"bytes_verified":row["bytes_verified"],
                "verified_files":verified,"verified_directories":directories,**payload,
                **({"reviewed_import":True} if reviewed else {}),
                **({"mounted_transfer":transfer} if transfer else {}),
                **({"held_reservation_bytes":held} if held is not None else {}),**({"mounted_manifest":retained} if retained else {})}
