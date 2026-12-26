"""Real isolated SMB server for the Run 22.5 broker qualification.
Adapted from the existing independently qualified disposable D+ browser lab.
No production share, network target, or host user configuration is accepted.
"""
import contextlib
import os
from pathlib import Path
import pwd
import secrets
import shutil
import signal
import socket
import subprocess
import tempfile
import time

def run(args):
    subprocess.run(args,check=True,timeout=30)

@contextlib.contextmanager
def cifs(*,c_profile_scope=False,writer=None,disk_backed=False):
    if os.geteuid()!=0 or os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("CI")!="true":
        raise RuntimeError("Dedicated disposable CI only")
    user=pwd.getpwnam(os.environ["SUDO_USER"])
    if user.pw_uid==0:raise RuntimeError("Unprivileged Samba backing user required")
    if writer is not None and writer!=(user.pw_uid,user.pw_gid):
        raise RuntimeError("Only the generated lab's unprivileged runner may be the browser writer")
    uid,gid=writer or (65534,65534)
    with contextlib.ExitStack() as stack:
        mounted=False;mount=None
        def mount_remains():
            if mount is None:return False
            try:
                target=str(mount)
                return any(row.split()[4]==target or row.split()[4].startswith(target+'/')
                           for row in Path('/proc/self/mountinfo').read_text().splitlines())
            except (OSError,ValueError,IndexError):return True
        def clean_generated(path):
            if mounted or mount_remains():
                print('REFUSE recursive fixture cleanup: CIFS release unconfirmed',flush=True)
                return
            shutil.rmtree(path)
        base=Path(tempfile.mkdtemp(prefix="xel-run225-cifs-",dir="/run"));base.chmod(0o711)
        stack.callback(clean_generated,base)
        share=base/"export"
        # The independent C checker opens each ancestor as the non-root
        # writer. Keep Samba private data in the original protected /run
        # directory, and use a separate readable /mnt ancestor containing
        # only the generated destination and non-secret scope profile.
        if c_profile_scope or disk_backed:
            public=Path(tempfile.mkdtemp(prefix="xel-run225-cifs-",dir="/mnt"))
            stack.callback(clean_generated,public)
            public.chmod(0o755)
            mount=public/"mount"
            if disk_backed:share=public/"export"
        else:mount=base/"mount"
        mount.mkdir(mode=0o700)
        for name in ("private","state","cache","locks","run","rpc","winbind"):
            (base/name).mkdir(mode=0o700)
        share.mkdir(mode=0o700)
        os.chown(share,user.pw_uid,user.pw_gid)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        password=secrets.token_urlsafe(24)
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
ncalrpc dir = {base/'rpc'}
winbindd socket directory = {base/'winbind'}
log file = {base/'smb.log'}
passdb backend = tdbsam
load printers = no
disable spoolss = yes
[archive]
path = {share}
valid users = {user.pw_name}
read only = no
""")
        subprocess.run(["smbpasswd","-c",str(conf),"-s","-a",user.pw_name],
                       input=password+"\n"+password+"\n",text=True,check=True,capture_output=True,timeout=25)
        creds=base/"creds";creds.write_text(f"username={user.pw_name}\npassword={password}\n");creds.chmod(0o600)
        # Match the already qualified virtual SMB fixture: detach stdin as
        # well as the process session, and preserve non-secret daemon logs.
        daemon_log=base/"daemon.log"
        with daemon_log.open("wb") as diagnostics:
            daemon=subprocess.Popen(["smbd","--foreground","--no-process-group","--configfile",str(conf)],
                                    stdin=subprocess.DEVNULL,stdout=diagnostics,stderr=subprocess.STDOUT,start_new_session=True)
        mounted=False
        try:
            for _ in range(100):
                if daemon.poll() is not None:raise RuntimeError(f"Ephemeral Samba exited ({daemon.returncode})")
                try:
                    with socket.create_connection(("127.0.0.1",port),.1):break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("Ephemeral Samba did not listen")
            opts=f"credentials={creds},port={port},vers=3.0,nosharesock,cache=none,actimeo=0,closetimeo=0,uid={uid},gid={gid},forceuid,forcegid,nodev,nosuid,noexec,file_mode=0600,dir_mode=0700"
            run(["mount","-t","cifs","//127.0.0.1/archive",str(mount),"-o",opts])
            mounted=True
            # A separate generated destination conflict fixture, no cleanup
            # by the application. Exercise the same no-replace kernel primitive
            # as publication with the normal unprivileged mounted-import UID.
            conflict=mount/'rename-conflict'
            conflict.mkdir(mode=0o700)
            code="""
import errno,os,sys
from xel_importer.importer import rename_exclusive
root=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
try:
    for name,payload in (('stage',b'new bytes'),('output',b'existing bytes')):
        fd=os.open(name,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600,dir_fd=root)
        try:os.write(fd,payload);os.fsync(fd)
        finally:os.close(fd)
    try:rename_exclusive(root,'stage',root,'output')
    except OSError as exc:assert exc.errno==errno.EEXIST,exc
    else:raise RuntimeError('No-replace unexpectedly overwrote an SMB file')
finally:os.close(root)
"""
            subprocess.run(['/usr/bin/setpriv',f'--reuid={uid}',f'--regid={gid}','--clear-groups',
                '--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all','--no-new-privs',
                '/usr/bin/python3','-B','-c',code,str(conflict)],check=True,timeout=20,
                env={'PATH':'/usr/bin:/bin','PYTHONPATH':os.getcwd(),'LC_ALL':'C'})
            if ((share/'rename-conflict'/'stage').read_bytes()!=b'new bytes' or
                    (share/'rename-conflict'/'output').read_bytes()!=b'existing bytes'):
                raise RuntimeError('No-replace server-side evidence differs')
            print('PASS: actual CIFS no-replace conflict; independent server bytes preserved',flush=True)
            yield mount,share
        except BaseException:
            for log in (daemon_log,base/"smb.log"):
                if log.is_file():print(f"Samba diagnostic {log.name}: {log.read_text(errors='replace')[-6000:]}",flush=True)
            raise
        finally:
            try:
                if mounted:
                    run(["umount",str(mount)])
                    if mount_remains():raise RuntimeError("CIFS mount release unconfirmed")
                    mounted=False
            finally:
                if daemon.poll() is None:os.killpg(daemon.pid,signal.SIGTERM)
                daemon.wait(timeout=15)

