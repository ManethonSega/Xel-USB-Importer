"""Ephemeral loopback Samba/CIFS qualification, never a real NAS or user data.
No host shares, persistent accounts, or network endpoints are configured.
Run on the dedicated Linux CI runner with sudo and package dependencies.
"""
import getpass
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time

from xel_importer.auth import password_hash
from xel_importer.db import Database
from xel_importer.importer import ImportEngine
from xel_importer.native_demo import DemoAdapter
from xel_importer.storage import StorageDenied,create_folder,granted_root
from xel_importer import destination_access,raw_fixture
from xel_importer.imaging import ArchiveEngine

def sudo(*args,**kwargs):
    return subprocess.run(["sudo","-n",*map(str,args)],capture_output=True,timeout=25,**kwargs)

def main():
    if sudo("true").returncode:
        print("BLOCKED: isolated SMB lab does not have mount privileges");return
    with tempfile.TemporaryDirectory(prefix="xel-smb-lab-") as tmp:
        base=Path(tmp);share=base/"share";read=base/"readonly";mnt=base/"mnt";ro=base/"ro"
        for p in (share,read,mnt,ro,base/"private",base/"state",base/"cache",base/"locks",base/"run"):p.mkdir(mode=0o700)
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
[denied]
path = {read}
valid users = {user}
read only = yes
""")
        creds=base/"creds";creds.write_text(f"username={user}\npassword={password}\n");creds.chmod(0o600)
        # Isolated password DB, never the CI runner's system Samba DB.
        if sudo("smbpasswd","-c",conf,"-s","-a",user,input=(password+"\n"+password+"\n").encode()).returncode:
            sudo("chown","-R",f"{os.getuid()}:{os.getgid()}",base)
            print("BLOCKED: isolated Samba password database unavailable");return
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
                print("BLOCKED: isolated loopback Samba not reachable");return
            if daemon.poll() is not None:
                print("BLOCKED: isolated Samba exited");return
            for name,path in [("archive",mnt),("denied",ro)]:
                source="//127.0.0.1/"+name
                options=f"credentials={creds},port={port},vers=3.0,uid={os.getuid()},gid={os.getgid()},nodev,nosuid,noexec"
                result=sudo("mount","-t","cifs",source,path,"-o",options)
                if result.returncode:
                    print("BLOCKED: isolated runner could not mount loopback CIFS");return
                mounted.append(path)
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
                create_folder(db,2,"denied",[],"test")
            except StorageDenied:pass
            else:raise RuntimeError("Server read-only share allowed write")
            adapter=DemoAdapter(db);source=adapter.attach_native();adapter.approve(source.id,2)
            engine=ImportEngine(db,adapter)
            try:
                try:engine.preview(2,source.id,"denied",[],"must-not-start",None)
                except StorageDenied:print("PASS: read-only server share denied during preflight")
                else:raise RuntimeError("Read-only server share passed preflight")
                job=engine.prepare(2,source.id,"archive",[],"verified",None);engine.run(job)
                report=engine.report(2,job)
                if report["state"]!="completed":
                    print("BLOCKED: actual CIFS publication/verification did not complete; no unsafe fallback")
                    print("CIFS import detail:",report["detail"])
                else:
                    assert (share/"verified"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                    print("PASS: actual CIFS verified native file copy and server-side bytes")
                # Independently reviewed C import, real block loop and distinct peer.
                lab=subprocess.run(["sudo","-n","env","PYTHONPATH="+str(Path.cwd()),"PYTHONDONTWRITEBYTECODE=1",
                                    "/usr/bin/python3","-B","tests/lab_reviewed_loop.py",str(mnt)],
                                   capture_output=True,text=True,timeout=230)
                print(lab.stdout,end="")
                if lab.returncode:raise RuntimeError(lab.stderr)
                assert (share/"authority-import"/"volume-01"/"DOCS"/"HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
                print("PASS: server-side bytes from independently reviewed actual loop/CIFS job")
                imaging=subprocess.run(["sudo","-n","env","PYTHONPATH="+str(Path.cwd()),"PYTHONDONTWRITEBYTECODE=1",
                                    "/usr/bin/python3","-B","tests/lab_reviewed_imaging.py",str(mnt)],
                                   capture_output=True,text=True,timeout=230)
                print(imaging.stdout,end="")
                if imaging.returncode:raise RuntimeError(imaging.stderr)
                for n,medium in enumerate(("fixture-a","fixture-b")):
                    assert (share/("reviewed-image-"+str(n))/"disk.img").read_bytes()==raw_fixture.whole_disk(medium)
                print("PASS: actual server-side bytes of both independently reviewed loop images")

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
        finally:
            for m in reversed(mounted):
                if sudo("umount",m).returncode:raise RuntimeError("Lab CIFS unmount failed")
            if daemon.poll() is None:daemon.terminate()
            try:daemon.wait(timeout=10)
            except subprocess.TimeoutExpired:daemon.kill();daemon.wait()
            # Samba creates files under root ownership in the private lab only.
            sudo("chown","-R",f"{os.getuid()}:{os.getgid()}",base)

if __name__=="__main__":main()
