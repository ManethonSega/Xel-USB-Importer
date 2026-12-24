"""Non-root, single-static-device D+ qualification broker (never an HTTP worker).

A reviewed Docker device mapping provides the outer boundary, NOT this module.
A host administrator must independently provide pre-protection; this service
cannot set BLKROSET, change mappings, mount sources, or qualify TrueNAS.
The only runnable example with a block mapping is the disposable CI loop lab.
"""
import os
from pathlib import Path
import re
import select
import signal
import stat
import sys
import threading
import time
import uuid
from dataclasses import dataclass

from .c_authority import Server, Ticket, TOKEN, record_token, trusted_json, probe
from .c_source import GuestPolicy, LinuxInventory, KernelMonitor, LeaseChecks, NODE
from .devices import SourceDenied
from .protected_worker import ProtectedWorker

HELPER_UID = 10002
PEER_UID = 10001
PEER_GID = 10001
POLICY = Path("/etc/xel-dplus/policy.json")
TICKET = Path("/etc/xel-dplus/source-ticket.json")
DESTINATION = Path("/etc/xel-dplus/destination-ticket.json")
CAPTURE_TICKET = Path("/etc/xel-dplus/capture-ticket.json")
SOCKET = Path("/run/xel-dplus/control.sock")
DYNAMIC_SOCKET = Path("/run/xel-dplus/authority/control.sock")
DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class DplusPolicy:
    controller: str
    port: str
    node: str
    dev: tuple[int, int]
    diskseq: int
    observation: str
    destinations: tuple[tuple[str, tuple[int, ...]], ...]
    peer_uid: int = PEER_UID
    purpose: str = "disposable-static-device-qualification"

    @classmethod
    def parse(cls, row):
        if not isinstance(row, dict) or set(row) != {
            "purpose", "controller", "port", "node", "dev", "diskseq", "observation", "destinations"
        } or row["purpose"] not in ("disposable-static-device-qualification", "authorized-docker-hotplug"):
            raise ValueError("Requires an explicit supported D+ policy")
        if not isinstance(row["port"], str):
            raise ValueError("Invalid port")
        GuestPolicy(row["controller"], frozenset({row["port"]}))
        node, dev, seq, token = (row[k] for k in ("node", "dev", "diskseq", "observation"))
        if (not isinstance(node, str) or not NODE.fullmatch(node)
                or not isinstance(dev, list) or len(dev) != 2
                or any(type(n) is not int or not 0 <= n < 2**20 for n in dev)
                or not dev[0] or type(seq) is not int or not 0 < seq < 2**64
                or not isinstance(token, str) or not DIGEST.fullmatch(token)):
            raise ValueError("Invalid exact block generation pin")
        roots = row["destinations"]
        if not isinstance(roots, dict) or not 1 <= len(roots) <= 32:
            raise ValueError("Independent destination scope required")
        for key, users in roots.items():
            if (not isinstance(key, str) or not TOKEN.fullmatch(key) or not isinstance(users, list)
                    or not 1 <= len(users) <= 64
                    or any(type(u) is not int or not 0 < u < 2**31 for u in users)):
                raise ValueError("Invalid destination scope")
        return cls(row["controller"], row["port"], node, tuple(dev), seq, token,
                   tuple(sorted((k, tuple(sorted(set(v)))) for k, v in roots.items())),
                   purpose=row["purpose"])

    @classmethod
    def load(cls):
        return cls.parse(trusted_json(POLICY))

    def matches(self, record):
        return (record.name == self.node and record.dev == self.dev
                and record.diskseq == self.diskseq and record.port == self.port
                and record.eligible is True and record.read_only is True
                and record_token(record) == self.observation)

    def permits(self, claim):
        return claim.operator in dict(self.destinations).get(claim.destination, ())


