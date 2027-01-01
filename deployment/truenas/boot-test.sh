#!/bin/bash
set -euo pipefail
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test -w . || { echo "Guest evidence directory not writable"; exit 1; }
cd out
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=xel-lab -addext "subjectAltName=IP:127.0.0.1,IP:192.168.10.5,DNS:xel-test.local" -keyout test.key -out test.pem 2>/dev/null
python3 - <<'PY'
import json,secrets
from pathlib import Path
cert = Path("test.pem").read_text()
obj={"schema":1,"rotate":"boot-test","host":"192.168.10.5","password":secrets.token_urlsafe(24),"server.pem":cert,"server.key":Path("test.key").read_text(),"ca.pem":cert}
Path("seed.raw").write_bytes(json.dumps(obj).encode().ljust(1048576,b"\0"))
PY
mv portal portal.bin
mkdir portal keys
cp portal.bin portal/portal
chmod 0555 portal/portal
printf 'FROM scratch\nCOPY portal /portal\nUSER 10001:10001\nENTRYPOINT ["/portal"]\n' > portal/Dockerfile
sudo install -m 0600 -o 10001 -g 10001 test.key keys/server.key
sudo install -m 0600 -o 10001 -g 10001 test.pem keys/server.pem
# Only create isolated disposable interfaces on the hosted runner.
test ! -e /etc/truenas
sudo ip link add br238 type bridge
sudo ip addr add 10.231.79.1/30 dev br238
sudo ip link set br238 up
addr=192.168.10.5
# Pin the disposable identity before the first link event and let udev finish.
sudo ip link add xeltest0 address 02:58:45:4c:05:01 type dummy
sudo udevadm settle --timeout=10
test "$(cat /sys/class/net/xeltest0/address)" = 02:58:45:4c:05:01
sudo ip link set xeltest0 up
sudo ip addr add "$addr/24" dev xeltest0
python3 ../deployment/truenas/test_bridge.py
sudo ip tuntap add dev xelguest0 mode tap user "$USER"
sudo ip link set xelguest0 master br238
sudo ip link set xelguest0 up
python3 ../deployment/truenas/test_portal.py compose
docker compose -p xel-ci -f test.json up --build -d
trap 'docker compose -p xel-ci -f test.json logs --tail 8; docker compose -p xel-ci -f test.json down; sudo ip tuntap del dev xelguest0 mode tap; sudo ip link del br238; sudo ip link del xeltest0' EXIT
cp /usr/share/OVMF/OVMF_VARS_4M.fd vars.fd
for d in system state; do qemu-img create -f qcow2 -F raw -b "$PWD/$d.raw" "$d.test"; done
for boot in 1 2 3 4 5; do
  extra=()
  disk=system.test
  state=state.test
  if [[ $boot == 3 ]]; then
    bash ../deployment/truenas/usb-lab.sh
  fi
  if [[ $boot == 4 ]]; then
    # Fresh installation, including an empty factory state disk and new UEFI settings.
    state=factory.test
    qemu-img create -f qcow2 -F raw -b "$PWD/state.raw" "$state"
    cp /usr/share/OVMF/OVMF_VARS_4M.fd vars.fd
  fi
  if [[ $boot == 5 ]]; then
    docker compose -p xel-ci -f test.json down
    sudo ip addr del "$addr/24" dev xeltest0
    state=card.test
    qemu-img create -f qcow2 -F raw -b "$PWD/state.raw" "$state"
    python3 - <<'PYTHON'
import json
from pathlib import Path
p=Path('seed.raw')
cfg=json.loads(p.read_bytes().rstrip(bytes(1)))
p.write_bytes(json.dumps(dict(cfg,reader_only=True)).encode().ljust(1048576,bytes(1)))
PYTHON
  fi
  if [[ $boot -ge 3 ]]; then
    disk=usb-$boot.test
    qemu-img create -f qcow2 -F raw -b "$PWD/lab.raw" "$disk"
    extra=(-device qemu-xhci,id=card,p2=4,p3=4,addr=0xa)
    for letter in a b; do
      extra+=(-drive "if=none,id=drive$letter,format=raw,file=$letter.img" -device "usb-storage,bus=card.0,drive=drive$letter")
    done
  fi
