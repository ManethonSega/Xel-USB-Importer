"""Prepare the verified, device-free offline runtime in a Linux guest, not on TrueNAS."""
import argparse
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
from urllib.parse import urlsplit

try:
    from .bundle_metadata import verify
except ImportError:
    from bundle_metadata import verify

UID = 10001

def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs).strip()

def directory(value):
    p = Path(value).absolute()
    if p.resolve(strict=True) != p or not p.is_dir():
        raise ValueError("Use an existing, canonical directory without symlinks")
    return p

def mount_source(path):
    def decode(s):
        return re.sub(r"\\([0-7]{3})",lambda m:chr(int(m[1],8)),s)
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        a,b = line.split(" - ",1)
        fields, fs = a.split(), b.split()
        if decode(fields[4]) == str(path) and fs[0] == "cifs" and "rw" in fields[5].split(","):
            return decode(fs[1])
    raise ValueError("Archive must be an existing writable CIFS mount, not a local fallback")

def check_tls(tls, host):
    for name in ("server.pem","server.key","ca.pem"):
        p=tls/name
        st=p.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
            raise ValueError("TLS inputs must be regular files")
        if name=="server.key" and (st.st_uid!=UID or st.st_mode&0o077):
            raise ValueError("TLS private key must belong to UID 10001 with mode 0600 or stricter")
        if name!="server.key" and st.st_mode&0o022:
            raise ValueError("Certificate files must not be writable by group/others")
    try:ipaddress.ip_address(host);flag="-verify_ip"
    except ValueError:flag="-verify_hostname"
    run("openssl","verify","-CAfile",str(tls/"ca.pem"),flag,host,str(tls/"server.pem"))
    if run("openssl","x509","-in",str(tls/"server.pem"),"-pubkey","-noout") != run("openssl","pkey","-in",str(tls/"server.key"),"-pubout"):
        raise ValueError("TLS certificate and key disagree")

def configuration(image, state, tls, origin, cpu, ram, archive=None, lab=False, bind_ip=None, mode="C"):
    if mode not in ("C","D+"):raise ValueError("Unknown deployment mode")
    uri=urlsplit(origin)
    if uri.scheme!="https" or not uri.hostname or not uri.port or uri.username or uri.password or uri.path or uri.query or uri.fragment:
        raise ValueError("Use an HTTPS origin with an explicit port and no path")
    if not 1024<=uri.port<=65535 or not math.isfinite(cpu) or not math.isfinite(ram) or not .25<=cpu<=128 or not .25<=ram<=1024:
        raise ValueError("Invalid port or resource ceiling")
    state,tls=directory(state),directory(tls)
    paths=[state,tls]
    if archive is not None:paths.append(directory(archive))
    if any(a==b or a in b.parents or b in a.parents for i,a in enumerate(paths) for b in paths[i+1:]):
        raise ValueError("State, TLS and archive directories must be disjoint")
    if state.stat().st_uid!=UID or state.stat().st_mode&0o077:
        raise ValueError("State directory must be private and owned by UID 10001")
    if lab and (uri.hostname!="127.0.0.1" or archive is not None or bind_ip is not None):
        raise ValueError("Isolated lab uses loopback only, without an archive mount")
    if not lab and archive is None:
        raise ValueError("Production-shaped guest setup requires a scoped CIFS mount")
    check_tls(tls,uri.hostname)
    def bind(src,dst,readonly=False):
        return {"type":"bind","source":str(src),"target":dst,"read_only":readonly,"bind":{"create_host_path":False}}
    service={"image":image,"pull_policy":"never","user":"10001:10001","read_only":True,
             "cap_drop":["ALL"],"security_opt":["no-new-privileges:true"],"init":True,
             "cpus":cpu,"mem_limit":int(ram*2**30),"pids_limit":256,
             "tmpfs":["/tmp:rw,noexec,nosuid,nodev,size=256m","/run/xel-recovery:rw,noexec,nosuid,nodev,size=256m,nr_inodes=2048,mode=0700,uid=10001,gid=10001"],
             "volumes":[bind(state,"/var/lib/xel-importer"),bind(tls,"/tls",True)],
             "environment":{"XEL_ADMIN_CPU_MAX":str(cpu),"XEL_ADMIN_RAM_MAX_GIB":str(ram)},
             "command":["serve","--mode",mode,"--origin",origin,"--bind","127.0.0.1" if lab else "0.0.0.0","--cert","/tls/server.pem","--key","/tls/server.key"]}
    if lab:service["network_mode"]="none"
    else:
        source=mount_source(paths[2])
        service["volumes"].append(bind(paths[2],"/archive"))
        # Explicit IPv4 guest interface, never public wildcard on host.
        ip=ipaddress.IPv4Address(bind_ip or uri.hostname)
        if not (ip.is_loopback or ip in ipaddress.IPv4Network("10.0.0.0/8") or ip in ipaddress.IPv4Network("172.16.0.0/12") or ip in ipaddress.IPv4Network("192.168.0.0/16")):
            raise ValueError("Publish only on an explicit private IPv4 guest interface")
        service["ports"]=[f"{ip}:{uri.port}:{uri.port}"]
        print("Review scoped CIFS source before granting /archive:",source)
    return {"services":{"web":service}}

def prepare(args):
    if any(Path(p).exists() for p in ("/usr/bin/midclt","/usr/local/bin/midclt","/etc/truenas")):
        raise RuntimeError("Run only inside the Linux guest, never on a TrueNAS host")
    output=Path(args.output).absolute()
    directory(output.parent)
    if output.exists() or output.is_symlink():raise ValueError("Use a new configuration path")
    image=verify(args.bundle)
    config=configuration(image,args.state,args.tls,args.origin,args.cpu,args.ram,args.archive,args.loopback_lab,getattr(args,"bind_ip",None),getattr(args,"mode","C"))
    # Docker Compose accepts the exact content-addressed image ID. Tag it locally
    # with a unique digest-derived name, then assert the ID before writing config.
    run("docker","image","load","-i",str(args.bundle))
    if run("docker","image","inspect","--format","{{.Id}}",image)!=image:raise ValueError("Loaded image ID mismatch")
    tag="xel-usb-importer:offline-"+image.removeprefix("sha256:")
    run("docker","image","tag",image,tag)
    if run("docker","image","inspect","--format","{{.Id}}",tag)!=image:raise ValueError("Local image tag mismatch")
    config["services"]["web"]["image"]=tag
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:json.dump(config,f,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
    run("docker","compose","-f",str(output),"config","-q")
    print("Prepared development guest installation. Physical acquisition remains blocked.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","state","tls","output"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--origin",required=True);p.add_argument("--cpu",type=float,default=2);p.add_argument("--ram",type=float,default=4)
    p.add_argument("--mode",choices=("C","D+"),default="C",help="Device-free web runtime. D+ starts disabled.")
    p.add_argument("--bind-ip",help="Explicit private guest IPv4 address when the HTTPS origin uses a hostname");p.add_argument("--archive",type=Path);p.add_argument("--loopback-lab",action="store_true")
    prepare(p.parse_args())

if __name__=="__main__":main()
