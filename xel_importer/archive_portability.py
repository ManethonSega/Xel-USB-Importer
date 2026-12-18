"""Stopped, local administrator reconciliation of retained image/map bytes.

No rebind, copy, deletion, source access, or grant is performed. Manifest is
private trusted metadata; verifying a copy does not authorize it for recovery.
"""
import hashlib
import json
import os
from pathlib import Path
import stat

from . import storage, verified_image
from .imaging import MAP_NAME, coverage, map_text
from .importer import descend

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

def build(db, root):
    entries=[];not_initialized=[]
    with db.singleton(), db.connect() as c:
        if not c.execute("SELECT 1 FROM roots WHERE id=?",(root,)).fetchone():raise RuntimeError("Unknown archive root")
        for raw in c.execute("SELECT * FROM images WHERE root_id=? ORDER BY id",(root,)):
            i=dict(raw);parts=json.loads(i["parts"])
            if i["inode"] is None:
                not_initialized.append(i["id"]);continue
            if i["status"]=="indexing":raise RuntimeError("Stop indexing before reconciliation")
            with storage.directory(db,i["user_id"],root,parts) as (g,folder):
                if json.dumps(g,sort_keys=True)!=i["root_identity"]:raise RuntimeError("Archive root authorization differs")
                if i["job_id"]:
                    t=c.execute("SELECT output_device,output_inode FROM archive_tasks WHERE job_id=?",(i["job_id"],)).fetchone()
                    f=os.fstat(folder)
                    if not t or (f.st_dev,f.st_ino)!=tuple(t):raise RuntimeError("Archive directory identity differs")
                rows=[dict(r) for r in c.execute("SELECT * FROM image_ranges WHERE image_id=? ORDER BY offset",(i["id"],))]
                ch=c.execute("SELECT size,sha256,chunk_size,digests FROM verified_chunks WHERE image_id=?",(i["id"],)).fetchone()
                if ch and tuple(ch)[:3]!=(i["size"],i["hash"],verified_image.CHUNK):raise RuntimeError("Trusted chunk metadata differs")
                fd=regular(folder,i["filename"],(i["device"],i["inode"]))
                try:record=fingerprint(fd,i["size"],bytes(ch["digests"]) if ch else None,rows)
                finally:os.close(fd)
                if i["hash"] and record["sha256"]!=i["hash"]:raise RuntimeError("Stored archive digest differs")
                entries.append({"image":i["id"],"kind":"image","path":[*parts,i["filename"]],**record,
                                "prior_digest_verified":bool(i["hash"])})
                if i["job_id"]:
                    coverage(rows,i["size"])
                    expected=map_text(i,rows)
                    mp=regular(folder,MAP_NAME,(i["map_device"],i["map_inode"]))
                    try:record=fingerprint(mp,len(expected))
                    finally:os.close(mp)
                    if record["sha256"]!=hashlib.sha256(expected).hexdigest():raise RuntimeError("Canonical map differs")
                    entries.append({"image":i["id"],"kind":"map","path":[*parts,MAP_NAME],**record,"prior_digest_verified":True})
    return {"format":1,"scope":"registered-image-and-map-bytes-only","root":root,"entries":entries,"not_initialized":not_initialized}

def write(db, root, path):
    path=Path(path).absolute()
    if path.exists() or path.is_symlink():raise RuntimeError("Choose a new private manifest path")
    data=build(db,root)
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
    if data.get("format")!=1 or data.get("scope")!="registered-image-and-map-bytes-only":raise RuntimeError("Invalid archive manifest")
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
        return len(data["entries"])
    finally:os.close(fd)
