"""Portable durable saved-image jobs for the desktop candidate.

The OS account is the trust boundary. Destinations must be explicitly chosen,
stable private directories. No unqualified live-device access is implemented.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time
import uuid

from . import paths, reader, live
from .paths import Denied

def dump(value):
    return json.dumps(value,ensure_ascii=True,separators=(",",":"))

def uid():
    return uuid.uuid4().hex

IMAGE_CHECKPOINT=16*1024*1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS images(
 id TEXT PRIMARY KEY, path TEXT NOT NULL, stamp TEXT NOT NULL, sha TEXT NOT NULL,
 status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS live_sources(
 image TEXT PRIMARY KEY, source_key TEXT NOT NULL, generation TEXT NOT NULL,
 protected_since REAL NOT NULL, label TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entries(
 id INTEGER PRIMARY KEY, image TEXT NOT NULL, path TEXT NOT NULL, parent TEXT NOT NULL,
 volume INTEGER NOT NULL, offset INTEGER NOT NULL, inode INTEGER NOT NULL,
 kind TEXT NOT NULL, size INTEGER NOT NULL, deleted INTEGER NOT NULL, problem TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS entry_page ON entries(image,parent,id);
CREATE INDEX IF NOT EXISTS entry_image ON entries(image,id);
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, image TEXT NOT NULL, root TEXT NOT NULL, root_stamp TEXT NOT NULL,
 output TEXT NOT NULL, output_stamp TEXT NOT NULL, staging_stamp TEXT NOT NULL,
 mode TEXT NOT NULL, status TEXT NOT NULL, due REAL NOT NULL, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS items(
 job TEXT NOT NULL, ordinal INTEGER NOT NULL, entry INTEGER, path TEXT NOT NULL,
 kind TEXT NOT NULL, size INTEGER NOT NULL, problem TEXT NOT NULL,
 status TEXT NOT NULL, digest TEXT, staged_stamp TEXT, stage_name TEXT,
 PRIMARY KEY(job,ordinal), UNIQUE(job,path));
CREATE TABLE IF NOT EXISTS image_maps(
 job TEXT PRIMARY KEY, stage_name TEXT NOT NULL, stamp TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS image_chunks(
 job TEXT NOT NULL, offset INTEGER NOT NULL, length INTEGER NOT NULL, sha TEXT NOT NULL,
 PRIMARY KEY(job,offset));
CREATE TABLE IF NOT EXISTS scans(
 image TEXT PRIMARY KEY, checkpoint TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS directories(
 job TEXT NOT NULL,path TEXT NOT NULL,stamp TEXT NOT NULL,PRIMARY KEY(job,path));
"""