# Hosted runner udev may reset the KVM ACL after the last VM exits.
  args=(-accel tcg -cpu max)
  if test -e /dev/kvm; then sudo setfacl -m "u:$USER:rw" /dev/kvm; fi
  if test -r /dev/kvm && test -w /dev/kvm; then args=(-accel kvm -cpu host); fi
  log=boot-$boot.log
  qemu-system-x86_64 -machine q35 "${args[@]}" -m 4096 -smp 2 -no-reboot -display none -serial file:"$log" -monitor none \
   -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive if=pflash,format=raw,file=vars.fd \
   -drive file="$disk",format=qcow2,if=none,id=systemdisk -device virtio-blk-pci,drive=systemdisk,addr=0x3,bootindex=1 \
   "${extra[@]}" -drive file="$state",format=qcow2,if=none,id=statedisk -device virtio-blk-pci,drive=statedisk,addr=0x4 -drive file=seed.raw,format=raw,if=none,id=seed -device virtio-blk-pci,drive=seed,addr=0x5 -netdev tap,id=isolated,ifname=xelguest0,script=no,downscript=no -device virtio-net-pci,netdev=isolated &
  pid=$!
  for t in {1..100}; do
    kill -0 "$pid" 2>/dev/null || break
    if grep -Eq "XEL_(GUEST|CARD)_READY" "$log" 2>/dev/null; then break; fi
    if (( t > 18 )) && grep -q 'Traceback' "$log" 2>/dev/null; then sleep 5; break; fi
    sleep 3
  done
  if [[ $boot == 5 ]]; then
    grep -q XEL_CARD_READY "$log" || { tail -100 "$log"; kill "$pid" || true; exit 1; }
    (cd .. && sudo env GITHUB_WORKSPACE="$GITHUB_WORKSPACE" PYTHONPATH=. RUNNER_ENVIRONMENT="$RUNNER_ENVIRONMENT" /tmp/walkthrough/bin/python deployment/truenas/dplus_lab.py --combined) || { tail -100 "$log"; kill "$pid"; exit 1; }
    kill "$pid" || true
    wait "$pid" || true
    continue
  fi
  if grep -q 'XEL_GUEST_READY ' "$log"; then
    test "$(cat /sys/class/net/br238/carrier)" = 1
    PYTHONPATH=../deployment/truenas python3 -c 'from pathlib import Path; import manager as m; assert m.healthy(m.read_seed(Path(".")),seconds=12); print("PASS: verified the private guest directly over the live bridge")'
    python3 ../deployment/truenas/test_portal.py login "$addr" || { kill "$pid"; tail -135 "$log"; exit 1; }
    if [[ $boot -ge 3 ]]; then
      python3 ../deployment/truenas/test_portal.py usb "$addr" || { kill "$pid"; tail -135 "$log"; exit 1; }
    fi
    if [[ $boot == 1 ]]; then
      portal_id() {
        docker inspect --format '{{.Id}} {{.State.StartedAt}} {{.RestartCount}}' "$(docker compose -p xel-ci -f test.json ps -q portal)"
      }
      before=$(portal_id)
      sudo ip addr del "$addr/24" dev xeltest0
      addr=192.168.11.9
      sudo ip addr add "$addr/24" dev xeltest0
      python3 ../deployment/truenas/test_portal.py moved "$addr" || { kill "$pid"; tail -135 "$log"; exit 1; }
      test "$(portal_id)" = "$before"
      kill -0 "$pid"
      echo "PASS: changed live server IP with no portal or VM restart"
    fi
  fi
  kill "$pid" || true
  wait "$pid" || true
  tail -135 "$log"
  grep -q 'XEL_GUEST_READY ' "$log"
  echo "PASS: UEFI boot $boot, isolated guest, authenticated TLS response"
done
sha256sum -c source.sha256
