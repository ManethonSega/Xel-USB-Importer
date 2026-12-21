"""GitHub-hosted QEMU orchestration. No host block devices or shared folders."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tarfile
import tempfile
import time

IMAGE = "debian-12-generic-amd64.qcow2"
BASE = "https://cloud.debian.org/images/cloud/bookworm/latest"
ROOT = Path(__file__).resolve().parents[2]


def manifest_digest(text, name):
    hits=[]
    for line in text.splitlines():
        p=line.split()
        if len(p)==2 and p[1].removeprefix("*").removeprefix("./")==name:
            hits.append(p[0])
    if len(hits)!=1 or not re.fullmatch(r"[a-fA-F0-9]{128}", hits[0]):
        raise ValueError("Missing or ambiguous exact image checksum")
    return hits[0].lower()


def digest(path, algorithm="sha256"):
    with open(path,"rb") as f:return hashlib.file_digest(f,algorithm).hexdigest()


def run(*args, timeout=600):
    subprocess.run(args,check=True,timeout=timeout)


class QMP:
    def __init__(self, reader, writer):
        self.reader,self.writer=reader,writer
        self.events=[];self.seq=0
        if "QMP" not in self.read():raise RuntimeError("Missing QMP greeting")

    def read(self):
        data=self.reader.readline(1024*1024)
        if not data:raise RuntimeError("QMP closed")
        item=json.loads(data)
        if not isinstance(item,dict):raise RuntimeError("Malformed QMP object")
        return item

    def command(self, name, args=None):
        self.seq+=1
        self.writer.write((json.dumps({"execute":name,"arguments":args or {},"id":self.seq})+"\n").encode())
        self.writer.flush()
        for _ in range(512):
            item=self.read()
            if "event" in item:self.events.append(item);continue
            if item.get("id")!=self.seq or "return" not in item:
                raise RuntimeError(f"QMP {name} failed: {item}")
            return item["return"]
        raise RuntimeError("QMP event budget exceeded")

    def deleted(self, name):
        for _ in range(512):
            for event in self.events:
                if event.get("data",{}).get("device")==name:
                    if event["event"]=="DEVICE_DELETED":return
                    if event["event"]=="DEVICE_UNPLUG_GUEST_ERROR":raise RuntimeError(str(event))
            item=self.read()
            if "event" not in item:raise RuntimeError("Unexpected QMP response")
            self.events.append(item)
        raise RuntimeError("Missing DEVICE_DELETED")


def wait_for(log, marker, vm, seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        data=log.read_text(errors="replace") if log.exists() else ""
        if "XEL:FAIL" in data.splitlines():raise RuntimeError("Guest reported failure; see serial log")
        if marker in data.splitlines():return
        if vm.poll() is not None:raise RuntimeError(f"Guest stopped before {marker}")
        time.sleep(1)
    raise RuntimeError(f"Timed out waiting for {marker}")


def verify_guest_outcomes(lines):
    markers=[x for x in lines if x.startswith(("XEL:","UDISKS:","SMART:","CRASH:","SERVICE:","IO:","USBREAD:","C:"))]
    expected=["XEL:PROVISIONED","SMART:LIMIT","XEL:OFFLINE","UDISKS:PASS","XEL:UNPLUG","XEL:REATTACH","USBREAD:PASS","CRASH:PASS","SERVICE:PASS","IO:PASS","C:PASS","XEL:PASS"]
    limited=expected.copy();limited[3]="UDISKS:LIMIT"
    if markers==limited:
        raise RuntimeError("Independent C source lifecycle passed, but UDisks2 candidate remains unqualified")
    if markers!=expected:
        raise RuntimeError(f"Unexpected guest marker sequence: {markers}")


def backing_checks(work,sources):
    checks={}
    for key,source in sources.items():
        item={"expected":source["sha256"],"actual":None}
        try:item["actual"]=digest(work/f"{key}.img")
        except OSError as exc:item["error"]=type(exc).__name__
        checks[key]=item
    return checks


def guest_cloud_config(archive,sources,script):
    def write(path,content,mode="0600",encoded=False):
        result={"path":path,"permissions":mode,"content":content}
        if encoded:result["encoding"]="b64"
        return result
    # No filesystem mounting/repair tools are required for this source-only
    # guest. UDisks2 recommends ntfs-3g (which pulls fuse3/initramfs triggers).
    # Keep required runtime and polkit explicit; don't suppress dpkg triggers.
    return {"ssh_pwauth":False,"disable_root":True,"ssh_deletekeys":True,
            "package_update":True,"packages":["udisks2","python3-dbus","libpam-systemd","polkitd"],
            "write_files":[write("/etc/apt/apt.conf.d/99-xel-lab",'APT::Install-Recommends "false";\n',"0644"),
                           write("/root/xel-lab.tar.gz",base64.b64encode(archive).decode(),encoded=True),
                           write("/root/xel-lab-sources.json",json.dumps(sources)),
                           write("/root/xel-lab-start",script,"0700")],
            "runcmd":[["systemd-run","--no-block","--unit=xel-lab","/root/xel-lab-start"]]}


def prepare(work, evidence):
    from xel_importer.raw_fixture import whole_disk
    path=work/IMAGE
    for name in ("SHA512SUMS",IMAGE):
        run("curl","--fail","--location","--proto","=https","--proto-redir","=https","--retry","3","--max-time","300",
            "--output",str(work/name),f"{BASE}/{name}")
    expected=manifest_digest((work/"SHA512SUMS").read_text(),IMAGE)
    if digest(path,"sha512")!=expected:raise RuntimeError("Debian image checksum mismatch")
    (evidence/"debian-image.sha512").write_text(f"{expected}  {IMAGE}\n")
    info=json.loads(subprocess.check_output(["qemu-img","info","--output=json",str(path)],timeout=30))
    if (info.get("format")!="qcow2" or info.get("backing-filename") or
        info.get("format-specific",{}).get("data",{}).get("data-file")):
        raise RuntimeError("Unexpected cloud-image format or external backing")
    vm=work/"guest.qcow2"
    run("qemu-img","create","-f","qcow2","-F","qcow2","-b",str(path),str(vm),"8G")
    sources={}
    for label,medium in (("a","fixture-a"),("b","fixture-b")):
        img=work/f"{label}.img";img.write_bytes(whole_disk(medium))
        sources[label]={"size":img.stat().st_size,"sha256":digest(img)}
    # Only the app source and lab code; never checkout metadata or runner credentials.
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode="w:gz") as tar:
        for folder in (ROOT/"xel_importer",):
            for item in sorted(folder.rglob("*")):
                if item.is_file() and not item.is_symlink() and "__pycache__" not in item.parts:
                    tar.add(item,arcname=str(item.relative_to(ROOT)),recursive=False)
        tar.add(ROOT/"tests/virtual_lab/guest.py",arcname="guest.py")
        tar.add(ROOT/"deployment/c/xel-c-authority.service.example",arcname="authority.service.example")
    script="""#!/bin/sh
