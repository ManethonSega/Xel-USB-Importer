"""Bounded read-only view anchored to a trusted catalog's full-image digest.

The catalog commits chunk digests only after a stable whole-file hash. This
view does not claim storage is immutable: it admits only validated bytes,
checks permission and inode state before/after each read and retains at most
one verified immutable chunk in memory. Never accepts raw devices or paths.
"""
import fcntl
import hashlib
import os
import stat

from .devices import SourceDenied

CHUNK=4*1024**2
MAX_READ=1024**2
MAX_SIZE=2**63-1  # signed file offsets and SQLite INTEGER

class IntegrityDenied(SourceDenied):
    pass

def identity(st):
    return st.st_dev,st.st_ino,st.st_size,st.st_nlink,st.st_mtime_ns,st.st_ctime_ns

def manifest_length(size):
    return ((size+CHUNK-1)//CHUNK)*32

class VerifiedImage:
    def __init__(self,fd,size,digests,authorized):
        self.fd=fd;self.size=size;self.authorized=authorized
        st=os.fstat(fd)
        if (type(size) is not int or not 512<=size<=MAX_SIZE or size%512 or
            not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size!=size or
            fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY or
            not isinstance(digests,bytes) or len(digests)!=manifest_length(size)):
            raise SourceDenied("Verified saved-image descriptor or manifest invalid")
        self.identity=identity(st);self.digests=digests
        self.cached=None
        self.check()
    def check(self):
        if not self.authorized() or identity(os.fstat(self.fd))!=self.identity:
            self.cached=None
            raise IntegrityDenied("Saved-image identity or authorization changed")
    def verify_digest(self,expected):
        """Revalidate all current bytes before publishing detached cached output."""
        self.check()
        digest=hashlib.sha256()
        for start in range(0,self.size,CHUNK):
            self.check()
            length=min(CHUNK,self.size-start)
            data=os.pread(self.fd,length,start)
            if len(data)!=length or hashlib.sha256(data).digest()!=self.digests[(start//CHUNK)*32:(start//CHUNK+1)*32]:
                raise IntegrityDenied("Saved-image chunk differs from catalog before export")
            digest.update(data)
        self.check()
        if digest.hexdigest()!=expected:
            raise IntegrityDenied("Saved-image digest differs from catalog before export")
    def read(self,offset,length):
        if (type(offset) is not int or type(length) is not int or
            not 0<=offset<=self.size or not 0<=length<=MAX_READ or length>self.size-offset):
            raise SourceDenied("Bounded saved-image read refused")
        self.check()
        out=bytearray()
        while len(out)<length:
            pos=offset+len(out);index=pos//CHUNK
            if self.cached is None or self.cached[0]!=index:
                start=index*CHUNK;n=min(CHUNK,self.size-start)
                payload=os.pread(self.fd,n,start)
                if len(payload)!=n or hashlib.sha256(payload).digest()!=self.digests[index*32:(index+1)*32]:
                    self.cached=None
                    raise IntegrityDenied("Saved-image chunk differs from catalog")
                self.check()
                self.cached=(index,payload)
            payload=self.cached[1];relative=pos%CHUNK
            out.extend(payload[relative:relative+min(length-len(out),len(payload)-relative)])
            self.check()
        return bytes(out)
