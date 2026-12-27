#!/usr/bin/env python3
"""Root host bridge for the Xel D+ Docker hotplug workaround.

Installed by install_hotplug.sh and invoked only by the systemd template created
from the USB block-device udev rule. It never mounts a source and never clears
kernel read-only protection.
"""
import array
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import stat
import subprocess
import sys

POLICY = Path("/etc/xel-dplus-host/policy.json")
CONFIG = Path("/var/lib/xel-dplus/config")
ACTIVE = Path("/run/xel-dplus-host/active.json")
ENABLED = Path("/var/lib/xel-dplus/state/enabled.json")
MANAGER_SOCKET = Path("/var/lib/xel-dplus/runtime/manager/control.sock")
BDF = re.compile(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]")
PORT = re.compile(r"usb[1-9][0-9]{0,3}/[1-9][0-9]*(?:\.[1-9][0-9]*)*")
NODE = re.compile(r"sd[a-z]{1,6}")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}")
BOOT_ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
BLKROSET = 0x125D
BLKROGET = 0x125E
BLKGETDISKSEQ = 0x80081280
BLKGETSIZE64 = 0x80081272
BLKSSZGET = 0x1268


def fail(message):
    raise RuntimeError(message)


def text(path, maximum=256):
    value = Path(path).read_text(encoding="utf-8", errors="strict")
    if len(value) > maximum:
        fail("Oversized kernel metadata")
    return value.strip()


def current_boot_id():
    value = text("/proc/sys/kernel/random/boot_id", 64)
    if not BOOT_ID.fullmatch(value):
        fail("Invalid current kernel boot identity")
    return value


def number(path, maximum=(1 << 63) - 1):
    raw = text(path, 32)
    if not raw.isascii() or not raw.isdecimal() or int(raw) > maximum:
        fail("Invalid kernel number")
    return int(raw)


def devnum(path):
    raw = text(path, 48)
    if not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", raw):
        fail("Invalid kernel device number")
    return tuple(map(int, raw.split(":")))


def trusted_json(path):
    path = Path(path)
    for parent in path.parents:
        st = parent.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
            fail("Untrusted configuration parent")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022 or st.st_size > 32768:
            fail("Untrusted configuration file")
        with os.fdopen(fd, "r", encoding="utf-8", closefd=False) as stream:
            value = json.loads(stream.read(32769))
        return value
    finally:
        os.close(fd)


def policy():
    row = trusted_json(POLICY)
    keys = {"purpose", "container", "container_node", "controller",
            "allowed_ports", "allowed_majors", "destinations"}
    if not isinstance(row, dict) or set(row) != keys or row["purpose"] != "authorized-docker-hotplug":
        fail("Invalid host policy")
    if not isinstance(row["container"], str) or not NAME.fullmatch(row["container"]):
        fail("Invalid container")
    if row["container_node"] != "sdz":
        fail("Invalid fixed container node")
    if row["controller"] != "auto" and (not isinstance(row["controller"], str) or not BDF.fullmatch(row["controller"])):
        fail("Invalid controller")
    ports = row["allowed_ports"]
    if ports != ["auto"] and (not isinstance(ports, list) or not ports or len(set(ports)) != len(ports)
            or any(not isinstance(p, str) or not PORT.fullmatch(p) for p in ports)):
        fail("Invalid port policy")
    majors = row["allowed_majors"]
    if (not isinstance(majors, list) or not majors or len(set(majors)) != len(majors)
            or any(type(n) is not int or not 1 <= n < 512 for n in majors)):
        fail("Invalid block-major policy")
    destinations = row["destinations"]
    if not isinstance(destinations, dict) or not destinations:
        fail("Destination policy required")
    for key, users in destinations.items():
        if (not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", key)
                or not isinstance(users, list) or not users
                or any(type(u) is not int or not 0 < u < 2**31 for u in users)):
            fail("Invalid destination policy")
    return row


def manager_status():
    # The durable flag and live root peer must agree. A stale enabled flag
    # after manager loss or an unsuccessful state write cannot authorize
    # a new host protection action.
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(3)
        conn.connect(str(MANAGER_SOCKET))
        _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if uid != 0:
            fail("D+ manager identity mismatch")
        with conn.makefile("rwb") as stream:
            stream.write(b'{"op":"status"}\n')
            stream.flush()
            result = json.loads(stream.readline(4097))
    if (not isinstance(result, dict) or result.get("ok") is not True
            or type(result.get("enabled")) is not bool or type(result.get("active")) is not bool
            or result.get("state") not in ("waiting", "active", "disabled", "blocked")):
        fail("Invalid D+ manager status")
    return result