set -eu
exec >/dev/ttyS0 2>&1
trap 'rc=$?; if [ "$rc" -ne 0 ]; then echo XEL:FAIL; fi; poweroff' EXIT
cloud-init status --wait
# Smartmontools is authorized only in this disposable VM. No source attached
# yet. Block both systemd and legacy package-triggered smartd startup.
systemd-detect-virt --vm --quiet
test ! -e /usr/sbin/policy-rc.d
test ! -L /usr/sbin/policy-rc.d
cat >/usr/sbin/policy-rc.d <<'POLICY'
#!/bin/sh
exit 101
POLICY
chmod 0755 /usr/sbin/policy-rc.d
systemctl mask smartmontools.service smartd.service
for unit in smartmontools.service smartd.service; do
    test "$(readlink /etc/systemd/system/$unit)" = /dev/null
    test "$(systemctl show -p LoadState --value "$unit")" = masked
    test "$(systemctl show -p ActiveState --value "$unit")" = inactive
done
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends smartmontools
for unit in smartmontools.service smartd.service; do
    test "$(readlink /etc/systemd/system/$unit)" = /dev/null
    test "$(systemctl show -p LoadState --value "$unit")" = masked
    test "$(systemctl show -p ActiveState --value "$unit")" = inactive
done
echo XEL:PROVISIONED
# Do not extract or execute checkout code until host disconnected virtual NIC.
for n in $(seq 1 90); do
    connected=0
    for p in /sys/class/net/*; do
        [ "${p##*/}" = lo ] && continue
        [ "$(cat "$p/carrier" 2>/dev/null || echo 0)" = 1 ] && connected=1
    done
    [ "$connected" = 0 ] && break
    sleep 1
