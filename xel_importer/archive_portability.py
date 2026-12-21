"""Stopped, local administrator reconciliation of retained images and completed trees.

No rebind, copy, deletion, source access, or grant is performed. Manifest is
private trusted metadata; verifying a copy does not authorize it for recovery.
"""
import hashlib
import json
import os
from pathlib import Path
import stat
import re

from . import storage, verified_image
from .imaging import MAP_NAME, coverage, committed_map_text
from .importer import ImportDenied, descend

def regular(folder, name, identity=None):
    fd=os.open(storage.component(name),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=folder)
    try:
        s=os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or storage.mount_id(fd)!=storage.mount_id(folder) or (identity is not None and (s.st_dev,s.st_ino)!=identity):
            raise RuntimeError("Archive identity differs")
        return fd
    except BaseException:os.close(fd);raise

def fingerprint(fd, size=None, chunks=None, ranges=()):
    start=os.fstat(fd)
    if size is not None and start.st_size!=size:raise RuntimeError("Archive size differs")
    h=hashlib.sha256()
    step=verified_image.CHUNK
    chunk_count=0
    for offset in range(0,start.st_size,step):
        n=min(step,start.st_size-offset)
        data=os.pread(fd,n,offset)
        if len(data)!=n:raise RuntimeError("Short archive read")
        h.update(data)
        if chunks is not None:
            if hashlib.sha256(data).digest()!=chunks[chunk_count*32:chunk_count*32+32]:raise RuntimeError("Archive chunk digest differs")
            chunk_count+=1
    if chunks is not None and len(chunks)!=chunk_count*32:raise RuntimeError("Archive chunk manifest length differs")
    for r in ranges:
        if r["status"]!="+":continue
        if r["hash"] is None:raise RuntimeError("Readable range is missing its trusted digest")
        part=hashlib.sha256()
        for offset in range(r["offset"],r["offset"]+r["bytes"],step):
            n=min(step,r["offset"]+r["bytes"]-offset)
            data=os.pread(fd,n,offset)
            if len(data)!=n:raise RuntimeError("Short readable range")
            part.update(data)
        if part.hexdigest()!=r["hash"]:raise RuntimeError("Archive readable range digest differs")
    end=os.fstat(fd)
    def stamp(s):return (s.st_dev,s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns,s.st_nlink)
    if stamp(start)!=stamp(end):raise RuntimeError("Archive changed during validation")
    return {"bytes":start.st_size,"sha256":h.hexdigest()}

def _path(value):
    if not isinstance(value,list) or not value:
        raise RuntimeError("Invalid archive path")
    return tuple(storage.component(part) for part in value)

def _stamp(st):
    # Atime is allowed to change during a read-only audit.
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_nlink)

def _directory_identity(fd, expected):
    s=os.fstat(fd)
    if expected is not None and (s.st_dev,s.st_ino)!=expected:
        raise RuntimeError("Archive directory identity differs")

def _validate_tree(folder, expected, identities=None):
    """Match exact directories and file bytes without following symlinks/mounts.

    Expected names come from trusted completed-job records (or saved manifest).
    Never enumerate or descend into an unexpected entry.
    """
    identities=identities or {}
    before=_stamp(os.fstat(folder))
    children={():set()};observed={}
    for path,record in expected.items():
        if not path or record["kind"] not in ("file","dir"):
            raise RuntimeError("Invalid tree record")
        parent=path[:-1]
        if parent and (parent not in expected or expected[parent]["kind"]!="dir"):
            raise RuntimeError("Tree inventory is missing a parent directory")
        children.setdefault(parent,set()).add(path[-1])
        if record["kind"]=="dir":children.setdefault(path,set())
    # No recursion (deep original paths); each descriptor stays beneath root.
    for path,names in sorted(children.items()):
        with descend(folder,path) as fd:
            start=_stamp(os.fstat(fd));observed[path]=start
            _directory_identity(fd,identities.get(path))
            if set(os.listdir(fd))!=names:
                raise RuntimeError("Archive tree inventory differs (missing or extra entry)")
            for name in sorted(names):
                sub=(*path,name);record=expected[sub]
                if record["kind"]=="dir":
                    with descend(fd,(name,)) as child:
                        _directory_identity(child,identities.get(sub))
                    continue
                handle=regular(fd,name,identities.get(sub))
                try:
                    start_file=_stamp(os.fstat(handle))
                    actual=fingerprint(handle,record["bytes"])
                    if _stamp(os.fstat(handle))!=start_file:raise RuntimeError("Archive tree file changed during validation")
                    observed[sub]=start_file
                finally:os.close(handle)
                if actual["sha256"]!=record["sha256"]:raise RuntimeError("Archive tree file digest differs")
            if _stamp(os.fstat(fd))!=start or set(os.listdir(fd))!=names:
                raise RuntimeError("Archive tree changed during validation")
    # Detect a previously checked entry being replaced/changed while later
    # entries were read. This is not an atomic snapshot of external writes.
    for path,stamp in observed.items():
        if not path or expected[path]["kind"]=="dir":
            with descend(folder,path) as fd:current=_stamp(os.fstat(fd))
        else:
            with descend(folder,path[:-1]) as parent:
                handle=regular(parent,path[-1],identities.get(path))
                try:current=_stamp(os.fstat(handle))
                finally:os.close(handle)
        if current!=stamp:raise RuntimeError("Archive tree entry changed during validation")
    if _stamp(os.fstat(folder))!=before:raise RuntimeError("Archive tree root changed during validation")

