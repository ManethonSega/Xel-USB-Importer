"""Actual CIFS server quota checks on a unique file-backed OpenZFS pool.

Only for a dedicated ephemeral GitHub-hosted runner. No device input, no
physical disks, no production accounts, no test-data export or force flags.
"""
import errno
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import uuid

MIB=1024**2


def run(*args, check=True, input=None, timeout=60):
    return subprocess.run(list(map(str,args)),check=check,input=input,capture_output=True,timeout=timeout)


def output(*args):
    return run(*args).stdout.decode().strip()


def fill(path, uid, gid, limit):
    """Real server-enforced I/O by a non-root CIFS client, no sparse writes."""
    code=r"""
import errno,json,os,sys
path,limit=sys.argv[1],int(sys.argv[2])
written=0;failure=None;fd=None
try:
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    while written<limit:
        payload=os.urandom(1048576)
        n=os.write(fd,payload)
        if n!=len(payload):raise OSError(errno.ENOSPC,"short write")
        written+=n
        os.fsync(fd)
except OSError as e:failure=e.errno
finally:
    if fd is not None:
        try:os.close(fd)
        except OSError as e:failure=e.errno
print(json.dumps({"bytes_written":written,"errno":failure}))
"""
    import sys
    p=subprocess.run([sys.executable,"-c",code,str(path),str(limit)],user=uid,group=gid,extra_groups=[],
                     capture_output=True,text=True,check=True,timeout=120)
    data=json.loads(p.stdout)
    if data["errno"] not in (errno.EDQUOT,errno.ENOSPC):
        raise RuntimeError("Quota did not deny writes with EDQUOT or ENOSPC: "+str(data))
    return data


