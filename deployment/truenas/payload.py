"""Streaming sparse image transport. All output names are fixed, no archive extraction."""
from pathlib import Path
import errno
import hashlib
import json
import os
import struct
import zipfile

HEADER = struct.Struct('>QI')
BLOCK = 1024*1024
LIMITS = {'system.raw':10*1024**3,'state.raw':30*1024**3,'portal':32*1024**2}


def pack_file(out,path):
    digest=hashlib.sha256()
    size=path.stat().st_size
    with path.open('rb',buffering=0) as f:
        at=0
        while at<size:
            try:at=os.lseek(f.fileno(),at,os.SEEK_DATA)
            except OSError as e:
                if e.errno==errno.ENXIO:break
                raise
            end=min(os.lseek(f.fileno(),at,os.SEEK_HOLE),size)
            f.seek(at)
            while at<end:
                data=f.read(min(BLOCK,end-at))
                if not data:raise ValueError('Short source')
                if data.count(0)!=len(data):
                    chunk=HEADER.pack(at,len(data))+data
                    out.write(chunk)
                    digest.update(chunk)
                at+=len(data)
    return dict(size=size,sha256=digest.hexdigest())


class Payload:
    def __init__(self,path):
        self.path=path

    def initial_bytes(self):
        # Sparse disk holes do not require physical storage.
        with zipfile.ZipFile(self.path) as z:
            return sum(z.getinfo(n+'.blocks').file_size for n in LIMITS)

    def unpack(self,dest,system_only=False,portal_only=False):
        with zipfile.ZipFile(self.path) as z:
            meta=json.loads(z.read('images.json'))
            for name in (['portal'] if portal_only else ['system.raw','portal'] if system_only else LIMITS):
                size=meta[name]['size']
                if not 0<size<=LIMITS[name]:raise ValueError('Invalid size')
                digest=hashlib.sha256()
                with z.open(name+'.blocks') as src, open(dest/name,'xb') as f:
                    os.fchmod(f.fileno(),0o600)
                    at=0
                    while head:=src.read(HEADER.size):
                        pos,n=HEADER.unpack(head)
                        if pos<at or not 1<=n<=BLOCK or pos+n>size:
                            raise ValueError('Invalid sparse image')
                        chunk=src.read(n)
                        if len(chunk)!=n:raise ValueError('Truncated image')
                        digest.update(head+chunk)
                        f.seek(pos)
                        f.write(chunk)
                        at=pos+n
                    if digest.hexdigest()!=meta[name]['sha256']:
                        raise ValueError('Damaged image')
                    f.truncate(size)
                    f.flush()
                    os.fsync(f.fileno())