def runtime_guard(policy):
    """Minimum enforceable local prerequisites, not proof of host permissions."""
    try:
        if os.getuid() != HELPER_UID or os.geteuid() != HELPER_UID or os.getegid() != PEER_GID:
            return False
        fields = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
        if fields["NoNewPrivs"].strip() != "1" or any(
            int(fields[key].strip(), 16) != 0 for key in ("CapEff", "CapPrm", "CapAmb", "CapInh")
        ):
            return False
        # The dynamic child is non-root and has no effective/permitted caps.
        # Its container bounding set may retain only the mapper's MKNOD,
        # SETUID and SETGID capabilities. no-new-privileges prevents the child
        # from gaining those capabilities through exec.
        bounding = int(fields["CapBnd"].strip(), 16)
        mapper_bounds = (1 << 27) | (1 << 7) | (1 << 6)
        if (policy.purpose == "disposable-static-device-qualification" and bounding != 0
                or policy.purpose == "authorized-docker-hotplug" and bounding & ~mapper_bounds):
            return False
        if not all(os.statvfs(path).f_flag & os.ST_RDONLY for path in ("/", "/sys", str(POLICY.parent))):
            return False
        # Reject additional exposed block nodes; never open a device to inventory it.
        count = 0
        found = []
        def walk_error(exc):
            raise exc
        for parent, dirs, names in os.walk("/dev", followlinks=False, onerror=walk_error):
            count += len(dirs) + len(names)
            if count > 4096:
                return False
            for name in names:
                path = Path(parent) / name
                st = path.lstat()
                if stat.S_ISBLK(st.st_mode):
                    found.append((str(path), (os.major(st.st_rdev), os.minor(st.st_rdev))))
        return found == [("/dev/" + policy.node, policy.dev)]
    except (OSError, ValueError, KeyError):
        return False