def main():
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or os.geteuid()!=0:
        raise RuntimeError("Requires dedicated ephemeral GitHub-hosted runner via sudo")
    uid,gid=int(os.environ["SUDO_UID"]),int(os.environ["SUDO_GID"])
    if uid<=0 or gid<=0:raise RuntimeError("Non-root client identity required")
    if not all(shutil.which(x) for x in ("zpool","zfs","smbd","smbpasswd","mount.cifs","setfacl")):
        raise RuntimeError("BLOCKED: required ZFS/Samba/ACL tools unavailable")
    mod=run("modprobe","zfs",check=False)
    if mod.returncode:raise RuntimeError("BLOCKED: runner ZFS kernel module unavailable: "+mod.stderr.decode().strip())
    print(output("zfs","version"),flush=True)
    suffix=uuid.uuid4().hex[:12];pool="xelci_"+suffix
    base=Path(tempfile.mkdtemp(prefix="xel-zfs-ci-"));base.chmod(0o711)
    image=base/"vdev.file";fd=os.open(image,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:os.ftruncate(fd,1024*MIB)
    finally:os.close(fd)
    accounts=[];mounted=[];daemon=None;created=False
    try:
        if run("zpool","list","-H",pool,check=False).returncode==0:raise RuntimeError("Pool name already exists")
        run("zpool","create","-o","cachefile=none","-O","compression=off","-O","acltype=posixacl",
            "-O","mountpoint=none",pool,str(image))
        created=True
        a=base/"allowed";b=base/"sibling"
        run("zfs","create","-o",f"mountpoint={a}","-o","quota=32M",pool+"/allowed")
        run("zfs","create","-o",f"mountpoint={b}",pool+"/sibling")
        for label in ("a","b"):
            name="xel"+label+suffix
            run("useradd","--system","--user-group","--no-create-home","--shell","/usr/sbin/nologin",name)
            accounts.append(name)
        one,two=accounts
        u1,u2=(pwd.getpwnam(x).pw_uid for x in accounts)
        assert u1!=u2 and u1 and u2
        run("zfs","set",f"userquota@{u1}=8M",pool+"/allowed")
        run("setfacl","-m",f"u:{one}:rwx,u:{two}:rwx",a)
        os.chmod(b,0o700);os.chown(b,u2,pwd.getpwnam(two).pw_gid)
        (b/"sentinel.txt").write_text("only authorized second account\n")
        for p in ("private","state","cache","locks","run"):
            (base/p).mkdir(mode=0o700)
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        conf=base/"smb.conf"
        conf.write_text(f"""[global]
server role = standalone server
security = user
map to guest = Never
interfaces = 127.0.0.1
bind interfaces only = yes
smb ports = {port}
private dir = {base/'private'}
state directory = {base/'state'}
cache directory = {base/'cache'}
lock directory = {base/'locks'}
pid directory = {base/'run'}
log file = {base/'smb.log'}
passdb backend = tdbsam
load printers = no
disable spoolss = yes
[allowed]
path = {a}
valid users = {one} {two}
read only = no
[sibling]
path = {b}
valid users = {two}
read only = yes
""")
        credentials={}
        for name in accounts:
            password=secrets.token_urlsafe(24)
            run("smbpasswd","-c",conf,"-s","-a",name,input=(password+"\n"+password+"\n").encode())
            path=base/(name+".creds")
            f=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(f,"w") as out:out.write(f"username={name}\npassword={password}\n")
            credentials[name]=path
        daemon=subprocess.Popen(["smbd","--foreground","--no-process-group","--configfile",str(conf)],
                               stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        for _ in range(100):
            if daemon.poll() is not None:raise RuntimeError("Isolated Samba exited")
            try:
                with socket.create_connection(("127.0.0.1",port),.1):break
            except OSError:time.sleep(.1)
        else:raise RuntimeError("Samba not ready")
        def mount(label,share,account,allow):
            path=base/label;path.mkdir(mode=0o700)
            opts=f"credentials={credentials[account]},port={port},vers=3.0,nosharesock,cache=none,uid={uid},gid={gid},forceuid,forcegid,nodev,nosuid,noexec,file_mode=0600,dir_mode=0700"
            result=run("mount","-t","cifs","//127.0.0.1/"+share,path,"-o",opts,check=False)
            if result.returncode==0:
                mounted.append(path)
                if not allow:raise RuntimeError("Unauthorized account mounted sibling")
                return path
            if allow or "permission denied" not in result.stderr.decode().lower():
                raise RuntimeError("Unexpected CIFS mount failure: "+result.stderr.decode())
            return None
        m1=mount("client1","allowed",one,True);m2=mount("client2","allowed",two,True)
        sibling=mount("client2-sibling","sibling",two,True)
        assert (sibling/"sentinel.txt").read_text()=="only authorized second account\n"
        mount("client1-denied","sibling",one,False)
        print("PASS: distinct SMB credentials and sessions; sibling independently exists and denied to first account",flush=True)
        # Server dataset grants actual write privileges to both, then each limit denies.
        first=fill(m1/"user-quota.bin",uid,gid,24*MIB)
        run("zpool","sync",pool)
        first_used=int(output("zfs","get","-Hp","-o","value",f"userused@{u1}",pool+"/allowed"))
        first_limit=int(output("zfs","get","-Hp","-o","value",f"userquota@{u1}",pool+"/allowed"))
        assert first_limit==8*MIB and 4*MIB<=first_used<=12*MIB and 4*MIB<=first["bytes_written"]<24*MIB
        assert (a/"user-quota.bin").stat().st_uid==u1
        second=fill(m2/"dataset-quota.bin",uid,gid,48*MIB)
        run("zpool","sync",pool)
        dataset_used=int(output("zfs","get","-Hp","-o","value","used",pool+"/allowed"))
        dataset_limit=int(output("zfs","get","-Hp","-o","value","quota",pool+"/allowed"))
        pool_free=int(output("zpool","list","-Hp","-o","free",pool))
        assert dataset_limit==32*MIB and 26*MIB<=dataset_used<=36*MIB
        assert second["bytes_written"]>=16*MIB and second["bytes_written"]<48*MIB
        assert (a/"dataset-quota.bin").stat().st_uid==u2 and pool_free>256*MIB
        print(json.dumps({"user_quota":first_limit,"user_used":first_used,"first_client":first,
                          "dataset_quota":dataset_limit,"dataset_used":dataset_used,
                          "second_client":second,"pool_free":pool_free}),flush=True)
        print("PASS: actual server-side user and dataset quota denies real CIFS allocating writes while pool has space",flush=True)
    finally:
        # Only resources created by this invocation. Never force/destroy existing pools.
        failures=[]
        for path in reversed(mounted):
            if run("umount",path,check=False).returncode:failures.append("unmount "+path.name)
        if daemon is not None:
            if daemon.poll() is None:daemon.terminate()
            try:daemon.wait(timeout=10)
            except subprocess.TimeoutExpired:daemon.kill();daemon.wait()
        if created:
            status=output("zpool","status","-P",pool)
            if str(image) not in status:failures.append("pool backing does not match; not destroyed")
            elif run("zpool","destroy",pool,check=False).returncode:failures.append("pool destroy")
        for account in reversed(accounts):
            if run("userdel",account,check=False).returncode:failures.append("account cleanup")
        if failures:raise RuntimeError("Lab cleanup failed: "+", ".join(failures))
        # Never recursively traverse a potentially mounted directory when pool
        # creation/cleanup is ambiguous. The hosted runner disposes this temp
        # directory; no credentials or images are uploaded.
        if created and run("zpool","list","-H",pool,check=False).returncode!=0:
            shutil.rmtree(base)


if __name__=="__main__":main()