def host_enabled():
    try:
        if trusted_json(ENABLED) != {"enabled": True, "version": 1}:
            return False
        state = manager_status()
        return state["enabled"] and state["state"] in ("waiting", "active")
    except (OSError, ValueError, TypeError, RuntimeError, json.JSONDecodeError):
        return False


def used_devices():
    used = set()
    for line in Path("/proc/1/mountinfo").read_text().splitlines():
        fields = line.split()
        if len(fields) < 10 or not re.fullmatch(r"\d+:\d+", fields[2]):
            fail("Invalid mount inventory")
        used.add(tuple(map(int, fields[2].split(":"))))
    swaps = Path("/proc/swaps").read_text().splitlines()
    if not swaps or not swaps[0].startswith("Filename"):
        fail("Invalid swap inventory")
    for line in swaps[1:]:
        name = line.split()[0]
        st = os.stat(name)
        if stat.S_ISBLK(st.st_mode):
            used.add((os.major(st.st_rdev), os.minor(st.st_rdev)))
    return used


def zpool_members():
    binary = shutil.which("zpool")
    if binary is None:
        fail("zpool command unavailable; cannot exclude pool members")
    result = subprocess.run([binary, "status", "-P"], capture_output=True, text=True,
                            timeout=10, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})
    # No imported pool is an acceptable empty set; malformed output is not.
    err=getattr(result,'stderr','')
    if len(result.stdout)+len(err)>1024*1024:
        fail("Oversized pool inventory")
    if result.returncode in (0,1) and (result.stdout.strip(),err.strip()) in (
            ('no pools available',''),('','no pools available')):
        return set()
    if result.returncode!=0 or err.strip():
        fail("Cannot inventory ZFS pool members")
    paths = set(re.findall(r"(?:^|\s)(/dev/[A-Za-z0-9._/-]+)(?=\s|$)", result.stdout, re.MULTILINE))
    if not paths:
        fail("Missing ZFS member identities")
    members = set()
    for path in paths:
        st = os.stat(path)
        if not stat.S_ISBLK(st.st_mode):
            fail("ZFS member is not a block device")
        members.add((os.major(st.st_rdev), os.minor(st.st_rdev)))
    return members


class InventoryUnavailable(RuntimeError):
    """Stop the complete admission scan if host exclusion evidence is lost."""


def exclusion_inventory():
    try:
        return used_devices(),zpool_members()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        raise InventoryUnavailable('Host exclusion inventory unavailable') from exc


def controller_and_port(path):
    interface = next((p for p in path.parents if (p / "bInterfaceClass").exists()), None)
    if interface is None or text(interface / "bInterfaceClass").lower() != "08":
        fail("Not USB mass storage")
    controller = next((p for p in interface.parents if BDF.fullmatch(p.name)), None)
    if controller is None or not text(controller / "class").startswith("0x0c03"):
        fail("USB controller ancestry unavailable")
    usb = interface.parent
    hub = next((p for p in usb.parents if re.fullmatch(r"usb[1-9][0-9]{0,3}", p.name)), None)
    if hub is None or hub.parent != controller:
        fail("USB port ancestry unavailable")
    port = hub.name + "/" + text(usb / "devpath")
    if not PORT.fullmatch(port):
        fail("Invalid USB port")
    return controller.name, port, usb


def ioctl_number(fd, request, kind):
    result = array.array(kind, [0])
    fcntl.ioctl(fd, request, result, True)
    return int(result[0])