def _tree_record(path,kind,size,digest):
    p=_path(path)
    if kind=="dir":
        return p,{"path":list(p),"kind":"dir"}
    if kind!="file" or type(size) is not int or size<0 or not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest):
        raise RuntimeError("Completed tree file has no trusted checksum")
    return p,{"path":list(p),"kind":"file","bytes":size,"sha256":digest}

def _completed_trees(db,c,root):
    trees=[];excluded=[]
    for j in c.execute("SELECT id,user_id,operation,state FROM jobs WHERE root_id=? AND operation IN ('import','recovery') ORDER BY id",(root,)):
        job=j["id"];op=j["operation"]
        if j["state"]!="completed":
            excluded.append({"job":job,"operation":op,"state":j["state"],"reason":"Incomplete output and staging are not certified"});continue
        if op=="import":
            t=c.execute("SELECT * FROM imports WHERE job_id=?",(job,)).fetchone()
            if t is None:raise RuntimeError("Completed import missing its destination record")
            parent=json.loads(t["destination_parts"]);name=t["destination_name"]
            rows=c.execute("SELECT * FROM import_entries WHERE job_id=? ORDER BY path",(job,))
        else:
            t=c.execute("SELECT * FROM archive_tasks WHERE job_id=?",(job,)).fetchone()
            if t is None:raise RuntimeError("Completed recovery missing its destination record")
            parent=json.loads(t["parent_parts"]);name=t["name"]
            rows=c.execute("SELECT * FROM recovery_entries WHERE job_id=? ORDER BY path",(job,))
        expected={};identities={};skipped=0
        for row in rows:
            if op=="import" and row["status"]=="skipped":
                skipped+=1;continue
            if op=="import" and row["status"]!="verified":raise RuntimeError("Completed import still has unverified records")
            path,record=_tree_record(json.loads(row["path"]),row["kind"],row["bytes"],
                                     row["expected_hash"] if op=="import" else row["sha256"])
            if path in expected:raise RuntimeError("Duplicate tree record")
            expected[path]=record
            if op=="import":
                if row["device"] is None or row["inode"] is None:raise RuntimeError("Import entry identity missing")
                identities[path]=(row["device"],row["inode"])
        # Recovery selection can create implicit parents that have no separate
        # entry in recovery_entries. Every implied directory remains required.
        if op=="recovery":
            for path in list(expected):
                for n in range(1,len(path)):
                    prefix=path[:n]
                    if prefix in expected and expected[prefix]["kind"]!="dir":raise RuntimeError("Recovery path conflict")
                    expected.setdefault(prefix,{"path":list(prefix),"kind":"dir"})
        if t["output_inode"] is None:raise RuntimeError("Completed tree has no retained output identity")
        with storage.directory(db,j["user_id"],root,parent) as (grant,fd):
            if not storage.same_archive_root(grant,t["root_identity"]):raise RuntimeError("Archive root authorization differs")
            _directory_identity(fd,(t["parent_device"],t["parent_inode"]))
            with descend(fd,(name,)) as output:
                identities[()]=(t["output_device"],t["output_inode"])
                _validate_tree(output,expected,identities)
        trees.append({"job":job,"operation":op,"path":[*parent,name],
                      "skipped_source_entries":skipped,"entries":[expected[p] for p in sorted(expected)]})
    return trees,excluded

