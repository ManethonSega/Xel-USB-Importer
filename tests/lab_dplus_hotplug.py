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
import select
import socket
import struct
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


# This program runs in a separate non-root, device-free OCI client. The
# existing reviewed importer uses the actual packaged native TSK engine and
# verified queue writer. It cannot issue helper tickets itself.
IMPORT_CLIENT = r"""
import json, os, stat, sys
from pathlib import Path
from qualify_run14 import drive_job, make_db
from xel_importer.dplus_hotplug import HotplugRequest

assert os.geteuid() == 10001 and not Path("/dev/sdz").exists()
assert not any(stat.S_ISBLK(p.lstat().st_mode) for p in Path("/dev").iterdir())
request, cid, preflight, job, scope = json.loads(sys.argv[1])
record = HotplugRequest.parse(request).record()
root = Path("/lab/output")
db = make_db(Path("/lab/state"), root)

def handoff(*args):
    # drive_job has completed and confirmed preflight release before this hook.
    print("PREFLIGHT_RELEASED", flush=True)
    if input() != "IMPORT_REVIEWED":
        raise RuntimeError("Independent import review missing")

selection = None if scope == "full" else [["volume-01", "DOCS", "HELLO.TXT"]]
report = drive_job(db, record, cid, root, scope, preflight, job,
                   Path("/run/xel-dplus/authority/control.sock"), 10002,
                   fault=handoff, selection=selection)
assert report["state"] == "completed", report
assert report["verified_files"] == 1, report
print("IMPORT_VERIFIED", flush=True)
"""


def authority_status(runtime):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(3)
        conn.connect(str(runtime / "authority" / "control.sock"))
        assert struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1] == 10002
        with conn.makefile("rwb") as stream:
            stream.write(b'{"op":"status"}\n')
            stream.flush()
            return json.loads(stream.readline(65537))


def reviewed_imports(image, root, runtime, config, initial, node):
    """Actual dynamic authority -> native parser -> managed verified writer.

    Independent fixture supervisor rotates root-owned one-use tickets only
    after the verified preflight releases the source. Never mount a source or
    the authority configuration into the device-free client.
    """
    sources = authority_status(runtime)["sources"]
    assert len(sources) == 1
    cid = sources[0]["connection"]

    def ticket(job):
        row = {"connection": cid, "job": job, "operator": 1,
               "destination": "root", "expires": time.time() + 300}
        for filename in ("source-ticket.json", "destination-ticket.json"):
            tmp = config / (filename + ".new")
            write_json(tmp, row, mode=0o640, gid=10001)
            tmp.replace(config / filename)

    for scope in ("full", "selected"):
        lab = root / ("import-" + scope)
        lab.mkdir(mode=0o700)
        output = lab / "output"
        output.mkdir(mode=0o700)
        for directory in (lab, output):
            os.chown(directory, 10001, 10001)
        preflight, job = uuid.uuid4().hex, uuid.uuid4().hex
        name = "xel-dplus-client-" + uuid.uuid4().hex[:12]
        ticket(preflight)
        command = [
            "docker", "run", "--rm", "-i", "--name", name, "--pull", "never",
            "--network", "none", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--user", "10001:10001",
            "--pids-limit", "64", "--memory", "512m", "--cpus", "1",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
            "--mount", f"type=bind,src={runtime},dst=/run/xel-dplus,readonly",
            "--mount", f"type=bind,src={lab},dst=/lab",
            "--entrypoint", "python", image, "-c", IMPORT_CLIENT,
            json.dumps([initial, cid, preflight, job, scope]),
        ]
        client = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True)
        try:
            if not select.select([client.stdout], [], [], 90)[0]:
                raise RuntimeError("Reviewed D+ preflight did not finish")
            marker = client.stdout.readline().strip()
            if marker != "PREFLIGHT_RELEASED":
                _, error = client.communicate(timeout=10)
                raise RuntimeError(f"D+ preflight failed: {marker} {error[-2000:]}")
            assert authority_status(runtime)["busy"] == 0
            ticket(job)
            out, err = client.communicate("IMPORT_REVIEWED\n", timeout=150)
            if client.returncode or "IMPORT_VERIFIED" not in out:
                raise RuntimeError(f"D+ reviewed import failed: {out[-2000:]} {err[-2000:]}")
            assert authority_status(runtime)["busy"] == 0
            recovered = output / scope / "volume-01"
            assert (recovered / "DOCS" / "HELLO.TXT").read_bytes() == b"Saved on fixture-a\n"
            expected = {"DOCS", "DOCS/HELLO.TXT"}
            if scope == "full":
                expected.add("EMPTY")
            assert {str(p.relative_to(recovered)) for p in recovered.rglob("*")} == expected
            # A second exclusive host open is possible only after all helper
            # source holders have exited. Never write the disposable source.
            fd = os.open(node, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK)
            os.close(fd)
            print(f"PASS: actual dynamic D+ authority and {scope} reviewed TSK import, independent byte/manifest and release", flush=True)
        finally:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=30)
            if client.poll() is None:
                client.kill()
                client.communicate(timeout=10)
            for filename in ("source-ticket.json", "destination-ticket.json"):
                (config / filename).unlink(missing_ok=True)


