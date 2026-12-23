"""Run 22 OCI proof for the explicitly authorized Docker hotplug workaround.

Creates a fresh read-only loop after the helper container starts, dynamically
creates one block node, proves bounded read and writable-open denial, then
removes the node and verifies the backing bytes are unchanged. No USB, pool,
boot disk or pre-existing block path is accepted as input.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid


def run(argv, timeout=30, check=True):
    return subprocess.run(argv, check=check, capture_output=True, text=True, timeout=timeout)


CREATE = r"""
import json,os
from pathlib import Path
from xel_importer.dplus_hotplug import ContainerBackend,HotplugRequest
row=json.loads(os.environ["XEL_REQUEST"])
request=HotplugRequest.parse(row)
ContainerBackend().create(request)
st=Path("/dev/sdz").lstat()
assert st.st_uid==10002 and st.st_gid==10001 and st.st_mode&0o777==0o440
"""

REMOVE = r"""
import json,os
from xel_importer.dplus_hotplug import ContainerBackend,HotplugRequest
request=HotplugRequest.parse(json.loads(os.environ["XEL_REQUEST"]))
ContainerBackend().remove(request)
"""

READ = r"""
import hashlib,os
fd=os.open("/dev/sdz",os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
try:
 data=os.pread(fd,131072,0)
 print(hashlib.sha256(data).hexdigest())
 try: os.open("/dev/sdz",os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
 except OSError: print("WRITE_DENIED")
 else: raise SystemExit("writable open unexpectedly allowed")
finally: os.close(fd)
"""


def main(image):
    if os.geteuid() != 0 or not shutil.which("docker") or not shutil.which("losetup"):
        raise RuntimeError("Root Docker/loop CI runner required")
    with tempfile.TemporaryDirectory(prefix="xel-dplus-hotplug-") as folder:
        root = Path(folder)
        backing = root / "source.bin"
        payload = (b"Xel dynamic D+ disposable bytes\n" * 8192)[:131072].ljust(131072, b"\0")
        backing.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        name = "xel-dplus-hotplug-" + uuid.uuid4().hex[:12]
        loop = None
        try:
            # Start first. The subsequently allocated loop proves the mapping is
            # dynamic rather than Docker's static --device assignment.
            run([
                "docker", "run", "-d", "--name", name, "--pull", "never",
                "--network", "none", "--read-only", "--pids-limit", "32",
                "--cpus", "1", "--memory", "256m", "--user", "0:0",
                "--cap-drop", "ALL", "--cap-add", "MKNOD", "--cap-add", "SETUID",
                "--cap-add", "SETGID", "--security-opt", "no-new-privileges",
                "--device-cgroup-rule", "b 7:* rm",
                "--entrypoint", "sleep", image, "infinity",
            ], timeout=60)
            inspected = json.loads(run(["docker", "inspect", name]).stdout)[0]
            host = inspected["HostConfig"]
            assert not host["Privileged"] and host["ReadonlyRootfs"]
            assert host["NetworkMode"] == "none" and not host["Devices"]
            assert set(host["CapAdd"]) == {"MKNOD", "SETUID", "SETGID"}
            assert host["DeviceCgroupRules"] == ["b 7:* rm"]

            loop = Path(run(["losetup", "--find", "--show", "--read-only", str(backing)]).stdout.strip())
            if not re.fullmatch(r"/dev/loop[0-9]+", str(loop)):
                raise RuntimeError("Unexpected disposable loop allocation")
            sysfs = Path("/sys/class/block") / loop.name
            dev = tuple(map(int, (sysfs / "dev").read_text().split(":")))
            seq = int((sysfs / "diskseq").read_text())
            initial = {
                "version": 1, "action": "add", "host_name": "sdb",
                "container_node": "sdz",
                "sysfs_path": str(sysfs.resolve()), "dev": list(dev),
                "diskseq": seq, "size": len(payload), "sector": 512,
                "port": "usb1/2", "model": "Disposable dynamic loop",
                "serial_hint": "lab-only", "partitions": [],
                "generation": "0" * 64,
            }
            identity = {k: initial[k] for k in (
                "host_name", "container_node", "sysfs_path", "dev", "diskseq",
                "size", "sector", "port", "model", "serial_hint", "partitions")}
            initial["generation"] = hashlib.sha256(
                json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            request = json.dumps(initial, separators=(",", ":"))

            run(["docker", "exec", "-e", "XEL_REQUEST=" + request, "--user", "0:0",
                 name, "python", "-c", CREATE])
            result = run(["docker", "exec", "--user", "10002:10001",
                          name, "python", "-c", READ]).stdout.splitlines()
            assert result == [digest, "WRITE_DENIED"], result

            # The web container is separate and never receives the helper node.
            absent = run(["docker", "run", "--rm", "--pull", "never", "--network", "none",
                          "--read-only", "--cap-drop", "ALL", "--security-opt",
                          "no-new-privileges", "--entrypoint", "python", image, "-c",
                          "from pathlib import Path; raise SystemExit(1 if Path('/dev/sdz').exists() else 0)"])
            assert absent.returncode == 0

            run(["docker", "exec", "-e", "XEL_REQUEST=" + request, "--user", "0:0",
                 name, "python", "-c", REMOVE])
            check = run(["docker", "exec", name, "python", "-c",
                         "from pathlib import Path; raise SystemExit(1 if Path('/dev/sdz').exists() else 0)"])
            assert check.returncode == 0
            assert hashlib.sha256(backing.read_bytes()).hexdigest() == digest
            print("PASS: dynamic post-start node, isolated web, nonroot exact read, writable denial, revoke and unchanged source")
        finally:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
            if loop is not None:
                current = (Path("/sys/class/block") / loop.name / "loop/backing_file").read_text().strip()
                if current == str(backing):
                    run(["losetup", "--detach", str(loop)])
                else:
                    raise RuntimeError("Loop ownership changed; refusing detach")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply exact local CI image")
    main(sys.argv[1])
