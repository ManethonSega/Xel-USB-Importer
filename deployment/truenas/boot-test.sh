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
obj={"schema":1,"host":"192.168.10.5","password":secrets.token_urlsafe(24),"server.pem":cert,"server.key":Path("test.key").read_text(),"ca.pem":cert}
Path("seed.raw").write_bytes(json.dumps(obj).encode().ljust(1048576,b"\0"))
PY
mv portal portal.bin
mkdir portal keys
cp portal.bin portal/portal
chmod 0555 portal/portal
printf 'FROM scratch\nCOPY portal /portal\nUSER 10001:10001\nENTRYPOINT ["/portal"]\n' > portal/Dockerfile
sudo install -m 0600 -o 10001 -g 10001 test.key keys/server.key
sudo install -m 0600 -o 10001 -g 10001 test.pem keys/server.pem
docker network create --subnet=10.231.79.0/28 --gateway=10.231.79.2 xel-ci
# The virtual guest and host must have distinct source addresses. QEMU
# otherwise receives its own .2 address as the client of the local forward.
sudo ip addr add 10.231.79.1/32 dev lo
sudo ip route replace local 10.231.79.2/32 dev lo src 10.231.79.1 table local
ip route get 10.231.79.2
addr=192.168.10.5
sudo ip link add xeltest0 type dummy
sudo ip link set xeltest0 up
sudo ip addr add "$addr/24" dev xeltest0
python3 ../deployment/truenas/test_portal.py compose
docker compose -p xel-ci -f test.json up --build -d
trap 'docker compose -p xel-ci -f test.json logs --tail 8; docker compose -p xel-ci -f test.json down; docker network rm xel-ci; sudo ip link del xeltest0; sudo ip addr del 10.231.79.1/32 dev lo' EXIT
cp /usr/share/OVMF/OVMF_VARS_4M.fd vars.fd
for d in system state; do qemu-img create -f qcow2 -F raw -b "$PWD/$d.raw" "$d.test"; done
for boot in 1 2; do
# Hosted runner udev may reset the KVM ACL after the last VM exits.
  args=(-accel tcg -cpu max)
  if test -e /dev/kvm; then sudo setfacl -m "u:$USER:rw" /dev/kvm; fi
  if test -r /dev/kvm && test -w /dev/kvm; then args=(-accel kvm -cpu host); fi
  log=boot-$boot.log
  qemu-system-x86_64 -machine q35 "${args[@]}" -m 4096 -smp 2 -no-reboot -display none -serial file:"$log" -monitor none \
   -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd -drive if=pflash,format=raw,file=vars.fd \
   -drive file=system.test,format=qcow2,if=virtio -drive file=state.test,format=qcow2,if=virtio \
   -drive file=seed.raw,format=raw,if=virtio -netdev user,id=isolated,restrict=on,net=10.231.79.0/24,host=10.231.79.1,dns=10.231.79.3,dhcpstart=10.231.79.16,hostfwd=tcp:10.231.79.2:8765-10.231.79.2:8765 -device virtio-net-pci,netdev=isolated &
  pid=$!
  for t in {1..100}; do
    kill -0 "$pid" 2>/dev/null || break
    if grep -q XEL_GUEST_READY "$log" 2>/dev/null; then break; fi
    if grep -q 'Traceback' "$log" 2>/dev/null; then sleep 5; break; fi
    sleep 3
  done
  if grep -q 'XEL_GUEST_READY setup' "$log"; then
    python3 ../deployment/truenas/test_portal.py login "$addr" || { kill "$pid"; exit 1; }
    if [[ $boot == 1 ]]; then
      portal_id() {
        docker inspect --format '{{.Id}} {{.State.StartedAt}} {{.RestartCount}}' "$(docker compose -p xel-ci -f test.json ps -q portal)"
      }
      before=$(portal_id)
      sudo ip addr del "$addr/24" dev xeltest0
      addr=192.168.11.9
      sudo ip addr add "$addr/24" dev xeltest0
      python3 ../deployment/truenas/test_portal.py moved "$addr" || { kill "$pid"; exit 1; }
      test "$(portal_id)" = "$before"
      kill -0 "$pid"
      echo "PASS: changed live server IP with no portal or VM restart"
    fi
  fi
  kill "$pid" || true
  wait "$pid" || true
  tail -45 "$log"
  grep -q 'XEL_GUEST_READY setup' "$log"
  echo "PASS: UEFI boot $boot, isolated guest, no destination pool, authenticated TLS response"
done
