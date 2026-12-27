"""Actual CIFS server quota checks on a unique file-backed OpenZFS pool.

Only for a dedicated ephemeral GitHub-hosted runner. No device input, no
physical disks, no production accounts, no test-data export or force flags.
"""
import errno
import json
import re
import stat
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


def fill(path, uid, gid, limit, block=1048576):
    """Real server-enforced I/O by a non-root CIFS client, no sparse writes."""
    code=r"""
import errno,json,os,sys
path,limit,block=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
written=0;failure=None;fd=None
try:
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    while written<limit:
        payload=os.urandom(min(block,limit-written))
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
    p=subprocess.run([sys.executable,"-c",code,str(path),str(limit),str(block)],user=uid,group=gid,extra_groups=[],
                     capture_output=True,text=True,check=True,timeout=120)
    data=json.loads(p.stdout)
    if data["errno"] not in (errno.EDQUOT,errno.ENOSPC):
        raise RuntimeError("Quota did not deny writes with EDQUOT or ENOSPC: "+str(data))
    return data


def pool_leaf(status,pool):
    """Only exactly one active GUID leaf, no spare/cache/log/additional vdev."""
    match=re.search(r"^config:\s*\n(.*?)^errors:",status,re.M|re.S)
    if not match:raise ValueError("Missing pool configuration")
    rows=[line.split() for line in match[1].splitlines() if line.strip()]
    if len(rows)!=3 or rows[0][:2]!=["NAME","STATE"] or rows[1][0]!=pool or rows[1][1]!="ONLINE":
        raise ValueError("Unexpected topology")
    if len(rows[2])<2 or not rows[2][0].isdigit() or rows[2][1]!="ONLINE":
        raise ValueError("Expected one online vdev GUID")
    return rows[2][0]


def verify_pool(image,pool,guid,leaf,identity):
    """Cross-check active topology against labels on the exact generated file."""
    st=image.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or (st.st_dev,st.st_ino)!=identity:
        raise ValueError("Backing identity changed")
    if output("zpool","get","-Hp","-o","value","guid",pool)!=guid:
        raise ValueError("Pool GUID changed")
    if pool_leaf(output("zpool","status","-g",pool),pool)!=leaf:
        raise ValueError("Vdev topology changed")
    labels=output("zdb","-l",image)
    names=set(re.findall(r"^\s*name:\s*'([^']+)'\s*$",labels,re.M))
    guids=set(re.findall(r"^\s*pool_guid:\s*(\d+)\s*$",labels,re.M))
    paths=set(re.findall(r"^\s*path:\s*'([^']+)'\s*$",labels,re.M))
    leaf_guids=set(re.findall(r"^\s*guid:\s*(\d+)\s*$",labels,re.M))
    if names!={pool} or guids!={guid} or paths!={str(image)} or leaf not in leaf_guids:
        raise ValueError("Backing label ownership mismatch")

def main():
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or os.geteuid()!=0:
        raise RuntimeError("Requires dedicated ephemeral GitHub-hosted runner via sudo")
    uid,gid=int(os.environ["SUDO_UID"]),int(os.environ["SUDO_GID"])
    if uid<=0 or gid<=0:raise RuntimeError("Non-root client identity required")
    if not all(shutil.which(x) for x in ("zpool","zfs","smbd","smbpasswd","mount.cifs","setfacl","zdb")):
        raise RuntimeError("BLOCKED: required ZFS/Samba/ACL tools unavailable")
    mod=run("modprobe","zfs",check=False)
    if mod.returncode:raise RuntimeError("BLOCKED: runner ZFS kernel module unavailable: "+mod.stderr.decode().strip())
    print(output("zfs","version"),flush=True)
    suffix=uuid.uuid4().hex[:12];pool="xelci_"+suffix
    base=Path(tempfile.mkdtemp(prefix="xel-zfs-ci-"))
    # The app opens each absolute ancestor O_RDONLY|O_DIRECTORY, not
    # merely traverses it. Permit the generated client group to read this
    # lab-only ancestor; keep credentials and private directories at 0600/0700.
    os.chown(base,0,gid);base.chmod(0o751)
    image=base/"vdev.file";fd=os.open(image,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:os.ftruncate(fd,1024*MIB)
    finally:os.close(fd)
    accounts=[];mounted=[];daemon=None;created=False;guid=None;leaf=None
    st=image.lstat();identity=(st.st_dev,st.st_ino)
    try:
        if run("zpool","list","-H",pool,check=False).returncode==0:raise RuntimeError("Pool name already exists")
        run("zpool","create","-o","cachefile=none","-O","compression=off","-O","acltype=posixacl",
            "-O","mountpoint=none",pool,str(image))
        created=True
        guid=output("zpool","get","-Hp","-o","value","guid",pool)
        leaf=pool_leaf(output("zpool","status","-g",pool),pool)
        verify_pool(image,pool,guid,leaf,identity)
        print("PASS: generated regular file labels and single-vdev pool ownership",flush=True)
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
        scope_parent=a/"scope-parent";scope_parent.mkdir(mode=0o755)
        scoped=scope_parent/"registered";scoped.mkdir(mode=0o700)
        run("setfacl","-m",f"u:{one}:rwx",scoped)
        other=scope_parent/"other-sibling";other.mkdir(mode=0o700);os.chown(other,u2,pwd.getpwnam(two).pw_gid)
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
[scoped]
path = {scoped}
valid users = {one}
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
            opts=f"credentials={credentials[account]},port={port},vers=3.0,nosharesock,cache=none,actimeo=0,uid={uid},gid={gid},forceuid,forcegid,nodev,nosuid,noexec,file_mode=0600,dir_mode=0700"
            result=run("mount","-t","cifs","//127.0.0.1/"+share,path,"-o",opts,check=False)
            if result.returncode==0:
                mounted.append(path)
                if not allow:raise RuntimeError("Unauthorized account mounted sibling")
                return path
            if allow or "permission denied" not in result.stderr.decode().lower():
                raise RuntimeError("Unexpected CIFS mount failure: "+result.stderr.decode())
            return None
        m1=mount("client1","allowed",one,True);m2=mount("client2","allowed",two,True)
        scoped_client=mount("client1-scoped","scoped",one,True)
        mid_client=mount("client1-mid","allowed",one,True)
        mount("client2-scoped-denied","scoped",two,False)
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
        # Reset only the two known generated filler files; leave baseline
        # evidence above intact. The same independently authenticated CIFS
        # mount now serves actual app jobs after successful admission.
        for name in ("user-quota.bin","dataset-quota.bin"):
            (a/name).unlink()
        run("zpool","sync",pool)
        run("zfs","set","quota=96M",pool+"/allowed")
        run("zfs","set",f"userquota@{u1}=48M",pool+"/allowed")
        import sys
        repo=Path(__file__).resolve().parents[2]
        sys.path.insert(0,str(repo))
        env={**os.environ,"PYTHONPATH":str(repo),"PYTHONDONTWRITEBYTECODE":"1"}
        def client(code,*args):
            return subprocess.run([sys.executable,"-c",code,*map(str,args)],
                                  env=env,user=uid,group=gid,extra_groups=[],capture_output=True,
                                  timeout=60,check=True)
        # Seed enough actual allocation to enforce a subsequently lowered
        # user quota even for a short map/payload write. No mocked errno.
        client("import os,sys; f=open(sys.argv[1],'xb'); f.write(os.urandom(2*1024**2)); f.flush(); os.fsync(f.fileno()); f.close()",m1/"seed.bin")
        run("zpool","sync",pool)
        assert int(output("zfs","get","-Hp","-o","value",f"userused@{u1}",pool+"/allowed"))>=2*MIB
        # The second independently authenticated session can still write
        # under the first user's quota limit; no shared client credentials.
        client("import pathlib,sys; pathlib.Path(sys.argv[1]).write_bytes(b'other account')",m2/"competitor.txt")
        assert (a/"competitor.txt").stat().st_uid==u2
        (a/"rename-origin").mkdir(mode=0o700);os.chown(a/"rename-origin",u1,pwd.getpwnam(one).pw_gid)
        run("setfacl","-m",f"u:{two}:rwx",a/"rename-origin")
        (a/"rename-origin"/"sentinel.txt").write_bytes(b"untouched")
        os.chmod(a/"rename-origin"/"sentinel.txt",0o644)
        modes=("positive","image-control","import","image","image-payload","dataset-import","competing","revoke","revoke-write","scope-import","scope-image","rename","disconnect-write","disconnect")
        if sys.argv[1:]==["--recovery"]:
            modes=[f"restore-{action}-{method}" for method in ("C","Dplus")
                   for action in ("control","quota","acl","move")]
        for mode in modes:
            state=base/("app-"+mode);state.mkdir(mode=0o700);os.chown(state,uid,gid)
            proc=subprocess.Popen([sys.executable,"-u",str(repo/"tests/virtual_lab/quota_app.py"),str(scoped_client if mode.startswith("scope-") else mid_client if mode=="disconnect-write" else m1),str(state),mode],
                                  env=env,user=uid,group=gid,extra_groups=[],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+70
                while not (state/"ready").exists():
                    if proc.poll() is not None:
                        out,err=proc.communicate();raise RuntimeError("App lab stopped before admitted checkpoint: "+out+err)
                    if time.monotonic()>deadline:raise RuntimeError("App lab checkpoint timed out")
                    time.sleep(.025)
                if mode in ("import","image","image-payload") or mode.startswith("restore-quota-"):
                    # Actual quota changes after preflight and after the
                    # app reached its write boundary; another server client
                    # can still allocate data while this account is denied.
                    run("zpool","sync",pool)
                    run("zfs","set",f"userquota@{u1}=1M",pool+"/allowed")
                    witness=fill(m1/("denial-"+mode+".bin"),uid,gid,2*MIB)
                    assert witness["bytes_written"]==0,witness
                    client("import pathlib,sys; pathlib.Path(sys.argv[1]).write_bytes(b'allowed other client')",m2/("compete-"+mode+".txt"))
                    assert (a/("compete-"+mode+".txt")).stat().st_uid==u2
                    print(json.dumps({"scenario":mode,"quota_denial":witness,"pool_free":int(output("zpool","list","-Hp","-o","free",pool))}),flush=True)
                elif mode.startswith("restore-acl-"):
                    assert (a/mode).stat().st_uid==u1
                    (a/mode).chmod(0o500)
                elif mode.startswith("restore-move-"):
                    client("import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.rename(p.with_name(p.name+'-old')); p.mkdir(); (p/'marker').write_bytes(b'preserved')",m2/mode)
                    run("setfacl","-m",f"u:{one}:rwx",a/mode)
                elif mode=="dataset-import":
                    # No user limit reached; another real client fills the
                    # dataset at the admitted application payload boundary.
                    run("zpool","sync",pool)
                    run("zfs","set","quota=32M",pool+"/allowed")
                    big=fill(m2/"dataset-app-big.bin",uid,gid,48*MIB)
                    tail=fill(m2/"dataset-app-tail.bin",uid,gid,2*MIB,4096)
                    run("zpool","sync",pool)
                    own=fill(m1/"dataset-app-witness.bin",uid,gid,4096,4096)
                    assert big["bytes_written"]>0 and own["bytes_written"]==0
                    used=int(output("zfs","get","-Hp","-o","value",f"userused@{u1}",pool+"/allowed"))
                    assert used<48*MIB and int(output("zpool","list","-Hp","-o","free",pool))>256*MIB
                    print(json.dumps({"scenario":mode,"competitor":big,"tail":tail,"app_witness":own,"user_used":used}),flush=True)
                elif mode=="competing":
                    client("import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.mkdir(); (p/'sentinel').write_bytes(b'competitor bytes')",m2/"competing-import")
                    assert (a/"competing-import"/"sentinel").stat().st_uid==u2
                elif mode.startswith("scope-"):
                    # The broad competitor can create in its own sibling,
                    # but sticky parent + root-owned scoped ancestors deny
                    # moves and writes across the independently registered root.
                    a.chmod(a.stat().st_mode|stat.S_ISVTX)
                    client("import pathlib,sys; (pathlib.Path(sys.argv[1])/sys.argv[2]).write_bytes(b'own sibling')",m2/"scope-parent"/"other-sibling",mode)
                    client("""import errno,os,pathlib,sys
