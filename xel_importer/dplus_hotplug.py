"""Run 22 D+ Docker hotplug workaround.

The web process never receives a block node. A dedicated helper container owns the
broader read-only device cgroup rule and CAP_MKNOD. A root mapper creates exactly
/dev/sdz, then starts the existing authority under the unprivileged helper UID.
The host udev service writes one exact, root-owned attachment request.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time

from .c_authority import TOKEN, record_token, trusted_json
from .c_source import BDF, NODE, PORT, BlockIdentity, Partition
from .devices import SourceDenied

CONTAINER_NODE = "sdz"
REQUEST = Path("/etc/xel-dplus/hotplug.json")
MANAGER_SOCKET = Path("/run/xel-dplus/manager/control.sock")
MANAGER_STATE = Path("/var/lib/xel-dplus/enabled.json")
HELPER_UID = 10002
PEER_UID = 10001
PEER_GID = 10001
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}")
DIGEST = re.compile(r"[0-9a-f]{64}")
BOOT_ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


def current_boot_id():
    value = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    if not BOOT_ID.fullmatch(value):
        raise SourceDenied("Invalid current kernel boot identity")
    return value



@dataclass(frozen=True)
class HostHotplugPolicy:
    container: str
    container_node: str
    controller: str
    allowed_ports: tuple[str, ...]
    allowed_majors: tuple[int, ...]
    destinations: tuple[tuple[str, tuple[int, ...]], ...]

    @classmethod
    def parse(cls, row):
        keys = {"purpose", "container", "container_node", "controller",
                "allowed_ports", "allowed_majors", "destinations"}
        if not isinstance(row, dict) or set(row) != keys or row["purpose"] != "authorized-docker-hotplug":
            raise ValueError("Explicit D+ Docker hotplug policy required")
        container = row["container"]
        node = row["container_node"]
        controller = row["controller"]
        ports = row["allowed_ports"]
        majors = row["allowed_majors"]
        destinations = row["destinations"]
        if not isinstance(container, str) or not NAME.fullmatch(container):
            raise ValueError("Invalid helper container")
        # A fixed high name avoids accidental collision with host/internal disk names.
        if node != CONTAINER_NODE or not NODE.fullmatch(node):
            raise ValueError("Container node must be the fixed D+ node")
        if not isinstance(controller, str) or (controller != "auto" and not BDF.fullmatch(controller)):
            raise ValueError("Invalid USB controller")
        if (not isinstance(ports, list) or not 1 <= len(ports) <= 64
                or len(set(ports)) != len(ports)
                or (ports != ["auto"] and any(not isinstance(p, str) or not PORT.fullmatch(p) for p in ports))
                or ("auto" in ports and ports != ["auto"])):
            raise ValueError("Exact USB ports required")
        if (not isinstance(majors, list) or not 1 <= len(majors) <= 16
                or len(set(majors)) != len(majors)
                or any(type(n) is not int or not 1 <= n < 512 for n in majors)):
            raise ValueError("Explicit block majors required")
        if not isinstance(destinations, dict) or not 1 <= len(destinations) <= 32:
            raise ValueError("Destination authorization required")
        normalized = []
        for key, users in destinations.items():
            if (not isinstance(key, str) or not TOKEN.fullmatch(key)
                    or not isinstance(users, list) or not 1 <= len(users) <= 64
                    or any(type(u) is not int or not 0 < u < 2**31 for u in users)):
                raise ValueError("Invalid destination authorization")
            normalized.append((key, tuple(sorted(set(users)))))
        return cls(container, node, controller, tuple(ports), tuple(majors), tuple(sorted(normalized)))

    def row(self):
        return {
            "purpose": "authorized-docker-hotplug",
            "container": self.container,
            "container_node": self.container_node,
            "controller": self.controller,
            "allowed_ports": list(self.allowed_ports),
            "allowed_majors": list(self.allowed_majors),
            "destinations": {key: list(users) for key, users in self.destinations},
        }


@dataclass(frozen=True)
class DeviceSnapshot:
    host_name: str
    sysfs_path: str
    controller: str
    dev: tuple[int, int]
    diskseq: int
    size: int
    sector: int
    port: str
    model: str
    serial_hint: str | None
    read_only: bool
    removable: bool
    usb_mass_storage: bool
    in_use: bool
    pool_member: bool
    partitions: tuple[Partition, ...] = ()


@dataclass(frozen=True)
class HotplugRequest:
    action: str
    host_name: str
    container_node: str
    sysfs_path: str
    dev: tuple[int, int]
    diskseq: int
    size: int
    sector: int
    port: str
    model: str
    serial_hint: str | None
    partitions: tuple[Partition, ...]
    generation: str
    boot_id: str

    @classmethod
    def parse(cls, row):
        keys = {"version", "action", "host_name", "container_node", "sysfs_path", "dev",
                "diskseq", "size", "sector", "port", "model", "serial_hint",
                "partitions", "generation", "boot_id"}
        if not isinstance(row, dict) or set(row) != keys or row["version"] != 1:
            raise ValueError("Invalid hotplug request")
        action = row["action"]
        host = row["host_name"]
        node = row["container_node"]
        path = row["sysfs_path"]
        dev = row["dev"]
        seq = row["diskseq"]
        size = row["size"]
        sector = row["sector"]
        port = row["port"]
        model = row["model"]
        serial = row["serial_hint"]
        partitions = row["partitions"]
        generation = row["generation"]
        boot_id = row["boot_id"]
        if not isinstance(boot_id, str) or not BOOT_ID.fullmatch(boot_id):
            raise ValueError("Invalid kernel boot identity")
        if action not in ("add", "remove"):
            raise ValueError("Invalid hotplug action")
        if not isinstance(host, str) or not NODE.fullmatch(host) or node != CONTAINER_NODE:
            raise ValueError("Invalid hotplug node")
        if (not isinstance(path, str) or not path.startswith("/sys/devices/") or len(path) > 4096
                or "/../" in path or "\x00" in path):
            raise ValueError("Invalid sysfs identity")
        if (not isinstance(dev, list) or len(dev) != 2
                or any(type(n) is not int or not 0 <= n < 2**20 for n in dev)
                or not dev[0]):
            raise ValueError("Invalid device number")
        if (type(seq) is not int or not 0 < seq < 2**64
                or type(size) is not int or size <= 0
                or sector not in (512, 1024, 2048, 4096) or size % sector):
            raise ValueError("Invalid attachment geometry")
        if not isinstance(port, str) or not PORT.fullmatch(port):
            raise ValueError("Invalid USB port")
        if not isinstance(model, str) or not 1 <= len(model) <= 100:
            raise ValueError("Invalid model")
        if serial is not None and (not isinstance(serial, str) or not 1 <= len(serial) <= 100):
            raise ValueError("Invalid serial hint")
        if not isinstance(partitions, list) or len(partitions) > 256:
            raise ValueError("Invalid partition inventory")
        parsed_parts = []
        for part in partitions:
            if (not isinstance(part, dict) or set(part) != {"number", "dev", "size", "read_only"}
                    or type(part["number"]) is not int or not 0 < part["number"] < 65536
                    or not isinstance(part["dev"], list) or len(part["dev"]) != 2
                    or any(type(n) is not int or not 0 <= n < 2**20 for n in part["dev"])
                    or type(part["size"]) is not int or part["size"] <= 0
                    or part["read_only"] is not True):
                raise ValueError("Invalid partition inventory")
            parsed_parts.append(Partition(part["number"], tuple(part["dev"]), part["size"], True))
        if len({p.number for p in parsed_parts}) != len(parsed_parts):
            raise ValueError("Duplicate partition number")
        if not isinstance(generation, str) or not DIGEST.fullmatch(generation):
            raise ValueError("Invalid generation")
        obj = cls(action, host, node, path, tuple(dev), seq, size, sector,
                  port, model, serial, tuple(parsed_parts), generation, boot_id)
        if obj._generation() != generation:
            raise ValueError("Hotplug request generation mismatch")
        return obj

    def _generation(self):
        row = {
            "host_name": self.host_name,
            "container_node": self.container_node,
            "sysfs_path": self.sysfs_path,
            "dev": list(self.dev),
            "diskseq": self.diskseq,
            "boot_id": self.boot_id,
            "size": self.size,
            "sector": self.sector,
            "port": self.port,
            "model": self.model,
            "serial_hint": self.serial_hint,
            "partitions": [asdict(p) for p in self.partitions],
        }
        return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def row(self):
        return {
            "version": 1,
            "action": self.action,
            "host_name": self.host_name,
            "container_node": self.container_node,
            "sysfs_path": self.sysfs_path,
            "dev": list(self.dev),
            "diskseq": self.diskseq,
            "boot_id": self.boot_id,
            "size": self.size,
            "sector": self.sector,
            "port": self.port,
            "model": self.model,
            "serial_hint": self.serial_hint,
            "partitions": [dict(asdict(p), dev=list(p.dev)) for p in self.partitions],
            "generation": self.generation,
        }

    def record(self):
        return BlockIdentity(
            self.container_node, self.sysfs_path, self.dev, self.diskseq,
            self.size, self.sector, self.port, self.model, "dynamic-host-rule",
            self.partitions, True, True, "DOCKER_HOTPLUG_AUTHORIZED", self.serial_hint,
        )

def admit(config: HostHotplugPolicy, source: DeviceSnapshot):
    if type(config) is not HostHotplugPolicy or type(source) is not DeviceSnapshot:
        raise TypeError("Typed hotplug policy and observation required")
    if (not NODE.fullmatch(source.host_name)
            or not source.sysfs_path.startswith("/sys/devices/")
            or not BDF.fullmatch(source.controller)
            or source.dev[0] not in config.allowed_majors
            or (config.controller != "auto" and source.controller != config.controller)
            or (config.allowed_ports != ("auto",) and source.port not in config.allowed_ports)
            or source.diskseq <= 0 or source.size <= 0
            or source.sector not in (512, 1024, 2048, 4096)
            or source.size % source.sector
            or source.read_only is not True
            or source.removable is not True
            or source.usb_mass_storage is not True
            or source.in_use is not False
            or source.pool_member is not False):
        raise ValueError("Device is outside the authorized D+ hotplug boundary")
    initial = HotplugRequest(
        "add", source.host_name, config.container_node, source.sysfs_path,
        source.dev, source.diskseq, source.size, source.sector, source.port,
        source.model[:100] or "USB storage",
        source.serial_hint[:100] if source.serial_hint else None,
        tuple(source.partitions), "0" * 64, current_boot_id(),
    )
    request = replace(initial, generation=initial._generation())
    record = request.record()
    authority = {
        "purpose": "authorized-docker-hotplug",
        "controller": source.controller if config.controller == "auto" else config.controller,
        "port": request.port,
        "node": request.container_node,
        "dev": list(request.dev),
        "diskseq": request.diskseq,
        "observation": record_token(record),
        "destinations": {key: list(users) for key, users in config.destinations},
    }
    return request, authority


def removal_request(active: HotplugRequest, host_name: str):
    if type(active) is not HotplugRequest or active.action != "add" or host_name != active.host_name:
        raise ValueError("Removal does not match the active generation")
    return replace(active, action="remove")


class DynamicMapper:
    """One generation at a time. Stop authority before removing its block node."""

    def __init__(self, backend):
        self.backend = backend
        self.current: HotplugRequest | None = None
        self.released_generation = None

    def clear(self):
        if self.current is not None:
            current = self.current
            self.backend.stop(current)
            self.backend.remove(current)
            # Do not lose the old mapping on an unconfirmed release or unlink.
            self.current = None
            self.released_generation = current.generation

    def apply(self, request: HotplugRequest):
        if type(request) is not HotplugRequest:
            raise TypeError("Validated hotplug request required")
        if request.action == "remove":
            if self.current is not None and self.current.generation == request.generation:
                self.clear()
            return
        if self.current == request:
            return
        self.clear()
        self.backend.create(request)
        self.current = request
        self.released_generation = None
        try:
            self.backend.start(request)
        except BaseException:
            self.clear()
            raise



class DynamicInventory:
    """Revalidate the root broker's exact generation without opening data.

    USB ancestry, boot/pool exclusion and initial protection belong to the
    root host broker. The capability-free authority independently rechecks the
    immutable block generation, geometry, partitions and current read-only
    state through sysfs before it accepts the broker's attestation.
    """

    def __init__(self, policy, *, request_path=REQUEST, sysfs=Path("/sys")):
        self.policy = policy
        self.request_path = Path(request_path)
        self.sysfs = Path(sysfs)

    @staticmethod
    def _number(path, limit=(1 << 63) - 1):
        raw = Path(path).read_text(encoding="utf-8", errors="strict").strip()
        if not raw.isascii() or not raw.isdecimal() or int(raw) > limit:
            raise ValueError("Invalid sysfs number")
        return int(raw)

    @staticmethod
    def _dev(path):
        raw = Path(path).read_text(encoding="utf-8", errors="strict").strip()
        if not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", raw):
            raise ValueError("Invalid sysfs device number")
        return tuple(map(int, raw.split(":")))

    def _request(self):
        return HotplugRequest.parse(trusted_json(self.request_path))

    def scan(self):
        try:
            request = self._request()
            if request.boot_id != current_boot_id() or request.action != "add":
                print("D+ dynamic inventory mismatch: action", file=sys.stderr, flush=True)
                return []
            logical = Path(request.sysfs_path)
            relative = logical.relative_to("/sys")
            root = (self.sysfs / "devices").resolve(strict=True)
            path = (self.sysfs / relative).resolve(strict=True)
            if not path.is_relative_to(root):
                print("D+ dynamic inventory mismatch: sysfs", file=sys.stderr, flush=True)
                return []
            dev = self._dev(path / "dev")
            seq = self._number(path / "diskseq")
            size = self._number(path / "size", ((1 << 63) - 1) // 512) * 512
            sector = self._number(path / "queue/logical_block_size", 65536)
            read_only = self._number(path / "ro", 1) == 1
            parts = []
            for entry in path.iterdir():
                if not (entry / "partition").exists():
                    continue
                part = Partition(
                    self._number(entry / "partition", 65535),
                    self._dev(entry / "dev"),
                    self._number(entry / "size", size // 512) * 512,
                    self._number(entry / "ro", 1) == 1,
                )
                if not part.number or not part.size:
                    raise ValueError("Invalid partition generation")
                parts.append(part)
            parts = tuple(sorted(parts, key=lambda item: item.number))
            checks = {
                "dev": dev == request.dev,
                "diskseq": seq == request.diskseq,
                "size": size == request.size,
                "sector": sector == request.sector,
                "partitions": parts == request.partitions,
                "read-only": read_only and all(item.read_only for item in parts),
            }
            failed = [key for key, value in checks.items() if not value]
            if failed:
                print("D+ dynamic inventory mismatch: " + ",".join(failed),
                      file=sys.stderr, flush=True)
                return []
            record = request.record()
            if record_token(record) != self.policy.observation:
                print("D+ dynamic inventory mismatch: observation", file=sys.stderr, flush=True)
                return []
            return [record]
        except (OSError, ValueError, TypeError, SourceDenied) as exc:
            print("D+ dynamic inventory error: " + type(exc).__name__,
                  file=sys.stderr, flush=True)
            return []

class ContainerBackend:
    """Privileged mapper boundary inside the dedicated helper container only."""

    def __init__(self, node_root=Path("/dev")):
        self.node_root = Path(node_root)
        self.process = None
        self.stop_writer = None

    def _path(self, request):
        if request.container_node != CONTAINER_NODE:
            raise SourceDenied("Unexpected container node")
        return self.node_root / CONTAINER_NODE

    def validate(self, request):
        # The saved enable preference is not a device identity. Independently
        # recheck the current kernel generation and root-owned policy before
        # creating a device mapping, including on automatic restart.
        from .dplus_authority import DplusPolicy
        policy = DplusPolicy.load()
        if DynamicInventory(policy).scan() != [request.record()]:
            raise SourceDenied("Current D+ generation could not be revalidated")

    def create(self, request):
        path = self._path(request)
        try:
            path.lstat()
        except FileNotFoundError:
            pass
        else:
            raise SourceDenied("D+ device node already exists")
        # The helper is deliberately denied CAP_CHOWN. Create the node while
        # using the authority's group so ownership is correct at birth.
        original_gid = os.getegid()
        if original_gid != 0:
            raise SourceDenied("D+ mapper group identity mismatch")
        os.setegid(PEER_GID)
        try:
            os.mknod(path, stat.S_IFBLK | 0o440, os.makedev(*request.dev))
        finally:
            os.setegid(original_gid)
        st = path.lstat()
        if (not stat.S_ISBLK(st.st_mode)
                or (os.major(st.st_rdev), os.minor(st.st_rdev)) != request.dev
                or st.st_uid != 0 or st.st_gid != PEER_GID
                or stat.S_IMODE(st.st_mode) != 0o440):
            path.unlink(missing_ok=True)
            raise SourceDenied("Created D+ node identity mismatch")

    @staticmethod
    def _drop():
        os.setgroups([])
        os.setgid(PEER_GID)
        os.setuid(HELPER_UID)

    def start(self, request):
        if self.process is not None:
            raise SourceDenied("D+ authority already active")
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC)
        try:
            process = subprocess.Popen(
                [sys.executable, "-m", "xel_importer.dplus_authority", "serve",
                 "--stop-fd", str(read_fd)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                # Container logs are administrator-only diagnostic evidence. The
                # authority emits no source data, policy body or secrets.
                stderr=None,
                close_fds=True,
                pass_fds=(read_fd,),
                preexec_fn=self._drop,
                env={"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C",
                     "PYTHONPATH": "/opt/xel-importer"},
            )
        except BaseException:
            os.close(read_fd)
            os.close(write_fd)
            raise
        os.close(read_fd)
        self.process = process
        self.stop_writer = write_fd

    def revoke(self):
        # Independent live revocation must precede potentially stalled fsync.
        if self.stop_writer is not None:
            os.close(self.stop_writer)
            self.stop_writer = None

    def stop(self, request):
        self.revoke()
        process = self.process
        if process is None:
            return
        try:
            result = process.wait(timeout=12)
        except subprocess.TimeoutExpired:
            # The root mapper intentionally has no CAP_KILL. Keep the process
            # pinned so teardown can be retried, and never remove its node.
            raise SourceDenied("D+ authority did not acknowledge cooperative stop")
        if result != 0:
            raise SourceDenied("D+ authority exited without confirmed worker release")
        self.process = None

    def remove(self, request):
        path = self._path(request)
        try:
            st = path.lstat()
        except FileNotFoundError:
            return
        if (not stat.S_ISBLK(st.st_mode)
                or (os.major(st.st_rdev), os.minor(st.st_rdev)) != request.dev
                or st.st_uid != 0 or st.st_gid != PEER_GID
                or stat.S_IMODE(st.st_mode) != 0o440):
            raise SourceDenied("Refusing to remove an unowned D+ node")
        path.unlink()


class Manager:
    def __init__(self, backend=None, *, request_path=REQUEST, state_path=MANAGER_STATE):
        self.mapper = DynamicMapper(backend or ContainerBackend())
        self.request_path = Path(request_path)
        self.state_path = Path(state_path)
        self.enabled = False
        self.blocked = False
        self.last = None
        self.lock = threading.RLock()
        # Persist only the administrator's enable preference, not a live lease.
        # Every restarted helper has to independently revalidate the request.
        self.release_path = self.state_path.with_name("released.json")
        self.disable_path = self.state_path.with_name("disabled.intent")
        try:
            self.enabled = trusted_json(self.state_path) == {"version": 1, "enabled": True}
        except (OSError, ValueError, TypeError, SourceDenied):
            pass
        if self.disable_path.exists():
            self.enabled=False
        try:
            receipt = trusted_json(self.release_path)
            if (isinstance(receipt, dict) and set(receipt) == {"boot_id", "generation"}
                    and receipt["boot_id"] == current_boot_id()
                    and isinstance(receipt["generation"], str) and DIGEST.fullmatch(receipt["generation"])):
                self.mapper.released_generation = receipt["generation"]
        except (OSError, ValueError, TypeError, SourceDenied):
            pass

    @staticmethod
    def _write_state(path, value):
        parent = path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = parent / (path.name + ".new")
        with tmp.open("w") as out:
            json.dump(value, out, sort_keys=True)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.chmod(tmp, 0o640)
        tmp.replace(path)
        dfd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)

    def _save_state(self):
        self._write_state(self.state_path, {"version": 1, "enabled": self.enabled})

    def _save_release(self, generation):
        self._write_state(self.release_path, {"boot_id": current_boot_id(), "generation": generation})

    def shutdown(self):
        """End live authority without changing the saved user preference."""
        with self.lock:
            self.enabled = False
            self.mapper.backend.revoke()
            self._clear_mapping()
            if self.blocked:
                raise SourceDenied("D+ shutdown release remains unconfirmed")

    def set_enabled(self, value):
        if type(value) is not bool:
            raise ValueError("Boolean enabled state required")
        with self.lock:
            if value and not self.enabled and self.mapper.current is not None:
                # A failed disable keeps the stale node pinned. Require
                # confirmed teardown before allowing another enable.
                self.blocked = True
                return self.status()
            self.enabled = value
            self.blocked = False
            if not value:
                # Deny ongoing reads before a possibly blocked durable write.
                # Deny new host events even if cooperative stop fails.
                self.mapper.backend.revoke()
                try:
                    # An interrupted false-flag replacement must not restore a
                    # stale true preference after restart. Persist intent first.
                    self._write_state(self.disable_path,{"version":1,"disabled":True})
                    self._save_state()
                except OSError:
                    self._clear_mapping()
                    self.blocked = True
                    raise
                else:
                    self._clear_mapping()
            else:
                try:
                    self._save_state()
                    if self.disable_path.exists():
                        self.disable_path.unlink()
                        dfd=os.open(self.state_path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
                        try:os.fsync(dfd)
                        finally:os.close(dfd)
                except OSError:
                    self.enabled=False
                    self.mapper.backend.revoke()
                    self._clear_mapping()
                    self.blocked=True
                    raise
                self.refresh()
            return self.status()

    def _clear_mapping(self):
        try:
            prior = self.mapper.current
            self.mapper.clear()
            if prior is not None:
                self._save_release(self.mapper.released_generation)
        except (OSError, RuntimeError, SourceDenied):
            self.blocked = True
            return
        self.last = None
        self.blocked = False

    def refresh(self):
        with self.lock:
            if not self.enabled:
                return
            try:
                row = trusted_json(self.request_path)
                # The host journal in /run is boot-local. Never reactivate an
                # old persistent request based solely on a reused diskseq.
                if isinstance(row, dict) and row.get("boot_id") != current_boot_id():
                    self._clear_mapping()
                    return
                request = HotplugRequest.parse(row)
                marker = (request.action, request.generation)
                if marker != self.last:
                    prior = self.mapper.current
                    if request.action == "add" and prior != request:
                        # Invalidate any previous receipt durably *before*
                        # a new mapping can establish a live holder.
                        self.mapper.backend.validate(request)
                        self._save_release(None)
                        self.mapper.released_generation = None
                    self.mapper.apply(request)
                    if prior is not None and self.mapper.current is None:
                        self._save_release(self.mapper.released_generation)
                    self.last = marker
                self.blocked = False
            except FileNotFoundError:
                self._clear_mapping()
            except Exception:
                self._clear_mapping()
                self.blocked = True

    def status(self):
        with self.lock:
            state = ("blocked" if self.blocked else "disabled" if not self.enabled
                     else "active" if self.mapper.current is not None else "waiting")
            return {"enabled": self.enabled, "state": state,
                    "active": self.mapper.current is not None}


def _reply(stream, value):
    stream.write(json.dumps(value, separators=(",", ":")).encode() + b"\n")
    stream.flush()


def manager_request(row, path=MANAGER_SOCKET):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(18)
        conn.connect(str(path))
        _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if uid != 0:
            raise SourceDenied("D+ manager identity mismatch")
        with conn.makefile("rwb") as stream:
            _reply(stream, row)
            result = json.loads(stream.readline(65537))
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise SourceDenied("D+ manager request denied")
    return result


def manager_health(path=MANAGER_SOCKET):
    try:
        result = manager_request({"op": "status"}, path)
        status={key: result[key] for key in ("enabled", "state", "active")}
        if result.get("protocol")=="generation-v2":status["protocol"]="generation-v2"
        return status
    except (OSError, ValueError, KeyError, TypeError, SourceDenied):
        return {"enabled": False, "state": "unavailable", "active": False}


def set_manager_enabled(value, path=MANAGER_SOCKET):
    if type(value) is not bool:
        raise ValueError("Boolean enabled state required")
    result = manager_request({"op": "set-enabled", "enabled": value}, path)
    return {key: result[key] for key in ("enabled", "state", "active")}


def serve_manager():
    if os.geteuid() != 0:
        raise SourceDenied("D+ manager requires the dedicated container root")
    parent = MANAGER_SOCKET.parent
    # The standard installer creates separate manager and authority socket
    # directories. The web container sees both only through a read-only bind.
    parent.mkdir(mode=0o2750, parents=True, exist_ok=True)
    pst = parent.lstat()
    if (not stat.S_ISDIR(pst.st_mode) or pst.st_uid != 0 or pst.st_gid != PEER_GID
            or stat.S_IMODE(pst.st_mode) != 0o2750):
        raise SourceDenied("D+ runtime directory ownership mismatch")
    MANAGER_SOCKET.unlink(missing_ok=True)
    manager = Manager()
    # Restore the saved enable preference, not an old source lease.
    # refresh independently validates the exact current attachment.
    stop = threading.Event()

    def shutdown(_sig, _frame):
        stop.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, shutdown)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(str(MANAGER_SOCKET))
        os.chmod(MANAGER_SOCKET, 0o660)
        server.listen(8)
        server.settimeout(.25)
        while not stop.is_set():
            manager.refresh()
            try:
                conn, _ = server.accept()
            except TimeoutError:
                continue
            with conn:
                conn.settimeout(3)
                _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                if uid not in (0, PEER_UID):
                    continue
                with conn.makefile("rwb") as stream:
                    try:
                        row = json.loads(stream.readline(4097))
                        if row == {"op": "status"}:
                            result = manager.status()
                            if uid == 0:
                                result["released_generation"] = (manager.mapper.released_generation
                                    if not result["active"] and result["state"] != "blocked" else None)
                        elif (isinstance(row, dict) and set(row) == {"op", "enabled"}
                              and row["op"] == "set-enabled" and type(row["enabled"]) is bool):
                            result = manager.set_enabled(row["enabled"])
                        else:
                            raise ValueError("Invalid manager request")
                        _reply(stream, {"ok": True, **result})
                    except (OSError, ValueError, TypeError, SourceDenied) as exc:
                        # Administrator-only helper log. Keep the report
                        # bounded and omit request or device data.
                        reason = str(exc).replace("\n", " ")[:120]
                        print(
                            "D+ manager request failed: "
                            + type(exc).__name__
                            + (": " + reason if reason else ""),
                            file=sys.stderr,
                            flush=True,
                        )
                        try:
                            _reply(stream, {"ok": False})
                        except OSError:
                            pass
    finally:
        try:
            manager.shutdown()
        finally:
            server.close()
            MANAGER_SOCKET.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        if sys.argv[1:] != ["serve"]:
            raise SourceDenied("Specify serve")
        serve_manager()
    except (OSError, ValueError, SourceDenied, subprocess.SubprocessError):
        raise SystemExit("D+ hotplug manager prerequisites failed")