class DplusAuthority:
    """One exact attachment per helper lifetime. Any lost observation retires it.

    No guest-root assumptions or automatic protection. Tickets and destination
    receipts are separate root-owned files. The receipt is lab-only authorization,
    not proof of actual TrueNAS ACL or destination capacity. Run 14 must additionally
    revalidate the app's own source and destination grants.
    """
    def __init__(self, config, inventory, monitor, *, guard, policy_current, ticket,
                 destination, worker_factory=ProtectedWorker.open, clock=time.time, grant_broker=None):
        self.grant_broker = grant_broker
        self.config = config
        self.inventory = inventory
        self.monitor = monitor
        self.guard = guard
        self.policy_current = policy_current
        self.ticket = ticket
        self.destination = destination
        self.worker_factory = worker_factory
        self.clock = clock
        self.lock = threading.RLock()
        self.cid = uuid.uuid4().hex
        self.record = None
        self.retired = False
        self.leases = {}
        self.consumed = set()

    def refresh(self):
        with self.lock:
            if self.retired:
                return
            try:
                if not self.guard():
                    raise SourceDenied("runtime-guard")
                if not self.policy_current():
                    raise SourceDenied("policy-changed")
                if self.monitor.changed():
                    raise SourceDenied("kernel-epoch")
                observed = self.inventory.scan()
                if len(observed) != 1:
                    raise SourceDenied("generation-unavailable")
                if not self.config.matches(observed[0]):
                    raise SourceDenied("policy-observation-mismatch")
                matches = observed
                if self.monitor.changed():
                    raise SourceDenied("kernel-epoch-after-inventory")
                if self.record is not None and self.record != matches[0]:
                    raise SourceDenied("generation-changed")
                self.record = matches[0]
            except Exception as exc:
                # A subsequent insertion or recovered monitor cannot resurrect an
                # old policy/connection. Administrator must recreate the helper.
                reason = str(exc) if isinstance(exc, SourceDenied) else "inventory-error"
                print("D+ authority retired: " + reason[:80], file=sys.stderr, flush=True)
                self.record = None
                self.retired = True

    def status(self):
        self.refresh()
        with self.lock:
            r = self.record
            return {"state": "blocked" if self.retired else ("docker-hotplug" if self.config.purpose == "authorized-docker-hotplug" else "disposable-qualification"),
                    "protected": int(r is not None), "candidates": int(r is not None),
                    "busy": len(self.leases), "qualified": False,
                    "sources": [] if r is None else [{"connection": self.cid, "port": r.port,
                        "model": r.model, "bytes": r.size, "read_only": True,
                        "reason": "DOCKER_HOTPLUG_AUTHORIZED" if self.config.purpose == "authorized-docker-hotplug" else "STATIC_MAPPING_TARGET_UNQUALIFIED", "observation": record_token(r)}]}

    def _claims(self, claim):
        try:
            if self.grant_broker:
                source,dest=self.grant_broker.checks(claim)
                return source,dest and self.config.permits(claim)
            source = Ticket.parse(self.ticket(), self.clock()) == claim
            dest = self.config.permits(claim) and Ticket.parse(self.destination(), self.clock()) == claim
            source = source and Ticket.parse(self.ticket(), self.clock()) == claim
            dest = dest and Ticket.parse(self.destination(), self.clock()) == claim
            return source, dest
        except Exception:
            return False, False

    def _checks(self, cid, record, claim):
        self.refresh()
        source, dest = self._claims(claim)
        self.refresh()
        with self.lock:
            present = cid == self.cid and not self.retired and self.record == record
        return LeaseChecks(present, self.config.matches(record), source, dest, present)

    def acquire(self, cid, job, operator, destination):
        return self._acquire(cid,job,operator,destination,self.worker_factory)

    def acquire_capture(self,cid,job,operator,destination):
        if self.config.purpose != "authorized-docker-hotplug":
            raise SourceDenied("Native acquisition requires dynamic D+")
        from .dplus_capture import NativeCaptureWorker
        def review():
            row=trusted_json(CAPTURE_TICKET)
            if (not isinstance(row,dict) or set(row)!={"connection","job","operator","destination","review"}
                    or (row["connection"],row["job"],row["operator"],row["destination"])!=(cid,job,operator,destination)):
                raise SourceDenied("Independent native capture review unavailable")
            if self.grant_broker is not None and hasattr(self.grant_broker,"capture_scope"):
                self.grant_broker.capture_scope(job,row["review"])
            return row["review"]
        def factory(record,checks,timeout):
            return NativeCaptureWorker(record,checks,timeout=timeout,capture_review=review)
        return self._acquire(cid,job,operator,destination,factory,capture=True)

    def _acquire(self,cid,job,operator,destination,factory,*,capture=False):
        self.refresh()
        with self.lock:
            r = self.record
            if (cid != self.cid or r is None or self.retired or self.leases
                    or job in self.consumed or len(self.consumed) >= 256):
                raise SourceDenied("Pinned source or grant unavailable; review mapping")
            try:
                claim = (self.grant_broker.issue(cid,job,operator,destination,self.config.peer_uid,capture=capture)
                         if self.grant_broker else Ticket.parse(self.ticket(), self.clock()))
            except Exception as exc:
                raise SourceDenied("Independent D+ source ticket required") from exc
            if (claim.connection, claim.job, claim.operator, claim.destination)!=(cid,job,operator,destination):
                raise SourceDenied("Pinned source or grant unavailable; review mapping")
            self.leases[cid] = None
            self.consumed.add(claim.job)
        worker = None
        opening = False
        try:
            checks = lambda record: self._checks(cid, record, claim)
            if not checks(r).allowed():
                raise SourceDenied("Separate source and destination tickets required")
            # Already non-root and capability-free. No setuid, root launcher or
            # raw source descriptor in the web process.
            opening = True
            worker = factory(r, checks, timeout=10)
            with self.lock:
                self.leases[cid] = worker
            if not checks(r).allowed():
                raise SourceDenied("Source or permission changed during worker start")
            return worker
        except BaseException:
            if worker is not None:
                self.release(cid, worker)
            else:
                with self.lock:
                    if opening:
                        # Factory failure after opening begins cannot prove
                        # that a partially started child no longer holds the FD.
                        self.retired = True
                        self.record = None
                    else:
                        self.leases.pop(cid, None)
            raise

    def release(self, cid, worker):
        worker.close()
        if not worker.released:
            raise SourceDenied("Worker release cannot be confirmed")
        with self.lock:
            if self.leases.get(cid) is worker:
                self.leases.pop(cid)

    def stop(self):
        with self.lock:
            self.retired = True
            self.record = None
        # No successful exit receipt while a lease is starting, held, or
        # release is unconfirmed. Acquisition observes retirement and must
        # unwind; a failed teardown keeps this generation pinned.
        deadline = time.monotonic() + 6
        while True:
            with self.lock:
                workers = list(self.leases.items())
            if not workers:
                return
            for cid, worker in workers:
                if worker is not None:
                    self.release(cid, worker)
            if time.monotonic() >= deadline:
                raise SourceDenied("D+ source release unconfirmed at shutdown")
            time.sleep(.025)