def set_read_only(node, expected, geometry):
    fd = os.open(node, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if not stat.S_ISBLK(st.st_mode) or (os.major(st.st_rdev), os.minor(st.st_rdev)) != expected:
            fail("Block node changed")
        # Check the opened generation before the state-changing ioctl. A
        # reused major/minor alone is not identity.
        if (ioctl_number(fd, BLKGETDISKSEQ, "Q"),
                ioctl_number(fd, BLKGETSIZE64, "Q"),
                ioctl_number(fd, BLKSSZGET, "i")) != geometry:
            fail("Geometry changed before protection")
        if not host_enabled():
            fail("D+ disabled before protection")
        fcntl.ioctl(fd, BLKROSET, array.array("i", [1]), True)
        if ioctl_number(fd, BLKROGET, "i") != 1:
            fail("Kernel read-only protection failed")
        return (ioctl_number(fd, BLKGETDISKSEQ, "Q"),
                ioctl_number(fd, BLKGETSIZE64, "Q"),
                ioctl_number(fd, BLKSSZGET, "i"))
    finally:
        os.close(fd)


def safe_model(value):
    return "".join(ch for ch in value if ch.isprintable())[:100] or "USB storage"


def observe(node, config, protect=True, expected=None, *, require_protected=False):
    path = Path(node)
    if path.parent != Path("/dev") or not NODE.fullmatch(path.name):
        fail("Only kernel sd disk nodes are accepted")
    st = path.lstat()
    if not stat.S_ISBLK(st.st_mode):
        fail("Not a block device")
    sysfs = (Path("/sys/class/block") / path.name).resolve(strict=True)
    root = Path("/sys/devices").resolve(strict=True)
    if not sysfs.is_relative_to(root) or sysfs.name != path.name:
        fail("Block sysfs identity invalid")
    controller, port, usb = controller_and_port(sysfs)
    if config["controller"] != "auto" and controller != config["controller"]:
        fail("USB controller not approved")
    if config["allowed_ports"] != ["auto"] and port not in config["allowed_ports"]:
        fail("USB port not approved")
    dev = devnum(sysfs / "dev")
    if dev != (os.major(st.st_rdev), os.minor(st.st_rdev)) or dev[0] not in config["allowed_majors"]:
        fail("Device number outside Docker cgroup policy")
    if number(sysfs / "removable", 1) != 1:
        fail("Device is not kernel-removable")
    used,pool = exclusion_inventory()
    in_use = dev in used or any((sysfs / "holders").iterdir())
    partitions = []
    for entry in sysfs.iterdir():
        if not (entry / "partition").exists():
            continue
        pdev = devnum(entry / "dev")
        psize = number(entry / "size") * 512
        pnum = number(entry / "partition", 65535)
        pro = number(entry / "ro", 1) == 1
        in_use = in_use or pdev in used or any((entry / "holders").iterdir())
        partitions.append({"number": pnum, "dev": list(pdev), "size": psize, "read_only": pro})
    if in_use or dev in pool or any(tuple(part["dev"]) in pool for part in partitions):
        fail("Mounted, held, swap or ZFS pool member refused")
    seq = number(sysfs / "diskseq")
    size = number(sysfs / "size") * 512
    sector = number(sysfs / "queue/logical_block_size", 65536)
    if size <= 0 or sector not in (512, 1024, 2048, 4096) or size % sector or seq <= 0:
        fail("Invalid disk geometry")
    if protect:
        if expected is not None and (list(dev), seq, size, sector, str(sysfs), controller, port) != (
                expected["dev"], expected["diskseq"], expected["size"], expected["sector"],
                expected["sysfs_path"], expected["controller"], expected["port"]):
            fail("Disk changed since non-mutating admission")
        observed_seq, observed_size, observed_sector = set_read_only(path, dev, (seq, size, sector))
        if (observed_seq, observed_size, observed_sector) != (seq, size, sector):
            fail("Geometry changed during protection")
    ro = number(sysfs / "ro", 1) == 1
    refreshed = []
    for part in partitions:
        part["read_only"] = number(sysfs / (path.name + str(part["number"])) / "ro", 1) == 1
        refreshed.append(part)
    if (protect or require_protected) and (not ro or any(not p["read_only"] for p in refreshed)):
        fail("Disk and partitions are not read-only")
    try:
        model = safe_model(text(sysfs / "device/model"))
    except OSError:
        model = "USB storage"
    try:
        serial = safe_model(text(usb / "serial")) or None
    except OSError:
        serial = None
    return {
        "host_name": path.name, "sysfs_path": str(sysfs), "dev": list(dev),
        "diskseq": seq, "size": size, "sector": sector, "port": port,
        "controller": controller, "model": model, "serial_hint": serial,
        "partitions": sorted(refreshed, key=lambda p: p["number"]),
    }


def generation(record):
    keys = ("host_name", "container_node", "sysfs_path", "dev", "diskseq", "boot_id",
            "size", "sector", "port", "model", "serial_hint", "partitions")
    return hashlib.sha256(json.dumps({k: record[k] for k in keys},
                                    sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def observation(request):
    record = {
        "name": "sdz", "path": request["sysfs_path"], "dev": request["dev"],
        "diskseq": request["diskseq"], "size": request["size"], "sector": request["sector"],
        "port": request["port"], "model": request["model"], "reader_hint": "dynamic-host-rule",
        "partitions": request["partitions"], "eligible": True, "read_only": True,
        "reason": "DOCKER_HOTPLUG_AUTHORIZED", "serial_hint": request["serial_hint"],
    }
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic_json(path, value, *, mode=0o600, gid=0):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
        fail("Untrusted D+ state directory")
    temp = path.parent / (path.name + ".new")
    temp.unlink(missing_ok=True)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, mode)
    try:
        os.fchown(fd, 0, gid)
        os.fchmod(fd, mode)
        data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode() + b"\n"
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temp, path)
    dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def docker_guard(config, major):
    binary = shutil.which("docker")
    if binary is None:
        fail("Docker unavailable")
    result = subprocess.run([binary, "inspect", config["container"]], capture_output=True,
                            text=True, timeout=10, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})
    if result.returncode or len(result.stdout) > 1024 * 1024:
        fail("D+ helper container unavailable")
    data = json.loads(result.stdout)
    if not isinstance(data, list) or len(data) != 1:
        fail("Unexpected Docker inspection")
    item = data[0]
    host = item["HostConfig"]
    labels = item["Config"].get("Labels") or {}
    rules = set(host.get("DeviceCgroupRules") or [])
    expected_rules = {f"b {item}:* rm" for item in config["allowed_majors"]}
    caps = {str(x).upper().removeprefix("CAP_") for x in host.get("CapAdd") or []}
    drops = {str(x).upper().removeprefix("CAP_") for x in host.get("CapDrop") or []}
    security = set(host.get("SecurityOpt") or [])
    binds = host.get("Binds") or []
    # Inspect effective mounts (including --mount), not just legacy Binds.
    expected_mounts = {
        ("/var/lib/xel-dplus/config", "/etc/xel-dplus", False),
        ("/var/lib/xel-dplus/state", "/var/lib/xel-dplus", True),
        ("/var/lib/xel-dplus/runtime", "/run/xel-dplus", True),
    }
    mounts = item.get("Mounts")
    if not isinstance(mounts, list):
        fail("Missing effective D+ helper mounts")
    effective = []
    for mount in mounts:
        if (mount.get("Type") == "tmpfs" and mount.get("Destination") == "/tmp"):
            continue
        if mount.get("Type") != "bind" or type(mount.get("RW")) is not bool:
            fail("Unexpected D+ helper mount")
        effective.append((mount.get("Source"), mount.get("Destination"), mount["RW"]))
    if len(effective) != len(expected_mounts) or set(effective) != expected_mounts:
        fail("D+ helper effective mount contract mismatch")
    if (not item["State"]["Running"] or host["Privileged"] or not host["ReadonlyRootfs"]
            or host["NetworkMode"] != "none" or labels.get("org.xel.dplus-helper") != "1"
            or caps != {"MKNOD", "SETUID", "SETGID"} or "ALL" not in drops
            or "no-new-privileges:true" not in security or host.get("PidMode")
            or rules != expected_rules or f"b {major}:* rm" not in rules
            or host.get("Devices") or any(b.startswith("/dev:") or ":/dev:" in b for b in binds)):
        fail("D+ helper security contract mismatch")