# Real GNU ddrescue runs in the mapped helper, not the device-free writer.
IMAGING_CLIENT = r"""
import json, os, stat, sys
from pathlib import Path
from qualify_run14 import make_db
from qualify_run15 import setup, wait
from xel_importer.dplus_hotplug import HotplugRequest
from xel_importer.dplus_capture import DplusCaptureLease
from xel_importer.c_client import QualificationReader
from xel_importer.reviewed_imaging import CaptureAttempt, ReviewedImageAdapter

assert os.geteuid()==10001 and not Path("/dev/sdz").exists()
assert not any(stat.S_ISBLK(p.lstat().st_mode) for p in Path("/dev").iterdir())
request,cid,job,expected,domain=json.loads(sys.argv[1])
record=HotplugRequest.parse(request).record()
root=Path("/lab/output")
db=make_db(Path("/lab/state"),root)
domain=tuple(domain) if domain is not None else None
attempt=CaptureAttempt(job,job,domain=domain)
def factory(a,allowed):
    control=QualificationReader(record,a.receipt,1,"root",
        lambda r:r==record and allowed(),path=Path("/run/xel-dplus/authority/control.sock"),
        expected_uid=10002,capture=True)
    lease=DplusCaptureLease(record,control,expected,domain=a.domain)
    pass_once=lease.run_pass
    def review_before_first(*args):
        lease.run_pass=pass_once
        print("IMAGE_PIN_READY",flush=True)
        if input()!="IMAGE_PIN_REVIEWED":raise RuntimeError("Independent pinned image review required")
        return pass_once(*args)
    lease.run_pass=review_before_first
    return lease
adapter=ReviewedImageAdapter(db,record,cid,1,"root",(),"image",attempt,expected,
    source_current=lambda r:r==record,lease_factory=factory)
with db.connect() as conn:conn.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
imports,archives,manager=setup(db,[adapter])
try:
    assert archives.preview(1,cid,"root",[],"image",reviewed_job=job)["can_start"]
    archives.prepare(1,cid,"root",[],"image",reviewed_job=job)
    archives.submit(job)
    states,*_=wait(db,[job],manager,timeout=240)
    report=archives.report(1,job)
    assert states[job]=="completed",report
    assert report["image"]["coverage"]["readable_bytes"]==(record.size if domain is None else domain[1]),report
    assert archives.verify(1,job)["map_matches"] is True
    if domain is None:
        print("IMAGE_RELEASED",flush=True)
        if input()!="DETACH_RECOVERY":raise RuntimeError("Independent source release required")
        # Saved image recovery is independent of the now-revoked source.
        result=archives.inspect(1,job)
        assert any(e["path"][-1]=="HELLO.TXT" and not e["deleted"] for e in result["entries"]),result
        recovery=archives.prepare_recovery(1,job,"root",[],"recovered","extract")
        archives.submit(recovery)
        states,*_=wait(db,[recovery],manager,timeout=120)
        assert states[recovery]=="completed",states
    print("IMAGE_VERIFIED",flush=True)
finally:
    manager.shutdown()
    imports.shutdown()
"""