def serve_authority(authority, path=SOCKET, *, stop_fd=None):
    """Serve the shared bounded read protocol, under a separate socket identity."""
    parent = path.parent.lstat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != HELPER_UID
            or parent.st_gid != PEER_GID or parent.st_mode & 0o022):
        raise SourceDenied("Untrusted static helper socket directory")
    os.umask(0o077)
    server = Server(path, authority)
    stop = threading.Event()
    previous = {}
    def shutdown(signum, frame):
        if not stop.is_set():
            stop.set()
            threading.Thread(target=server.shutdown, daemon=True).start()
    try:
        for sig in (signal.SIGTERM, signal.SIGINT):
            previous[sig] = signal.signal(sig, shutdown)
        if stop_fd is not None:
            def cooperative_stop():
                try:
                    while os.read(stop_fd, 1):
                        pass
                except OSError:
                    pass
                finally:
                    # Keep the read end until service exit; EOF is a second
                    # independent revocation signal even when the flag cannot
                    # be persisted or the cooperative shutdown stalls.
                    # The capability-free child may signal itself. This avoids
                    # granting CAP_KILL to the root mapper after its UID drop.
                    os.kill(os.getpid(), signal.SIGTERM)
            threading.Thread(target=cooperative_stop, daemon=True).start()
        os.chmod(path, 0o660)
        def poll():
            while not stop.is_set():
                authority.refresh()
                stop.wait(.25)
        thread = threading.Thread(target=poll, daemon=True)
        thread.start()
        server.serve_forever(.25)
    finally:
        stop.set()
        try:
            authority.stop()
        finally:
            server.server_close()
            path.unlink(missing_ok=True)
            if stop_fd is not None:
                os.close(stop_fd)
            for sig, old in previous.items():
                signal.signal(sig, old)


def dynamic_enabled(stop_fd=None):
    # A failed cooperative stop must not allow further source reads. The
    # authority can read, but cannot modify, the root-owned manager flag.
    from .dplus_hotplug import MANAGER_STATE
    try:
        if stop_fd is not None and select.select([stop_fd], [], [], 0)[0]:
            return False
        return trusted_json(MANAGER_STATE) == {"enabled": True, "version": 1}
    except (OSError, ValueError, TypeError, SourceDenied):
        return False


def serve(stop_fd=None):
    policy = DplusPolicy.load()
    if not runtime_guard(policy):
        raise SourceDenied("Non-root, no-effective-capability, single protected mapping required")
    monitor = KernelMonitor()
    inventory = LinuxInventory(GuestPolicy(policy.controller, frozenset({policy.port})))
    if policy.purpose == "authorized-docker-hotplug":
        from .dplus_hotplug import DynamicInventory
        inventory = DynamicInventory(policy, sysfs=inventory.sysfs)
    broker = None
    if policy.purpose == "authorized-docker-hotplug":
        from .dplus_profile import DeploymentGrantBroker
        broker = DeploymentGrantBroker(POLICY.parent / "review/profile.json", policy,
                                       lambda: trusted_json(TICKET), lambda: trusted_json(DESTINATION))
    try:
        authority = DplusAuthority(policy, inventory,
            monitor, guard=lambda: runtime_guard(policy) and
                (policy.purpose != "authorized-docker-hotplug" or
                 (stop_fd is not None and dynamic_enabled(stop_fd))),
            policy_current=lambda: DplusPolicy.load() == policy,
            ticket=lambda: trusted_json(TICKET), destination=lambda: trusted_json(DESTINATION), grant_broker=broker)
        serve_authority(
            authority,
            DYNAMIC_SOCKET if policy.purpose == "authorized-docker-hotplug" else SOCKET,
            stop_fd=stop_fd,
        )
    finally:
        monitor.close()


def helper_health():
    dynamic = probe(DYNAMIC_SOCKET, expected_uid=HELPER_UID)
    return dynamic if dynamic["state"] != "unavailable" else probe(SOCKET, expected_uid=HELPER_UID)


if __name__ == "__main__":
    try:
        args = sys.argv[1:]
        stop_fd = None
        if len(args) == 3 and args[:2] == ["serve", "--stop-fd"]:
            if not args[2].isascii() or not args[2].isdecimal():
                raise SourceDenied("Invalid cooperative stop descriptor")
            stop_fd = int(args[2])
            if not 3 <= stop_fd <= 1024:
                raise SourceDenied("Invalid cooperative stop descriptor")
            os.fstat(stop_fd)
        elif args != ["serve"]:
            raise SourceDenied("Static qualification helper requires explicit serve command")
        serve(stop_fd)
    except (OSError, ValueError, SourceDenied) as exc:
        # Bounded container-log evidence only. Do not serialize configuration,
        # device content, tickets or other request data here.
        raise SystemExit(
            "D+ authority prerequisites failed: "
            + type(exc).__name__ + ": " + str(exc)[:240]
        )