def supervised_add(manager, node, *, expected_toggle=None):
    """In-process disposable v2 supervisor only. No CLI or installer switch.

    Reuse all host exclusions. This adapter may only observe an already
    protected disk. It cannot change block flags, mint an operator grant,
    publish a legacy ticket or select a service account.
    """
    from xel_importer.c_source import Partition
    from xel_importer.dplus_hotplug import HostHotplugPolicy, DeviceSnapshot
    from xel_importer.generation_controller import GenerationController
    if type(manager) is not GenerationController or not NODE.fullmatch(Path(node).name) or Path(node).parent!=Path('/dev'):
        fail('Expected a supervised USB disk observation')
    def snapshot():
        config=policy()
        approved=HostHotplugPolicy.parse(config)
        from xel_importer.generation_journal import ObservationRefused
        try:
            row=observe(node,config,protect=False,require_protected=True)
            if row['host_name']!=Path(node).name:fail('Changed host observation')
        except InventoryUnavailable:
            raise
        except (FileNotFoundError,RuntimeError,ValueError) as exc:
            if expected_toggle is None:raise
            raise ObservationRefused('Ineligible or departed D+ disk') from exc
        docker_guard(config,row['dev'][0])
        partitions=tuple(Partition(part['number'],tuple(part['dev']),part['size'],part['read_only'])
                         for part in row['partitions'])
        device=DeviceSnapshot(row['host_name'],row['sysfs_path'],row['controller'],tuple(row['dev']),
            row['diskseq'],row['size'],row['sector'],row['port'],row['model'],row['serial_hint'],
            read_only=True,removable=True,usb_mass_storage=True,in_use=False,pool_member=False,partitions=partitions)
        return approved,device
    return manager.attach_host(snapshot,expected_toggle=expected_toggle)


