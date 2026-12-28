"""Shared read-only TSK bindings. Executed in the ordinary-user job process.

No physical paths reach the parser. TSK reads from an already opened regular file.
Release qualification still requires an OS confinement boundary for untrusted media.
"""
import json
import os
import pytsk3 as tsk
from .paths import Denied, handle_stamp, component

class Image(tsk.Img_Info):
    def __init__(self, handle):
        self.handle = handle
        self.live = getattr(handle, "protected_source", False)
        self.identity = None if self.live else handle_stamp(handle)
        self.length = handle.length if self.live else self.identity[2]
        super().__init__(url="", type=tsk.TSK_IMG_TYPE_EXTERNAL)
    def get_size(self):
        return self.length
    def read(self, offset, size):
        if (offset < 0 or size < 0 or offset > self.length or
                size > self.length-offset):
            raise Denied("Read outside the reviewed image")
        if not self.live and handle_stamp(self.handle) != self.identity:
            raise Denied("Source image changed")
        self.handle.seek(offset)
        return self.handle.read(size)
    def close(self):
        pass  # The job owns the handle.

def volumes(image):
    try:
        vs=tsk.Volume_Info(image)
    except OSError:
        fs=tsk.FS_Info(image, offset=0)
        if int(fs.info.block_size)*int(fs.info.block_count)>image.length:raise Denied("Filesystem extent exceeds image")
        yield 1, 0, image.length, fs
        return
    found=False
    for v in vs:
        if not v.flags & tsk.TSK_VS_PART_FLAG_ALLOC:
            continue
        found=True
        start, length=int(v.start)*vs.info.block_size,int(v.len)*vs.info.block_size
        if start<0 or length<=0 or start+length>image.length:
            yield int(v.addr),start,length,None
            continue
        try:
            fs=tsk.FS_Info(image,offset=start)
            if int(fs.info.block_size)*int(fs.info.block_count)>length:
                fs=None
        except (OSError, RuntimeError):
            fs=None
        yield int(v.addr),start,length,fs
    if not found:
        fs=tsk.FS_Info(image,offset=0)
        if int(fs.info.block_size)*int(fs.info.block_count)>image.length:
            raise Denied("Filesystem extent exceeds image")
        yield 1,0,image.length,fs

def walk(fs, prefix):
    """Iterative traversal. No fixed lifetime entry count or tree depth cutoff."""
    seen={int(fs.info.root_inum)}
    ntfs=int(fs.info.ftype)==int(tsk.TSK_FS_TYPE_NTFS)
    named_deleted=set()
    stack=[(iter(fs.open_dir(inode=fs.info.root_inum)),tuple(prefix))]
    while stack:
        it,parent=stack[-1]
        try:
            node=next(it)
        except StopIteration:
            stack.pop()
            continue
        info=node.info
        if not info.name or info.name.name in (b".",b".."):
            continue
        raw=info.name.name
        name=raw.decode("utf-8","surrogateescape")
        meta=info.meta
        if meta and meta.type in (tsk.TSK_FS_META_TYPE_VIRT,tsk.TSK_FS_META_TYPE_VIRT_DIR):
            continue  # synthetic TSK controls, not on-disk files
        path=(*parent,name)
        deleted=bool(info.name.flags & tsk.TSK_FS_NAME_FLAG_UNALLOC)
        kind="unreadable"
        problem=""
        try:
            component(name)
        except Denied as exc:
            problem=str(exc)
        if meta:
            if meta.type==tsk.TSK_FS_META_TYPE_REG:kind="file"
            elif meta.type==tsk.TSK_FS_META_TYPE_DIR:kind="dir"
            else:kind="unsupported"
        inum=int(meta.addr) if meta else -1
        size=int(meta.size) if kind=="file" else 0
        # A stale deleted name may refer to a newly allocated file.
        if deleted and meta and meta.flags & tsk.TSK_FS_META_FLAG_ALLOC:
            problem="Deleted record refers to currently allocated metadata"
        if deleted and meta and hasattr(info.name,"meta_seq") and hasattr(meta,"seq"):
            if info.name.meta_seq and meta.seq and info.name.meta_seq!=meta.seq:
                problem="Deleted metadata sequence mismatch"
        if kind=="unreadable" or kind=="unsupported" or size<0:
            problem=problem or "Unsupported or unreadable entry"
        if kind=="dir" and not deleted and not problem:
            if inum in seen:
                problem="Repeated directory identity"
            else:
                seen.add(inum)
                try:
                    children=iter(fs.open_dir(inode=inum))
                except (OSError, RuntimeError):
                    problem="Cannot read directory"
                else:
                    yield path,kind,size,inum,deleted,problem
                    stack.append((children,path))
                    continue
        if ntfs and deleted and kind=="file" and not problem:
            named_deleted.add(inum)
        yield path,kind,size,inum,deleted,problem
    # A removed NTFS directory entry may leave an intact unallocated MFT
    # record without a usable name. The virtual TSK orphan listing alone is
    # insufficient (confirmed on the generated native Windows disk). Walk
    # the complete metadata range, retaining candidate provenance by inode.
    if ntfs:
        unavailable=0
        for inode in range(int(fs.info.first_inum),int(fs.info.last_inum)+1):
            if inode in named_deleted:continue
            try:
                item=fs.open_meta(inode=inode)
                meta=item.info.meta
                if not meta:continue
                if (meta.type==tsk.TSK_FS_META_TYPE_REG and
                        meta.flags & tsk.TSK_FS_META_FLAG_UNALLOC and
                        meta.flags & tsk.TSK_FS_META_FLAG_USED and
                        not meta.flags & tsk.TSK_FS_META_FLAG_ALLOC and int(meta.size)>=0):
                    # No original name or path is established by this record.
                    yield (*prefix,"$XelDeletedOrphans",f"candidate-{inode}.bin"),"file",int(meta.size),inode,True,""
            except (OSError,RuntimeError):
                unavailable+=1  # unused slots and unreadable records both occur
        if unavailable:
            yield (*prefix,"$XelDeletedOrphans","metadata-scan-notice"),"unreadable",0,-1,True,f"{unavailable} metadata slots unused or unreadable; recovery may be incomplete"

def content(fs, inode, size):
    f=fs.open_meta(inode=inode)
    if not f.info.meta or f.info.meta.type!=tsk.TSK_FS_META_TYPE_REG or f.info.meta.size!=size:
        raise Denied("Metadata no longer matches the selected regular file")
    pos=0
    while pos<size:
        n=min(1024*1024,size-pos)
        b=f.read_random(pos,n)
        if len(b)!=n:
            raise Denied("Incomplete file read")
        yield bytes(b)
        pos+=n

def path_json(parts):
    return json.dumps(parts,ensure_ascii=True,separators=(",",":"))
