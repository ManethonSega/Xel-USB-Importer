"""Run 3 image acquisition and recovery. Hardware engines stay gated.

Only the immutable whole-disk fixture can be acquired by this checkpoint.
Saved ordinary raw files may be indexed, but only known fixture images are
parsed for extraction. Unknown files never reach an unqualified parser.
"""
import contextlib
import errno
import hashlib
import json
import os
import stat
import time
import uuid

from . import recovery_scan, native_checkpoint, native_recovery, unearth_recovery
from . import raw_fixture as fixture, storage, native_fixture, native_acquisition, native_reader, verified_image
import shutil
from . import reviewed_native_acquisition as reviewed_native
from .reviewed_imaging import ReviewedImageAdapter, ReviewedImageRouter
from .devices import SourceDenied
from .importer import ImportDenied, identity, portable_name, encode, decode, descend, file_fd, hash_fd, free_bytes, rename_exclusive, publication_stamp

MAX_RETRIES=2
MAP_NAME="disk.map"
IMAGE_NAME="disk.img"
NATIVE_ENGINES=(native_acquisition.ENGINE,reviewed_native.ENGINE)

def write_all(fd,data,offset=0):
    while data:
        n=os.pwrite(fd,data,offset)
        if n<=0:raise OSError("Short write")
        offset+=n;data=data[n:]

def digest_fd(fd,check=lambda:None):
    os.lseek(fd,0,os.SEEK_SET)
    return hash_fd(fd,check)

def verified_capture(fd,check):
    """Build read proofs while rehashing the reopened, released capture."""
    digest = hashlib.sha256()
    chunks = bytearray()
    size = os.fstat(fd).st_size
    for start in range(0,size,verified_image.CHUNK):
        check()
        length = min(verified_image.CHUNK,size-start)
        block = os.pread(fd,length,start)
        if len(block)!=length:
            raise ImportDenied("Short read during capture verification")
        digest.update(block)
        chunks.extend(hashlib.sha256(block).digest())
    return (size,digest.hexdigest()),chunks


def map_text(image,rows):
    # GNU-style ranges; synthetic tool identity is explicitly stated.
    lines=["# Xel canonical GNU ddrescue extent checkpoint" if image["engine"] in (native_acquisition.ENGINE,reviewed_native.ENGINE) else "# Xel synthetic sector map; not a GNU ddrescue execution",
           "# image "+image["id"]+" source "+image["fingerprint"],
           "# current_pos current_status current_pass","0x0 ? 1",
           "# pos size status"]
    lines.extend(f"0x{r['offset']:X} 0x{r['bytes']:X} {r['status']}" for r in rows)
    return ("\n".join(lines)+"\n").encode()

def native_copy_domain(engine,size=0,selection=None):
    if engine==reviewed_native.ENGINE:return reviewed_native.first_copy_domain(size,selection)
    if engine==native_acquisition.ENGINE:return native_acquisition.DEMO_DOMAIN
    raise ImportDenied("Invalid native copy engine")

def native_copy_policy(engine,selection=None,size=0):
    # The geometry is part of the durable contract; later changes must not
    # silently make earlier overlapping reservations appear unclaimed.
    domain=native_copy_domain(engine,size,selection)
    if engine==reviewed_native.ENGINE and domain==reviewed_native.LARGE_WHOLE_DOMAIN:
        return f"copy-only-domain-v2:{domain}:whole:{size}"
    policy=f"copy-only-domain-v1:{domain}"
    return policy if selection is None else policy+f":selected:{selection[0]}:{selection[1]}"

def committed_map_text(image,rows,record=None):
    """One exact saved-map contract for imaging and stopped archive export."""
    if record is None:return map_text(image,rows)
    if image["engine"] not in NATIVE_ENGINES:raise ImportDenied("Native checkpoint attached to non-native image")
    if record["publish_state"]!="committed":raise ImportDenied("Native map publication pending review")
    return native_checkpoint.validate_record(image,rows,record)

def coverage(rows,size):
    totals={"?":0,"+":0,"-":0};end=0
    for r in rows:
        if r["offset"]!=end or r["bytes"]<=0 or r["status"] not in totals:
            raise ImportDenied("Invalid or incomplete range map")
        end+=r["bytes"];totals[r["status"]]+=r["bytes"]
    if end!=size:raise ImportDenied("Range map has incorrect logical size")
    return {"readable_bytes":totals["+"],"unreadable_bytes":totals["-"],"untried_bytes":totals["?"],"size":size}

