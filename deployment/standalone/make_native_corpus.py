"""Build disposable regular filesystem images using distribution formatters.
No access to /dev or existing media. The resulting compressed test files are
bundled only for offline self-test, not real user input.
"""
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile

PAYLOAD=b"Xel known native file corpus\n"

def cmd(*args,env=None):
    subprocess.run(args,check=True,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=60)

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        payload=base/"sample.txt";payload.write_bytes(PAYLOAD)
        tree=base/"tree";tree.mkdir();(tree/"Empty").mkdir();(tree/"Nested").mkdir()
        (tree/"Nested"/"sample.txt").write_bytes(PAYLOAD)
        (tree/".hidden.txt").write_bytes(b"hidden\n")
        deep=tree
        for i in range(32):
            deep=deep/(f"long-directory-{i:02d}");deep.mkdir()
        (deep/"études-مرحبا.txt").write_bytes(PAYLOAD)
        for fs,size in (("fat32",40),("ext4",16),("ntfs",32),("exfat",16)):
            image=base/(fs+".img")
            with image.open("xb") as f:f.truncate(size*1024*1024)
            if fs=="fat32":
                cmd("mkfs.vfat","-F","32",str(image))
                cmd("mmd","-i",str(image),"::Empty","::Nested")
                cmd("mcopy","-i",str(image),str(payload),"::Nested/sample.txt")
            elif fs=="ext4":
                cmd("mkfs.ext4","-q","-F","-d",str(tree),str(image))
            elif fs=="ntfs":
                cmd("mkfs.ntfs","-F","-Q",str(image))
                cmd("ntfscp",str(image),str(payload),"/sample.txt")
            else:
                cmd("mkfs.exfat",str(image))
            with image.open("rb") as source,gzip.open(out/(fs+".img.gz"),"wb",compresslevel=5) as target:
                while data:=source.read(1024*1024):target.write(data)
            image.unlink()
if __name__=="__main__":main(Path(sys.argv[1]))