def protected_candidates():
    """Kernel hints only. Never open a disk or change a flag during enumeration."""
    candidates=[]
    for entry in Path('/sys/class/block').iterdir():
        if not NODE.fullmatch(entry.name):
            continue
        try:
            path=entry.resolve(strict=True)
            if (not path.is_relative_to('/sys/devices') or path.name!=entry.name
                    or number(path/'removable',1)!=1 or number(path/'ro',1)!=1):
                continue
            controller_and_port(path)
        except (OSError,ValueError,RuntimeError):
            continue
        candidates.append(entry.name)
    return tuple(sorted(candidates))


def supervised_rediscover(manager):
    """Observe already protected disks on a clean, enabled supervisor restart."""
    from xel_importer.generation_controller import GenerationController
    if type(manager) is not GenerationController or not manager.ownership:
        fail('Live supervisor required for rediscovery')
    with manager.lock:
        manager.ownership.require_open()
        if (not manager.ownership.enabled or not manager.workers.enabled or manager.journal.load().entries
                or manager.status()['blocked'] or manager.status()['active']):
            fail('Clean enabled supervisor required for rediscovery')
        epoch=manager.toggle
    from xel_importer.generation_journal import ObservationRefused
    accepted=[]
    for name in protected_candidates():
        with manager.lock:
            if manager.toggle!=epoch:
                fail('D+ preference changed during rediscovery')
        # Use the same two independent observations, exclusions and Docker
        # checks as a hotplug add. Never consume a saved worker grant here.
        try:
            accepted.append(supervised_add(manager,'/dev/'+name,expected_toggle=epoch))
        except ObservationRefused:
            # Ineligible or departed media cannot authorize another slot.
            # Do not suppress a changed journal or ownership failure.
            manager.ownership.require_open()
            manager.journal.load()
            print('D+ restart observation refused for',name,file=sys.stderr)
    with manager.lock:
        if manager.toggle!=epoch:fail('D+ preference changed during rediscovery')
        manager.ownership.require_open()
    return tuple(accepted)


def supervised_session(journal,backend_factory):
    from xel_importer.generation_controller import supervisor_session
    return supervisor_session(journal,backend_factory,rediscover=supervised_rediscover)


def supervised_remove(manager, node):
    """Withdraw only a departed disk in the disposable v2 supervisor.

    A kernel name is a lookup hint, never a release receipt. A delayed
    event for a reused name must leave a live matching disk untouched.
    Exact teardown and acknowledgment still belong to the supervisor.
    """
    from xel_importer.generation_controller import GenerationController
    path = Path(node)
    if type(manager) is not GenerationController or not NODE.fullmatch(path.name) or path.parent != Path('/dev'):
        fail('Expected a supervised USB disk removal')
    with manager.lock:
        if not manager.ownership:
            fail('Supervised removal requires a live controller')
        try:
            manager.ownership.require_open()
            saved = manager.journal.load()
        except BaseException:
            manager.workers.disable()
            raise
        matches = [b for b in saved.entries if b.request.host_name == path.name]
        if not matches:
            return False
        if len(matches) != 1 or saved.boot_id != current_boot_id():
            fail('Ambiguous or stale host removal')
        binding, = matches
        if binding.request.action == 'remove':
            return False
        try:
            sequence = number(Path('/sys/class/block') / path.name / 'diskseq')
        except FileNotFoundError:
            sequence = None
        if sequence == binding.request.diskseq:
            return False
        manager.withdraw(binding.slot, binding.request.generation)
        return True