def reviewed_images(image,root,runtime,config,initial,node,payload,manager_name):
    cid=authority_status(runtime)["sources"][0]["connection"]
    expected=hashlib.sha256(payload).hexdigest()
    for domain in ((512,1024*1024),None):
        scope="full" if domain is None else "selected"
        lab=root/("image-"+scope);lab.mkdir(mode=0o700)
        output=lab/"output";output.mkdir(mode=0o700)
        for directory in (lab,output):os.chown(directory,10001,10001)
        job=uuid.uuid4().hex;name="xel-dplus-image-"+uuid.uuid4().hex[:12]
        row={"connection":cid,"job":job,"operator":1,"destination":"root","expires":time.time()+300}
        for filename in ("source-ticket.json","destination-ticket.json"):
            write_json(config/filename,row,mode=0o640,gid=10001)
        command=["docker","run","--rm","-i","--name",name,"--pull","never",
            "--network","none","--read-only","--cap-drop","ALL",
            "--security-opt","no-new-privileges","--user","10001:10001",
            "--pids-limit","64","--memory","512m","--cpus","1",
            "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
            "--mount",f"type=bind,src={runtime},dst=/run/xel-dplus,readonly",
            "--mount",f"type=bind,src={lab},dst=/lab",
            "--entrypoint","python",image,"-c",IMAGING_CLIENT,
            json.dumps([initial,cid,job,expected,domain])]
        client=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            if not select.select([client.stdout],[],[],90)[0]:raise RuntimeError("D+ image pin not allocated")
            marker=client.stdout.readline().strip()
            if marker!="IMAGE_PIN_READY":
                out,err=client.communicate(timeout=10)
                raise RuntimeError(f"D+ image preflight failed: {marker} {out[-1000:]} {err[-2000:]}")
            pinned=output/"image"/"disk.img";mp=output/"image"/"disk.map"
            st=pinned.stat()
            assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size==len(payload)
            pin={k:row[k] for k in ("connection","job","operator","destination")}
            pin["review"]={"output":[st.st_dev,st.st_ino],"domain":domain,"retries":0,"map_sha256":hashlib.sha256(mp.read_bytes()).hexdigest()}
            write_json(config/"capture-ticket.json",pin,mode=0o640,gid=10001)
            client.stdin.write("IMAGE_PIN_REVIEWED\n");client.stdin.flush()
            if domain is None:
                if not select.select([client.stdout],[],[],240)[0]:
                    raise RuntimeError("D+ full image did not finish")
                mark=client.stdout.readline().strip()
                if mark!="IMAGE_RELEASED":
                    out,err=client.communicate(timeout=10)
                    raise RuntimeError(f"D+ capture failed: {mark} {out[-1000:]} {err[-2000:]}")
                assert authority_status(runtime)["busy"]==0
                for filename in ("source-ticket.json","destination-ticket.json"):
                    (config/filename).unlink()
                disabled=json.loads(run(["docker","exec","--user","10001:10001",manager_name,"python","-c",
                    "import json;from xel_importer.dplus_hotplug import set_manager_enabled;print(json.dumps(set_manager_enabled(False)))"]).stdout)
                assert disabled=={"enabled":False,"state":"disabled","active":False},disabled
                out,err=client.communicate("DETACH_RECOVERY\n",timeout=140)
            else:
                out,err=client.communicate(timeout=260)
            if client.returncode or "IMAGE_VERIFIED" not in out:
                raise RuntimeError(f"D+ imaging failed: {out[-1500:]} {err[-2500:]}")
            actual=(output/"image"/"disk.img").read_bytes()
            if domain is None:
                assert actual==payload
                candidates=list((output/"recovered").rglob("HELLO.TXT"))
                assert len(candidates)==1 and candidates[0].read_bytes()==b"Saved on fixture-a\n"
            else:
                a,n=domain
                assert len(actual)==len(payload) and actual[a:a+n]==payload[a:a+n]
                assert actual[:a]==bytes(a) and actual[a+n:]==bytes(len(payload)-a-n)
            if domain is None:
                restored=json.loads(run(["docker","exec","--user","10001:10001",manager_name,"python","-c",
                    "import json;from xel_importer.dplus_hotplug import set_manager_enabled;print(json.dumps(set_manager_enabled(True)))"]).stdout)
                assert restored["enabled"] and restored["active"],restored
                for _ in range(80):
                    try:
                        if authority_status(runtime)["sources"]:break
                    except (OSError,ValueError,KeyError):pass
                    time.sleep(.1)
                else:raise RuntimeError("D+ source authority failed after saved-image recovery")
            assert authority_status(runtime)["busy"]==0
            fd=os.open(node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK);os.close(fd)
            print(f"PASS: actual dynamic D+ native ddrescue {scope}, independent byte oracle and confirmed release",flush=True)
        finally:
            subprocess.run(["docker","rm","-f",name],capture_output=True,timeout=30)
            if client.poll() is None:client.kill();client.communicate(timeout=10)
            for filename in ("source-ticket.json","destination-ticket.json","capture-ticket.json"):
                (config/filename).unlink(missing_ok=True)


