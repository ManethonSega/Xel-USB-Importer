"""Terminate a separate writer on disposable disk at three durable checkpoints."""
import hashlib
import os
from pathlib import Path
import tempfile
from xel_importer import managed_usb as usb
from xel_importer.devices import SourceDenied

UNIT=1024**2
def block(pos,n):
    return hashlib.shake_256(str(pos).encode()).digest(n)

def exercise(percent):
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)
        fd=os.open(target,os.O_RDONLY|os.O_DIRECTORY)
        part=target/usb.image_partial("6"*32)
        row=dict(job="6"*32,action="image",engine="unearth",done=0,total=100*UNIT)
        try:
            child=os.fork()
            if not child:
                try:
                    def fault(pos,n):
                        if pos==percent*UNIT:
                            while part.stat().st_size<pos:
                                import time
                                time.sleep(.005)
                            with part.open("rb") as f:os.fsync(f.fileno())
                            os._exit(47)
                        return block(pos,n)
                    usb.verified_file(fd,"disk.img",row["total"],fault,row,lambda:True)
                finally:os._exit(2)
            assert os.waitpid(child,0)[1]==47<<8
            ident=part.stat()
            assert ident.st_size==percent*UNIT
            row["resuming"]=True
            usb.checkpoint(target,fd,row)
            try:
                usb.verified_file(fd,"disk.img",row["total"],lambda p,n:b"Z"*n,row,lambda:True)
            except SourceDenied:pass
            else:raise AssertionError("Replaced source accepted")
            assert part.stat().st_size==ident.st_size and part.stat().st_ino==ident.st_ino
            digest,_,_=usb.verified_file(fd,"disk.img",row["total"],block,row,lambda:True)
            assert row["reused"]==percent*UNIT and row["done"]==row["total"]
            final=target/"disk.img"
            assert final.stat().st_ino==ident.st_ino
            h=hashlib.sha256()
            with final.open("rb") as f:
                for i in range(100):
                    data=f.read(UNIT)
                    assert data==block(i*UNIT,UNIT)
                    h.update(data)
            assert h.hexdigest()==digest
            print("PASS killed shared writer",percent,"percent, replacement denied, inode reused, exact output",digest,flush=True)
        finally:os.close(fd)

if __name__=="__main__":
    for point in (1,40,99):exercise(point)