def add(node):
    # Installed is not enabled. Until the administrator uses the web button,
    # the udev rule performs no device observation or read-only mutation.
    if not host_enabled():
        return
    config = policy()
    candidate = observe(node, config, protect=False)
    docker_guard(config, candidate["dev"][0])
    if ACTIVE.exists():
        active = trusted_json(ACTIVE)
        if active.get("action") == "remove":
            status = manager_status()
            if (not status["active"] and status["state"] == "waiting"
                    and status.get("released_generation") == active.get("generation")):
                ACTIVE.unlink()
            else:
                fail("Previous D+ generation release is unconfirmed")
        else:
            # Repeated events for the same attachment require no mutation; a
            # different attachment must wait for an acknowledged removal.
            if all(active.get(key) == candidate[key] for key in
                   ("host_name", "sysfs_path", "dev", "diskseq", "size", "sector")):
                return
            fail("Another D+ device generation is still active")
    if not host_enabled():
        return
    status = manager_status()
    if status["state"] != "waiting" or status["active"]:
        fail("D+ manager is not waiting for a new generation")
    record = observe(node, config, protect=True, expected=candidate)
    # Controller belongs to the independent policy, not the strict request.
    request = {"version": 1, "action": "add", "container_node": "sdz", "boot_id": current_boot_id(),
               **{k: v for k, v in record.items() if k != "controller"}}
    request["generation"] = generation(request)
    authority = {
        "purpose": "authorized-docker-hotplug", "controller": record["controller"],
        "port": record["port"], "node": "sdz", "dev": record["dev"],
        "diskseq": record["diskseq"], "observation": observation(request),
        "destinations": config["destinations"],
    }
    if not host_enabled():
        fail("D+ disabled during protection")
    # Reserve durably before publishing an actionable request. A crash here
    # leaves a blocked reservation, never an untracked mapped source.
    atomic_json(ACTIVE, request)
    atomic_json(CONFIG / "policy.json", authority, mode=0o640, gid=10001)
    # The root manager and the capability-free authority both revalidate this
    # exact generation.  Keep it private to the dedicated D+ peer group.
    atomic_json(CONFIG / "hotplug.json", request, mode=0o640, gid=10001)


def remove(node):
    name = Path(node).name
    if not NODE.fullmatch(name) or not ACTIVE.exists():
        return
    active = trusted_json(ACTIVE)
    if active.get("host_name") != name:
        return
    if active.get("action") == "remove":
        return
    # A delayed stop for a reused kernel node name cannot revoke a currently
    # present generation. The exact diskseq must no longer be present.
    present = Path("/sys/class/block") / name
    try:
        if number(present / "diskseq") == active["diskseq"]:
            return
    except FileNotFoundError:
        pass
    request = dict(active)
    request["action"] = "remove"
    atomic_json(CONFIG / "hotplug.json", request, mode=0o640, gid=10001)
    # Keep the host slot until the manager acknowledges this generation's
    # teardown; a stop timeout must never admit a different source.
    atomic_json(ACTIVE, request)


def still_protected(binding,pinned):
    # This is the slower host check. Reuse the complete swap, partition,
    # system and pool exclusions, independently of the live helper's sysfs view.
    if policy()!=pinned:return False
    r=binding.request
    row=observe('/dev/'+r.host_name,pinned,protect=False,require_protected=True)
    return (row['host_name']==r.host_name and row['sysfs_path']==r.sysfs_path
            and tuple(row['dev'])==r.dev and row['diskseq']==r.diskseq
            and row['size']==r.size and row['sector']==r.sector and row['port']==r.port)


