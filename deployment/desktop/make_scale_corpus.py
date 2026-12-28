"""Generate disposable ext4 images with independently known path sets on Linux."""
from pathlib import Path
import gzip
import shutil
import subprocess
import sys
import tempfile

def cmd(*args):
    subprocess.run(args,check=True)
def pack(image,dest):
    with image.open("rb") as f,gzip.open(dest,"wb",compresslevel=1) as out:
        shutil.copyfileobj(f,out,1024*1024)
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);tree=root/"tree";tree.mkdir()
        # The same independent path pattern as Run 23, without importing its
        # Linux-specific parser. Every 999th file stores an independent marker.
        for i in range(1000):
            sub=tree/f"d{i:04}";sub.mkdir()
            for j in range(999):
                p=sub/f"record-{i:04}-{j:04}.txt"
                with p.open("xb") as f:
                    if j==998:f.write(f"known:{i}".encode())
        image=root/"large.img"
        with image.open("xb") as f:f.truncate(1000*1024**2)
        cmd("mkfs.ext4","-q","-F","-b","4096","-N","1050000","-d",str(tree),str(image))
        cmd("debugfs","-w","-R","rmdir lost+found",str(image))
        pack(image,out/"million.img.gz")
        deep=root/"deep";deep.mkdir()
        leaf=deep.joinpath(*("d",)*600,"tail.txt")
        leaf.parent.mkdir(parents=True);leaf.write_bytes(b"correct")
        image=root/"deep.img"
        with image.open("xb") as f:f.truncate(32*1024**2)
        cmd("mkfs.ext4","-q","-F","-d",str(deep),str(image))
        pack(image,out/"deep.img.gz")
if __name__=="__main__":main(Path(sys.argv[1]))
