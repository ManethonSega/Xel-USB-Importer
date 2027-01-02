"""Standalone dense private storage and publication qualification, disposable files only."""
from pathlib import Path
import tempfile, hashlib, os, mmap, shutil
from xel_importer import native_recovery, recovery_data, managed_usb
from xel_importer.db import Database

def main():
    unit=1024**2
    with tempfile.TemporaryDirectory(dir=".") as scratch:
        root=Path(scratch).resolve()
        n=4096*unit+4097
        assert shutil.disk_usage(root).free>2*n+unit*512
        f=root/"input.bin"
        h=hashlib.sha256()
        with f.open("wb") as w:
            for i in range(0,n,unit):
                d=hashlib.shake_256(str(i).encode()).digest(min(n-i,unit))
                w.write(d)
                h.update(d)
        key=h.hexdigest()
        assert f.stat().st_blocks*512>=n
        db=Database(root/"state")
        with recovery_data.storage(db,lambda:None):
            with native_recovery._read_regular(f,None) as data:
                assert isinstance(data,mmap.mmap)
                assert recovery_data.encode(data,key)=={"chunks":key}
        f.unlink()
        blocks=recovery_data.Blocks(db,{"bytes":n,"sha256":key})
        blocks.verify(lambda:None)
        for i in (16,128,256,1025,4096):
            expected=hashlib.shake_256(str((i-1)*unit).encode()).digest(unit)[-1:]+hashlib.shake_256(str(i*unit).encode()).digest(1)
            assert blocks[i*unit-1:i*unit+1]==expected
        row=dict(action="recover",done=0,total=n)
        fd=os.open(root,os.O_DIRECTORY|os.O_RDONLY)
        try:
            managed_usb.verified_file(fd,"output.bin",n,lambda p,k:blocks[p:p+k],row,lambda:None)
        finally:os.close(fd)
        with (root/"output.bin").open("rb") as stream:
            assert hashlib.file_digest(stream,"sha256").hexdigest()==key
        print("PASS dense SQLite, high range read, verified export",n,key)

if __name__=="__main__":main()
