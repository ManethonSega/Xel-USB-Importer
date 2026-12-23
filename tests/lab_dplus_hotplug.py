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
import time
import uuid


def run(argv, timeout=30, check=True):
    return subprocess.run(argv, check=check, capture_output=True, text=True, timeout=timeout)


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


def write_json(path, value, mode=0o600, gid=0):
    path.write_text(json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n")
    os.chown(path, 0, gid)
    path.chmod(mode)


def main(image):
    if os.geteuid() != 0 or not shutil.which("docker") or not shutil.which("losetup"):
        raise RuntimeError("Root Docker/loop CI runner required")
    with tempfile.TemporaryDirectory(prefix="xel-dplus-hotplug-") as folder:
        root = Path(folder)
        backing = root / "source.bin"
        payload = (b"Xel dynamic D+ disposable bytes\n" * 8192)[:131072].ljust(131072, b"\0")
        backing.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        config = root / "config"
        state = root / "state"
        runtime = root / "runtime"
        for directory in (config, state, runtime):
            directory.mkdir(mode=0o700)
        os.chown(config, 0, 10001)
        config.chmod(0o750)
        runtime.chmod(0o755)
        manager_runtime = runtime / "manager"
        authority_runtime = runtime / "authority"
        manager_runtime.mkdir(mode=0o750)
        authority_runtime.mkdir(mode=0o750)
        os.chown(manager_runtime, 0, 10001)
        os.chown(authority_runtime, 10002, 10001)
        manager_runtime.chmod(0o2750)
        authority_runtime.chmod(0o2750)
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
                "--mount", f"type=bind,src={config},dst=/etc/xel-dplus,readonly",
                "--mount", f"type=bind,src={state},dst=/var/lib/xel-dplus",
                "--mount", f"type=bind,src={runtime},dst=/run/xel-dplus",
                "--entrypoint", "python", image, "-m", "xel_importer.dplus_hotplug", "serve",
            ], timeout=60)
            inspected = json.loads(run(["docker", "inspect", name]).stdout)[0]
            host = inspected["HostConfig"]
            assert not host["Privileged"] and host["ReadonlyRootfs"]
            assert host["NetworkMode"] == "none" and not host["Devices"]
            assert {item.upper().removeprefix("CAP_") for item in host["CapAdd"]} == {"MKNOD", "SETUID", "SETGID"}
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
            from xel_importer.c_authority import record_token
            from xel_importer.dplus_hotplug import HotplugRequest
            parsed = HotplugRequest.parse(initial)
            policy = {
                "purpose": "authorized-docker-hotplug",
                "controller": "0000:00:14.0", "port": "usb1/2",
                "node": "sdz", "dev": list(dev), "diskseq": seq,
                "observation": record_token(parsed.record()),
                "destinations": {"lab": [7]},
            }
            write_json(config / "policy.json", policy, mode=0o640, gid=10001)
            write_json(config / "hotplug.json", initial, mode=0o640, gid=10001)

            manager_code = (
                "import json; from xel_importer.dplus_hotplug import manager_health; "
                "print(json.dumps(manager_health()))"
            )
            for _ in range(80):
                ready = run(["docker", "exec", "--user", "10001:10001",
                             name, "python", "-c", manager_code], check=False)
                if ready.returncode == 0:
                    try:
                        if json.loads(ready.stdout)["state"] == "disabled":
                            break
                    except (ValueError, KeyError, TypeError):
                        pass
                time.sleep(.1)
            else:
                raise RuntimeError("D+ manager did not start")

            enable = (
                "import json; from xel_importer.dplus_hotplug import set_manager_enabled; "
                "print(json.dumps(set_manager_enabled(True)))"
            )
            enabled = json.loads(run(["docker", "exec", "--user", "10001:10001",
                                      name, "python", "-c", enable]).stdout)
            assert enabled["enabled"] and enabled["active"], enabled
            health_code = (
                "import json; from xel_importer.dplus_authority import helper_health; "
                "print(json.dumps(helper_health()))"
            )
            for _ in range(80):
                health = json.loads(run(["docker", "exec", "--user", "10001:10001",
                                         name, "python", "-c", health_code]).stdout)
                if health["state"] == "docker-hotplug":
                    break
                time.sleep(.1)
            else:
                logs = run(["docker", "logs", name], check=False)
                detail = (logs.stdout + logs.stderr).strip()[-2000:]
                raise RuntimeError(f"Dynamic authority did not start: {health}; helper log: {detail}")
            result = run(["docker", "exec", "--user", "10002:10001",
                          name, "python", "-c", READ]).stdout.splitlines()
            assert result == [digest, "WRITE_DENIED"], result

            # The web container is separate and never receives the helper node.
            absent = run(["docker", "run", "--rm", "--pull", "never", "--network", "none",
                          "--read-only", "--cap-drop", "ALL", "--security-opt",
                          "no-new-privileges", "--entrypoint", "python", image, "-c",
                          "from pathlib import Path; raise SystemExit(1 if Path('/dev/sdz').exists() else 0)"])
            assert absent.returncode == 0

            disable = (
                "import json; from xel_importer.dplus_hotplug import set_manager_enabled; "
                "print(json.dumps(set_manager_enabled(False)))"
            )
            disable_run = run(["docker", "exec", "--user", "10001:10001",
                               name, "python", "-c", disable], check=False)
            if disable_run.returncode != 0:
                logs = run(["docker", "logs", name], check=False)
                detail = (logs.stdout + logs.stderr).strip()[-2000:]
                error = disable_run.stderr.strip()[-1000:]
                raise RuntimeError(
                    f"Dynamic disable failed: rc={disable_run.returncode}; "
                    f"stderr={error}; helper log: {detail}"
                )
            disabled = json.loads(disable_run.stdout)
            assert disabled == {"enabled": False, "state": "disabled", "active": False}
            check = run(["docker", "exec", name, "python", "-c",
                         "from pathlib import Path; raise SystemExit(1 if Path('/dev/sdz').exists() else 0)"])
            assert check.returncode == 0
            assert hashlib.sha256(backing.read_bytes()).hexdigest() == digest
            print("PASS: disabled-by-default manager, dynamic post-start node, authority startup, isolated web, nonroot exact read, writable denial, revoke and unchanged source")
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