class Workspace:
    def __init__(self, state):
        self.state=Path(state).absolute()
        self.state.mkdir(mode=0o700,parents=True,exist_ok=True)
        paths.directory(self.state)
        if os.name!="nt":
            st=self.state.stat()
            if st.st_uid!=os.getuid() or st.st_mode&0o077:
                raise Denied("Application state must be private to the current user")
        self.db=self.state/"desktop.sqlite3"
        if self.db.exists():
            paths.ordinary(self.db.lstat())
        with self.connect() as c:
            c.executescript(SCHEMA)

    @contextlib.contextmanager
    def connect(self):
        c=sqlite3.connect(self.db,timeout=30)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA synchronous=FULL")
        try:
            with c:
                yield c
        finally:
            c.close()

    def register(self,path):
        p=str(Path(path).absolute())
        with paths.read_file(p) as f:
            st=paths.handle_stamp(f)
            digest=paths.hash_handle(f)
        key=uid()
        with self.connect() as c:
            c.execute("INSERT INTO images VALUES(?,?,?,?,?)",(key,p,dump(st),digest,"registered"))
        return key

    def register_live(self, source_key):
        """Pin a separately granted medium to a whole-source baseline digest."""
        with live.opened(self.state, source_key) as f:
            digest=paths.hash_handle(f)
            f.check()
            info=dict(f.info)
        stamp=["protected-block",source_key,info["length"],info["sector"]]
        with self.connect() as c:
            row=c.execute("SELECT images.id FROM images JOIN live_sources ON live_sources.image=images.id WHERE source_key=? AND sha=? AND stamp=?",(source_key,digest,dump(stamp))).fetchone()
            if row:return row[0]
            key=uid()
            c.execute("INSERT INTO images VALUES(?,?,?,?,?)",(key,"Protected USB: "+info["label"],dump(stamp),digest,"registered"))
            c.execute("INSERT INTO live_sources VALUES(?,?,?,?,?)",(key,source_key,info["generation"],info["protected_since"],info["label"]))
        return key

    def live_source(self,key):
        with self.connect() as c:return c.execute("SELECT * FROM live_sources WHERE image=?",(key,)).fetchone()

    def image(self,key):
        with self.connect() as c:
            row=c.execute("SELECT * FROM images WHERE id=?",(key,)).fetchone()
        if row is None:
            raise Denied("Unknown image")
        return row

    @contextlib.contextmanager
    def open_image(self,key):
        image=self.image(key)
        source=self.live_source(key)
        if source:
            with live.opened(self.state,source["source_key"]) as f:
                expected=json.loads(image["stamp"])
                if ["protected-block",f.info["key"],f.length,f.info["sector"]]!=expected or paths.hash_handle(f)!=image["sha"]:
                    raise Denied("Connected medium differs from the registered protected baseline")
                try:yield f
                except BaseException:
                    f.check()  # classify a withdrawn source, even if TSK wrapped the error
                    raise
                f.check()
                if paths.hash_handle(f)!=image["sha"]:raise Denied("Connected medium changed during work")
                f.check()
                with self.connect() as c:c.execute("UPDATE live_sources SET generation=?,protected_since=? WHERE image=?",(f.info["generation"],f.info["protected_since"],key))
            return
        with paths.read_file(image["path"],json.loads(image["stamp"])) as f:
            if paths.hash_handle(f)!=image["sha"]:
                raise Denied("Image digest differs from its registration")
            yield f
            if paths.hash_handle(f)!=image["sha"]:
                raise Denied("Image digest changed before completion")

    def index(self,key,guard=lambda:None):
        from .runtime import lock
        if key!=self.image(key)["id"]:raise Denied("Unknown image")
        with lock(self.state/(key+".index.lock")) as acquired:
            if not acquired:raise Denied("Inventory already running")
            return self._index(key,guard)

    def _index(self,key,guard):
        with self.connect() as c:
            row=c.execute("SELECT status FROM images WHERE id=?",(key,)).fetchone()
            if row is None:
                raise Denied("Unknown image")
            if row[0]=="indexed":
                return
            c.execute("UPDATE images SET status='indexing' WHERE id=?",(key,))
            c.execute("DELETE FROM entries WHERE image=?",(key,))
        # Hold status until the parsed source is independently rechecked.
        batch=[]
        def add(volume,offset,path,kind,size,inode,deleted,problem):
            batch.append((key,reader.path_json(path),reader.path_json(path[:-1]),
                          volume,offset,inode,kind,size,int(deleted),problem))
            if len(batch)>=256:
                self._insert(batch)
        try:
            with self.open_image(key) as f:
                image=reader.Image(f)
                for ident,offset,length,fs in reader.volumes(image):
                    guard();prefix=("volume-"+str(ident),)
                    add(ident,offset,prefix,"dir",0,-1,False,
                        "" if fs is not None else "Unreadable or unsupported volume")
                    if fs is not None:
                        for path,kind,size,inode,deleted,problem in reader.walk(fs,prefix):
                            if not batch:guard()
                            add(ident,offset,path,kind,size,inode,deleted,problem)
                guard();self._insert(batch)
            with self.connect() as c:
                c.execute("UPDATE images SET status='indexed' WHERE id=?",(key,))
        except BaseException:
            with self.connect() as c:
                c.execute("UPDATE images SET status='incomplete' WHERE id=?",(key,))
            raise

    def _insert(self,batch):
        if batch:
            with self.connect() as c:
                c.executemany("INSERT INTO entries(image,path,parent,volume,offset,inode,kind,size,deleted,problem) VALUES(?,?,?,?,?,?,?,?,?,?)",batch)
            batch.clear()

    def scan_signatures(self,key,guard=lambda:None):
        from .runtime import lock
        if key!=self.image(key)["id"]:raise Denied("Unknown image")
        with lock(self.state/(key+".scan.lock")) as acquired:
            if not acquired:raise Denied("Signature scan already running")
            return self._scan_signatures(key,guard)

    def _scan_signatures(self,key,guard):
        """Persist the Run 23 contiguous candidate scan checkpoint per image."""
        from . import signatures
        if self.image(key)["status"]!="indexed":
            raise Denied("Index the image first")
        with self.connect() as c:
            r=c.execute("SELECT * FROM scans WHERE image=?",(key,)).fetchone()
        if r and r["status"]=="complete":
            return
        state=json.loads(r["checkpoint"]) if r else {"offset":0,"pending":{}}
        with self.open_image(key) as f:
            image=reader.Image(f)
            while state["offset"]<image.length:
                guard();hits=signatures.advance(image,state)
                with self.connect() as c:
                    for kind,start,end in hits:
                        rel=[f"found-{start:012x}.{kind}"]
                        c.execute("""INSERT INTO entries(image,path,parent,volume,offset,inode,kind,size,deleted,problem)
                             VALUES(?,?,?,?,?,?,?,?,?,?)""",
                            (key,dump(rel),"[]",-1,start,-1,"file",end-start,2,""))
                    c.execute("INSERT OR REPLACE INTO scans VALUES(?,?,?)",(key,dump(state),"scanning"))
        with self.connect() as c:
            c.execute("INSERT OR REPLACE INTO scans VALUES(?,?,?)",(key,dump(state),"complete"))

    def page(self,image,parent=(),search="",after=0,deleted=0,*,lookahead=False):
        limit=257 if lookahead else 256
        if self.image(image)["status"]!="indexed":
            raise Denied("Complete inventory required")
        with self.connect() as c:
            if search or deleted:
                return list(c.execute("""SELECT * FROM entries WHERE image=? AND id>?
                   AND deleted=? AND instr(lower(path),lower(?))>0 ORDER BY id LIMIT ?""",
                   (image,after,int(deleted),search,limit))) if search else list(c.execute(
                   "SELECT * FROM entries WHERE image=? AND id>? AND deleted=? ORDER BY id LIMIT ?",(image,after,int(deleted),limit)))
            return list(c.execute("""SELECT * FROM entries WHERE image=? AND parent=? AND id>?
                AND deleted=0 ORDER BY id LIMIT ?""",(image,reader.path_json(parent),after,limit)))

    def submit(self,image,root,mode="files",selection=(),due=None):
        """Reserve a fresh job tree. Existing files are never a job destination."""
        if mode not in ("files","deleted","signature","image","scan"):
            raise Denied("Unknown job type")
        src=self.image(image)
        if mode not in ("image","scan") and src["status"]!="indexed":
            raise Denied("Index the entire image before creating a job")
        root=paths.directory(Path(root).absolute())
        rootstamp=paths.directory_stamp(root)
        # Disallow private application state being used as archive output.
        if self.state==root or self.state in root.parents:
            raise Denied("Choose a destination outside the application state")
        job=uid()
        output=root/("Xel-"+job)
        outstamp=paths.mkdir_new(output)
        staging=paths.mkdir_new(output/"staging")
        paths.mkdir_new(output/"files")
        with self.connect() as c:
            c.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (job,image,str(root),dump(rootstamp),str(output),dump(outstamp),dump(staging),
                 mode,"queued",float(due if due is not None else time.time()),""))
            c.execute("INSERT INTO directories VALUES(?,?,?)",
                      (job,"[]",dump(paths.directory_stamp(output/"files"))))
            if mode=="scan":
                c.execute("INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?)",(job,1,None,dump(["scan-catalog"]),"scan",0,"","pending",None,None,None))
            elif mode=="image":
                c.execute("INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                          (job,1,None,dump(["disk.raw"]),"file",json.loads(src["stamp"])[2],"","pending",None,None,None))
            else:
                selected=[]
                for x in selection:
                    row=c.execute("SELECT * FROM entries WHERE id=? AND image=? AND deleted=?",
                                  (x,image,{"files":0,"deleted":1,"signature":2}[mode])).fetchone()
                    if not row:
                        raise Denied("Selection does not belong to this image and mode")
                    selected.append((row["id"],json.loads(row["path"]),row["kind"]))
                if mode in ("deleted","signature") and not selected:
                    raise Denied("Select the deleted candidates to export")
                # A disk-backed uniqueness index identifies case/normalization collisions.
                c.execute("CREATE TEMP TABLE keys(k TEXT PRIMARY KEY)")
                ordinal=0
                # Point selections use indexed lookups even on a million-entry source.
                dirs=[p for _,p,k in selected if k=="dir"]
                ids={i for i,_,_ in selected}
                query="SELECT * FROM entries WHERE image=? AND deleted=?"
                if ids and not dirs:
                    c.execute("CREATE TEMP TABLE chosen(id INTEGER PRIMARY KEY)")
                    c.executemany("INSERT INTO chosen VALUES(?)",((i,) for i in ids))
                    query+=" AND id IN (SELECT id FROM chosen)"
                for e in c.execute(query+" ORDER BY id",
                                   (image,{"files":0,"deleted":1,"signature":2}[mode])):
                    rel=json.loads(e["path"])
                    if ids and e["id"] not in ids and not any(rel[:len(p)]==p for p in dirs):
                        continue
                    problem=e["problem"]
                    if mode=="deleted":
                        rel=["candidate-"+str(e["id"])+".bin"]
                        if e["kind"]!="file":
                            problem=problem or "Deleted directory or unsupported candidate"
                    try:
                        for name in rel:paths.component(name)
                        c.execute("INSERT INTO keys VALUES(?)",(paths.name_key(rel),))
                    except (Denied,sqlite3.IntegrityError) as exc:
                        problem=problem or "Unsafe name or case collision"
                        rel=["unavailable-"+str(e["id"])]
                    ordinal+=1
                    c.execute("INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                              (job,ordinal,e["id"],dump(rel),e["kind"],e["size"],
                               problem,"pending",None,None,None))
                if not ordinal:
                    raise Denied("Empty selection")
        return job

    def job(self,key):
        with self.connect() as c:
            j=c.execute("SELECT * FROM jobs WHERE id=?",(key,)).fetchone()
        if j is None:raise Denied("Unknown job")
        return j

    def check(self,job):
        root=Path(job["root"]); out=Path(job["output"])
        if (paths.directory_stamp(root)!=json.loads(job["root_stamp"]) or
            paths.directory_stamp(out)!=json.loads(job["output_stamp"]) or
            paths.directory_stamp(out/"staging")!=json.loads(job["staging_stamp"])):
            raise Denied("Destination or staging identity changed")
        if self.job(job["id"])["status"]!="running":
            raise Denied("Job stopped")

    def folder(self,job,parts):
        self.check(job)
        p=Path(job["output"])/"files"
        for i in range(len(parts)+1):
            if i:p/=paths.component(parts[i-1])
            key=dump(parts[:i])
            with self.connect() as c:
                row=c.execute("SELECT stamp FROM directories WHERE job=? AND path=?",(job["id"],key)).fetchone()
                if row:
                    if paths.directory_stamp(p)!=json.loads(row[0]):
                        raise Denied("Destination subdirectory replaced")
                else:
                    st=paths.mkdir_new(p)
                    c.execute("INSERT INTO directories VALUES(?,?,?)",(job["id"],key,dump(st)))
        return p

    def _update(self,key,n,status,digest=None,staged=None,stage_name=None):
        with self.connect() as c:
            c.execute("UPDATE items SET status=?,digest=?,staged_stamp=?,stage_name=? WHERE job=? AND ordinal=?",
                      (status,digest,staged,stage_name,key,n))

    def status(self,key):
        with self.connect() as c:
            return dict(c.execute("SELECT status,count(*) FROM items WHERE job=? GROUP BY status",(key,)).fetchall())

    def control(self,key,action):
        allowed={"pause":("running","queued","waiting-source"),"cancel":("running","queued","paused","interrupted","waiting-source"),
                 "resume":("paused","interrupted")}
        result={"pause":"paused","cancel":"cancelled","resume":"queued"}
        if action not in allowed:raise Denied("Unknown control")
        with self.connect() as c:
            placeholders=",".join("?"*len(allowed[action]))
            c.execute("UPDATE jobs SET status=? WHERE id=? AND status IN ("+placeholders+")",
                      (result[action],key,*allowed[action]))

    def run(self,key,*,after_publish=None):
        with self.connect() as c:
            if not c.execute("UPDATE jobs SET status='running',message='' WHERE id=? AND status='queued' AND due<=?",
                             (key,time.time())).rowcount:
                return
        job=self.job(key)
        try:
            if job["mode"]=="scan":
                self.index(job["image"],lambda:self.check(job))
                self.scan_signatures(job["image"],lambda:self.check(job))
                self.check(job)
                self._update(key,1,"scanned")
                with self.connect() as c:c.execute("UPDATE jobs SET status='completed' WHERE id=? AND status='running'",(key,))
                return
            with self.open_image(job["image"]) as f:
                image=reader.Image(f)
                filesystems={}
                # Iterate bounded pages, retain all rows on disk.
                last=0
                while True:
                    with self.connect() as c:
                        rows=list(c.execute("""SELECT items.*,entries.offset,entries.inode FROM items
                           LEFT JOIN entries ON entries.id=items.entry
                           WHERE job=? AND ordinal>? ORDER BY ordinal LIMIT 256""",(key,last)))
                    if not rows:break
                    for row in rows:
                        last=row["ordinal"];self.check(job)
                        if row["problem"]:
                            self._update(key,last,"excluded");continue
                        if row["kind"]=="dir":
                            self.folder(job,json.loads(row["path"]))
                            self._update(key,last,"verified");continue
                        if row["kind"]!="file":raise Denied("Unsupported entry")
                        def blocks():
                            if job["mode"]=="image":
                                f.seek(0)
                                yield from iter(lambda:f.read(paths.CHUNK),b"")
                            elif job["mode"]=="signature":
                                pos=row["offset"];remaining=row["size"]
                                while remaining:
                                    n=min(remaining,paths.CHUNK)
                                    b=image.read(pos,n)
                                    if len(b)!=n:raise Denied("Incomplete signature range")
                                    yield b;remaining-=n;pos+=n
                            else:
                                off=row["offset"]
                                if off not in filesystems:
                                    filesystems[off]=reader.tsk.FS_Info(image,offset=off)
                                yield from reader.content(filesystems[off],row["inode"],row["size"])
                        if job["mode"]=="image" and row["status"] not in ("publishing","verified"):
                            self.copy_raw(job,row,f,after_publish)
                        else:self.copy_item(job,row,blocks,after_publish)
            self.check(job)
            status=self.status(key)
            outcome="incomplete" if status.get("excluded") else "verified"
            with self.connect() as c:
                c.execute("UPDATE jobs SET status=? WHERE id=? AND status='running'",(outcome,key))
        except BaseException as exc:
            with self.connect() as c:
                next_status="waiting-source" if isinstance(exc,live.SourceUnavailable) and self.live_source(job["image"]) else "interrupted"
                c.execute("UPDATE jobs SET status=?,message=?,due=CASE WHEN ?='waiting-source' THEN ? ELSE due END WHERE id=? AND status='running'",
                          (next_status,str(exc)[:500],next_status,time.time()+5,key))
            raise

    def _raw_checkpoint(self,key,offset,length,sha):
        with self.connect() as c:c.execute("INSERT INTO image_chunks VALUES(?,?,?,?)",(key,offset,length,sha))

    def copy_raw(self,job,row,source,hook):
        """Resume a healthy image into its verified private stage, without
        truncating retained bytes or replacing a published result. A bad sector
        still interrupts this healthy-copy mode; no synthetic zero coverage.
        """
        key=job["id"];size=row["size"];parent=self.folder(job,[]);target=parent/"disk.raw"
        if target.exists() or target.is_symlink():raise Denied("Existing output will not be overwritten")
        with self.connect() as c:m=c.execute("SELECT * FROM image_maps WHERE job=?",(key,)).fetchone()
        if m is None:
            name="raw-"+uid()+".partial";stage=Path(job["output"])/"staging"/name
            with stage.open("xb") as f:
                f.flush();os.fsync(f.fileno());stamp=dump(paths.handle_identity(f))
            paths.sync_directory(stage.parent)
            with self.connect() as c:c.execute("INSERT INTO image_maps VALUES(?,?,?)",(key,name,stamp))
        else:name=m["stage_name"];stamp=m["stamp"];stage=Path(job["output"])/"staging"/paths.component(name)
        self.check(job)
        with paths.resume_stage(stage,json.loads(stamp)) as f:
            count=os.fstat(f.fileno()).st_size
            if count>size:raise Denied("Staged raw image exceeds the source")
            pos=0
            # Verify each durable chunk against its recorded digest before any
            # continuation. Memory stays bounded even for very large disks.
            with self.connect() as c:
                for chunk in c.execute("SELECT * FROM image_chunks WHERE job=? ORDER BY offset",(key,)):
                    self.check(job)
                    n=chunk["length"]
                    if chunk["offset"]!=pos or n<=0 or n>IMAGE_CHECKPOINT or pos+n>count:raise Denied("Raw image map is inconsistent")
                    h=hashlib.sha256();left=n
                    while left:
                        data=f.read(min(left,paths.CHUNK))
                        if not data:raise Denied("Retained raw image truncated")
                        h.update(data);left-=len(data)
                    if h.hexdigest()!=chunk["sha"]:raise Denied("Retained raw image verification failed")
                    pos+=n
            # A crash can leave bytes after the last committed checkpoint.
            # Accept them only after an exact reread of the protected source,
            # then fsync and commit. Never truncate even an uncommitted tail.
            source.seek(pos)
            while pos<count:
                n=min(IMAGE_CHECKPOINT,count-pos);left=n;h=hashlib.sha256()
                while left:
                    self.check(job);part=f.read(min(left,paths.CHUNK))
                    if not part or part!=source.read(len(part)):raise Denied("Uncommitted raw bytes differ from source")
                    h.update(part);left-=len(part)
                f.flush();os.fsync(f.fileno());self._raw_checkpoint(key,pos,n,h.hexdigest());pos+=n
            if shutil.disk_usage(parent).free<size-pos:raise Denied("Not enough destination space")
            while pos<size:
                self.check(job);n=min(IMAGE_CHECKPOINT,size-pos);left=n;h=hashlib.sha256()
                while left:
                    self.check(job);part=source.read(min(left,paths.CHUNK))
                    if not part:raise Denied("Incomplete raw read")
                    f.write(part);h.update(part);left-=len(part)
                f.flush();os.fsync(f.fileno());self._raw_checkpoint(key,pos,n,h.hexdigest());pos+=n
            digest=paths.hash_handle(f)
            if digest!=self.image(job["image"])["sha"]:raise Denied("Raw image digest differs from approved source baseline")
        self.check(job);self.folder(job,[])
        with paths.read_file(stage) as staged:
            if paths.handle_identity(staged)!=json.loads(stamp) or os.fstat(staged.fileno()).st_size!=size or paths.hash_handle(staged)!=digest:
                raise Denied("Verified raw stage changed before publication")
        self._update(key,row["ordinal"],"publishing",digest,stamp,name)
        paths.publish(stage,target);paths.sync_directory(parent)
        if hook:hook(row["ordinal"])
        revised=dict(row,status="publishing",digest=digest,staged_stamp=stamp,stage_name=name)
        self.copy_item(job,revised,lambda:(),None)

    def copy_item(self,job,row,blocks,hook):
        key=job["id"];n=row["ordinal"]; rel=json.loads(row["path"])
        parent=self.folder(job,rel[:-1]);target=parent/paths.component(rel[-1])
        stage=Path(job["output"])/"staging"/paths.component(row["stage_name"] or (str(n)+"-"+uid()+".partial"))
        def verify(path,digest,identity):
            with paths.read_file(path) as f:
                if paths.handle_identity(f)!=json.loads(identity):
                    raise Denied("Published or staged file identity changed")
                if os.fstat(f.fileno()).st_size!=row["size"] or paths.hash_handle(f)!=digest:
                    raise Denied("Published or staged file verification failed")
        if row["status"] in ("verified","publishing"):
            digest,identity=row["digest"],row["staged_stamp"]
            if target.exists() or target.is_symlink():
                verify(target,digest,identity)
            elif row["status"]=="publishing":
                verify(stage,digest,identity)
                self.check(job)
                paths.publish(stage,target)
                paths.sync_directory(parent)
                verify(target,digest,identity)
            else:
                raise Denied("Previously verified output is missing")
        else:
            if stage.exists() or stage.is_symlink():
                raise Denied("Staging attempt already exists")
            if target.exists() or target.is_symlink():
                raise Denied("Existing output will not be overwritten")
            if shutil.disk_usage(parent).free<row["size"]:
                raise Denied("Not enough destination space")
            h=hashlib.sha256();length=0
            with stage.open("xb") as out:
                for block in blocks():
                    self.check(job)
                    self.folder(job,rel[:-1])
                    length+=len(block)
                    if length>row["size"]:raise Denied("Overlong source")
                    out.write(block);h.update(block)
                out.flush();os.fsync(out.fileno())
                identity=dump(paths.handle_identity(out))
            if length!=row["size"]:raise Denied("Incomplete copy")
            digest=h.hexdigest()
            verify(stage,digest,identity)
            # Intent precedes no-replace publication. Record exact retained stage.
            self._update(key,n,"publishing",digest,identity,stage.name)
            self.check(job);self.folder(job,rel[:-1])
            paths.publish(stage,target)
            paths.sync_directory(parent)
            if hook:hook(n)
            verify(target,digest,identity)
        self._update(key,n,"verified",digest,identity,stage.name)

    def summaries(self, history=False, offset=0):
        """Read a consistent snapshot off the GUI thread. Active work stays visible."""
        with self.connect() as c:
            c.execute("BEGIN")
            where="" if history else "WHERE j.status IN ('running','waiting-source','queued','paused','interrupted')"
            rows=c.execute("""SELECT j.*, i.path AS source, s.label AS drive, s.source_key
                FROM jobs j JOIN images i ON i.id=j.image
                LEFT JOIN live_sources s ON s.image=i.id """+where+
                " ORDER BY j.rowid DESC LIMIT 101 OFFSET ?",(offset,)).fetchall()
            result=[]
            for row in rows[:100]:
                r=dict(row)
                groups=c.execute("""SELECT status,COUNT(*),SUM(size) FROM items
                                    WHERE job=? GROUP BY status""",(r["id"],)).fetchall()
                r["counts"]={k:n for k,n,_ in groups}
                r["total"]=sum(b for _,_,b in groups)
                r["done"]=sum(b for k,_,b in groups if k=="verified")
                if r["mode"]=="image" and r["status"]!="verified":
                    r["done"]=c.execute("SELECT COALESCE(SUM(length),0) FROM image_chunks WHERE job=?",(r["id"],)).fetchone()[0]
                result.append(r)
            return result,len(rows)>100

    def report(self,key):
        with self.connect() as c:
            c.execute("BEGIN")
            job=dict(c.execute("SELECT j.*,i.path AS source FROM jobs j JOIN images i ON i.id=j.image WHERE j.id=?",(key,)).fetchone())
            job["counts"]=dict(c.execute("SELECT status,count(*) FROM items WHERE job=? GROUP BY status",(key,)))
            source=c.execute("SELECT * FROM live_sources WHERE image=?",(job["image"],)).fetchone()
            if source:
                job["protected_source"]={k:source[k] for k in ("label","generation","protected_since")}
                job["source_baseline_sha256"]=c.execute("SELECT sha FROM images WHERE id=?",(job["image"],)).fetchone()[0]
                job["earlier_changes"]="Unknown before protection"
            if job["mode"]=="image":
                job["checkpointed_bytes"]=c.execute("SELECT COALESCE(SUM(length),0) FROM image_chunks WHERE job=?",(key,)).fetchone()[0]
            if job["mode"]=="scan":
                job["candidate_counts"]=dict(c.execute("SELECT deleted,count(*) FROM entries WHERE image=? AND deleted!=0 GROUP BY deleted",(job["image"],)).fetchall())
                job["inventory_notices"]=c.execute("SELECT count(*) FROM entries WHERE image=? AND problem!=''",(job["image"],)).fetchone()[0]
        if job["mode"]=="scan" and job["status"]=="completed":
            meaning="Scan finished. Review possible matches and save them separately. No files were exported."
        elif job["status"]!="verified" or set(job["counts"])!={"verified"}:
            meaning="No complete result confirmed. Check the status and remaining entries before relying on any output."
        elif job["mode"]=="image":
            meaning=("Whole protected disk copied and verified." if source else
                     "Saved image copy verified. This does not establish original physical sector coverage.")
        elif job["mode"] in ("signature","deleted"):
            meaning="Exported bytes verified. Original file names and contents may be incomplete."
        else:
            meaning="All selected entries verified."
        job["meaning"]=meaning
        return job

