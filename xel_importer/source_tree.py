"""Descriptor-relative source reader for a future qualified isolated mount.

A caller must supply a trusted, already opened directory FD. The production
constructor refuses writable or unqualified mounts. The explicit local fixture
constructor is used only by tests; there is no HTTP or physical device route.
"""
import os
from dataclasses import asdict
import stat
from . import storage
from .devices import SourceDenied
from .mount_view import verify_mount_view
from .source_names import posix_name_evidence

FILE_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK

class DirectoryReader:
    def __init__(self,root_fd,*,block_protected=False,driver_qualified=False,fixture=False,mount_evidence=None):
        self.fd=os.dup(root_fd)
        try:
            if not stat.S_ISDIR(os.fstat(self.fd).st_mode):raise SourceDenied("Source root is not a directory")
            self.mount=storage.mount_id(self.fd)
            self.fixture=fixture
            if not fixture:
                if not block_protected or not driver_qualified:
                    raise SourceDenied("Source mount, block protection or driver qualification unverified")
                if mount_evidence is None:
                    matches=[record for record in storage.mount_records() if record[0]==self.mount]
                    if not matches or "ro" not in matches[0][4]:
                        raise SourceDenied("Source mount, block protection or driver qualification unverified")
                else:verify_mount_view(self.fd,mount_evidence)
        except BaseException:
            os.close(self.fd);raise
        self.snapshot={}

    @property
    def closed(self):
        return self.fd is None
    
    def close(self):
        if self.fd is not None:
            os.close(self.fd);self.fd=None

    def _directory(self,parts):
        if self.closed:raise SourceDenied("Source directory released")
        fd=os.dup(self.fd)
        try:
            for part in parts:
                # A literal backslash is legal in Linux source data. Preserve it for
                # reporting even when the destination cannot represent the name.
                if not part or part in (".","..") or "/" in part or "\x00" in part:
                    raise SourceDenied("Invalid source path component")
                child=os.open(part,storage.DIR_FLAGS,dir_fd=fd)
                os.close(fd);fd=child
                if storage.mount_id(fd)!=self.mount:raise SourceDenied("Nested source mount excluded")
            return fd
        except BaseException:
            os.close(fd);raise

    def inventory(self):
        self.snapshot={}
        todo=[()]
        while todo:
            path=todo.pop()
            fd=self._directory(path)
            try:
                for name in sorted(os.listdir(fd)):
                    sub=(*path,name)
                    st=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    kind="dir" if stat.S_ISDIR(st.st_mode) else "file" if stat.S_ISREG(st.st_mode) else "link" if stat.S_ISLNK(st.st_mode) else "special"
                    note=""
                    evidence=posix_name_evidence(name)
                    if evidence.status=="review":
                        kind="unreadable";note="Undecodable source name; original bytes preserved for review"
                    if kind=="dir":
                        try:
                            child=self._directory(sub);os.close(child);todo.append(sub)
                        except (OSError,SourceDenied):
                            kind="unreadable";note="Source folder unavailable or nested mount"
                    self.snapshot[sub]=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,kind)
                    yield {"path":sub,"kind":kind,"bytes":st.st_size if kind=="file" else 0,
                           "mtime_ns":st.st_mtime_ns,"atime_ns":st.st_atime_ns,"note":note,
                           "name_evidence":asdict(evidence),
                           "source_bytes":st.st_size if stat.S_ISREG(st.st_mode) else None}
            finally:os.close(fd)

    def read(self,path,offset,length):
        if not 0<=length<=1024*1024 or offset<0:raise SourceDenied("Invalid source read range")
        expected=self.snapshot.get(tuple(path))
        if not expected or expected[-1]!="file":raise SourceDenied("Unlisted or nonregular source entry")
        parent=self._directory(path[:-1])
        try:
            fd=os.open(path[-1],FILE_FLAGS,dir_fd=parent)
            try:
                st=os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or storage.mount_id(fd)!=self.mount or (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,"file")!=expected:
                    raise SourceDenied("Source entry identity, type or size changed")
                return os.pread(fd,length,offset)
            finally:os.close(fd)
        finally:os.close(parent)
