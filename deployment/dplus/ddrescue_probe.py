"""Optional real ddrescue resume check on the sealed synthetic descriptor only."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
from fd_probe import PAYLOAD, pass_fixture

def main():
    binary=shutil.which("ddrescue")
    if not binary:
        print("BLOCKED: GNU ddrescue not installed")
        return 2
    with tempfile.TemporaryDirectory() as work:
        image=Path(work)/"fixture.img"
        progress=Path(work)/"fixture.map"
        helper,worker=socket.socketpair(socket.AF_UNIX,socket.SOCK_DGRAM)
        with helper,worker:
            fd=pass_fixture(helper,worker,"fixture")
            try:
                source=f"/proc/self/fd/{fd}"
                # Stop at an explicit acquisition size and resume the same map.
                # This checks partial acquisition, not unplug or physical error behavior.
                for options in (["--size=4096"],[]):
                    subprocess.run([binary,"--no-scrape",*options,source,str(image),str(progress)],
                                   pass_fds=(fd,),check=True,timeout=30)
                if image.read_bytes()!=PAYLOAD:
                    raise RuntimeError("Image does not match the sealed fixture")
                print("PASS: actual ddrescue descriptor acquisition and map continuation")
            finally:
                os.close(fd)
    return 0
if __name__=="__main__":
    raise SystemExit(main())
