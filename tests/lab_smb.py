"""Ephemeral loopback Samba/CIFS qualification, never a real NAS or user data.
No host shares, persistent accounts, or network endpoints are configured.
Run on the dedicated Linux CI runner with sudo and package dependencies.
"""
import getpass
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from xel_importer.auth import password_hash
from xel_importer.db import Database
from xel_importer.importer import ImportEngine
from xel_importer.native_demo import DemoAdapter
from xel_importer.storage import StorageDenied,create_folder,granted_root,list_folders
from xel_importer import destination_access,raw_fixture
from xel_importer.imaging import ArchiveEngine

def sudo(*args,**kwargs):
    return subprocess.run(["sudo","-n",*map(str,args)],capture_output=True,timeout=25,**kwargs)

def main():
    if os.getuid()==0 or not all(shutil.which(x) for x in ("sudo","smbd","smbpasswd","mount.cifs")) or sudo("true").returncode:
        print("BLOCKED: isolated SMB lab requires a non-root service account, Samba/CIFS tools and dedicated runner mount privileges");return False
    with tempfile.TemporaryDirectory(prefix="xel-smb-lab-") as tmp:
        base=Path(tmp);exports=base/"exports";exports.mkdir(mode=0o700)
        share=exports/"authorized-subtree";sibling=exports/"denied-sibling";read=base/"readonly";mnt=base/"mnt";ro=base/"ro";outside=base/"outside-mount"
        for p in (share,sibling,read,mnt,ro,outside,base/"private",base/"state",base/"cache",base/"locks",base/"run"):p.mkdir(mode=0o700)
        (sibling/"private.txt").write_bytes(b"not part of the archive export")
        (mnt/"fallback-sentinel").write_bytes(b"local mountpoint must remain untouched")
        hidden=share/"hidden-folder";hidden.mkdir(mode=0o700);hidden.chmod(0)
        denied_child=share/"readonly-child";denied_child.mkdir(mode=0o500)
        late_child=share/"late-denial";late_child.mkdir(mode=0o700)
        user=getpass.getuser();password=secrets.token_urlsafe(24)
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
[archive]
path = {share}
valid users = {user}
read only = no
hide unreadable = yes
[outside]
path = {sibling}
invalid users = {user}
read only = yes
browseable = no
[denied]
path = {read}
valid users = {user}
read only = yes
""")
        creds=base/"creds"
        fd=os.open(creds,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:f.write(f"username={user}\npassword={password}\n")
        # Isolated password DB, never the CI runner's system Samba DB.
        if sudo("smbpasswd","-c",conf,"-s","-a",user,input=(password+"\n"+password+"\n").encode()).returncode:
            sudo("chown","-R",f"{os.getuid()}:{os.getgid()}",base)
            print("BLOCKED: isolated Samba password database unavailable");return False
        daemon=subprocess.Popen(["sudo","-n","smbd","--foreground","--no-process-group","--configfile",str(conf)],
                                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        mounted=[]
        try:
            for _ in range(50):
                if daemon.poll() is not None:break
                try:
                    with socket.create_connection(("127.0.0.1",port),.1):break
                except OSError:time.sleep(.1)
            else:
                print("BLOCKED: isolated loopback Samba not reachable");return False
            if daemon.poll() is not None:
                print("BLOCKED: isolated Samba exited");return False
            # Qualify the stricter CIFS observation contract. Default attribute
            # caching and deferred SMB3 close can expose pre-close timestamps
            # after a writer has flushed; never ignore stamp changes.
            # https://man7.org/linux/man-pages/man8/mount.cifs.8.html
            options=f"credentials={creds},port={port},vers=3.0,cache=none,actimeo=0,closetimeo=0,uid={os.getuid()},gid={os.getgid()},nodev,nosuid,noexec"
            print("CIFS qualification: cache=none,actimeo=0,closetimeo=0; full stamp comparison retained",flush=True)
            for name,path in [("archive",mnt),("denied",ro)]:
                source="//127.0.0.1/"+name
                result=sudo("mount","-t","cifs",source,path,"-o",options)
                if result.returncode:
                    print("BLOCKED: isolated runner could not mount loopback CIFS");return False
                mounted.append(path)
            if sudo("mount","-t","cifs","//127.0.0.1/outside",outside,"-o",options).returncode==0:
                mounted.append(outside)
                raise RuntimeError("Archive service credential mounted the denied sibling share")
            assert (sibling/"private.txt").read_bytes()==b"not part of the archive export"
            print("PASS: scoped server export writable; same credential denied sibling export")
            db=Database(base/"app")
            with db.connect() as c:
                c.execute("INSERT INTO users VALUES(1,'admin',?)",(password_hash("test-only-admin"),))
                c.execute("INSERT INTO users VALUES(2,'operator',?)",(password_hash("test-only-operator"),))
                c.execute("INSERT INTO user_roles VALUES(1,'admin')")
                for name,path in [("archive",mnt),("denied",ro)]:
                    c.execute("INSERT INTO roots VALUES(?,?,?,'cifs',?,NULL,NULL)",(name,name,str(path),"//127.0.0.1/"+name))
                    c.execute("INSERT INTO folder_requests(user_id,requested,created) VALUES(2,?,0)",(str(path),))
                c.execute("INSERT INTO folder_requests(user_id,requested,created) VALUES(2,?,0)",(str(mnt/"subtree"),))
                c.execute("UPDATE import_settings SET min_free_bytes=0")
            try:destination_access.decide(db,1,3,"approve","archive")
            except StorageDenied:pass
            else:raise RuntimeError("Subtree request allowed a wider share")
            destination_access.decide(db,1,1,"approve","archive")
            create_folder(db,2,"archive",[],"test")
            try:
                destination_access.decide(db,1,2,"approve","denied")
            except StorageDenied:pass
            else:raise RuntimeError("Server read-only share obtained writable app grant")
            try:granted_root(db,2,"denied")
            except StorageDenied:pass
            else:raise RuntimeError("Denied server root retained app grant")
            assert "hidden-folder" not in list_folders(db,2,"archive",[])
            try:list_folders(db,2,"archive",["hidden-folder"])
            except StorageDenied:pass
            else:raise RuntimeError("Unreadable server directory opened")
            try:create_folder(db,2,"archive",["readonly-child"],"must-not-exist")
            except StorageDenied:pass
            else:raise RuntimeError("Server ACL allowed forbidden child folder creation")
            assert not (denied_child/"must-not-exist").exists()
            print("PASS: denied root is ungranted, unreadable subtree hidden, authorized root does not override server child ACL")
            adapter=DemoAdapter(db);source=adapter.attach_native();adapter.approve(source.id,2)
            engine=ImportEngine(db,adapter)
            try:
                try:engine.preview(2,source.id,"denied",[],"must-not-start",None)
                except StorageDenied:print("PASS: read-only server share denied during preflight")
                else:raise RuntimeError("Read-only server share passed preflight")
                job=engine.prepare(2,source.id,"archive",[],"verified",None);engine.run(job)
                report=engine.report(2,job)
                if report["state"]!="completed":
                    raise RuntimeError("Actual CIFS publication/verification did not complete: "+report["detail"])
                else:
                    assert (share/"verified"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                    print("PASS: actual CIFS verified native file copy and server-side bytes")
                # The actual server directory becomes unwritable after a valid
                # preflight/reservation. No simulated filesystem exception.
                adapter.approve(source.id,2)
                blocked=engine.prepare(2,source.id,"archive",["late-denial"],"must-not-publish",None)
                late_child.chmod(0o500)
                try:
                    engine.run(blocked)
                    assert engine.report(2,blocked)["state"]=="interrupted"
                    assert not (late_child/"must-not-publish").exists()
                finally:late_child.chmod(0o700)
                print("PASS: genuine server ACL loss after reservation prevented native import publication")
                # Independently reviewed C import, real block loop and distinct peer.
                lab=subprocess.run(["sudo","-n","env","PYTHONPATH="+str(Path.cwd()),"PYTHONDONTWRITEBYTECODE=1",
                                    "/usr/bin/python3","-B","tests/lab_reviewed_loop.py",str(mnt)],
                                   capture_output=True,text=True,timeout=230)
                print(lab.stdout,end="")
                if lab.returncode:raise RuntimeError(lab.stderr)
                assert (share/"authority-import"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                assert (share/"authority-import"/"volume-01"/"MULTI.BIN").read_bytes()==bytes(range(256))*8192
                print("PASS: server-side bytes from independently reviewed actual loop/CIFS job")
                if os.environ.get("XEL_REVIEWED_BROWSER")=="1":
                    from lab_reviewed_loop import browser_manifest
                    screenshots=base/"reviewed-browser"
                    screenshots.mkdir(mode=0o700)
                    cache=os.environ.get("PLAYWRIGHT_BROWSERS_PATH",str(Path("~/.cache/ms-playwright").expanduser()))
                    import lab_run23
                    browser_cases=("full","selected","revoked","acl")
                    for case in browser_cases:
                        result=subprocess.run(["sudo","-n","env","PYTHONPATH="+str(Path.cwd()),"PYTHONDONTWRITEBYTECODE=1",
                                               "/usr/bin/python3","-B","tests/lab_reviewed_loop.py",str(mnt),"--browser",
                                               sys.executable,cache,case,str(screenshots)],
                                              capture_output=True,text=True,timeout=275)
                        print(result.stdout,end="")
                        if result.returncode:raise RuntimeError(result.stderr)
                        browser_manifest(share/("browser-"+case),case)
                        print("PASS: verified exact independent Samba server manifest for browser "+case,flush=True)
                    for case in ("full","selected","pause-resume","cancel"):
                        result=subprocess.run(["sudo","-n","env","PYTHONPATH="+str(Path.cwd()),"PYTHONDONTWRITEBYTECODE=1",
                                               "/usr/bin/python3","-B","tests/lab_reviewed_imaging.py",str(mnt),"--browser",
                                               sys.executable,cache,case,str(screenshots)],
                                              capture_output=True,text=True,timeout=600 if case=="full" else 230)
                        print(result.stdout,end="")
                        if result.returncode:raise RuntimeError(result.stderr)
                        payload=raw_fixture.whole_disk("fixture-a")
                        if case=="full":payload=lab_run23.disk()
                        expected_image=(bytes(512)+payload[512:1536]+bytes(len(payload)-1536)) if case=="selected" else payload
                        actual=(share/("browser-image-"+case)/"disk.img").read_bytes()
                        if case=="cancel":
                            assert len(actual)==len(payload) and actual[:512]==payload[:512]
                        else:assert actual==expected_image
                        print("PASS: independent server-side bytes for reviewed browser imaging "+case,flush=True)
                    lab_run23.tree(share/"browser-paired")
                    lab_run23.verify_exports(share)
                    expected={f"browser-{case}-{state}.png" for case in (*browser_cases,"paired") for state in ("preflight","report")}
                    expected.update(f"browser-image-{case}-{state}.png" for case in ("full","selected","pause-resume","cancel") for state in ("preflight","report"))
                    expected.update(("browser-recovery-full-report.png","browser-recovery-deleted-report.png",
                                     "run23-connected.png","run23-saved.png"))
                    lab_run23.tree(share/"browser-recovery-full")
                    exported=share/"browser-recovery-full"/"volume-01"
                    assert (exported/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                    assert (exported/"EMPTY").is_dir() and sorted(str(p.relative_to(exported)) for p in exported.rglob("*"))==["DOCS","DOCS/HELLO.TXT","EMPTY"]
                    deleted=[p for p in (share/"browser-recovery-deleted").rglob("*") if p.is_file()]
                    assert len(deleted)==1 and deleted[0].read_bytes()==b"Deleted but still recoverable on fixture-a\n"
                    assert not (share/"browser-forbidden-recovery").exists()
                    print("PASS: server-side saved-image allocated/deleted recovery bytes, partial recovery refused",flush=True)
                    if {p.name for p in screenshots.iterdir()}!=expected:
                        raise RuntimeError("Missing or unexpected reviewed browser screenshots")
                    destination=Path(os.environ["XEL_SCREENSHOTS"])/"run18-c"
                    destination.mkdir(parents=True,exist_ok=True)
                    for name in sorted(expected):shutil.copyfile(screenshots/name,destination/name)
                    (destination/"manifest.json").write_text(json.dumps(sorted(expected),indent=2)+"\n")
                imaging=subprocess.run(["sudo","-n","env","PYTHONPATH="+str(Path.cwd()),"PYTHONDONTWRITEBYTECODE=1",
                                    "/usr/bin/python3","-B","tests/lab_reviewed_imaging.py",str(mnt)],
                                   capture_output=True,text=True,timeout=230)
                print(imaging.stdout,end="")
                if imaging.returncode:raise RuntimeError(imaging.stderr)
                for n,medium in enumerate(("fixture-a","fixture-b")):
                    assert (share/("reviewed-image-"+str(n))/"disk.img").read_bytes()==raw_fixture.whole_disk(medium)
                print("PASS: actual server-side bytes of both independently reviewed loop images")
                revoked=subprocess.run(["sudo","-n","env","PYTHONPATH="+str(Path.cwd()),"PYTHONDONTWRITEBYTECODE=1",
                                    "/usr/bin/python3","-B","tests/lab_reviewed_imaging.py",str(mnt),"--revoke-second"],
                                   capture_output=True,text=True,timeout=230)
                print(revoked.stdout,end="")
                if revoked.returncode:raise RuntimeError(revoked.stderr)
                assert (share/"revoked-image-0"/"disk.img").read_bytes()==raw_fixture.whole_disk("fixture-a")
                print("PASS: independently verified server bytes of the peer image after source grant revocation")

                # Known FAT structure but not a built-in digest; register through
                # mounted CIFS and compare detached recovery on the server side.
                saved=bytearray(raw_fixture.whole_disk("fixture-b"));saved[-1]=17
                (share/"saved.img").write_bytes(saved)
                archives=ArchiveEngine(db,adapter,engine)
                j,image=archives.queue_register(2,"archive",[],"saved.img","SMB saved image",[])
                archives.run_catalog(j)
                if archives.report(2,j)["state"]!="completed":raise RuntimeError("CIFS catalog failed")
                k=archives.prepare_recovery(2,image,"archive",[],"saved-output","extract")
                archives.run_recovery(k)
                report=archives.report(2,k)
                if report["state"]!="completed":raise RuntimeError("CIFS recovery failed: "+report["detail"])
                assert (share/"saved-output"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-b\n"
                assert (share/"saved.img").read_bytes()==saved
                q=archives.queue_verify(2,image)
                destination_access.revoke(db,1,2,"archive")
                archives.run_catalog(q)
                with db.connect() as c:assert c.execute("SELECT state FROM jobs WHERE id=?",(q,)).fetchone()[0]=="interrupted"
                print("PASS: actual CIFS registered saved image, detached verified extraction and queued verification revoke")
                try:granted_root(db,2,"archive")
                except StorageDenied:pass
                else:raise RuntimeError("Application revocation failed")
                print("PASS: actual loopback CIFS registered-root access, server denied write to read-only share, app grant revoked")
            finally:engine.shutdown()
            # Reopen durable private state using the same still-mounted scoped
            # service credential. Application grants are independent of SMB
            # sessions, and a revoked app grant cannot return after restart.
            db=Database(base/"app");db.recover()
            try:create_folder(db,2,"archive",[],"revoked-after-restart")
            except StorageDenied:pass
            else:raise RuntimeError("Revoked app grant restored after service-state restart")
            assert not (share/"revoked-after-restart").exists()
            with db.connect() as c:
                request=c.execute("INSERT INTO folder_requests(user_id,requested,created) VALUES(2,?,?)",(str(mnt),time.time())).lastrowid
            destination_access.decide(db,1,request,"approve","archive")
            db=Database(base/"app");db.recover()
            create_folder(db,2,"archive",[],"allowed-after-restart")
            assert (share/"allowed-after-restart").is_dir()
            print("PASS: app revoke survives state restart; explicit fresh grant restores exact existing CIFS access")
            # Unmount only this disposable lab mount and prove the underlying
            # local directory is not accepted as a fallback, even with a grant.
            if sudo("umount",mnt).returncode:raise RuntimeError("Lab CIFS unmount failed")
            mounted.remove(mnt)
            try:create_folder(db,2,"archive",[],"must-not-fallback")
            except StorageDenied:pass
            else:raise RuntimeError("Lost share wrote into local fallback")
            assert sorted(p.name for p in mnt.iterdir())==["fallback-sentinel"]
            assert (mnt/"fallback-sentinel").read_bytes()==b"local mountpoint must remain untouched"
            print("PASS: actual CIFS unmount refused local fallback and retained local sentinel")
            print("LIMIT: server-side ACL errors exercised; independently enforced per-user/dataset quota not available in this lab")
        finally:
            for m in reversed(mounted):
                if sudo("umount",m).returncode:raise RuntimeError("Lab CIFS unmount failed")
            if daemon.poll() is None:daemon.terminate()
            try:daemon.wait(timeout=10)
            except subprocess.TimeoutExpired:daemon.kill();daemon.wait()
            # Samba creates files under root ownership in the private lab only.
            sudo("chown","-R",f"{os.getuid()}:{os.getgid()}",base)
            hidden.chmod(0o700);denied_child.chmod(0o700)
        return True

if __name__=="__main__":raise SystemExit(0 if main() else 1)