done
[ "$connected" = 0 ]
mkdir -p /opt/xel-lab
tar -xzf /root/xel-lab.tar.gz -C /opt/xel-lab
cd /opt/xel-lab
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 -u guest.py
echo XEL:PASS
"""
    config=guest_cloud_config(buf.getvalue(),sources,script)
    (work/"user-data").write_text("#cloud-config\n"+json.dumps(config))
    (work/"meta-data").write_text("instance-id: xel-ci-lab\nlocal-hostname: xel-ci-lab\n")
    run("cloud-localds",str(work/"seed.iso"),str(work/"user-data"),str(work/"meta-data"))
    return sources


def attach(q,label):
    # Explicit blockdev nodes are not auto-deleted on unplug. USB BOT is a
    # documented hotplug device; attach its SCSI LUN before exposing it.
    name="stick"+label
    q.command("device_add",{"driver":"usb-bot","bus":"xhci.0","port":"1" if label=="a" else "2","id":name,"serial":"XEL-DISPOSABLE-DUPLICATE"})
    q.command("device_add",{"driver":"scsi-hd","bus":name+".0","lun":0,"drive":"src"+label,
                            "id":"lun"+label,"serial":"XEL-DISPOSABLE-DUPLICATE"})
    q.command("qom-set",{"path":"/machine/peripheral/"+name,"property":"attached","value":True})


def main(evidence):
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or os.geteuid()==0:
        raise RuntimeError("Requires unprivileged ephemeral GitHub-hosted runner")
    evidence=evidence.resolve();evidence.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="xel-qemu-") as tmp:
        work=Path(tmp);sources=prepare(work,evidence)
        serial=evidence/"guest-serial.txt";qmp=work/"qmp.sock"
        cmd=["qemu-system-x86_64","-machine","q35","-accel","tcg,thread=multi","-cpu","max",
             "-smp","2","-m","3072","-nodefaults","-display","none","-no-reboot",
             "-serial",f"file:{serial}","-qmp",f"unix:{qmp},server=on,wait=off",
             "-drive",f"file={work/'guest.qcow2'},if=none,id=osdisk,format=qcow2",
             "-device","virtio-blk-pci,drive=osdisk,bootindex=1","-boot","strict=on",
             "-drive",f"file={work/'seed.iso'},if=virtio,format=raw,readonly=on",
             "-device","qemu-xhci,id=xhci,bus=pcie.0,addr=0x6",
             "-netdev","user,id=net0","-device","virtio-net-pci,netdev=net0,id=labnic"]
        for label in sources:
            cmd+=["-blockdev",json.dumps({"driver":"file","filename":str(work/f"{label}.img"),"node-name":"file"+label}),
                  "-blockdev",json.dumps({"driver":"raw","file":"file"+label,"node-name":"src"+label})]
        with (evidence/"qemu-stderr.txt").open("w") as err:
            vm=None
            try:
                vm=subprocess.Popen(cmd,stdout=err,stderr=err)
                for _ in range(60):
                    if qmp.exists():break
                    if vm.poll() is not None:raise RuntimeError("QEMU failed to start")
                    time.sleep(.5)
                else:raise RuntimeError("QMP socket unavailable")
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
                    s.settimeout(45);s.connect(str(qmp))
                    with s.makefile("rb") as reader,s.makefile("wb") as writer:
                        q=QMP(reader,writer);q.command("qmp_capabilities")
                        wait_for(serial,"XEL:PROVISIONED",vm,600)
                        # Hypervisor disconnects the only NIC; guest must confirm carrier down.
                        q.command("set_link",{"name":"labnic","up":False})
                        wait_for(serial,"XEL:OFFLINE",vm,90)
                        attach(q,"a");attach(q,"b")
                        wait_for(serial,"XEL:UNPLUG",vm,360)
                        q.command("device_del",{"id":"stickb"});q.deleted("stickb")
                        wait_for(serial,"XEL:REATTACH",vm,90)
                        attach(q,"b")
                        wait_for(serial,"XEL:PASS",vm,700)  # separate process and systemd service crash/review lifecycles
                if vm.wait(timeout=60)!=0:raise RuntimeError("QEMU exit failure")
                lines=serial.read_text(errors="replace").splitlines()
                for line in lines:
                    if line.startswith(("GUARD:","UDISKS:","SMART:","SMART package:","CRASH:","SERVICE:","SYSTEMD:","IO:","USBREAD:","MEASURE:","C:","PASS:","LIMIT:")):
                        print(line,flush=True)
                verify_guest_outcomes(lines)
            except Exception:
                # Preserve full serial artifact and show a bounded diagnostic
                # directly in job logs, even if artifact retrieval is unavailable.
                if serial.exists():
                    print("Guest serial tail:",*serial.read_text(errors="replace").splitlines()[-35:],sep="\n",flush=True)
                raise
            finally:
                try:
                    if vm is not None:
                        if vm.poll() is None:vm.terminate()
                        try:vm.wait(timeout=10)
                        except subprocess.TimeoutExpired:vm.kill();vm.wait()
                finally:
                    checks=backing_checks(work,sources)
                    (evidence/"source-checksums.json").write_text(json.dumps(checks,indent=2)+"\n")
                    if any(v["expected"]!=v["actual"] for v in checks.values()):
                        raise RuntimeError("Disposable USB backing image changed or could not be verified")
        print("PASS: real emulated guest USB lifecycle and unchanged writable backing files")


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--evidence",required=True,type=Path)
    main(p.parse_args().evidence)