def check_active_slots(active,pinned):
    for binding,worker in active:
        try:
            if not still_protected(binding,pinned):worker.revoke()
        except InventoryUnavailable:
            # Missing global swap or pool evidence affects every disk.
            for _,peer in active:peer.revoke()
            return
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
            worker.revoke()


def mounted_target():
    from xel_importer.c_authority import Destination
    row=trusted_json('/etc/xel-dplus-host/mounted.json')
    if set(row)!={'purpose','target'} or row['purpose']!='disposable-dplus-imports':
        fail('Disposable mounted profile required')
    return Destination.parse(row['target'])


def mounted_service(store, target, private, stopping):
    # Explicit disposable host only. The existing Docker guard, protected
    # candidates and exclusions are still required for every fresh cohort.
    import tempfile
    from xel_importer.dplus_authority import DplusPolicy
    from xel_importer.dplus_slot import SlotInventory
    from xel_importer.dplus_service import MountedService
    if len(target.operators)!=1:fail('One local operator required')
    pending=[]
    pinned=policy()
    def discover(manager):
        if policy()!=pinned or mounted_target()!=target:fail('Mounted policy changed')
        pending.extend(supervised_rediscover(manager))
    def observed(binding):
        if policy()!=pinned or mounted_target()!=target:return False
        inventory=SlotInventory(DplusPolicy.parse(service.policies[binding]),binding)
        return inventory.scan()==[binding.request.record()]
    def additional(manager,active):
        from xel_importer.generation_journal import ObservationRefused
        if policy()!=pinned or mounted_target()!=target:fail('Mounted policy changed')
        busy={b.request.host_name for b in active}
        epoch=manager.toggle
        for name in protected_candidates():
            if name in busy:continue
            try:
                yield supervised_add(manager,'/dev/'+name,expected_toggle=epoch)
            except ObservationRefused:
                manager.ownership.require_open()
                manager.journal.load()
    service=MountedService(store,10001,10001,observed)
    with service.open(discover) as manager:
        while not stopping.is_set():
            status=manager.status()
            if status['blocked']:fail('Outstanding D+ worker release')
            if not status['enabled']:
                stopping.wait(.5)
                continue
            if not pending:discover(manager)
            if not pending:
                stopping.wait(2)
                continue
            service.admit(pending,target,target.operators[0])
            pending.clear()
            service.start()
            with tempfile.TemporaryDirectory(dir=private) as area:
                service.serve_live(Path('/var/lib/xel-importer'),area,stopping,additional,
                                   lambda active:check_active_slots(active,pinned))
                service.retire()


def run_mounted(*,initialize=False):
    import signal
    import threading
    from xel_importer.generation_journal import JournalStore
    target=mounted_target()
    root=Path('/var/lib/xel-dplus-mounted')
    private=Path('/run/xel-dplus-mounted')
    for folder in (root,private):
        st=folder.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o077:
            fail('Private service directory required')
    journal=JournalStore(root/'journal')
    if initialize:
        journal.root.mkdir(mode=0o700)
        journal.initialize()
        return
    # supervisor_session requires an existing locked journal. Never replace
    # vanished evidence with a fresh empty supervisor on service restart.
    os.environ['XEL_REQUIRE_TOOL_MANIFEST']='1'
    stopping=threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:stopping.set())
    mounted_service(journal,target,private,stopping)


def main(argv):
    if os.geteuid()==0 and argv[1:]==['initialize-mounted-disposable']:
        return run_mounted(initialize=True)
    if os.geteuid()==0 and argv[1:]==['mounted-disposable']:
        return run_mounted()
    if os.geteuid() != 0 or len(argv) != 3 or argv[1] not in ("add", "remove"):
        fail("Usage: xel-dplus-hotplug add|remove /dev/sdX (root only)")
    # udev service instances can overlap. Serialize admission/removal so both
    # cannot decide that the one active slot is free before protection.
    parent = ACTIVE.parent
    st = parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
        fail("Untrusted D+ event lock directory")
    fd = os.open(parent / "event.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o077:
            fail("Untrusted D+ event lock")
        fcntl.flock(fd, fcntl.LOCK_EX)
        if argv[1] == "add":
            add(argv[2])
        else:
            remove(argv[2])
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError,
            subprocess.SubprocessError, json.JSONDecodeError):
        raise SystemExit("Xel D+ host hotplug action denied")

