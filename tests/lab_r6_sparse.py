"""Read back an entire sparse partial with deterministic markers and a dense suffix."""
import hashlib
import os
from pathlib import Path
import tempfile
from xel_importer import managed_usb as usb
from xel_importer.devices import SourceDenied

UNIT=1024**2
PREFIX=99*1024**3
TOTAL=PREFIX+3*UNIT
markers={n:hashlib.shake_256(str(n).encode()).digest(UNIT) for n in
         (0,40*1024, PREFIX//UNIT-1, PREFIX//UNIT, PREFIX//UNIT+1, PREFIX//UNIT+2)}
zero=bytes(UNIT)


def source(pos,n):
    assert pos%UNIT==0 and n==UNIT
    return markers.get(pos//UNIT,zero)


def exercise():
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)
        row=dict(action="image",total=TOTAL,resuming=True,engine="xel",job="c"*32)
        part=path/usb.image_partial(row['job'])
        with part.open('wb') as f:
            for i,data in markers.items():
                if i*UNIT<PREFIX:
                    f.seek(i*UNIT)
                    f.write(data)
            os.fsync(f.fileno())
        old=part.stat()
        assert old.st_size==PREFIX and old.st_blocks*512<PREFIX
        fd=os.open(path,os.O_DIRECTORY|os.O_RDONLY)
        try:
            for engine in ("ddrescue","xel"):
                row["engine"]=engine
                try:
                    usb.checkpoint(path,fd,row)
                    if engine=='xel':
                        usb.verified_file(fd,'disk.img',TOTAL,lambda *_:zero,row,lambda:True)
                except SourceDenied as exc:
                    print('EXPECTED',engine,exc,flush=True)
                else:
                    raise AssertionError('missing map or different source was trusted')
                assert part.stat().st_size==PREFIX and part.stat().st_ino==old.st_ino
            digest,chunks,_=usb.verified_file(fd,'disk.img',TOTAL,source,row,lambda:True)
        finally:
            os.close(fd)
        final=path/'disk.img'
        assert final.stat().st_ino==old.st_ino and final.stat().st_size==TOTAL
        assert row['done']==TOTAL and row['reused']==PREFIX
        with final.open('rb') as f:
            for i,data in markers.items():
                f.seek(i*UNIT)
                assert f.read(UNIT)==data
        print('PASS 99 GiB sparse Xel partial rechecked, 3 MiB appended, full readback, same inode',digest,len(chunks))


if __name__=='__main__':
    exercise()
