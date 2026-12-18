"""Populate a freshly generated exFAT fixture on an isolated CI runner.
No argument may identify a block node. Only the script's private image is mounted.
The package itself still uses unmounted, sealed regular image fixtures.
"""
import gzip
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

PAYLOAD=b"Xel known native file corpus\n"

def main(corpus):
    if os.geteuid()!=0:raise RuntimeError("Run as root only on an isolated disposable CI runner")
    with tempfile.TemporaryDirectory(prefix="xel-exfat-lab-") as tmp:
        base=Path(tmp);image=base/"source.bin";mount=base/"mount";mount.mkdir()
        with image.open("xb") as f:f.truncate(16*1024*1024)
        subprocess.run(["mkfs.exfat",str(image)],check=True,stdout=subprocess.DEVNULL,timeout=30)
        allocation=subprocess.run(["losetup","--find","--show",str(image)],capture_output=True,text=True,timeout=10)
        if allocation.returncode:
            print("BLOCKED: exFAT populated-file check cannot allocate disposable loop");return
        node=allocation.stdout.strip()
        if not re.fullmatch(r"/dev/loop[0-9]+",node):raise RuntimeError("Unexpected loop allocation")
        backing=Path("/sys/class/block")/Path(node).name/"loop/backing_file"
        def owned():return backing.read_text().strip()==str(image)
        if not owned():raise RuntimeError("Unexpected loop backing")
        mounted=False
        try:
            result=subprocess.run(["mount","-t","exfat","-o","nodev,nosuid,noexec",node,str(mount)],capture_output=True,timeout=15)
            if result.returncode:
                print("BLOCKED: runner cannot mount disposable exFAT fixture");return
            mounted=True
            (mount/"Nested").mkdir();(mount/"Empty").mkdir();(mount/"Nested"/"sample.txt").write_bytes(PAYLOAD)
            subprocess.run(["umount",str(mount)],check=True,timeout=15);mounted=False
            with image.open("rb") as f,gzip.open(corpus/"exfat.img.gz.new","wb") as target:
                while data:=f.read(1024*1024):target.write(data)
            # Controlled CI corpus replacement, not application/user data.
            os.chmod(corpus/"exfat.img.gz.new",0o644)
            os.replace(corpus/"exfat.img.gz.new",corpus/"exfat.img.gz")
            (corpus/"exfat-populated").touch()
            print("PASS: generated populated exFAT image, detached before parser")
        finally:
            if mounted:subprocess.run(["umount",str(mount)],check=True,timeout=15)
            if owned():subprocess.run(["losetup","--detach",node],check=True,timeout=15)
            else:raise RuntimeError("Loop backing changed; refusing detach")
if __name__=="__main__":main(Path(sys.argv[1]))