def build(db, root, include_trees=False):
    entries=[];not_initialized=[]
    with db.singleton(), db.connect() as c:
        if not c.execute("SELECT 1 FROM roots WHERE id=?",(root,)).fetchone():raise RuntimeError("Unknown archive root")
        for raw in c.execute("SELECT * FROM images WHERE root_id=? ORDER BY id",(root,)):
            i=dict(raw);parts=json.loads(i["parts"])
            if i["inode"] is None:
                not_initialized.append(i["id"]);continue
            if i["status"]=="indexing":raise RuntimeError("Stop indexing before reconciliation")
            with storage.directory(db,i["user_id"],root,parts) as (g,folder):
                if not storage.same_archive_root(g,i["root_identity"]):raise RuntimeError("Archive root authorization differs")
                if i["job_id"]:
                    t=c.execute("SELECT output_device,output_inode FROM archive_tasks WHERE job_id=?",(i["job_id"],)).fetchone()
                    f=os.fstat(folder)
                    if not t or (f.st_dev,f.st_ino)!=tuple(t):raise RuntimeError("Archive directory identity differs")
                rows=[dict(r) for r in c.execute("SELECT * FROM image_ranges WHERE image_id=? ORDER BY offset",(i["id"],))]
                ch=c.execute("SELECT size,sha256,chunk_size,digests FROM verified_chunks WHERE image_id=?",(i["id"],)).fetchone()
                if ch and tuple(ch)[:3]!=(i["size"],i["hash"],verified_image.CHUNK):raise RuntimeError("Trusted chunk metadata differs")
                if i["job_id"]:coverage(rows,i["size"])
                fd=regular(folder,i["filename"],(i["device"],i["inode"]))
                try:record=fingerprint(fd,i["size"],bytes(ch["digests"]) if ch else None,rows)
                finally:os.close(fd)
                if i["hash"] and record["sha256"]!=i["hash"]:raise RuntimeError("Stored archive digest differs")
                entries.append({"image":i["id"],"kind":"image","path":[*parts,i["filename"]],**record,
                                "prior_digest_verified":bool(i["hash"])})
                if i["job_id"]:
                    coverage(rows,i["size"])
                    checkpoint=c.execute("SELECT * FROM native_checkpoints WHERE image_id=?",(i["id"],)).fetchone()
                    try:expected=committed_map_text(i,rows,checkpoint)
                    except ImportDenied as exc:raise RuntimeError(str(exc)) from exc
                    mp=regular(folder,MAP_NAME,(i["map_device"],i["map_inode"]))
                    try:record=fingerprint(mp,len(expected))
                    finally:os.close(mp)
                    if record["sha256"]!=hashlib.sha256(expected).hexdigest():raise RuntimeError("Canonical map differs")
                    entries.append({"image":i["id"],"kind":"map","path":[*parts,MAP_NAME],**record,"prior_digest_verified":True})
        trees,excluded=_completed_trees(db,c,root) if include_trees else ([],[])
    result={"format":1,"scope":"registered-image-and-map-bytes-only","root":root,"entries":entries,"not_initialized":not_initialized}
    if include_trees:
        result.update(format=2,scope="registered-images-maps-and-completed-output-trees",trees=trees,excluded_jobs=excluded)
    return result

def write(db, root, path, include_trees=False):
    path=Path(path).absolute()
    if path.exists() or path.is_symlink():raise RuntimeError("Choose a new private manifest path")
    data=build(db,root,include_trees)
    parent=storage.absolute_directory(path.parent)
    try:
        fd=os.open(path.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=parent)
        with os.fdopen(fd,"w") as f:json.dump(data,f,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
        os.fsync(parent)
    finally:os.close(parent)
    return data

def verify_copy(manifest, root):
    from .maintenance import _private_file
    with os.fdopen(_private_file(manifest),"r") as f:data=json.load(f)
    version=data.get("format")
    scopes={1:"registered-image-and-map-bytes-only",2:"registered-images-maps-and-completed-output-trees"}
    if version not in scopes or data.get("scope")!=scopes[version]:raise RuntimeError("Invalid archive manifest")
    if type(data.get("entries")) is not list or type(data.get("not_initialized")) is not list:
        raise RuntimeError("Invalid archive manifest entries")
    if version==2 and (type(data.get("trees")) is not list or type(data.get("excluded_jobs")) is not list):
        raise RuntimeError("Missing tree manifest section")
    fd=storage.absolute_directory(Path(root).absolute())
    try:
        for item in data["entries"]:
            parts=item["path"]
            if not isinstance(parts,list) or not parts:raise RuntimeError("Invalid archive path")
            for part in parts:storage.component(part)
            with descend(fd,parts[:-1]) as folder:
                if storage.mount_id(folder)!=storage.mount_id(fd):raise RuntimeError("Nested archive mount")
                file=regular(folder,parts[-1])
                try:actual=fingerprint(file,item["bytes"])
                finally:os.close(file)
                if actual["sha256"]!=item["sha256"]:raise RuntimeError("Archive copy digest differs")
        for tree in data.get("trees",[]) if version==2 else []:
            path=_path(tree["path"]);expected={}
            for e in tree["entries"]:
                parts,record=_tree_record(e["path"],e["kind"],e.get("bytes"),e.get("sha256"))
                if parts in expected:raise RuntimeError("Duplicate tree record")
                expected[parts]=record
            with descend(fd,path) as output:_validate_tree(output,expected)
        return len(data["entries"])+sum(len(tree["entries"]) for tree in data.get("trees",[]) if version==2)
    finally:os.close(fd)