p=pathlib.Path(sys.argv[1])
for old,new in ((p/'scope-parent',p/'escaped-parent'),(p/'scope-parent'/'registered',p/'escaped-root')):
 try:old.rename(new)
 except OSError as e:assert e.errno in (errno.EACCES,errno.EPERM),e
 else:raise AssertionError('unauthorized rename succeeded')
try:(p/'scope-parent'/'registered'/'intruder').write_bytes(b'bad')
except OSError as e:assert e.errno in (errno.EACCES,errno.EPERM),e
else:raise AssertionError('unauthorized write succeeded')
""",m2)
                    assert not (a/"escaped-parent").exists() and not (a/"escaped-root").exists()
                    assert not (scoped/"intruder").exists()
                    print("PASS: actual broader SMB client denied scoped ancestor/root rename and write during admitted "+mode,flush=True)
                elif mode=="rename":
                    client("import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.rename(p.with_name('rename-moved')); p.mkdir(); (p/'replacement.txt').write_bytes(b'competitor')",m2/"rename-origin")
                    assert (a/"rename-moved"/"sentinel.txt").read_bytes()==b"untouched"
                    assert (a/"rename-origin"/"replacement.txt").stat().st_uid==u2
                    run("setfacl","-m",f"u:{one}:rwx",a/"rename-origin")
                    before_rename={n:sorted(p.name for p in (a/n).iterdir()) for n in ("rename-origin","rename-moved")}
                    print("RENAME BEFORE:",before_rename,flush=True)
                    assert before_rename=={"rename-origin":["replacement.txt"],"rename-moved":["sentinel.txt"]}
                elif mode in ("revoke","revoke-write"):
                    client("from pathlib import Path; from xel_importer.db import Database; from xel_importer.destination_access import revoke; import sys; revoke(Database(Path(sys.argv[1])),2,1,'root')",state/"db")
                elif mode=="disconnect-write":
                    # Detach ONLY the generated independent mount with an
                    # open staging FD. The pinned FD can remain live; app
                    # must not treat a writable local substitute as the share.
                    assert mid_client.parent==base and mid_client in mounted
                    assert output("findmnt","-n","-M",mid_client,"-o","FSTYPE,SOURCE").split()==["cifs","//127.0.0.1/allowed"]
                    run("umount","-l",mid_client);mounted.remove(mid_client)
                    assert run("findmnt","-n","-M",mid_client,check=False).returncode!=0
                    os.chown(mid_client,uid,gid);mid_client.chmod(0o700)
                    client("import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.write_bytes(b'local only')",mid_client/"fallback-sentinel")
                elif mode=="disconnect":
                    # No fallback after an admitted job; unmount only our own
                    # exact generated client mount.
                    run("umount",m1);mounted.remove(m1)
                    os.chown(m1,uid,gid);m1.chmod(0o700)
                    client("import pathlib,sys; p=pathlib.Path(sys.argv[1]); p.write_bytes(b'local only')",m1/"fallback-sentinel")
                (state/"continue").touch()
                out,err=proc.communicate(timeout=150);print(out,end="",flush=True)
                if proc.returncode:raise RuntimeError("Quota app lab failure: "+err)
                if mode.startswith("restore-"):
                    from xel_importer.raw_fixture import png
                    out=a/mode
                    if "-control-" in mode:
                        payload,=out.iterdir()
                        assert payload.read_bytes()==png()
                    elif "-move-" in mode:
                        assert list(out.iterdir())==[out/"marker"] and (out/"marker").read_bytes()==b"preserved"
                        assert all(f.name.startswith(".xel-partial-") for f in (a/(mode+"-old")).iterdir())
                    else:
                        assert all(f.name.startswith(".xel-partial-") for f in out.iterdir())
                elif mode=="positive":
                    assert (a/"positive-import"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                elif mode=="image-control":
                    from xel_importer.raw_fixture import whole_disk
                    assert (a/"positive-image"/"disk.img").read_bytes()==whole_disk("fixture-b")
                elif mode in ("import","dataset-import"):
                    name="quota-import" if mode=="import" else mode+"-import"
                    assert not any(p.is_file() for p in (a/name).rglob("*"))
                elif mode in ("image","image-payload"):
                    from xel_importer.raw_fixture import whole_disk
                    captured_image=a/("quota-image" if mode=="image" else "payload-image")/"disk.img"
                    assert captured_image.is_file() and captured_image.read_bytes()!=whole_disk("fixture-b")
                elif mode=="competing":
                    assert sorted(p.name for p in (a/"competing-import").iterdir())==["sentinel"]
                    assert (a/"competing-import"/"sentinel").read_bytes()==b"competitor bytes"
                elif mode in ("revoke-write","disconnect-write"):
                    assert not any(p.is_file() for p in (a/(mode+"-import")).rglob("*"))
                    if mode=="disconnect-write":
                        assert sorted(p.name for p in mid_client.iterdir())==["fallback-sentinel"]
                        assert (mid_client/"fallback-sentinel").read_bytes()==b"local only"
                elif mode=="scope-import":
                    assert (scoped/"scope-import-import"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                    assert sorted(p.name for p in other.iterdir())==["scope-import"]
                elif mode=="scope-image":
                    from xel_importer.raw_fixture import whole_disk
                    assert (scoped/"scope-image"/"disk.img").read_bytes()==whole_disk("fixture-b")
                    assert sorted(p.name for p in other.iterdir())==["scope-image","scope-import"]
                elif mode=="rename":
                    actual={n:sorted(p.name for p in (a/n).iterdir()) for n in ("rename-origin","rename-moved")}
                    print("RENAME AFTER:",actual,flush=True)
                    assert actual==before_rename,(before_rename,actual)
                    assert (a/"rename-moved"/"sentinel.txt").read_bytes()==b"untouched"
                    assert (a/"rename-origin"/"replacement.txt").read_bytes()==b"competitor"
                elif mode in ("revoke","disconnect"):
                    assert not (a/(mode+"-import")).exists()
                if mode=="disconnect":
                    assert sorted(p.name for p in m1.iterdir())==["fallback-sentinel"]
                    assert (m1/"fallback-sentinel").read_bytes()==b"local only"
            finally:
                if proc.poll() is None:proc.kill();proc.wait(timeout=10)
                if mode in ("import","image","image-payload") or mode.startswith("restore-quota-"):
                    run("zfs","set",f"userquota@{u1}=48M",pool+"/allowed")
                if mode=="dataset-import":
                    run("zfs","set","quota=96M",pool+"/allowed")
                    for name in ("dataset-app-big.bin","dataset-app-tail.bin","dataset-app-witness.bin"):
                        (a/name).unlink(missing_ok=True)
                if mode.startswith("scope-"):a.chmod(a.stat().st_mode&~stat.S_ISVTX)
        print("PASS: actual server quota interruption, independent competitor, moved ancestor, revoked grant and lost mount fail closed",flush=True)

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
            try:
                if not guid or not leaf:raise ValueError("Initial pool identity unavailable")
                verify_pool(image,pool,guid,leaf,identity)
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                failures.append("pool backing not verified; not destroyed: "+str(exc))
                print("CLEANUP DIAGNOSTIC:",output("zpool","status","-P",pool),flush=True)
            else:
                if run("zpool","destroy",pool,check=False).returncode:failures.append("pool destroy")
        for account in reversed(accounts):
            if run("userdel",account,check=False).returncode:failures.append("account cleanup")
        if failures:raise RuntimeError("Lab cleanup failed: "+", ".join(failures))
        # Never recursively traverse a potentially mounted directory when pool
        # creation/cleanup is ambiguous. The hosted runner disposes this temp
        # directory; no credentials or images are uploaded.
        if created and run("zpool","list","-H",pool,check=False).returncode!=0:
            shutil.rmtree(base)


if __name__=="__main__":main()
