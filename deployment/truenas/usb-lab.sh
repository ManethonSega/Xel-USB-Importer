#!/bin/bash
# Called only from the disposable hosted VM lab, after two unmodified boots.
set -euo pipefail
test "${RUNNER_ENVIRONMENT:-}" = github-hosted && test ! -e /etc/truenas || exit 1
test -e boot-2.log
# Prevent package post-install scripts from starting default file sharing on the runner.
export DEBIAN_FRONTEND=noninteractive
sudo systemctl mask smbd.service nmbd.service samba-ad-dc.service
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends samba cifs-utils
sudo install -d -m 0755 /run/samba
# Bind only the private guest bridge. Map the random share login to the test
# runner inside this private Samba database. No TrueNAS users or settings.
mkdir -m 700 export private cache locks run state scratch
PYTHONPATH=..:../deployment/truenas python3 - <<'PY'
from pathlib import Path
import json,secrets,getpass,subprocess
from workflow import disk
root=Path.cwd()
user=getpass.getuser()
seed=root/'seed.raw'
cfg=json.loads(seed.read_bytes().rstrip(b'\0'))
name='xel_'+secrets.token_hex(6)
secret=secrets.token_urlsafe(36)
cfg.update(card='emulated',share=name,secret=secret,rotate='new-guest',
           password=secrets.token_urlsafe(24))
seed.write_bytes(json.dumps(cfg).encode().ljust(1048576,b'\0'))
(root/'users.map').write_text(f'{user} = {name}\n')
(root/'lab.conf').write_text(f"""[global]
interfaces = 10.231.79.1/30
bind interfaces only = yes
smb ports = 445
map to guest = Never
username map = {root}/users.map
private dir = {root}/private
state directory = {root}/state
cache directory = {root}/cache
lock directory = {root}/locks
pid directory = {root}/run
log file = {root}/samba.log
passdb backend = tdbsam
load printers = no
disable spoolss = yes
[{name}]
path = {root}/export
valid users = {user}
read only = no
[sealed]
path = {root}/export
valid users = {user}
read only = no
smb encrypt = required
""")
subprocess.run(['sudo','smbpasswd','-c',str(root/'lab.conf'),'-s','-a',user],input=(secret+'\n')*2,text=True,check=True)
for letter in 'ab':
    Path(letter+'.img').write_bytes(disk(letter))
PY
sha256sum a.img b.img > source.sha256
# Samba enumerates active interfaces at startup. Keep carrier on the private
# bridge while there is no guest, without a route to the external network.
sudo ip link add xellab0 type dummy
sudo ip link set xellab0 master br238
sudo ip link set xellab0 up
sudo smbd -D --configfile="$PWD/lab.conf"
sudo test -d /run/samba
for n in {1..20}; do
  if ss -Htln | grep -q '10.231.79.1:445'; then break; fi
  sleep 1
done
if ! ss -Htln | grep -q '10.231.79.1:445'; then
  ss -Htln | grep 445 || true
  sudo tail -30 samba.log
  exit 1
fi
echo 'PASS: private SMB endpoint listening on bridge'
# Only substitute the PCI IDs on a disposable copy. The installer, Docker
# service, USB worker and storage path are unchanged. Never mount a source.
cp --sparse=always system.raw lab.raw
sudo mount -o loop,offset=269484032,nodev,nosuid,noexec lab.raw scratch
trap 'sudo umount scratch' EXIT
sudo sed -i -e s/0x1912/0x1b36/g -e s/0x0014/0x000d/g scratch/opt/xel-importer/guest.py scratch/etc/udev/rules.d/60-xel.rules
sudo cmp ../deployment/truenas/managed.conf scratch/etc/systemd/system/xel-c-authority.service.d/managed.conf
sudo umount scratch
trap - EXIT
# Measure only the destination leg with the same SMB dialect and byte stream.
python3 - <<'PY'
import os,json,time,subprocess,tempfile,hashlib
from pathlib import Path
cfg=json.loads(Path('seed.raw').read_bytes().rstrip(b'\0'))
data=os.urandom(2**20)
check=hashlib.sha256(data*64).digest()
with tempfile.NamedTemporaryFile(mode='w') as creds:
    creds.write("username="+cfg["share"]+"\npassword="+cfg['secret']+"\n")
    creds.flush()
    for label,share in [('negotiated',cfg['share']),('required','sealed'),('direct',None)]:
        path=Path('scratch' if share else 'export')/'destination-probe'
        if share:
            opts=f'credentials={creds.name},vers=3.1.1,nosharesock,uid={os.getuid()},gid={os.getgid()}'
            subprocess.run(['sudo','mount','-t','cifs','//10.231.79.1/'+share,'scratch','-o',opts],check=True)
        try:
            state='local'
            if share:
                result=json.loads(subprocess.check_output(['sudo','smbstatus','-s',str(Path('lab.conf').resolve()),'--json']))
                state=[v.get('encryption',{}).get('cipher','unknown') for v in result['tcons'].values() if v.get('service')==share]
            start=time.monotonic()
            cpu=time.process_time()
            with path.open('xb') as f:
                for _ in range(64):f.write(data)
                f.flush()
                os.fsync(f.fileno())
            with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').digest()==check
            print('Destination verified',label,state,'64 MiB wall %.4fs client CPU %.4fs'%(time.monotonic()-start,time.process_time()-cpu))
            path.unlink()
        finally:
            if share:subprocess.run(['sudo','umount','scratch'],check=True)
PY