def main(image,paired=False):
    if os.geteuid() != 0 or not shutil.which("docker") or not shutil.which("losetup"):
        raise RuntimeError("Root Docker/loop CI runner required")
    with tempfile.TemporaryDirectory(prefix="xel-dplus-hotplug-") as folder:
        root = Path(folder)
        backing = root / "source.bin"
        from xel_importer.raw_fixture import whole_disk
        payload = whole_disk("fixture-a")
        if os.environ.get("XEL_DPLUS_BROWSER")=="1":
            if paired:
                import lab_run23
                payload=lab_run23.disk()
            else:payload=payload.ljust(32*1024*1024,b"\0")
        backing.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        prefix_digest = hashlib.sha256(payload[:131072]).hexdigest()
        config = root / "config"
        state = root / "state"
        runtime = root / "runtime"
        for directory in (config, state, runtime):
            directory.mkdir(mode=0o700)
        os.chown(config, 0, 10001)
        config.chmod(0o750)
        os.chown(state, 0, 10001)
        state.chmod(0o2750)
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
                "--cpus", "1", "--memory", "512m", "--user", "0:0",
                "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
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
                "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                "sysfs_path": str(sysfs.resolve()), "dev": list(dev),
                "diskseq": seq, "size": len(payload), "sector": 512,
                "port": "usb1/2", "model": "Disposable dynamic loop",
                "serial_hint": "lab-only", "partitions": [],
                "generation": "0" * 64,
            }
            identity = {k: initial[k] for k in (
                "host_name", "container_node", "sysfs_path", "dev", "diskseq", "boot_id",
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
                "destinations": {"lab": [7], "root": [1]},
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
            assert result == [prefix_digest, "WRITE_DENIED"], result
            if paired:
                from lab_dplus_browser import browser_cases
                def detach():
                    nonlocal loop
                    if ((sysfs/"loop/backing_file").read_text().strip()!=str(backing)
                            or int((sysfs/"diskseq").read_text())!=seq):
                        raise RuntimeError("Refusing to detach changed source")
                    fd=os.open(loop,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK)
                    os.close(fd)
                    run(["losetup","--detach",str(loop)])
                    loop=None
                    if (sysfs/"loop/backing_file").exists():
                        raise RuntimeError("D+ source still attached")
                browser_cases(image,root,runtime,config,initial,loop,payload,name,paired=True,detach=detach)
                assert loop is None
                assert hashlib.sha256(backing.read_bytes()).hexdigest()==digest
                print("PASS: two-volume D+ browser round trip and unchanged source",digest,flush=True)
                return
            reviewed_imports(image, root, runtime, config, initial, loop)
            reviewed_images(image,root,runtime,config,initial,loop,payload,name)
            if os.environ.get("XEL_DPLUS_BROWSER")=="1":
                from lab_dplus_browser import browser_cases
                browser_cases(image,root,runtime,config,initial,loop,payload,name)
            old_cid=authority_status(runtime)["sources"][0]["connection"]
            run(["docker","restart","--time","20",name],timeout=45)
            for _ in range(100):
                try:
                    health=authority_status(runtime)
                    if health["sources"] and health["sources"][0]["connection"]!=old_cid:break
                except (OSError,ValueError,KeyError):pass
                time.sleep(.1)
            else:raise RuntimeError("Enabled D+ did not restore fresh authority after restart")
            restored=json.loads(run(["docker","exec","--user","10001:10001",name,"python","-c",manager_code]).stdout)
            assert restored["enabled"] and restored["active"],restored
            assert run(["docker","exec","--user","10002:10001",name,"python","-c",READ]).stdout.splitlines()==[prefix_digest,"WRITE_DENIED"]
            print("PASS: enabled preference restores fresh authority automatically",flush=True)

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
            run(["docker","restart","--time","20",name],timeout=45)
            for _ in range(100):
                saved=json.loads(run(["docker","exec","--user","10001:10001",name,"python","-c",manager_code],check=False).stdout or "{}")
                if saved.get("state")=="disabled":break
                time.sleep(.1)
            else:raise RuntimeError("Explicit D+ disable did not survive restart")
            assert saved=={"enabled":False,"state":"disabled","active":False}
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
    if os.environ.get("XEL_DPLUS_BROWSER")=="1":
        main(sys.argv[1],paired=True)