class ArchiveEngine:
    def __init__(self,db,adapter,imports):
        self.db=db;self.adapter=adapter;self.imports=imports
        self.executor=imports.executor # Direct engine test fallback; production app uses JobManager.

    def _row(self,sql,params):
        with self.db.connect() as conn:r=conn.execute(sql,params).fetchone()
        if not r:raise ImportDenied("Unknown or unauthorized archive record")
        return dict(r)

    def image(self,uid,i):
        return self._row("SELECT * FROM images WHERE id=? AND user_id=?",(i,uid))

    def _task(self,j):
        return self._row("SELECT jobs.*,archive_tasks.* FROM jobs JOIN archive_tasks ON id=job_id WHERE id=?",(j,))

    def _ranges(self,i):
        with self.db.connect() as conn:return [dict(r) for r in conn.execute("SELECT * FROM image_ranges WHERE image_id=? ORDER BY offset",(i,))]

    def _event(self,conn,j,kind,detail):
        self.imports._event(conn,j,kind,detail)

    def _capacity(self,conn,fd,required,exclude=None):
        data=self.imports._capacity(conn,fd,exclude)
        if required>data["usable_bytes"]:raise ImportDenied("Insufficient unreserved capacity or free-space floor")
        return data

    def _budget(self,size,sector):
        # Full logical capacity + conservative range-map and directory overhead.
        return size + (size//sector + 1)*128 + 65536

    def _destination(self,conn,grant,fd,parts,name):
        portable_name(name,os.fpathconf(fd,"PC_NAME_MAX"))
        self.imports._path_conflict(conn,grant,parts,name,identity(fd))
        if self.imports._existing(fd,name):raise ImportDenied("Destination exists; choose a fresh folder")

    def _record_task(self,conn,j,uid,connection,grant,fd,parts,name,operation,budget,image,mode,selection=None,parent=None):
        root=grant["id"]
        conn.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?)",(j,uid,connection,root,encode((*parts,name)),operation,"queued",time.time(),"Awaiting worker"))
        conn.execute("""INSERT INTO archive_tasks(job_id,parent_device,parent_inode,root_identity,parent_parts,name,image_id,
                      mode,selection,byte_budget,parent_job) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                     (j,*identity(fd),json.dumps(grant,sort_keys=True),encode(parts),name,image,mode,json.dumps(selection),budget,parent))
        conn.execute("INSERT INTO reservations VALUES(?,?,?)",(j,root,budget))
        self._event(conn,j,"queued","Archive task reserved")

    def _source(self,uid,connection):
        c,info=self.adapter.raw_info(connection,uid)
        if not c.read_only or not info["unmounted"] or info["size"]<=0 or info["sector"]<=0 or info["size"]%info["sector"]:
            raise ImportDenied("Whole-disk geometry or protection is unverified")
        if info["engine"]==reviewed_native.ENGINE and isinstance(self.adapter,(ReviewedImageAdapter,ReviewedImageRouter)):
            return c,info
        if info["engine"]!="synthetic sector reader":raise ImportDenied("Physical imaging engine is not qualified")
        if native_acquisition.enabled():info={**info,"engine":native_acquisition.ENGINE}
        return c,info

    def _reviewed_adapter(self,connection):
        return self.adapter.for_connection(connection) if isinstance(self.adapter,ReviewedImageRouter) else self.adapter

    def _reviewed(self,info,uid,connection,root,parts,name,job):
        if info["engine"]==reviewed_native.ENGINE:
            self.adapter.validate_image_request(connection,uid,root,parts,name,job)
            return True
        if job is not None:raise ImportDenied("Reviewed imaging is private qualification only")
        return False

    def preview(self,uid,connection,root,parts,name,*,reviewed_job=None):
        c,info=self._source(uid,connection)
        reviewed=self._reviewed(info,uid,connection,root,parts,name,reviewed_job)
        selection=info.get("capture_domain") if reviewed else None
        with storage.directory(self.db,uid,root,parts) as (grant,fd):
            if grant["kind"]!="demo" and not (reviewed and grant["kind"]=="cifs"):raise ImportDenied("Acquisition requires an approved development or reviewed CIFS root")
            if reviewed:self._reviewed_adapter(connection).validate_destination_fd(grant,fd)
            storage.probe_write(fd)
            required=self._budget(info["size"],info["sector"])
            with self.db.connect() as conn:
                self._destination(conn,grant,fd,parts,name)
                capacity=self._capacity(conn,fd,required)
        return {"source":c.label,"size":info["size"],"sector":info["sector"],"required_bytes":required,
                "destination":"/".join([grant["path"],*parts,name]),"capacity":capacity,
                "engine":info["engine"],"capture_domain":list(selection) if selection is not None else None,"can_start":True}

    def prepare(self,uid,connection,root,parts,name,retries=0,chain=None,*,reviewed_job=None):
        if retries not in range(MAX_RETRIES+1) or chain not in (None,"metadata","deep"):
            raise ImportDenied("Invalid retry count or recovery chain")
        c,info=self._source(uid,connection)
        reviewed=self._reviewed(info,uid,connection,root,parts,name,reviewed_job)
        selection=info.get("capture_domain") if reviewed else None
        if reviewed and (chain!=getattr(self._reviewed_adapter(connection),"preview_chain",None)
                         or chain and (selection is not None or chain!="metadata")):
            raise ImportDenied("Preview the same whole-image recovery choice before starting")
        j=reviewed_job or uuid.uuid4().hex;size=info["size"];sector=info["sector"];budget=self._budget(size,sector)
        with storage.directory(self.db,uid,root,parts) as (grant,fd):
            if grant["kind"]!="demo" and not (reviewed and grant["kind"]=="cifs"):raise ImportDenied("Acquisition requires an approved development or reviewed CIFS root")
            if reviewed:self._reviewed_adapter(connection).validate_destination_fd(grant,fd)
            storage.probe_write(fd)
            with self.db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                self._destination(conn,grant,fd,parts,name);self._capacity(conn,fd,budget)
                self._lock_source(conn,c)
                if reviewed:
                    reviewed_adapter=self._reviewed_adapter(connection)
                    reviewed_adapter.validate_destination_fd(grant,fd)
                    reviewed_adapter.authorize_admission(conn,retries,selection)
                self._record_task(conn,j,uid,c.id,grant,fd,parts,name,"image",budget,j,"image",selection=selection)
                conn.execute("""INSERT INTO images(id,user_id,job_id,root_id,parts,filename,label,medium,fingerprint,
                    source_fingerprint,size,sector,engine,status,created,root_identity,retries,chain,chain_state)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (j,uid,j,root,encode((*parts,name)),IMAGE_NAME,name,c.medium,info["fingerprint"],c.fingerprint,size,sector,
                     info["engine"],"queued",time.time(),json.dumps(grant,sort_keys=True),retries,chain,"acquisition" if chain else None))
                conn.executemany("INSERT INTO image_ranges(image_id,offset,bytes,status) VALUES(?,?,?,'?')",
                    ((j,0,size),) if selection is not None or (reviewed and size>reviewed_native.MAX_SIZE) else ((j,o,min(fixture.CHUNK,size-o)) for o in range(0,size,fixture.CHUNK)))
                conn.execute("INSERT INTO image_maps VALUES(?,?,?)",(j,encode((*parts,name,MAP_NAME)),info["fingerprint"]))
                if info["engine"] in NATIVE_ENGINES:
                    self._event(conn,j,"native-retry-budget","Lifetime native retry accounting initialized")
                    self._event(conn,j,"native-copy-policy",native_copy_policy(info["engine"],selection,size))
        return j

    def _require_selected_policy(self,conn,t,i):
        if i["engine"] not in NATIVE_ENGINES:return
        current=conn.execute("SELECT selection FROM archive_tasks WHERE job_id=?",(i["id"],)).fetchone()
        selection=json.loads(t["selection"] or "null")
        if not current or json.loads(current[0] or "null")!=selection:
            raise ImportDenied("Acquisition domain changed during reservation")
        markers=[r[0] for r in conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='native-copy-policy'",(i["id"],))]
        if selection is None:
            if any(":selected:" in marker for marker in markers):
                raise ImportDenied("Original selected acquisition domain missing")
            large=i["engine"]==reviewed_native.ENGINE and i["size"]>reviewed_native.MAX_SIZE
            if large:
                reviewed_native.capture_scope(i["size"],i["sector"],None)
            if (large or any(marker.startswith("copy-only-domain-v2:") for marker in markers)) and markers!=[native_copy_policy(i["engine"],None,i["size"])]:
                raise ImportDenied("Whole acquisition lifetime policy changed")
            return
        if i["engine"]!=reviewed_native.ENGINE:raise ImportDenied("Selected capture not independently reviewed")
        reviewed_native.capture_scope(i["size"],i["sector"],selection)
        if markers!=[native_copy_policy(i["engine"],selection,i["size"])]:raise ImportDenied("Selected acquisition lifetime policy changed")

    def _claim_native_copy(self,j,offset,length):
        """Reserve each first-copy domain at most once for this image lifetime.

        A crash before launch or map publication intentionally burns the free
        attempt. Never infer untried source bytes from an interrupted map.
        Pre-policy images have unknown read history and receive no free replay.
        """
        t=self._task(j);i=self.image(t["user_id"],j)
        selection=json.loads(t["selection"] or "null");domain=native_copy_domain(i["engine"],i["size"],selection)
        start,total=reviewed_native.capture_scope(i["size"],i["sector"],selection) if i["engine"]==reviewed_native.ENGINE else (0,i["size"])
        end=start+total
        if (type(offset) is not int or type(length) is not int or offset<start or offset>=end or
                (offset!=start and offset%domain) or length!=min(domain-offset%domain,end-offset) or length%i["sector"]):
            raise ImportDenied("Invalid native copy domain")
        detail=f"{offset}:{length}"
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._native_checkpoint_grant(conn,t,i)
            self._require_selected_policy(conn,t,i)
            if not conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='native-copy-policy' AND detail=?",(j,native_copy_policy(i["engine"],selection,i["size"]))).fetchone():
                return False
            if conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='native-copy-reserved' AND detail=?",(j,detail)).fetchone():
                return False
            self._event(conn,j,"native-copy-reserved",detail)
        return True

    def _claim_native_retry(self,j):
        # Reserve a pass before launch. A crash or failed launch leaves it charged.
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            image=conn.execute("""SELECT images.*, archive_tasks.selection, jobs.connection_id, jobs.operation FROM images JOIN jobs ON jobs.id=images.job_id
                JOIN archive_tasks ON archive_tasks.job_id=jobs.id LEFT JOIN job_controls ON job_controls.job_id=jobs.id
                WHERE images.id=? AND images.engine IN (?,?) AND jobs.state='running'
                AND images.stop=0 AND job_controls.request IS NULL""",(j,*NATIVE_ENGINES)).fetchone()
            initialized=conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='native-retry-budget'",(j,)).fetchone()
            unknown=conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='native-retry-history-unknown'",(j,)).fetchone()
            if not image or not initialized or unknown:return False
            self._require_selected_policy(conn,image,image)
            if image["engine"]==reviewed_native.ENGINE:self._native_checkpoint_grant(conn,image,image)
            used=conn.execute("SELECT COUNT(*) FROM events WHERE job_id=? AND kind='native-retry-reserved'",(j,)).fetchone()[0]
            if used>=image["retries"]:return False
            self._event(conn,j,"native-retry-reserved",f"Reserved native retry pass {used+1} of {image['retries']}")
        return used+1

    def _lock_source(self,conn,c):
        from .jobs import require_source_clear
        require_source_clear(conn,c.device)
        if not self.imports.manager and conn.execute("""SELECT 1 FROM jobs JOIN connection_details cd ON jobs.connection_id=cd.connection_id
                          WHERE state IN ('queued','running') AND cd.device_id=?""",(c.device,)).fetchone():
            raise ImportDenied("Another job already owns this device")

    @contextlib.contextmanager
    def _parent(self,t):
        with storage.directory(self.db,t["user_id"],t["root_id"],decode(t["parent_parts"])) as (g,fd):
            if json.dumps(g,sort_keys=True)!=t["root_identity"] or identity(fd)!=(t["parent_device"],t["parent_inode"]):
                raise ImportDenied("Destination identity or authorization changed")
            if t["operation"]=="image" and isinstance(self.adapter,(ReviewedImageAdapter,ReviewedImageRouter)):
                self._reviewed_adapter(t["connection_id"]).validate_destination_fd(g,fd)
            yield fd

    @contextlib.contextmanager
    def _output(self,t,create=False):
        with self._parent(t) as parent:
            if t["output_inode"] is None:
                if not create:raise ImportDenied("Output not initialized")
                os.mkdir(t["name"],0o700,dir_fd=parent)
                with descend(parent,(t["name"],)) as fd:
                    with self.db.connect() as conn:
                        conn.execute("UPDATE archive_tasks SET output_device=?,output_inode=? WHERE job_id=?",(*identity(fd),t["job_id"]))
                    os.fsync(parent)
                    yield fd
            else:
                with descend(parent,(t["name"],)) as fd:
                    if identity(fd)!=(t["output_device"],t["output_inode"]):raise ImportDenied("Output directory replaced")
                    yield fd

    def _regular(self,folder,name,ids=None,write=False,new=False):
        flags=(os.O_RDWR if write else os.O_RDONLY)|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
        if new:flags|=os.O_CREAT|os.O_EXCL
        fd=os.open(storage.component(name),flags,0o600,dir_fd=folder)
        try:
            s=os.fstat(fd)
            if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or storage.mount_id(fd)!=storage.mount_id(folder) or (ids and identity(fd)!=ids):
                raise ImportDenied("Unexpected file identity or type")
            return fd
        except BaseException:os.close(fd);raise

    def _sync_map(self,fd,i):
        data=map_text(i,self._ranges(i["id"]))
        write_all(fd,data);os.ftruncate(fd,len(data));os.fsync(fd)

    def _native_checkpoint(self,i):
        if i["engine"] not in NATIVE_ENGINES:return None
        with self.db.connect() as conn:
            record=conn.execute("SELECT * FROM native_checkpoints WHERE image_id=?",(i["id"],)).fetchone()
        return dict(record) if record else None

    def _current_map(self,i,rows=None):
        rows=self._ranges(i["id"]) if rows is None else rows
        record=self._native_checkpoint(i)
        return committed_map_text(i,rows,record)

    def _check_map(self,fd,i,*,allow_pending=False):
        record=self._native_checkpoint(i)
        if record and record["publish_state"]=="pending":
            native_checkpoint.validate_record(i,self._ranges(i["id"]),record)
            if not allow_pending:raise ImportDenied("Native map publication pending review")
            # Never reconcile arbitrary or torn data, even if the inode matches.
            if native_checkpoint.sha(native_checkpoint.read_map(fd)) not in (record["prior_map_sha256"],record["map_sha256"]):
                raise ImportDenied("Pending native map differs from both journal digests; retained for review")
            return
        expected=self._current_map(i)
        if os.fstat(fd).st_size!=len(expected) or os.pread(fd,len(expected),0)!=expected:
            raise ImportDenied("Map identity or content mismatch; retained for review")

    def _stage_native_checkpoint(self,i,image,mp,rows,parsed,version,authorized):
        # The native worker has returned; no next command may launch until
        # this checkpoint is published. Preserve the exact GNU phase/states.
        from .tool_engines import parse_ddrescue_map
        from .jobs import progress
        if i["engine"] not in NATIVE_ENGINES:raise ImportDenied("Not a native image")
        prior_rows=self._ranges(i["id"])
        prior_map=self._current_map(i,prior_rows)
        if native_checkpoint.read_map(mp)!=prior_map:raise ImportDenied("Prior native map differs from committed checkpoint")
        prior=native_checkpoint.sha(prior_map)
        old=self._native_checkpoint(i)
        data=native_checkpoint.encode_map(i,parsed)
        parsed=parse_ddrescue_map(data.decode("ascii"),i["size"],sector=i["sector"])
        generation=1 if old is None else old["generation"]+1
        record=dict(image_id=i["id"],generation=generation,publish_state="pending",map_data=data,
                    map_sha256=native_checkpoint.sha(data),prior_map_sha256=prior,
                    range_sha256=native_checkpoint.binding(i,rows,parsed),image_device=i["device"],image_inode=i["inode"],
                    map_device=i["map_device"],map_inode=i["map_inode"],root_identity=i["root_identity"],size=i["size"],sector=i["sector"],
                    phase_position=parsed["phase"][0],phase_status=parsed["phase"][1],phase_pass=parsed["phase"][2])
        os.fsync(image)
        native_checkpoint.validate_files(i,rows,record,image,mp,authorized)
        native_checkpoint.validate_previous(prior_rows,rows,image,authorized)
        if not authorized() or native_checkpoint.read_map(mp)!=prior_map:raise ImportDenied("Native checkpoint permission or prior map changed")
        t=self._task(i["id"])
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            actual=conn.execute("SELECT generation,publish_state,map_sha256 FROM native_checkpoints WHERE image_id=?",(i["id"],)).fetchone()
            if (None if actual is None else tuple(actual))!=(None if old is None else (old["generation"],old["publish_state"],old["map_sha256"])):
                raise ImportDenied("Native checkpoint changed before journaling")
            self._native_checkpoint_grant(conn,t,i)
            conn.execute("UPDATE images SET hash=NULL WHERE id=?",(i["id"],))
            conn.execute("DELETE FROM image_ranges WHERE image_id=?",(i["id"],))
            conn.executemany("INSERT INTO image_ranges VALUES(?,?,?,?,?,?)",
                ((i["id"],r["offset"],r["bytes"],r["status"],r["attempts"],r["hash"]) for r in rows))
            fields=tuple(record)
            conn.execute("INSERT INTO native_checkpoints("+",".join(fields)+") VALUES("+",".join("?" for _ in fields)+") ON CONFLICT(image_id) DO UPDATE SET "+
                         ",".join(f"{field}=excluded.{field}" for field in fields[1:]),tuple(record.values()))
            n=sum(r["bytes"] for r in rows if r["status"]=="+")
            conn.execute("UPDATE archive_tasks SET bytes_done=? WHERE job_id=?",(n,i["id"]))
            progress(conn,i["id"],n,"native map checkpoint pending publication")
            self._event(conn,i["id"],"native-checkpoint",version+"; "+str(n)+" rescued bytes; map publication pending")

    def _native_checkpoint_grant(self,conn,t,i):
        self._terminal_grant(conn,t)
        running=conn.execute("""SELECT jobs.state,images.stop,connections.attached FROM jobs
            JOIN images ON images.job_id=jobs.id JOIN connections ON connections.id=jobs.connection_id
            WHERE jobs.id=?""",(i["id"],)).fetchone()
        if not running or tuple(running)!=("running",0,1):raise ImportDenied("Native checkpoint job or source not active")
        if conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(t["user_id"],t["connection_id"])).fetchone():
            raise ImportDenied("Native source revoked")
        if i["engine"]==reviewed_native.ENGINE and not conn.execute("SELECT 1 FROM source_grants WHERE user_id=? AND connection_id=?",(t["user_id"],t["connection_id"])).fetchone():
            raise ImportDenied("Native reviewed source grant revoked")

    def _publish_native_checkpoint(self,i,image,mp,authorized):
        record=self._native_checkpoint(i)
        if not record or record["publish_state"]!="pending":return
        self._check_map(mp,i,allow_pending=True)
        if not authorized():raise ImportDenied("Native checkpoint publication permission revoked")
        native_checkpoint.validate_files(i,self._ranges(i["id"]),record,image,mp,authorized)
        if not authorized():raise ImportDenied("Native checkpoint publication permission revoked")
        current=native_checkpoint.sha(native_checkpoint.read_map(mp))
        if current==record["prior_map_sha256"] and current!=record["map_sha256"]:
            write_all(mp,record["map_data"]);os.ftruncate(mp,len(record["map_data"]))
        elif current!=record["map_sha256"]:
            raise ImportDenied("Pending native map changed before publication")
        os.fsync(mp)
        if native_checkpoint.read_map(mp)!=record["map_data"] or not authorized():raise ImportDenied("Native checkpoint publication not verified")
        t=self._task(i["id"])
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._native_checkpoint_grant(conn,t,i)
            if conn.execute("UPDATE native_checkpoints SET publish_state='committed' WHERE image_id=? AND generation=? AND publish_state='pending' AND map_sha256=?",
                            (i["id"],record["generation"],record["map_sha256"])).rowcount!=1:
                raise ImportDenied("Native checkpoint changed before publication commit")
            self._event(conn,i["id"],"native-map-published","Exact native map checkpoint published")

    def _check_source(self,t,i,lease,needed=0):
        from .jobs import checkpoint
        checkpoint(self.db,t["id"])
        self.adapter.assert_active(t["connection_id"],lease)
        current=self.image(t["user_id"],i["id"])
        if current["stop"]:raise ImportDenied("Stopped at a safe checkpoint")
        with self._output(self._task(t["id"])) as fd:
            with self.db.connect() as conn:self._capacity(conn,fd,needed,t["id"])
            if current["inode"] is not None:
                self._capture_paths(fd,current)

    def _capture_paths(self,folder,i,expected=None):
        """Check reachable image and map, not merely previously opened descriptors."""
        with contextlib.ExitStack() as stack:
            image=self._regular(folder,IMAGE_NAME,(i["device"],i["inode"]))
            stack.callback(os.close,image)
            mp=self._regular(folder,MAP_NAME,(i["map_device"],i["map_inode"]))
            stack.callback(os.close,mp)
            if os.fstat(image).st_size!=i["size"]:raise ImportDenied("Reachable image size changed")
            if expected is not None:
                from .jobs import checkpoint
                def check():
                    checkpoint(self.db,i["id"])
                    with self._output(self._task(i["id"])) as reachable:
                        for name,fd in ((IMAGE_NAME,image),(MAP_NAME,mp)):
                            fresh=self._regular(reachable,name,identity(fd));os.close(fresh)
                stamps=(publication_stamp(image),publication_stamp(mp))
                self._check_map(mp,i)
                record=self._native_checkpoint(i)
                if record:
                    def authorized():check();return True
                    native_checkpoint.validate_files(i,self._ranges(i["id"]),record,image,mp,authorized)
                chunks = None
                if i["size"]>native_reader.MAX_IMAGE:
                    actual,chunks = verified_capture(image,check)
                else:
                    actual = digest_fd(image,check)
                if actual!=expected:raise ImportDenied("Reachable image checksum changed")
                # Map can change while the image is being hashed.
                self._check_map(mp,i)
                check()
                final=(publication_stamp(image),publication_stamp(mp))
                if final!=stamps:
                    fields=("device","inode","size","mtime","ctime","mode","links")
                    changed=[label+"."+field for label,before,after in zip(("image","map"),stamps,final)
                             for field,a,b in zip(fields,before,after) if a!=b]
                    raise ImportDenied("Reachable image or map changed during verification: "+", ".join(changed))

                return chunks

    def _open_capture(self,folder,i,check=lambda:None):
        if i["inode"] is None:
            image=self._regular(folder,IMAGE_NAME,write=True,new=True)
            try:mp=self._regular(folder,MAP_NAME,write=True,new=True)
            except BaseException:os.close(image);raise
            try:
                os.ftruncate(image,i["size"]);os.fsync(image)
                self._sync_map(mp,i);os.fsync(folder)
                with self.db.connect() as conn:
                    conn.execute("UPDATE images SET device=?,inode=?,map_device=?,map_inode=? WHERE id=?",(*identity(image),*identity(mp),i["id"]))
                return image,mp
            except BaseException:os.close(image);os.close(mp);raise
        image=self._regular(folder,IMAGE_NAME,(i["device"],i["inode"]),write=True)
        try:
            mp=self._regular(folder,MAP_NAME,(i["map_device"],i["map_inode"]),write=True)
            try:
                self._check_map(mp,i,allow_pending=True)
                if os.fstat(image).st_size!=i["size"]:raise ImportDenied("Image size changed")
                last_check=0.0
                def check_hash():
                    nonlocal last_check
                    now=time.monotonic()
                    if now-last_check>=.05:check();last_check=now
                check()
                if i["hash"] and digest_fd(image,check_hash)[1]!=i["hash"]:raise ImportDenied("Retained image checksum changed")
                for r in self._ranges(i["id"]):
                    if r["status"]=="+":
                        check_hash()
                        if hashlib.sha256(os.pread(image,r["bytes"],r["offset"])).hexdigest()!=r["hash"]:
                            raise ImportDenied("Retained readable range checksum changed")
                check()
                return image,mp
            except BaseException:os.close(mp);raise
        except BaseException:os.close(image);raise

    def _capture_range(self,t,i,image,mp,lease,r):
        self._check_source(t,i,lease,r["bytes"])
        status="+";digest=None
        try:
            data=self.adapter.read_raw(t["connection_id"],lease,r["offset"],r["bytes"])
            if len(data)!=r["bytes"]:raise OSError(errno.EIO,"Short source read")
        except OSError as exc:
            if exc.errno!=errno.EIO:raise
            status="-"
        if status=="+":
            self._check_source(t,i,lease,r["bytes"])
            write_all(image,data,r["offset"]);os.fsync(image)
            digest=hashlib.sha256(data).hexdigest()
        with self.db.connect() as conn:
            conn.execute("UPDATE image_ranges SET status=?,hash=?,attempts=attempts+1 WHERE image_id=? AND offset=?",
                         (status,digest,i["id"],r["offset"]))
            conn.execute("UPDATE archive_tasks SET bytes_done=(SELECT COALESCE(SUM(bytes),0) FROM image_ranges WHERE image_id=? AND status='+') WHERE job_id=?",(i["id"],t["id"]))
        self._sync_map(mp,i)
        with self.db.connect() as conn:
            from .jobs import progress
            progress(conn,t["id"],conn.execute("SELECT bytes_done FROM archive_tasks WHERE job_id=?",(t["id"],)).fetchone()[0],"acquiring sectors")

    def _split_bad(self,i,mp):
        with self.db.connect() as conn:
            for r in conn.execute("SELECT * FROM image_ranges WHERE image_id=? AND status='-' AND bytes>?",(i["id"],i["sector"])).fetchall():
                conn.execute("DELETE FROM image_ranges WHERE image_id=? AND offset=?",(i["id"],r["offset"]))
                conn.executemany("INSERT INTO image_ranges VALUES(?,?,?,'-',?,NULL)",
                    ((i["id"],o,i["sector"],r["attempts"]) for o in range(r["offset"],r["offset"]+r["bytes"],i["sector"])))
        self._sync_map(mp,i)

    def _terminal_grant(self,conn,t):
        storage.require_grant_snapshot(conn,t["user_id"],t["root_id"],t["root_identity"])
        request=conn.execute("SELECT request FROM job_controls WHERE job_id=?",(t["id"],)).fetchone()
        if request and request[0]:raise ImportDenied("Operator "+request[0]+" requested; stopped at a checkpoint")
        if t["operation"]=="image" and conn.execute("SELECT 1 FROM images WHERE job_id=? AND stop=1",(t["id"],)).fetchone():
            raise ImportDenied("Operator stop requested; terminal publication withheld")
        if t["operation"]=="image" and isinstance(self.adapter,(ReviewedImageAdapter,ReviewedImageRouter)):
            self._reviewed_adapter(t["connection_id"]).authorize_checkpoint(conn)

    def _finish_transaction(self,conn,j,state,detail):
        from .jobs import finish_state
        state,detail=finish_state(conn,j,state,detail)
        conn.execute("UPDATE jobs SET state=?,detail=? WHERE id=?",(state,detail,j))
        conn.execute("DELETE FROM reservations WHERE job_id=?",(j,))
        self._event(conn,j,state,detail)
        if state=="cancelled":
            conn.execute("UPDATE images SET status='cancelled' WHERE job_id=?",(j,))
        conn.execute("UPDATE images SET chain_state=? WHERE chain_job=?",("recovery "+state,j))
        return state

    def _finish(self,j,state,detail):
        with self.db.connect() as conn:
            return self._finish_transaction(conn,j,state,detail)

    def run_image(self,j):
        chunks = None
        with self.db.connect() as conn:
            changed=conn.execute("UPDATE jobs SET state='running',detail='Acquiring sectors' WHERE id=? AND state='queued'",(j,)).rowcount
            if changed:conn.execute("UPDATE images SET status='running' WHERE id=?",(j,))
        if not changed:return
        t=self._task(j);i=self.image(t["user_id"],j)
        lease=None;state="interrupted";status="interrupted";detail="Acquisition interrupted";digest=None;protected=False;released=False
        try:
            from .jobs import checkpoint,stage
            checkpoint(self.db,j)
            c,info=self._source(t["user_id"],t["connection_id"])
            from .jobs import require_source_clear
            with self.db.connect() as conn:require_source_clear(conn,c.device)
            if (c.medium,c.fingerprint,info["fingerprint"],info["size"],info["sector"])!=(i["medium"],i["source_fingerprint"],i["fingerprint"],i["size"],i["sector"]):
                raise ImportDenied("Source identity or geometry changed")
            selection=json.loads(t["selection"] or "null")
            if selection!=(list(info["capture_domain"]) if info.get("capture_domain") is not None else None):
                raise ImportDenied("Acquisition domain differs from independent review")
            with self.db.connect() as conn:self._require_selected_policy(conn,t,i)
            if i["stop"]:raise ImportDenied("Stopped before acquiring source")
            with self._parent(t) as fd:
                with self.db.connect() as conn:self._capacity(conn,fd,t["byte_budget"],j)
            if i["engine"]==reviewed_native.ENGINE:
                def destination():
                    checkpoint(self.db,j)
                    if self.image(t["user_id"],j)["stop"]:raise ImportDenied("Stopped before acquiring source")
                    with self._parent(t) as fd:
                        with self.db.connect() as conn:self._capacity(conn,fd,min(i["size"],reviewed_native.DOMAIN),j)
                    return True
                lease=self.adapter.open_reviewed_image(t,i,destination)
            else:lease=self.adapter.open_readonly(c.id,t["user_id"])
            stage(self.db,j,"acquiring sectors")
            with self._output(t,create=True) as folder:
                resume_check=(lambda:self._check_source(t,i,lease)) if i["engine"]==reviewed_native.ENGINE else lambda:None
                image,mp=self._open_capture(folder,i,resume_check)
                try:
                    if i["engine"] in NATIVE_ENGINES:
                        reviewed=i["engine"]==reviewed_native.ENGINE
                        if reviewed and i["inode"] is not None:self.adapter.validate_resume(t,i,image,mp,check=resume_check)
                        stage(self.db,j,"running GNU ddrescue on reviewed disposable descriptor" if reviewed else "running GNU ddrescue on sealed demo medium")
                        def authorized():
                            self._check_source(t,i,lease,min(i["size"],reviewed_native.DOMAIN) if reviewed else 0)
                            return True
                        def claim_retry():
                            return authorized() and self._claim_native_retry(j)
                        def claim_copy(offset,length):
                            return authorized() and self._claim_native_copy(j,offset,length)
                        # A pending publication may be reconciled only after
                        # the retained files have passed fresh resume review.
                        current=self.image(t["user_id"],j)
                        self._publish_native_checkpoint(current,image,mp,authorized)
                        # Any prior terminal whole-file hash was verified by
                        # _open_capture. Clear it before a new native write,
                        # retaining the per-range checkpoint hashes instead.
                        with self.db.connect() as conn:
                            conn.execute("UPDATE images SET hash=NULL WHERE id=? AND status='running'",(j,))
                        prior=self._ranges(j)
                        current_map=self._current_map(current,prior)
                        capture=(self.adapter.capture_native(c.id,lease,i,image,current_map,prior,authorized,claim_retry,claim_copy) if reviewed else
                                 native_acquisition.capture(i,image,current_map,authorized,claim_retry,claim_copy))
                        for rows,version,parsed in capture:
                            self._check_source(t,i,lease)
                            self._stage_native_checkpoint(current,image,mp,rows,parsed,version,authorized)
                            self._publish_native_checkpoint(current,image,mp,authorized)
                    else:
                        for r in self._ranges(j):
                            if r["status"]=="?":self._capture_range(t,i,image,mp,lease,r)
                        # No retry until every initially accessible range has been attempted.
                        for attempt in range(1,i["retries"]+1):
                            if not any(r["status"]=="-" and r["attempts"]<=attempt for r in self._ranges(j)):continue
                            self._check_source(t,i,lease)
                            self._split_bad(i,mp)
                            for r in self._ranges(j):
                                if r["status"]=="-" and r["attempts"]<=attempt:self._capture_range(t,i,image,mp,lease,r)
                    cv=coverage(self._ranges(j),i["size"])
                    self._check_source(t,i,lease)
                    os.fsync(image);self._check_map(mp,self.image(t["user_id"],j))
                    stage(self.db,j,"verifying saved image")
                    if i["engine"]==reviewed_native.ENGINE and (selection is not None or i["size"]>reviewed_native.MAX_SIZE):
                        # Keep the independent source and target authorization
                        # live during a possibly multi-GiB logical hash.
                        last_check=0.0
                        def check_hash():
                            nonlocal last_check
                            now=time.monotonic()
                            if now-last_check>=.05:
                                self._check_source(t,i,lease)
                                last_check=now
                        n,digest=digest_fd(image,check_hash)
                    else:n,digest=digest_fd(image)
                    checkpoint(self.db,j)
                    self._check_source(t,i,lease)
                    if n!=i["size"]:raise ImportDenied("Saved image size mismatch")
                    if cv["readable_bytes"]==i["size"]:
                        if digest!=i["fingerprint"]:raise ImportDenied("Trusted source and image checksum mismatch")
                        os.fchmod(image,0o400);os.fchmod(mp,0o400);os.fsync(image);os.fsync(mp);os.fsync(folder)
                        protected=True;status="complete";state="completed";detail="Full coverage and saved SHA-256 verified"+("; GNU ddrescue executed on sealed demo medium" if i["engine"]==native_acquisition.ENGINE else "; GNU ddrescue executed on reviewed disposable descriptor" if i["engine"]==reviewed_native.ENGINE else "")
                    else:
                        status="partial";detail="Partial coverage; missing ranges are not genuine zeros"
                        if selection is not None:
                            rows=self._ranges(j)
                            rescued=native_acquisition.scope_readable([(r["offset"],r["bytes"],r["status"]) for r in rows],selection)
                            if rescued==selection[1]:
                                state="completed"
                                detail="Selected byte domain fully rescued; whole medium incomplete; excluded bytes are not genuine zeros"
                except BaseException:
                    # A displaced or revoked output is not a trusted digest baseline.
                    # Never perform a second source read after failure.
                    if i["engine"]!=reviewed_native.ENGINE:
                        try:
                            with self._output(self._task(j)) as reachable:
                                reopened=self._regular(reachable,IMAGE_NAME,identity(image))
                                try:os.fsync(image);_,digest=digest_fd(reopened)
                                finally:os.close(reopened)
                        except (OSError,ImportDenied,storage.StorageDenied):
                            digest=None
                    else:
                        # Preserve the last committed checkpoint; do not read
                        # a revoked destination to make a new trusted baseline.
                        try:os.fsync(image)
                        except OSError:pass
                    raise
                finally:os.close(image);os.close(mp)
        except Exception as exc:
            detail=str(exc)
        finally:
            try:
                if lease is not None:
                    self.adapter.close(t["connection_id"],lease)
                    released=True
            except Exception:
                state="interrupted";status="interrupted";protected=False;detail="Worker source release could not be confirmed"
                from .jobs import quarantine_source
                quarantine_source(self.db,t["connection_id"],detail)
            if status in ("complete","partial"):
                try:
                    with self._output(self._task(j)) as reachable:
                        chunks = self._capture_paths(reachable,self.image(t["user_id"],j),(i["size"],digest))
                    with self._output(self._task(j)) as reachable:
                        self._capture_paths(reachable,self.image(t["user_id"],j))
                except Exception as exc:
                    state="interrupted";status="interrupted";protected=False;detail=str(exc)
            with self.db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if status in ("complete","partial"):
                    try:self._terminal_grant(conn,t)
                    except (ImportDenied,storage.StorageDenied,SourceDenied) as exc:
                        state="interrupted";status="interrupted";protected=False;detail=str(exc)
                # A bad map, unconfirmed release, revoked final approval or
                # replaced file is not accepted as a fresh baseline.
                if i["engine"]==reviewed_native.ENGINE and status not in ("complete","partial"):digest=None
                conn.execute("UPDATE images SET status=?,hash=CASE WHEN ? THEN ? ELSE COALESCE(?,hash) END,protected=?,chain_state=CASE WHEN chain IS NULL THEN NULL WHEN ?='complete' THEN 'ready' ELSE 'review required' END WHERE id=?",
                    (status,int(i["engine"]==reviewed_native.ENGINE),digest,digest,int(protected),status,j))
                if status=="complete" and chunks is not None:
                    self._save_chunks(conn,i,digest,chunks)
                if released:self._event(conn,j,"image-source-released","Acquisition adapter confirmed source lease release")
                # Image and job completion must commit together. A process
                # interruption rolls both back, allowing restart reconciliation.
                self._finish_transaction(conn,j,state,detail)
        if status=="complete" and i["chain"]:
            try:self.continue_chain(i["user_id"],j,automatic=True)
            except (ImportDenied,storage.StorageDenied,SourceDenied,OSError) as exc:
                with self.db.connect() as conn:
                    conn.execute("UPDATE images SET chain_state=? WHERE id=? AND chain_job IS NULL",("review required: "+str(exc),j))

    def submit(self,j,**options):
        if self.imports.manager:return self.imports.manager.submit(j,**options)
        t=self._task(j)
        self.executor.submit(self.run_image if t["operation"]=="image" else self.run_catalog if t["operation"] in ("register","verify") else self.run_recovery,j)

    def stop(self,uid,j):
        i=self.image(uid,j)
        if not i["job_id"]:raise ImportDenied("Existing image has no acquisition job")
        with self.db.connect() as conn:
            if conn.execute("UPDATE images SET stop=1 WHERE id=? AND status IN ('queued','running')",(j,)).rowcount!=1:
                raise ImportDenied("Only active acquisition can stop")
        return {"stop_requested":True}

    def resume(self,uid,j,connection,retries,*,reviewed_attempt=None):
        i=self.image(uid,j);t=self._task(j)
        if retries not in range(MAX_RETRIES+1) or retries<i["retries"]:raise ImportDenied("Retry budget cannot decrease or exceed two")
        if t["state"]!="interrupted" or i["status"] not in ("interrupted","partial"):
            raise ImportDenied("Only interrupted or partial acquisition can resume")
        if i["status"]=="partial" and retries<=i["retries"]:
            raise ImportDenied("Partial image needs an explicit additional bounded retry pass")
        c,info=self._source(uid,connection)
        if (c.medium,c.fingerprint,info["fingerprint"],info["size"],info["sector"])!=(i["medium"],i["source_fingerprint"],i["fingerprint"],i["size"],i["sector"]):
            raise ImportDenied("Source identity or geometry changed")
        if json.loads(t["selection"] or "null")!=(list(info["capture_domain"]) if info.get("capture_domain") is not None else None):
            raise ImportDenied("Acquisition domain differs from independent resume review")
        with self.db.connect() as conn:self._require_selected_policy(conn,t,i)
        if i["engine"]==reviewed_native.ENGINE:
            adapter=self.adapter.for_connection(connection) if isinstance(self.adapter,ReviewedImageRouter) else self.adapter
            if not isinstance(adapter,ReviewedImageAdapter) or reviewed_attempt!=adapter.attempt.receipt or connection!=t["connection_id"] or i["inode"] is None:
                raise ImportDenied("Fresh private same-attachment resume review and retained output required")
        elif reviewed_attempt is not None:raise ImportDenied("Reviewed attempt is private qualification only")
        # Validate retained map and bytes before accepting a resumed job.
        if i["inode"] is not None:
            with self._output(t) as fd:
                def check():
                    if i["engine"]==reviewed_native.ENGINE:
                        self.adapter.validate_image_request(connection,uid,t["root_id"],decode(t["parent_parts"]),t["name"],j)
                        with self._output(self._task(j)) as reachable:self._capture_paths(reachable,i)
                image,mp=self._open_capture(fd,i,check)
                try:
                    if i["engine"]==reviewed_native.ENGINE:self.adapter.validate_resume(t,i,image,mp,check=check)
                finally:os.close(image);os.close(mp)
        with self._parent(t) as fd:
            with self.db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                current=conn.execute("""SELECT jobs.state,images.status,images.retries FROM jobs
                    JOIN images ON images.job_id=jobs.id WHERE jobs.id=?""",(j,)).fetchone()
                if not current or tuple(current)!=(t["state"],i["status"],i["retries"]):
                    raise ImportDenied("Job state changed")
                self._lock_source(conn,c);self._capacity(conn,fd,t["byte_budget"])
                if i["engine"]==reviewed_native.ENGINE:
                    reviewed_adapter=self._reviewed_adapter(connection)
                    reviewed_adapter.validate_destination_fd(json.loads(t["root_identity"]),fd)
                    reviewed_adapter.authorize_admission(conn,retries,info.get("capture_domain"),resume=True)
                if i["engine"] in NATIVE_ENGINES and not conn.execute(
                        "SELECT 1 FROM events WHERE job_id=? AND kind='native-retry-budget'",(j,)).fetchone():
                    self._event(conn,j,"native-retry-budget","Legacy job adopted into lifetime native retry accounting")
                    if current["retries"]:
                        self._event(conn,j,"native-retry-history-unknown","Prior native retry usage is unknown; further retry stages are disabled")
                if i["engine"] in NATIVE_ENGINES and i["status"]=="partial" and conn.execute(
                        "SELECT 1 FROM events WHERE job_id=? AND kind='native-retry-history-unknown'",(j,)).fetchone():
                    raise ImportDenied("Prior native retry history is unknown; further retry stages are unavailable")
                conn.execute("INSERT INTO reservations VALUES(?,?,?)",(j,t["root_id"],t["byte_budget"]))
                conn.execute("UPDATE jobs SET state='queued',connection_id=?,detail='Resume requested' WHERE id=?",(connection,j))
                conn.execute("UPDATE images SET status='queued',stop=0,retries=? WHERE id=?",(retries,j))
                self._event(conn,j,"queued","Source, map and destination checked for resume")
        return j

    def _file(self,uid,i):
        return self._image_file(uid,i)

    @contextlib.contextmanager
    def _saved_folder(self,uid,i):
        # A new independently authorized read may access the same physical
        # saved archive after regrant. Never use this helper for active writers.
        parts=decode(i["parts"])
        if i["job_id"]:
            t=self._task(i["job_id"])
            with storage.directory(self.db,uid,i["root_id"],parts[:-1]) as (g,parent):
                if not storage.same_archive_root(g,i["root_identity"]) or identity(parent)!=(t["parent_device"],t["parent_inode"]):
                    raise ImportDenied("Saved image parent replaced")
        with storage.directory(self.db,uid,i["root_id"],parts) as (g,folder):
            if not storage.same_archive_root(g,i["root_identity"]):raise ImportDenied("Image root authorization changed")
            if i["job_id"] and identity(folder)!=(t["output_device"],t["output_inode"]):
                raise ImportDenied("Image directory replaced")
            yield folder

    @contextlib.contextmanager
    def _image_file(self,uid,i):
        with self._saved_folder(uid,i) as folder:
            if not i["inode"]:raise ImportDenied("Image not initialized")
            fd=self._regular(folder,i["filename"],(i["device"],i["inode"]))
            try:
                if os.fstat(fd).st_size!=i["size"]:raise ImportDenied("Image size changed")
                yield fd
            finally:os.close(fd)

    def _saved_map(self,uid,i):
        with self._saved_folder(uid,i) as folder:
            mp=self._regular(folder,MAP_NAME,(i["map_device"],i["map_inode"]))
            try:self._check_map(mp,i)
            finally:os.close(mp)

    def register(self,uid,root,parts,filename,label,tags,sector=512):
        if sector not in (512,4096):raise ImportDenied("Choose 512 or 4096 byte logical sectors")
        if not filename.lower().endswith((".img",".raw",".dd")):raise ImportDenied("Only ordinary raw image files are supported")
        if not label.strip():raise ImportDenied("Give the image a name")
        j=uuid.uuid4().hex
        with storage.directory(self.db,uid,root,parts) as (g,folder):
            fd=self._regular(folder,filename)
            try:
                start=os.fstat(fd)
                if start.st_size>native_reader.MAX_IMAGE:raise ImportDenied("Use queued registration for large images")
                n,digest=digest_fd(fd);end=os.fstat(fd)
                if n<=0 or n%sector or n!=start.st_size or (start.st_mtime_ns,start.st_ctime_ns)!=(end.st_mtime_ns,end.st_ctime_ns):
                    raise ImportDenied("Raw file must be stable, nonempty and sector-aligned")
                with self.db.connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    storage.require_grant_snapshot(conn,uid,root,json.dumps(g,sort_keys=True))
                    if conn.execute("SELECT 1 FROM images WHERE device=? AND inode=?",identity(fd)).fetchone():raise ImportDenied("Image already indexed")
                    # An existing image must not be a mutable output managed by another task.
                    self.imports._path_conflict(conn,g,parts,filename,identity(folder))
                    conn.execute("""INSERT INTO images(id,user_id,root_id,parts,filename,label,size,sector,engine,status,
                        created,tags,hash,root_identity,device,inode) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (j,uid,root,encode(parts),filename,label,n,sector,"registered raw file","registered",time.time(),json.dumps(tags),digest,json.dumps(g,sort_keys=True),*identity(fd)))
            finally:os.close(fd)
        return j

    def _catalog_task(self,conn,j,uid,i,g,folder,mode):
        # Read-only catalog work reserves a queue slot, not output capacity.
        conn.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?)",
            (j,uid,None,g["id"],encode((*decode(i["parts"]),i["filename"])),mode,"queued",time.time(),"Awaiting read-only image worker"))
        conn.execute("""INSERT INTO archive_tasks(job_id,parent_device,parent_inode,root_identity,parent_parts,name,
                     image_id,mode,byte_budget) VALUES(?,?,?,?,?,?,?,?,0)""",
                     (j,*identity(folder),json.dumps(g,sort_keys=True),i["parts"],i["filename"],i["id"],mode))
        self._event(conn,j,"queued","Read-only image catalog task")

    def queue_register(self,uid,root,parts,filename,label,tags,sector=512,*,verified=None,capture=None):
        if sector not in (512,4096):raise ImportDenied("Choose 512 or 4096 byte logical sectors")
        if not filename.lower().endswith((".img",".raw",".dd")) or not label.strip():
            raise ImportDenied("Choose an ordinary raw image and a name")
        j=uuid.uuid4().hex;image=uuid.uuid4().hex
        with storage.directory(self.db,uid,root,parts) as (g,folder):
            fd=self._regular(folder,filename)
            try:
                st=os.fstat(fd)
                if st.st_size<=0 or st.st_size%sector:raise ImportDenied("Image must be nonempty and sector-aligned")
                with self.db.connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    old=conn.execute("SELECT * FROM images WHERE device=? AND inode=?",identity(fd)).fetchone()
                    if old:
                        if old["user_id"]!=uid or old["status"]!="index interrupted" or old["root_id"]!=root or old["parts"]!=encode(parts) or old["filename"]!=filename or old["size"]!=st.st_size or old["sector"]!=sector:
                            raise ImportDenied("Image already indexed or pending")
                        image=old["id"]
                        conn.execute("UPDATE images SET status='indexing',label=?,tags=? WHERE id=?",(label,json.dumps(tags),image))
                    else:
                        self.imports._path_conflict(conn,g,parts,filename,identity(folder))
                        conn.execute("""INSERT INTO images(id,user_id,root_id,parts,filename,label,size,sector,engine,status,
                            created,tags,root_identity,device,inode) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (image,uid,root,encode(parts),filename,label,st.st_size,sector,"registered raw file","indexing",
                             time.time(),json.dumps(tags),json.dumps(g,sort_keys=True),*identity(fd)))
                    i=dict(conn.execute("SELECT * FROM images WHERE id=?",(image,)).fetchone())
                    if verified is None:
                        self._catalog_task(conn,j,uid,i,g,folder,"register")
                    else:
                        digest,chunks,stamp=verified
                        storage.require_grant_snapshot(conn,uid,root,json.dumps(g,sort_keys=True))
                        if publication_stamp(fd)!=stamp:raise ImportDenied("The image changed after verification")
                        self._save_chunks(conn,i,digest,chunks)
                        conn.execute("UPDATE images SET status='registered',hash=?,engine='Xel verified USB capture' WHERE id=?",(digest,image))
                        if capture is not None:
                            from .managed_usb import coverage_map
                            spans=[dict(offset=o,bytes=n,status=s) for o,n,s in coverage_map(capture)]
                            cv=coverage(spans,i["size"])
                            if cv["unreadable_bytes"]!=capture["missing_bytes"]:raise ImportDenied("Inconsistent source coverage")
                            conn.executemany("INSERT INTO image_ranges VALUES(?,?,?,?,?,NULL)",
                                ((image,o,n,s,1 if s=='+' else 1+capture['retries']) for o,n,s in coverage_map(capture)))
                            conn.execute("UPDATE images SET source_fingerprint=?,label=?,engine=? WHERE id=?",
                                (capture['fingerprint'],label+' (partial)' if capture["missing_bytes"] else label,
                                 'Xel partial USB capture' if capture['missing_bytes'] else 'Xel verified USB capture',image))
                        j=None
            finally:os.close(fd)
        return j,image

    def queue_verify(self,uid,image):
        i=self.image(uid,image)
        if i["status"] not in ("complete","partial","interrupted","registered") or not i["hash"]:
            raise ImportDenied("No saved digest to verify")
        j=uuid.uuid4().hex
        with storage.directory(self.db,uid,i["root_id"],decode(i["parts"])) as (g,folder):
            with self._file(uid,i):
                with self.db.connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    self._catalog_task(conn,j,uid,i,g,folder,"verify")
        return j

    def _catalog_hash(self,t,i):
        from .jobs import checkpoint,progress
        uid=t["user_id"];j=t["id"]
        with self._parent(t),self._file(uid,i) as fd:
            start=publication_stamp(fd);h=hashlib.sha256();chunks=bytearray()
            manifest=(os.environ.get("XEL_MANAGED_USB")=="1" or native_reader.MAX_IMAGE<i["size"]) and i["size"]<=verified_image.MAX_SIZE
            step=verified_image.CHUNK if manifest else 1048576
            from concurrent.futures import ThreadPoolExecutor
            from . import performance
            feedback=performance.Overlap()
            # Executors start their thread lazily. A change to the live quota
            # can both release and restore overlap without restarting the job.
            with (ThreadPoolExecutor(1,thread_name_prefix="xel-index") if manifest else contextlib.nullcontext()) as pool:
                for offset in range(0,i["size"],step):
                    started=time.monotonic()
                    checkpoint(self.db,j)
                    with self._parent(t),self._file(uid,i):pass
                    block=os.pread(fd,min(step,i["size"]-offset),offset)
                    if len(block)!=min(step,i["size"]-offset):raise ImportDenied("Saved file truncated")
                    allowed=pool is not None and performance.overlap_available(self.db)
                    proof=pool.submit(hashlib.sha256,block) if allowed and feedback.parallel else None
                    h.update(block)
                    if manifest:chunks.extend((proof.result() if proof else hashlib.sha256(block)).digest())
                    with self.db.connect() as conn:
                        conn.execute("UPDATE archive_tasks SET bytes_done=? WHERE job_id=?",(offset+len(block),j))
                        progress(conn,j,offset+len(block),"hashing saved image")
                    if allowed:feedback.record(len(block),time.monotonic()-started)
            checkpoint(self.db,j)
            with self._parent(t),self._file(uid,i):pass
            end=publication_stamp(fd)
            if start!=end:raise ImportDenied("Image changed during hashing")
            return h.hexdigest(),bytes(chunks) if manifest else None,end

    def _save_chunks(self,conn,i,digest,chunks):
        if chunks is None:return
        if len(chunks)!=verified_image.manifest_length(i["size"]):raise ImportDenied("Chunk manifest length mismatch")
        conn.execute("""INSERT INTO verified_chunks VALUES(?,?,?,?,?,?)
             ON CONFLICT(image_id) DO UPDATE SET size=excluded.size,sha256=excluded.sha256,
             chunk_size=excluded.chunk_size,digests=excluded.digests,created=excluded.created""",
             (i["id"],i["size"],digest,verified_image.CHUNK,chunks,time.time()))

    def _chunks(self,i,*,load=True):
        with self.db.connect() as conn:
            row=conn.execute("SELECT "+("digests" if load else "length(digests)")+" FROM verified_chunks WHERE image_id=? AND size=? AND sha256=? AND chunk_size=? AND length(digests)=?",
               (i["id"],i["size"],i["hash"],verified_image.CHUNK,verified_image.manifest_length(i["size"]))).fetchone()
        return row[0] if row else None

    def run_catalog(self,j):
        with self.db.connect() as conn:
            changed=conn.execute("UPDATE jobs SET state='running',detail='Hashing saved image' WHERE id=? AND state='queued'",(j,)).rowcount
        if not changed:return
        t=self._task(j);i=self.image(t["user_id"],t["image_id"])
        state="interrupted";detail="Catalog operation interrupted"
        digest=chunks=None
        try:
            from .jobs import checkpoint
            digest,chunks,stamp=self._catalog_hash(t,i)
            checkpoint(self.db,j)
            if t["mode"]=="register":
                detail="Saved raw image indexed; original source coverage unknown";state="completed"
            else:
                map_ok=True
                if i["job_id"]:
                    try:self._saved_map(t["user_id"],i)
                    except (ImportDenied,storage.StorageDenied,OSError):map_ok=False
                state="completed" if digest==i["hash"] and map_ok else "failed"
                detail=("Saved SHA-256 matches" if digest==i["hash"] else "Saved SHA-256 mismatch")+"; "+("map matches" if i["job_id"] and map_ok else "map mismatch" if i["job_id"] else "original coverage unknown")
            with self._parent(t),self._file(t["user_id"],i) as fd:
                if publication_stamp(fd)!=stamp:raise ImportDenied("Saved image changed after hashing")
        except Exception as exc:state="interrupted";detail=str(exc)
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if state in ("completed","failed"):
                try:self._terminal_grant(conn,t)
                except (ImportDenied,storage.StorageDenied) as exc:state="interrupted";detail=str(exc)
            if t["mode"]=="register":
                if state=="completed":
                    if conn.execute("UPDATE images SET status='registered',hash=? WHERE id=? AND status='indexing'",(digest,i["id"])).rowcount!=1:
                        state="interrupted";detail="Registration state changed"
                    else:self._save_chunks(conn,i,digest,chunks)
                if state!="completed":
                    conn.execute("UPDATE images SET status='index interrupted' WHERE id=? AND status='indexing'",(i["id"],))
            elif state in ("completed","failed"):
                if state=="completed":self._save_chunks(conn,i,digest,chunks)
                self._event(conn,j,"digest",digest)
            self._finish_transaction(conn,j,state,detail)

    def tag(self,uid,i,tags):
        record=self.image(uid,i);storage.granted_root(self.db,uid,record["root_id"])
        with self.db.connect() as conn:conn.execute("UPDATE images SET tags=? WHERE id=?",(json.dumps(tags),i))

    def library(self,uid,query=""):
        with self.db.connect() as conn:rows=[dict(r) for r in conn.execute("SELECT * FROM images WHERE user_id=? AND status!='deleted' AND status NOT LIKE 'unlisted:%' ORDER BY created DESC",(uid,))]
        result=[]
        confined=native_recovery.available()
        unearth_available=confined and unearth_recovery.available()
        for i in rows:
            try:storage.granted_root(self.db,uid,i["root_id"])
            except storage.StorageDenied:continue
            summary=self.summary(i)
            summary["availability"]=self._availability(i)
            if i["status"]=="indexing":
                with self.db.connect() as conn:
                    tick=conn.execute("""SELECT a.bytes_done,c.speed,c.progress_at FROM archive_tasks a
                        JOIN job_controls c ON c.job_id=a.job_id JOIN jobs j ON j.id=a.job_id
                        WHERE a.image_id=? AND a.mode='register' AND j.state IN ('running','queued')
                        ORDER BY j.created DESC LIMIT 1""",(i["id"],)).fetchone()
                if tick:
                    summary["indexed"]=tick[0]
                    summary["index_speed"]=tick[1] if tick[2] and time.time()-tick[2]<5 else None
            summary["native_recovery_available"]=(confined and i["sector"]==512 and
                (i["size"]<=native_reader.MAX_IMAGE or self._chunks(i,load=False) is not None))
            summary["unearth_candidate_available"]=(confined and i["sector"]==512 and i["size"]<=verified_image.MAX_SIZE
                and (i["size"]<=native_reader.MAX_IMAGE or self._chunks(i,load=False) is not None)
                and unearth_available)
            if i["chain"] and not i["chain_job"]:
                with self.db.connect() as conn:
                    summary["chain_release_confirmed"]=bool(conn.execute(
                        "SELECT 1 FROM events WHERE job_id=? AND kind='image-source-released'",(i["job_id"],)).fetchone())
            haystack=" ".join(str(summary[k]) for k in ("label","medium","original_device","status","tags","location","root_label","created","date"))
            if query.casefold() in haystack.casefold():result.append(summary)
        return result

    def _reported_coverage(self,i,rows,record):
        """Only published journal data can describe native readable coverage."""
        if i["engine"] in NATIVE_ENGINES:
            if record is None:
                if any(r["status"]!="?" for r in rows):return None
            else:
                if record["publish_state"]!="committed":return None
                try:native_checkpoint.validate_record(i,rows,record)
                except ImportDenied:return None
        try:return coverage(rows,i["size"])
        except ImportDenied:return None

    def _reported_map_matches(self,uid,i,data):
        """Read only the already authorized, pinned saved map."""
        try:
            with self._saved_folder(uid,i) as folder:
                mp=self._regular(folder,MAP_NAME,(i["map_device"],i["map_inode"]))
                try:return native_checkpoint.read_map(mp)==data
                finally:os.close(mp)
        except (ImportDenied,storage.StorageDenied,OSError):return False

    def summary(self,i,*,report_view=None):
        if report_view is not None:
            cv,public_hash=report_view
        elif i["job_id"]:
            with self.db.connect() as conn:
                conn.execute("BEGIN")
                i=dict(conn.execute("SELECT * FROM images WHERE id=? AND user_id=?",(i["id"],i["user_id"])).fetchone())
                rows=[dict(r) for r in conn.execute("SELECT * FROM image_ranges WHERE image_id=? ORDER BY offset",(i["id"],))]
                record=conn.execute("SELECT * FROM native_checkpoints WHERE image_id=?",(i["id"],)).fetchone()
                cv=self._reported_coverage(i,rows,record)
            if cv is not None and record is not None and not self._reported_map_matches(i["user_id"],i,record["map_data"]):
                cv=None
            public_hash=i["hash"] if cv is not None else None
        else:
            cv,public_hash=None,i["hash"]
            if i["engine"]=="Xel verified USB capture" and public_hash and i["status"]=="registered":
                cv=dict(readable_bytes=i["size"],untried_bytes=0,unreadable_bytes=0,size=i["size"])
            elif i["engine"]=="Xel partial USB capture" and public_hash and i["status"]=="registered":
                cv=self._reported_coverage(i,self._ranges(i["id"]),None)
        with self.db.connect() as conn:
            linked=[dict(r) for r in conn.execute("""SELECT jobs.id,operation,state,detail FROM jobs JOIN archive_tasks ON id=job_id
                WHERE image_id=? AND id<>? AND jobs.user_id=?
                AND root_id IN (SELECT root_id FROM root_grants WHERE user_id=?)
                AND root_id NOT IN (SELECT root_id FROM root_review)
                ORDER BY jobs.created DESC""",(i["id"],i["id"],i["user_id"],i["user_id"]))]
            device=conn.execute("SELECT label FROM media WHERE id=?",(i["medium"],)).fetchone()
            root=conn.execute("SELECT label FROM roots WHERE id=?",(i["root_id"],)).fetchone()
            session=conn.execute("SELECT updated FROM recovery_scans WHERE image_id=? AND digest=?",(i["id"],i["hash"])).fetchone()
        return {"scan_updated":session[0] if session else None,"id":i["id"],"job":i["job_id"],"label":i["label"],"medium":i["medium"],"original_device":device[0] if device else None,"root_label":root[0] if root else i["root_id"],"status":i["status"],"size":i["size"],"sector":i["sector"],"created":i["created"],
                "date":time.strftime("%Y-%m-%d",time.gmtime(i["created"])),"tags":json.loads(i["tags"]),"sha256":public_hash,"engine":i["engine"],
                "location":[i["root_id"],*decode(i["parts"]),i["filename"]],"coverage":cv,"protected_mode":bool(i["protected"]),
                "protection_note":"Read-only mode set at finalization; not a verified immutable snapshot or hold" if i["protected"] else "Not immutable",
                "retry_passes":i["retries"],"chain":i["chain"],"chain_state":i["chain_state"],"chain_job":i["chain_job"],"recovery_runs":linked}

    def report(self,uid,j):
        t=self._task(j)
        if t["user_id"]!=uid:raise ImportDenied("Archive task is not authorized")
        storage.granted_root(self.db,uid,t["root_id"])
        i=self.image(uid,t["image_id"])
        storage.granted_root(self.db,uid,i["root_id"])
        with self.db.connect() as conn:
            conn.execute("BEGIN")
            t=dict(conn.execute("SELECT jobs.*,archive_tasks.* FROM jobs JOIN archive_tasks ON id=job_id WHERE id=? AND user_id=?",(j,uid)).fetchone())
            i=dict(conn.execute("SELECT * FROM images WHERE id=? AND user_id=?",(i["id"],uid)).fetchone())
            if t["operation"]=="image":self._require_selected_policy(conn,t,i)
            entries=[dict(r) for r in conn.execute("SELECT * FROM recovery_entries WHERE job_id=? ORDER BY path",(j,))]
            events=[dict(r) for r in conn.execute("SELECT kind,detail,created FROM events WHERE job_id=? ORDER BY id",(j,))]
            ranges=[dict(r) for r in conn.execute("SELECT * FROM image_ranges WHERE image_id=? ORDER BY offset",(i["id"],))] if t["operation"]=="image" else []
            record=conn.execute("SELECT * FROM native_checkpoints WHERE image_id=?",(i["id"],)).fetchone() if t["operation"]=="image" and i["engine"] in NATIVE_ENGINES else None
            acquisition_release=(bool(conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='image-source-released'",(i["job_id"],)).fetchone()) if i["job_id"] else None)
        for e in entries:e["path"]=list(decode(e["path"]))
        allocated=None
        native_retries=None;native_copy_domains=None;native_map_checkpoint=None;capture_domain=None
        report_view=None;bytes_done=t["bytes_done"]
        if t["operation"]=="image":
            selection=json.loads(t["selection"] or "null")
            if selection is not None:
                start,length=reviewed_native.capture_scope(i["size"],i["sector"],selection)
                rescued=native_acquisition.scope_readable([(r["offset"],r["bytes"],r["status"]) for r in ranges],(start,length))
                capture_domain={"offset":start,"bytes":length,"readable_bytes":rescued,"excluded_bytes":i["size"]-length}
            if i["status"] in ("complete","partial"):
                try:
                    with self._file(uid,i) as fd:allocated=os.fstat(fd).st_blocks*512
                except (ImportDenied,storage.StorageDenied,OSError):
                    pass
            if i["engine"] in NATIVE_ENGINES:
                kinds=[event["kind"] for event in events]
                if any(event["kind"]=="native-copy-policy" and event["detail"]==native_copy_policy(i["engine"],selection,i["size"]) for event in events):
                    native_copy_domains=kinds.count("native-copy-reserved")
                if "native-retry-budget" in kinds and "native-retry-history-unknown" not in kinds:
                    native_retries=kinds.count("native-retry-reserved")
                if record:
                    try:
                        from .tool_engines import parse_ddrescue_map
                        data=native_checkpoint.validate_record(i,ranges,record)
                        parsed=parse_ddrescue_map(data.decode("ascii"),i["size"],sector=i["sector"])
                        native_map_checkpoint={"publication":record["publish_state"],"generation":record["generation"],
                                               "phase":list(parsed["phase"]),"status_bytes":parsed["status_bytes"]}
                    except ImportDenied:native_map_checkpoint={"publication":"invalid"}
                else:native_map_checkpoint={"publication":"unknown"}
                # Check the on-disk map against the same journal snapshot.
                # A concurrent publication may temporarily fail this check;
                # withhold coverage rather than promote unverified bytes.
                if native_map_checkpoint["publication"]=="committed":
                    if self._reported_map_matches(uid,i,data):native_map_checkpoint["map_file_matches"]=True
                    else:native_map_checkpoint={"publication":"invalid"}
                cv=self._reported_coverage(i,ranges,record)
                if native_map_checkpoint["publication"] in ("pending","invalid") or cv is None:
                    if capture_domain is not None:capture_domain["readable_bytes"]=None
                    ranges=[];bytes_done=None;report_view=(None,None)
                else:
                    bytes_done=cv["readable_bytes"]
                    if capture_domain is not None:bytes_done=capture_domain["readable_bytes"]
                    report_view=(cv,i["hash"])
        image_summary=self.summary(i,report_view=report_view)
        image_summary["availability"]=self._availability(i)
        return {"id":j,"state":t["state"],"detail":t["detail"],"operation":t["operation"],"image":image_summary,
                "ranges":ranges,
                "parent_job":t["parent_job"],
                "acquisition_job":i["job_id"],
                "acquisition_release_recorded":acquisition_release,
                "retry_of":json.loads(t["selection"]).get("retry_of") if t["operation"]=="recovery" else None,
                "recovery_engine":(json.loads(t["selection"]).get("scan_provenance") or {}).get("engine") if t["operation"]=="recovery" else None,
                "recovery_domain":(json.loads(t["selection"]).get("scan_provenance") or {}).get("domain") if t["operation"]=="recovery" else None,
                "recovery_source_revision":(json.loads(t["selection"]).get("scan_provenance") or {}).get("revision") if t["operation"]=="recovery" else None,
                "recovery_candidate_policy":(json.loads(t["selection"]).get("scan_provenance") or {}).get("policy") if t["operation"]=="recovery" else None,
                "recovery_inspection_opt_in":(json.loads(t["selection"]).get("scan_provenance") or {}).get("inspection") if t["operation"]=="recovery" else None,
                "recovery_candidate_methods":(json.loads(t["selection"]).get("scan_provenance") or {}).get("methods") if t["operation"]=="recovery" else None,
                "recovery_provenance":({"extract":"allocated tree","metadata":"deleted metadata candidate","deep":"reconstructed signature candidate","carve":(("unverified ext4 content-correlated candidate" if "content-correlated" in (json.loads(t["selection"]).get("scan_provenance") or {}).get("methods",[]) else "unverified ext4 named candidate") if (json.loads(t["selection"]).get("scan_provenance") or {}).get("domain")=="ext4" else "reconstructed signature candidate")}.get(t["mode"]) if t["operation"]=="recovery" else None),
                "destination":[t["root_id"],*decode(t["parent_parts"]),t["name"]],"entries":entries,"events":events,
                "bytes_done":bytes_done,"byte_budget":t["byte_budget"],"output_allocated_bytes":allocated,
                "capture_domain":capture_domain,"native_retry_passes_reserved":native_retries,"native_copy_domains_reserved":native_copy_domains,"native_map_checkpoint":native_map_checkpoint}

    def verify(self,uid,j):
        i=self.image(uid,j)
        if i["status"] not in ("complete","partial","interrupted","registered") or not i["hash"]:raise ImportDenied("No saved digest to verify")
        if i["size"]>native_reader.MAX_IMAGE:raise ImportDenied("Use queued verification for large images")
        with self._file(uid,i) as fd:
            n,digest=digest_fd(fd);read_only=not bool(os.fstat(fd).st_mode&0o222)
        map_matches=None
        if i["job_id"]:
            try:
                self._saved_map(uid,i)
                map_matches=True
            except (ImportDenied,storage.StorageDenied,OSError):map_matches=False
        return {"matches":n==i["size"] and digest==i["hash"],"sha256":digest,"coverage":self.summary(i)["coverage"],
                "map_matches":map_matches,"local_read_only_mode":read_only}

    def compare(self,uid,j,connection,confirmed):
        i=self.image(uid,j)
        if not confirmed or i["status"]!="complete":raise ImportDenied("Explicit healthy-source comparison of a complete image required")
        c,info=self._source(uid,connection)
        if info["engine"]==reviewed_native.ENGINE or not info["healthy"] or (c.medium,info["fingerprint"],c.fingerprint)!=(i["medium"],i["fingerprint"],i["source_fingerprint"]):
            raise ImportDenied("Source changed, unhealthy or unverified")
        verified=self.verify(uid,j)
        if not verified["matches"] or verified["map_matches"] is not True:
            raise ImportDenied("Saved image or sector map changed; source comparison refused")
        with self.db.connect() as conn:self._lock_source(conn,c)
        lease=self.adapter.open_readonly(c.id,uid)
        try:
            h=hashlib.sha256()
            for offset in range(0,i["size"],fixture.CHUNK):
                data=self.adapter.read_raw(c.id,lease,offset,min(fixture.CHUNK,i["size"]-offset))
                if len(data)!=min(fixture.CHUNK,i["size"]-offset):raise ImportDenied("Short source read")
                h.update(data)
            return {"matches":h.hexdigest()==i["hash"],"source_sha256":h.hexdigest(),"explicit_second_pass":True}
        finally:self.adapter.close(c.id,lease)

    @staticmethod
    def _saved_binding(i):
        # Pin the acquisition/registration record, not mutable labels or tags.
        return {key:i[key] for key in ("id","user_id","job_id","root_id","root_identity",
                "parts","filename","device","inode","size","sector","engine","status",
                "hash","fingerprint","map_device","map_inode","protected")}

    def _check_saved(self,uid,i):
        # Take a consistent read-only journal snapshot and validate one
        # canonical map. Avoid rereading the range table for each check.
        with self.db.connect() as conn:
            conn.execute("BEGIN")
            row=conn.execute("SELECT * FROM images WHERE id=? AND user_id=?",(i["id"],uid)).fetchone()
            if row is None or self._saved_binding(dict(row))!=self._saved_binding(i):
                raise ImportDenied("Saved image record changed; review required")
            if i["status"] not in ("complete","registered") or not i["hash"]:
                raise ImportDenied("Incomplete image requires coverage review; recovery disabled")
            expected=None
            if i["job_id"]:
                t=conn.execute("SELECT user_id,image_id,operation,state FROM jobs JOIN archive_tasks ON id=job_id WHERE id=?",(i["job_id"],)).fetchone()
                if not t or tuple(t)!=(uid,i["id"],"image","completed"):
                    raise ImportDenied("Acquisition has not completed; recovery disabled")
                if i["status"]!="complete" or not i["protected"] or i["hash"]!=i["fingerprint"]:
                    raise ImportDenied("Acquisition finalization is not verified")
                rows=[dict(r) for r in conn.execute("SELECT * FROM image_ranges WHERE image_id=? ORDER BY offset",(i["id"],))]
                if coverage(rows,i["size"])["readable_bytes"]!=i["size"]:
                    raise ImportDenied("Acquisition contains unread or unresolved regions")
                record=conn.execute("SELECT * FROM native_checkpoints WHERE image_id=?",(i["id"],)).fetchone()
                if i["engine"] in NATIVE_ENGINES and (not record or record["publish_state"]!="committed"):
                    raise ImportDenied("Native acquisition requires a committed map checkpoint")
                expected=committed_map_text(i,rows,dict(record) if record is not None else None)
            elif i["status"]!="registered":
                raise ImportDenied("Saved image has no valid acquisition or registration record")
        if expected is not None:
            with self._saved_folder(uid,i) as folder:
                mp=self._regular(folder,MAP_NAME,(i["map_device"],i["map_inode"]))
                try:
                    if os.fstat(mp).st_size!=len(expected) or os.pread(mp,len(expected),0)!=expected:
                        raise ImportDenied("Map identity or content mismatch; retained for review")
                finally:os.close(mp)
        with self._file(uid,i):
            pass

    def _availability(self,i):
        # History and current reachability are different facts. A cheap
        # library check is never presented as a whole-file verification.
        if i["status"] not in ("complete","registered") or not i["hash"]:
            return {"eligible":False,"state":"incomplete or unindexed"}
        try:self._check_saved(i["user_id"],i)
        except (ImportDenied,storage.StorageDenied,SourceDenied,OSError):
            return {"eligible":False,"state":"missing, changed or requires review"}
        return {"eligible":True,"state":"identity and map checked; content not rehashed" if i["job_id"] else
                "Saved file found, content not rehashed. Xel checks the data as you read it."}

    @contextlib.contextmanager
    def _saved_reader(self,uid,i,check=lambda:True):
        self._check_saved(uid,i)
        def authorized():
            if not check():return False
            # Reopen the registered root and verify exact image and map identities.
            self._check_saved(uid,i)
            return True
        with self._file(uid,i) as fd:
            if i["size"]<=native_reader.MAX_IMAGE and self._chunks(i,load=False) is None:
                reader=native_reader.ImageReader.saved(fd,i["size"],i["hash"],authorized,i["sector"])
            else:
                chunks=self._chunks(i)
                if chunks is None:raise ImportDenied("Queue checksum verification to build the verified read manifest")
                reader=native_reader.ImageReader.verified(fd,i["size"],chunks,authorized,i["sector"])
            with reader:
                layout=recovery_scan.saved_layout(self,i)
                if layout:
                    if layout.get("filesystem")!="fat16" or layout.get("sector_bytes")!=512:
                        raise ImportDenied("Unsupported retained recovered layout")
                    reader.use_recovered_slice(layout["start_sector"],layout["sectors"])
                yield reader

    def _native_inventory(self,reader,include_deleted=True):
        partitions=[];entries=[]
        for index,v in enumerate(reader.inventory(),1):
            partitions.append({"id":index,"start_sector":v.slice.start//v.slice.sector,
                               "sectors":v.size//v.slice.sector,"bytes":v.size,
                               "status":("Partition geometry only · " if v.status!="readable" else "")+v.filesystem+" · "+v.status+" · "+v.reason})
            if v.status!="readable":continue
            omissions=[e for e in v.entries if e.kind not in ("file","dir")]
            if omissions:partitions[-1]["status"]+=f"; {len(omissions)} unsupported entries omitted (links, special or unreadable)"
            entries.append({"id":v.id,"path":[v.id],"kind":"dir","deleted":False,"bytes":0,
                            "mtime_ns":None,"note":"Partition root","volume":v.id})
            for e in v.entries:
                if e.kind not in ("file","dir"):continue
                path=[v.id,*e.path]
                ident=hashlib.sha256(json.dumps(path,ensure_ascii=False).encode()).hexdigest()
                entries.append({"id":ident,"path":path,"kind":e.kind,"deleted":False,"bytes":e.size,
                                "mtime_ns":e.mtime_ns,"note":e.note,"volume":v.id})
        if not include_deleted:return partitions,entries
        # A failed FAT deleted scan does not invalidate allocated extraction;
        # never silently claim metadata recovery available on that volume.
        try:
            for vid,deleted in reader.deleted_inventory().items():
                if any(v.id==vid and v.status!="readable" for v in reader.volumes):
                    partitions.append({"id":vid+" metadata","bytes":0,
                                       "status":"Deleted metadata candidates only; allocated tree unavailable and filesystem geometry may be incomplete"})
                for e in deleted:
                    path=[vid,*e.path];original=list(e.path)
                    # Preserve unknown FAT first characters as substitutions,
                    # and represent NTFS named streams as separate portable
                    # candidate files rather than attempting to restore ADS.
                    fs=reader.deleted_volumes[vid].filesystem
                    if e.attribute_id is None and fs!="exfat":
                        path=[("_"+component[1:] if component.startswith("?") else component) for component in path]
                    extra={}
                    if e.attribute_id is not None:
                        if e.stream_name is not None:path[-1]+=".__xel_stream__."+e.stream_name
                        extra={"attribute_id":e.attribute_id,"sequence":e.sequence,"metadata_address":e.inode,
                               "stream_name":e.stream_name,"path_uncertain":e.path_uncertain}
                        note=f"Deleted NTFS MFT {e.inode} sequence {e.sequence} DATA attribute {e.attribute_id} candidate; original integrity unknown; reported path "+"/".join(original)
                        if e.path_uncertain:note+="; deleted parent generation, original path uncertain"
                        if e.stream_name is not None:note+="; named stream "+e.stream_name+" exported separately (not restored ADS)"
                    else:
                        note=("Deleted exFAT" if fs=="exfat" else "Deleted FAT")+" metadata candidate; original path and recovered content may be incomplete or overwritten; reported path "+"/".join(original)
                    if fs=="exfat":extra["metadata_address"]=e.inode
                    key=["deleted",vid,*original]+([e.inode,e.sequence,e.attribute_id,e.stream_name] if e.attribute_id is not None else [e.inode] if fs=="exfat" else [])
                    ident=hashlib.sha256(json.dumps(key,ensure_ascii=False).encode()).hexdigest()
                    entries.append({"id":ident,"path":path,"kind":"file","deleted":True,"bytes":e.size,"mtime_ns":e.mtime_ns,
                                    "note":note,"volume":vid,"native_path":original,**extra})
        except (native_reader.SourceDenied,ValueError) as exc:
            if isinstance(exc,(verified_image.IntegrityDenied,native_reader.NativeReleaseUnconfirmed)) or not reader.authorized():raise
            partitions.append({"id":"deleted scan","bytes":0,"status":"Deleted metadata unavailable: "+str(exc)})
        return partitions,entries

    def inspect(self,uid,j,check=lambda:True,browse=False):
        if not check():raise ImportDenied("Image inspection permission revoked")
        i=self.image(uid,j);self._check_saved(uid,i)
        medium=fixture.known_medium(i["hash"]) if i["sector"]==fixture.SECTOR else None
        # Exact known fixture retains established recovery/selection semantics.
        if medium is not None:
            with self._file(uid,i) as fd:
                def checked():
                    if not check():raise ImportDenied("Image inspection permission revoked")
                n,sha=digest_fd(fd,checked)
                if n!=i["size"] or sha!=i["hash"]:raise ImportDenied("Image checksum changed")
                checked();data=os.pread(fd,n,0);checked()
                if fixture.sha(data)!=i["hash"]:raise ImportDenied("Image changed during inspection")
                partitions=fixture.partitions(data,n);entries=fixture.fixture_entries(data)
                for p in partitions:p["status"]="Known FAT16 fixture (native recovery when bundled)"
            return {"image":self.summary(i),"partitions":partitions,"entries":entries,
                    "supported":True,"modes":["extract","metadata","deep"],"note":"Known fixture reader"}
        large=i["size"]>native_reader.MAX_IMAGE
        qualified=not large or i["size"]<=verified_image.MAX_SIZE and self._chunks(i,load=False)
        if qualified and shutil.which("xel-fs-reader"):
            with self._saved_reader(uid,i,check) as reader:
                partitions,entries=self._native_inventory(reader,not browse)
            if not entries:
                return dict(image=self.summary(i),partitions=partitions,entries=[],supported=False,modes=[],
                            note='No directory could be opened. Check the partition details below. You can still search by signature.')
            if entries:
                return {"image":self.summary(i),"partitions":partitions,"entries":entries,
                         "supported":bool(entries),"modes":(["extract"] if any(not e["deleted"] for e in entries) else [])+(["metadata"] if any(e["deleted"] for e in entries) else []),
                        "note":("Verified chunk-stream saved-image extraction; only catalog-matching bytes reach the parser. " if large else "Bounded sealed native saved-image extraction; ")+"Unsupported entries/metadata not reproduced. Conservative FAT, exFAT and NTFS deleted metadata candidates when available; use signature search for reconstructed candidates."}
        # Geometry-only metadata for large images: bounded MBR/GPT header
        # validation reads at most the two small partition tables, never runs
        # a filesystem parser and never claims the saved SHA was rechecked.
        with self._file(uid,i) as fd:
            start=os.fstat(fd)
            if i["size"]<=native_reader.MAX_IMAGE:
                n,sha=digest_fd(fd)
                if n!=i["size"] or sha!=i["hash"]:raise ImportDenied("Image checksum changed")
            try:
                slices=native_reader.partitions(fd,i["sector"])
                partitions=[{"id":n,"start_sector":v.start//v.sector,"sectors":v.length//v.sector,"bytes":v.length,
                             "status":"Whole-image candidate; no validated partition table" if v.start==0 else "Partition geometry only; filesystem unqualified"}
                            for n,v in enumerate(slices,1)]
            except native_reader.SourceDenied as exc:
                partitions=[{"id":"layout","bytes":0,"status":"Layout refused: "+str(exc)}]
            end=os.fstat(fd)
            if (start.st_mtime_ns,start.st_ctime_ns,start.st_size)!=(end.st_mtime_ns,end.st_ctime_ns,end.st_size):
                raise ImportDenied("Image changed during layout preview")
            with self._file(uid,i):pass
        return {"image":self.summary(i),"partitions":partitions,"entries":[],"supported":False,"modes":[],
                "note":("This older image needs a one-time integrity check before browsing." if not qualified else
                        "The file reader is missing. Update Xel and reopen this image."),"needs_manifest":bool(not qualified and i["hash"] and shutil.which("xel-fs-reader"))}

    def _selection(self,uid,i,mode,selection,types,free_only,check=lambda:True):
        if mode=="carve":
            if not check():raise ImportDenied("Recovery selection permission revoked")
            found=recovery_scan.selected(self,uid,i,selection)
            if not check():raise ImportDenied("Recovery selection permission revoked")
            return None,found
        scan=self.inspect(uid,i["id"],check,browse=mode=="extract")
        if not scan["supported"] or mode not in scan["modes"]:raise ImportDenied(scan["note"])
        data=None
        if i["sector"]==fixture.SECTOR and fixture.known_medium(i["hash"]) is not None:
            if not check():raise ImportDenied("Recovery selection permission revoked")
            with self._file(uid,i) as fd:data=os.pread(fd,i["size"],0)
            if not check():raise ImportDenied("Recovery selection permission revoked")
            if fixture.sha(data)!=i["hash"]:raise ImportDenied("Image checksum changed")
        if mode=="deep":
            if not types or any(t not in ("pdf","png") for t in types):raise ImportDenied("Choose qualified fixture signature types")
            entries=list(fixture.signatures(data,types,free_only))
        elif mode in ("extract","metadata"):
            entries=[e for e in scan["entries"] if e["deleted"]==(mode=="metadata")]
            if selection is not None:
                ids={e["id"]:e for e in entries}
                if len(ids)!=len(entries):raise ImportDenied("Recovery entry identity is ambiguous")
                if not selection or len(set(selection))!=len(selection) or any(x not in ids for x in selection):
                    raise ImportDenied("Unknown, duplicate or empty entry selection")
                selected=set(selection)
                prefixes=[ids[x]["path"] for x in selection if ids[x]["kind"]=="dir"]
                entries=[e for e in entries if e["id"] in selected or any(e["path"][:len(p)]==p for p in prefixes)]
        else:raise ImportDenied("Unknown recovery method")
        if not entries:raise ImportDenied("No matching recoverable entries")
        return data,entries

    @staticmethod
    def _entries_binding(entries):
        return hashlib.sha256(json.dumps(entries,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()

    def _chain_parent(self,conn,uid,i,mode,parent,retry_of=None):
        if parent!=i["id"] or i["job_id"]!=parent or i["status"]!="complete" or i["chain"]!=mode:
            raise ImportDenied("Recovery chain must use the exact completed parent image and approved mode")
        row=conn.execute("SELECT state FROM jobs WHERE id=? AND user_id=? AND operation='image'",(parent,uid)).fetchone()
        if not row or row[0]!="completed" or not conn.execute(
                "SELECT 1 FROM events WHERE job_id=? AND kind='image-source-released'",(parent,)).fetchone():
            raise ImportDenied("Recovery chain requires confirmed acquisition source release")
        if i["chain_job"]!=retry_of:
            raise ImportDenied("Recovery chain already submitted or retry association changed")

    def prepare_recovery(self,uid,j,root,parts,name,mode,selection=None,types=None,free_only=True,parent=None,*,retry_of=None,automatic_grant=None):
        i=self.image(uid,j);types=["pdf","png"] if types is None else types
        self._check_saved(uid,i)
        layout_binding=recovery_scan.saved_layout(self,i)
        prior=None
        if retry_of is not None:
            prior=self._task(retry_of)
            if (prior["user_id"],prior["image_id"],prior["operation"],prior["mode"],prior["root_id"],decode(prior["parent_parts"]))!=(uid,j,"recovery",mode,root,tuple(parts)):
                raise ImportDenied("Recovery retry does not match the previous job")
            if prior["state"] not in ("interrupted","failed","cancelled") or prior["parent_job"]!=parent:
                raise ImportDenied("Recovery retry requires the exact unsuccessful prior job")
            options=json.loads(prior["selection"])
            if options.get("image_binding")!=self._saved_binding(i) or options.get("layout_binding")!=layout_binding:
                raise ImportDenied("Recovery retry requires the original saved image binding; prepare a new job")
            if (options["ids"],options["types"],options["free_only"])!=(selection,types,free_only):
                raise ImportDenied("Recovery retry selection differs from the original job")
        if parent is not None:
            with self.db.connect() as conn:self._chain_parent(conn,uid,i,mode,parent,retry_of)

        source=storage.granted_root(self.db,uid,i["root_id"])
        if automatic_grant is not None and (parent!=j or root!=i["root_id"] or source!=automatic_grant):
            raise ImportDenied("Automatic recovery requires the original acquisition grant; explicit review required")
        def source_current():
            if storage.granted_root(self.db,uid,i["root_id"])!=source:
                raise ImportDenied("Saved image grant lifetime changed; review required")
            return True
        _,entries=self._selection(uid,i,mode,selection,types,free_only,source_current)
        source_current()
        entry_binding=self._entries_binding(entries)
        scan_provenance=({"engine":recovery_scan.native_backend(entries[0]["native_mode"]),"domain":entries[0]["native_mode"]} if entries and all(e.get("native_carved") for e in entries) else None)
        if scan_provenance and scan_provenance["domain"]=="ext4":
            scan_provenance["revision"]=unearth_recovery.REVISION
            scan_provenance["methods"]=sorted({e["candidate_method"] for e in entries})
            scan_provenance["policy"]=entries[0]["candidate_policy"]
            scan_provenance["inspection"]=entries[0]["candidate_inspection"]
            if any(e.get("candidate_policy")!=scan_provenance["policy"] or e.get("candidate_inspection") is not scan_provenance["inspection"] for e in entries):
                raise ImportDenied("Conflicting Unearth candidate authorization policy")
        if prior is not None and (options.get("entries_binding")!=entry_binding or options.get("scan_provenance")!=scan_provenance):
            raise ImportDenied("Recovery retry inventory differs from the original job; prepare a new job")
        self._check_saved(uid,i)
        k=uuid.uuid4().hex
        with storage.directory(self.db,uid,root,parts) as (g,fd):
            if g["kind"] not in ("demo","cifs","zfs"):raise ImportDenied("Choose an available destination for recovery.")
            if automatic_grant is not None and g!=automatic_grant:
                raise ImportDenied("Automatic recovery destination grant changed; explicit review required")
            storage.probe_write(fd)
            # Refuse path aliases/collisions before writing any file; never
            # silently flatten or overwrite on a case-insensitive SMB share.
            from .importer import path_key
            seen={};file_paths={tuple(e["path"]) for e in entries if e["kind"]=="file"}
            for e in entries:
                for component in e["path"]:portable_name(component,os.fpathconf(fd,"PC_NAME_MAX"))
                for depth in range(1,len(e["path"])+1):
                    prefix=tuple(e["path"][:depth]);key=tuple(path_key(x) for x in prefix)
                    if depth<len(e["path"]) and prefix in file_paths:
                        raise ImportDenied("Recovery file aliases another entry's parent")
                    if key in seen and seen[key]!=prefix:raise ImportDenied("Recovery path has a case or normalization collision")
                    seen[key]=prefix
            if len({tuple(e["path"]) for e in entries})!=len(entries):raise ImportDenied("Recovery output names are ambiguous")
            budget=sum(max(4096,((e["bytes"]+4095)//4096)*4096) for e in entries)+65536
            with self.db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                storage.require_grant_snapshot(conn,uid,root,json.dumps(g,sort_keys=True))
                storage.require_grant_snapshot(conn,uid,i["root_id"],json.dumps(source,sort_keys=True))
                self._destination(conn,g,fd,parts,name);self._capacity(conn,fd,budget)
                current=dict(conn.execute("SELECT * FROM images WHERE id=? AND user_id=?",(j,uid)).fetchone())
                if self._saved_binding(current)!=self._saved_binding(i) or recovery_scan.saved_layout(self,i,conn)!=layout_binding:
                    raise ImportDenied("Saved image record changed; review required")
                if prior is not None:
                    previous=conn.execute("SELECT state FROM jobs WHERE id=? AND user_id=?",(retry_of,uid)).fetchone()
                    if not previous or previous[0] not in ("interrupted","failed","cancelled"):
                        raise ImportDenied("Recovery retry state changed")
                    # An interrupted retry still has a durable ancestry. Do not
                    # submit another child of the same unsuccessful attempt.
                    if conn.execute("SELECT 1 FROM archive_tasks JOIN jobs ON jobs.id=job_id WHERE jobs.operation='recovery' AND json_extract(selection,'$.retry_of')=?",(retry_of,)).fetchone():
                        raise ImportDenied("Recovery retry already submitted")
                if parent:self._chain_parent(conn,uid,current,mode,parent,retry_of)
                self._record_task(conn,k,uid,None,g,fd,parts,name,"recovery",budget,j,mode,
                                  {"ids":selection,"types":types,"free_only":free_only,"source_grant":source,
                                   "image_binding":self._saved_binding(i),"entries_binding":entry_binding,"layout_binding":layout_binding,"scan_provenance":scan_provenance,"retry_of":retry_of},parent)
                conn.execute("UPDATE archive_tasks SET payload_bytes=? WHERE job_id=?",(sum(e["bytes"] for e in entries),k))
                if parent:conn.execute("UPDATE images SET chain_job=?,chain_state='recovery queued' WHERE id=?",(k,parent))
        return k

    @contextlib.contextmanager
    def _recovery_directory(self,j,path,known_dirs):
        """Reopen from authorized root and check every tracked ancestor."""
        with self._output(self._task(j)) as root, contextlib.ExitStack() as stack:
            fd=root
            if identity(fd)!=known_dirs[()]:raise ImportDenied("Recovery output replaced")
            for n,name in enumerate(path,1):
                child=os.open(name,storage.DIR_FLAGS,dir_fd=fd)
                stack.callback(os.close,child)
                if identity(child)!=known_dirs[path[:n]] or storage.mount_id(child)!=storage.mount_id(root):
                    raise ImportDenied("Recovery directory replaced")
                fd=child
            yield fd

    def _recovery_file(self,j,path,known_dirs,ids,expected):
        with self._recovery_directory(j,path[:-1],known_dirs) as folder:
            fd=self._regular(folder,path[-1],ids)
            try:
                from .jobs import checkpoint
                def authorized():
                    checkpoint(self.db,j)
                    with self._recovery_directory(j,path[:-1],known_dirs) as reachable:
                        fresh=self._regular(reachable,path[-1],ids);os.close(fresh)
                before=publication_stamp(fd)
                if digest_fd(fd,authorized)!=expected or publication_stamp(fd)!=before:raise ImportDenied("Published recovery checksum mismatch")
                authorized()
                return before
            finally:os.close(fd)

    def _recovery_inventory(self,j,known_dirs,known_files):
        children_by_parent={path:set() for path in known_dirs}
        for path in set(known_dirs)|set(known_files):
            if path:children_by_parent[path[:-1]].add(path)
        for path in known_dirs:
            with self._recovery_directory(j,path,known_dirs) as folder:
                actual={(*path,name) for name in os.listdir(folder)}
                children=children_by_parent[path]
                if actual!=children:raise ImportDenied("Recovery output inventory changed")
        stamps={}
        for path,(ids,expected_digest) in known_files.items():
            from .jobs import checkpoint
            checkpoint(self.db,j)
            stamps[path]=self._recovery_file(j,path,known_dirs,ids,expected_digest)
        for path in known_dirs:
            checkpoint(self.db,j)
            with self._recovery_directory(j,path,known_dirs) as folder:
                if {(*path,name) for name in os.listdir(folder)}!=children_by_parent[path]:
                    raise ImportDenied("Recovery output inventory changed")
                for sub in children_by_parent[path]:
                    if sub in stamps:
                        fd=self._regular(folder,sub[-1],known_files[sub][0])
                        try:
                            if publication_stamp(fd)!=stamps[sub]:raise ImportDenied("Recovery file changed during final verification")
                        finally:os.close(fd)
                    else:
                        with self._recovery_directory(j,sub,known_dirs):pass

    def run_recovery(self,j):
        # Reuse thread-private SQLite handles, never rows or grant decisions.
        # Each connect() still verifies the state inode and ends its transaction.
        with self.db.worker_connections():
            return self._run_recovery(j)

    def _run_recovery(self,j):
        with self.db.connect() as conn:
            changed=conn.execute("UPDATE jobs SET state='running',detail='Reading saved image' WHERE id=? AND state='queued'",(j,)).rowcount
        if not changed:return
        t=self._task(j);state="interrupted";detail="Scan interrupted; restart into new output"
        stack=contextlib.ExitStack()
        try:
            from .jobs import checkpoint,stage,progress
            checkpoint(self.db,j)
            i=self.image(t["user_id"],t["image_id"]);opt=json.loads(t["selection"])
            source=opt.get("source_grant")
            if opt.get("image_binding")!=self._saved_binding(i):
                raise ImportDenied("Recovery source image binding missing or changed; prepare a new job")
            if t["parent_job"]:
                with self.db.connect() as conn:self._chain_parent(conn,t["user_id"],i,t["mode"],t["parent_job"],j)
            if not isinstance(source,dict):raise ImportDenied("Recovery source grant review required; prepare a new job")
            def authorized():
                checkpoint(self.db,j)
                if storage.granted_root(self.db,t["user_id"],i["root_id"])!=source:
                    raise ImportDenied("Saved image grant lifetime changed; review required")
                if recovery_scan.saved_layout(self,i)!=opt.get("layout_binding"):
                    raise ImportDenied("Recovered layout changed; prepare a new job")
                self._check_saved(t["user_id"],i)
                with self._parent(t):pass
                return True
            authorized()
            data,entries=self._selection(t["user_id"],i,t["mode"],opt["ids"],opt["types"],opt["free_only"],authorized)
            if opt.get("entries_binding")!=self._entries_binding(entries):
                raise ImportDenied("Recovery inventory changed since approval; prepare a new job")
            reader=None
            if data is None:
                reader=stack.enter_context(self._saved_reader(t["user_id"],i,authorized))
                if t["mode"]=="carve":
                    rechecked=recovery_scan.selected(self,t["user_id"],i,opt["ids"])
                else:
                    _,rechecked=self._native_inventory(reader,t["mode"]!="extract")
                by_id={e["id"]:e for e in rechecked}
                if any(by_id.get(e["id"])!=e for e in entries):raise ImportDenied("Native selection changed")

            with self._parent(t) as fd:
                with self.db.connect() as conn:self._capacity(conn,fd,t["byte_budget"],j)
            native_payloads=None
            if t["mode"]=="carve" and any(e.get("native_carved") for e in entries):
                if not all(e.get("native_carved") for e in entries):raise ImportDenied("Mixed native and range candidate selection")
                native_payloads=recovery_scan.native_payloads(self,t["user_id"],i,entries)
            if native_payloads is not None and reader is not None and isinstance(reader.fd,verified_image.VerifiedImage):
                stage(self.db,j,"revalidating complete saved image before cached recovery")
                reader.fd.verify_digest(i["hash"])
            if data is not None and native_fixture.enabled():
                stage(self.db,j,"running native recovery on known saved fixture")
                native_payloads=native_fixture.recover(data,entries,t["mode"],opt["types"],opt["free_only"],authorized)
                checkpoint(self.db,j)
            stage(self.db,j,"extracting sealed saved image" if reader else "extracting or scanning saved image")
            if reader is not None and isinstance(reader.fd,verified_image.VerifiedImage):reader.fd.check()
            with self._output(t,create=True) as root:
                known_dirs={():identity(root)};known_files={}
                for e in entries:
                    checkpoint(self.db,j)
                    for name in e["path"]:portable_name(name,os.fpathconf(root,"PC_NAME_MAX"))
                    # Revalidate source and destination grants for each output.
                    authorized()
                    if reader is not None and isinstance(reader.fd,verified_image.VerifiedImage):reader.fd.check()
                    with self._output(self._task(j)) as check:
                        with self.db.connect() as conn:self._capacity(conn,check,e["bytes"],j)
                    path=tuple(e["path"]);parents=path[:-1] if e["kind"]=="file" else path
                    opened=os.dup(root)
                    try:
                        prefix=()
                        for name in parents:
                            prefix=(*prefix,name)
                            if prefix not in known_dirs:os.mkdir(name,0o700,dir_fd=opened)
                            child=os.open(name,storage.DIR_FLAGS,dir_fd=opened)
                            os.close(opened);opened=child
                            if storage.mount_id(opened)!=storage.mount_id(root):raise ImportDenied("Nested output mount")
                            actual=identity(opened)
                            if prefix in known_dirs and known_dirs[prefix]!=actual:raise ImportDenied("Recovery directory replaced")
                            known_dirs[prefix]=actual
                        sha=None
                        if e["kind"]=="file":
                            temp=".xel-partial-"+uuid.uuid4().hex
                            fd=self._regular(opened,temp,write=True,new=True)
                            try:
                                h=hashlib.sha256()
                                for offset in range(0,e["bytes"],1048576):
                                    authorized()
                                    n=min(1048576,e["bytes"]-offset)
                                    if t["mode"]=="carve":
                                        payload=(native_payloads[e["id"]][offset:offset+n] if e.get("native_carved") else
                                                 recovery_scan.read(reader,e["offset"]+offset,n))
                                    elif reader:
                                        opts={"attribute_id":e["attribute_id"]} if "attribute_id" in e else {}
                                        payload=reader.read(e["volume"],e.get("native_path",path[1:]),offset,n,deleted=e["deleted"],**opts)
                                    elif native_payloads is not None:payload=native_payloads[e["id"]][offset:offset+n]
                                    else:payload=data[e["offset"]+offset:e["offset"]+offset+n]
                                    if len(payload)!=n:raise ImportDenied("Image entry truncated")
                                    write_all(fd,payload,offset);h.update(payload)
                                os.fsync(fd);sha=h.hexdigest()
                                if digest_fd(fd)!=(e["bytes"],sha):raise ImportDenied("Recovery read-back mismatch")
                                authorized()
                                if e["mtime_ns"] is not None:os.utime(fd,ns=(e["mtime_ns"],e["mtime_ns"]))
                                os.fsync(fd);ids=identity(fd)
                                with self._recovery_directory(j,parents,known_dirs) as reachable:
                                    check=self._regular(reachable,temp,ids);os.close(check)
                            finally:os.close(fd)
                            with self._recovery_directory(j,parents,known_dirs) as reachable:
                                check=self._regular(reachable,temp,ids);os.close(check)
                                authorized()
                                if reader is not None and isinstance(reader.fd,verified_image.VerifiedImage):reader.fd.check()
                                rename_exclusive(reachable,temp,reachable,path[-1])
                                os.fsync(reachable)
                            self._recovery_file(j,path,known_dirs,ids,(e["bytes"],sha))
                            known_files[path]=(ids,(e["bytes"],sha))
                        os.fsync(opened)
                        with self.db.connect() as conn:
                            conn.execute("INSERT INTO recovery_entries VALUES(?,?,?,?,?,?)",(j,encode(path),e["bytes"],sha,e["note"],e["kind"]))
                            conn.execute("UPDATE archive_tasks SET bytes_done=bytes_done+? WHERE job_id=?",(e["bytes"],j))
                            progress(conn,j,conn.execute("SELECT bytes_done FROM archive_tasks WHERE job_id=?",(j,)).fetchone()[0],"extracting or scanning saved image")
                    finally:os.close(opened)
                # Reapply directory timestamps after children have been published.
                for e in sorted((e for e in entries if e["kind"]=="dir" and e["mtime_ns"] is not None),key=lambda e:-len(e["path"])):
                    with self._recovery_directory(j,tuple(e["path"]),known_dirs) as d:os.utime(d,ns=(e["mtime_ns"],e["mtime_ns"]));os.fsync(d)
                os.fsync(root)
            checkpoint(self.db,j)
            stage(self.db,j,"verifying original image digest")
            # For large saved files the last full digest check runs inside the
            # queued recovery job, not a blocking browser request.
            if i["size"]>native_reader.MAX_IMAGE:
                h=hashlib.sha256()
                with self._file(t["user_id"],i) as fd:
                    before=verified_image.identity(os.fstat(fd))
                    if reader is not None and isinstance(reader.fd,verified_image.VerifiedImage):
                        reader.fd.check()
                        if before!=reader.fd.identity:raise ImportDenied("Saved image changed before final verification")
                    for off in range(0,i["size"],verified_image.CHUNK):
                        authorized();n=min(verified_image.CHUNK,i["size"]-off)
                        payload=os.pread(fd,n,off)
                        if len(payload)!=n:raise ImportDenied("Saved image truncated during final verification")
                        h.update(payload)
                    authorized()
                    if verified_image.identity(os.fstat(fd))!=before or h.hexdigest()!=i["hash"]:
                        raise ImportDenied("Image changed during recovery")
            elif not self.verify(t["user_id"],i["id"])["matches"]:raise ImportDenied("Image changed during recovery")
            authorized()
            if reader is not None and isinstance(reader.fd,verified_image.VerifiedImage):reader.fd.check()
            state="completed";detail="Selected fixture output verified; recovered files may lack original names or completeness"
            if native_payloads is not None:detail+="; native TSK/PhotoRec worker bytes verified"
            if reader:detail=("Selected verified chunk-stream saved-image" if i["size"]>native_reader.MAX_IMAGE else "Selected sealed saved-image")+" tree and file bytes verified; unsupported metadata and entries not reproduced"
            if t["mode"]=="metadata":
                detail+="; deleted metadata candidates only, original content, paths and completeness may be unknown or overwritten"
            if t["mode"]=="deep":
                detail+="; reconstructed candidates only, original names and file integrity remain unknown"
            if t["mode"]=="carve":
                detail=("Unearth ext4 candidate bytes verified on copy and read-back; original paths and integrity remain unverified." if (opt.get("scan_provenance") or {}).get("domain")=="ext4" else "Signature candidate bytes verified on copy and read-back; original names and file integrity remain unknown.")

        except Exception as exc:detail=str(exc)+". Retained output; restart into a new folder."
        finally:
            try:stack.close()
            except Exception:
                state="interrupted";detail="Saved image reader release could not be confirmed; retained output"
        if state=="completed":
            try:
                # The reader is now closed; recheck all published bytes and
                # inventory, not merely the previously held descriptors.
                self._recovery_inventory(j,known_dirs,known_files)
                authorized()
            except Exception as exc:
                state="interrupted";detail=str(exc)+". Retained output; restart into a new folder."
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if state=="completed":
                try:
                    self._terminal_grant(conn,t)
                    storage.require_grant_snapshot(conn,t["user_id"],i["root_id"],json.dumps(source,sort_keys=True))
                    if recovery_scan.saved_layout(self,i,conn)!=opt.get("layout_binding"):raise ImportDenied("Recovered layout changed")
                except (ImportDenied,storage.StorageDenied) as exc:
                    state="interrupted";detail=str(exc)+". Retained output; restart into a new folder."
            self._finish_transaction(conn,j,state,detail)

    def continue_chain(self,uid,j,*,automatic=False):
        i=self.image(uid,j)
        if not i["chain"] or i["status"]!="complete" or i["chain_job"]:raise ImportDenied("Chain requires a fully acquired image and no prior recovery run")
        t=self._task(j)
        name=t["name"]+"-recovered-"+j[:8]
        k=self.prepare_recovery(uid,j,t["root_id"],decode(t["parent_parts"]),name,i["chain"],parent=j,
                                automatic_grant=json.loads(t["root_identity"]) if automatic else None)
        try:self.submit(k)
        except RuntimeError:
            self._finish(k,"interrupted","Service stopping; restart recovery into a new output")
            raise ImportDenied("Service stopped before recovery could start")
        return k
