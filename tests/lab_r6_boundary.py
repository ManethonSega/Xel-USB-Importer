"""Generated WAV spanning two old boundaries and a sparse existing image."""
from pathlib import Path
import tempfile, hashlib, os, struct, shutil, subprocess
from xel_importer import native_recovery as native, recovery_data, managed_usb as usb
from xel_importer.db import Database

def main():
    unit=1024**2
    length=132*unit
    start=128*unit-512
    header=struct.pack("<4sI4s4sIHHIIHH4sI",b"RIFF",36+length,b"WAVE",b"fmt ",16,1,1,44100,88200,2,16,b"data",length)
    total=262*unit
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        stage=root/"source.dd"
        job={"job":"a"*32,"total":256*1024**3,"engine":"xel"}
        with (root/usb.image_partial(job["job"])).open("wb") as w:
            w.seek(99*1024**3-512)
            w.write(b"a"*512)
        fd=os.open(root,os.O_DIRECTORY|os.O_RDONLY)
        try:
            usb.checkpoint(root,fd,job)
            assert job["done"]==99*1024**3
        finally:os.close(fd)
        print("PASS 99 GiB sparse partial observation only, no simulated resume",flush=True)
        source=root/"original"
        expected=hashlib.sha256(header)
        with source.open("wb") as w:
            w.seek(start)
            w.write(header)
            for i in range(length//unit):
                d=hashlib.shake_256(str(i).encode()).digest(unit)
                expected.update(d)
                w.write(d)
            w.truncate(total)
        with source.open("rb") as f:
            native.stage_source(stage,lambda offset,n:os.pread(f.fileno(),n,offset),total,lambda:True)
        folder=root/"out"
        folder.mkdir()
        exe=shutil.which("photorec")
        opts="partition_none,options,keep_corrupted_file_no,fileopt,everything,enable"
        if native.supports_mail(exe):opts+=",dovecot,disable"
        subprocess.run([exe,"/log","/d",str(folder/"carved"),"/cmd",str(stage),opts+",wholespace,search"],
                       cwd=folder,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,check=True)
        with recovery_data.storage(Database(root/"state"),lambda:None):
            entries=native._outputs(folder,"whole")
            assert any(ext==".wav" and len(data)==length+44 and hashlib.sha256(data).digest()==expected.digest()
                       for ext,data in entries),[(ext,len(data)) for ext,data in entries[:12]]
        print("PASS staged PhotoRec WAV across 128 and 256 MiB",start,length+44,expected.hexdigest())

if __name__=="__main__":main()
