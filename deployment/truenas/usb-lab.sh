#!/bin/bash
# Called only from the disposable hosted VM lab, after two unmodified boots.
set -euo pipefail
test "${RUNNER_ENVIRONMENT:-}" = github-hosted && test ! -e /etc/truenas || exit 1
test -e boot-2.log
# Prevent package post-install scripts from starting default file sharing on the runner.
export DEBIAN_FRONTEND=noninteractive
sudo systemctl mask smbd.service nmbd.service samba-ad-dc.service
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends samba
sudo install -d -m 0755 /run/samba
# Bind only the private guest bridge. Map the random share login to the test
# runner inside this private Samba database. No TrueNAS users or settings.
mkdir -m 700 export private cache locks run state scratch
PYTHONPATH=.. python3 - <<'PY'
from pathlib import Path
import json,secrets,getpass,subprocess
from xel_importer.raw_fixture import whole_disk
root=Path.cwd()
user=getpass.getuser()
seed=root/'seed.raw'
cfg=json.loads(seed.read_bytes().rstrip(b'\0'))
name='xel_'+secrets.token_hex(6)
secret=secrets.token_urlsafe(36)
cfg.update(card='emulated',share=name,secret=secret)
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
""")
subprocess.run(['sudo','smbpasswd','-c',str(root/'lab.conf'),'-s','-a',user],input=(secret+'\n')*2,text=True,check=True)
for letter in 'ab':
    Path(letter+'.img').write_bytes(whole_disk('fixture-'+letter))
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
# Recheck guest unit changes against an earlier packaged runtime.
sudo cp ../deployment/truenas/managed.conf scratch/etc/systemd/system/xel-c-authority.service.d/managed.conf
# Keep guest diagnostics inside the isolated simulation with synthetic devices.
sudo sed -i '/^        except (OSError,ValueError,SourceDenied,TypeError,AttributeError):$/a\            import traceback; traceback.print_exc()' scratch/opt/xel-importer/xel_importer/c_authority.py
sudo sed -i 's/stderr=None if lab_stderr else subprocess.DEVNULL/stderr=None/' scratch/opt/xel-importer/xel_importer/protected_worker.py
sudo tee scratch/opt/xel-importer/guest-probe.py >/dev/null <<'PROBE'
import os,subprocess
print('GUEST FLAGS',[line.strip() for line in open('/proc/self/status') if line.startswith(('Cap','NoNew','Seccomp'))],flush=True)
for kwargs in [dict(start_new_session=True),dict(extra_groups=[]),dict(group=10002),dict(user=10002),dict(start_new_session=True,user=10002,group=10002,extra_groups=[])]:
    try: print('GUEST PROBE',kwargs,subprocess.check_output(['/usr/bin/id'],**kwargs),flush=True)
    except Exception as e: print('GUEST PROBE',kwargs,e,flush=True)
PROBE
printf '%s\n' 'ExecStartPre=/usr/bin/python3 /opt/xel-importer/guest-probe.py' 'StandardOutput=journal+console' 'StandardError=journal+console' | sudo tee -a scratch/etc/systemd/system/xel-c-authority.service.d/managed.conf
sudo umount scratch
trap - EXIT
