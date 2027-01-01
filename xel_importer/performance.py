"""Conservative resource discovery, explicit requested versus kernel-enforced caps."""
import json
import math
import os
import re
from pathlib import Path
import threading
import time

GIB = 2**30
PROFILES = {"Eco": (1, 2, 1), "Balanced": (2, 4, 2),
            "Performance": (4, 8, 3), "Intensive": (8, 16, 4)}
MAX_SLOTS = 4

def _read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None

def io_limits(nodes):
    """Finite per-device io.max limits visible in the cgroup ancestry.
    A missing non-root controller or invalid read is unknown. A readable
    empty root hierarchy is not proof of unlimited I/O outside the namespace.
    """
    bounds={};seen=False
    for index,node in enumerate(nodes):
        raw=_read(node/"io.max")
        if raw is None:
            if index!=len(nodes)-1:return None
            continue
        seen=True
        for line in raw.splitlines():
            fields=line.split()
            if len(fields)<2 or not re.fullmatch(r"[0-9]+:[0-9]+",fields[0]):return None
            device=fields[0];keys=set()
            for field in fields[1:]:
                key,sep,value=field.partition("=")
                if not sep or key not in ("rbps","wbps","riops","wiops") or key in keys:return None
                keys.add(key)
                if value=="max":continue
                if not re.fullmatch(r"[0-9]+",value) or not 0<int(value)<2**64:return None
                limits=bounds.setdefault(device,{})
                limits[key]=min(limits.get(key,int(value)),int(value))
    return bounds if seen else None

def clean_cache(snapshot,usage):
    """Estimate only clean inactive disk pages, retaining dirty and shared pages."""
    if not snapshot or not usage:return 0
    try:
        stats=dict(line.split() for line in snapshot.splitlines())
        inactive,total,dirty,writing,shared=(int(stats[k]) for k in
            ('inactive_file','file','file_dirty','file_writeback','shmem'))
        if not 0<=inactive<=total<=usage or min(dirty,writing,shared)<0:return 0
        return max(0,inactive-dirty-writing-shared)
    except (ValueError,KeyError):
        return 0


def memory_pressure(kernel):
    cap,used=kernel['memory_bytes'],kernel['memory_used']
    if not cap or used is None:return False
    return used-kernel.get('reclaimable_cache',0)>=.9*cap


def limits(root=Path("/sys/fs/cgroup")):
    # Only the actual cgroup v2 hierarchy, never host-visible RAM as an asserted cap.
    membership = _read(Path("/proc/self/cgroup")) or ""
    rel = next((line[3:].lstrip("/") for line in membership.splitlines() if line.startswith("0::")), "")
    group = root / rel
    # CPU can be disabled while the IO controller is active. Identify the
    # cgroup by its membership interface, never the presence of cpu.max.
    # A namespace-relative root fallback needs corroborating self membership.
    known=(group/"cgroup.procs").exists()
    if not known and str(os.getpid()) in (_read(root/"cgroup.procs") or "").split():
        group=root;known=True
    nodes = [group] if known else []
    while nodes and nodes[-1] != root and root in nodes[-1].parents:
        nodes.append(nodes[-1].parent)
    cpu, mem = [], []
    for node in nodes:
        raw = _read(node / "cpu.max")
        if raw:
            quota, period = raw.split()
            if quota != "max": cpu.append(int(quota) / int(period))
        raw = _read(node / "memory.max")
        if raw and raw != "max": mem.append(int(raw))
    cpus = min(cpu) if cpu else None
    ram = min(mem) if mem else None
    usage = _read(group / "memory.current")
    stat = _read(group / "cpu.stat") or ""
    times = dict(line.split() for line in stat.splitlines() if len(line.split()) == 2)
    io=_read(group/"io.stat")
    io_totals=None
    if io is not None:
        io_totals={"rbytes":0,"wbytes":0}
        for line in io.splitlines():
            for field in line.split()[1:]:
                key,sep,value=field.partition("=")
                if sep and key in io_totals:io_totals[key]+=int(value)
    events=_read(group/"memory.events") or ""
    mem_events={key:int(value) for key,value in (line.split() for line in events.splitlines() if len(line.split())==2)}
    return {"cpu": cpus, "memory_bytes": ram, "memory_used": int(usage) if usage else None,
            "reclaimable_cache":clean_cache(_read(group/"memory.stat"),int(usage) if usage else None),
            "io_bytes":io_totals,"io_limits":io_limits(nodes),"memory_events":mem_events,
            "cpu_usage_usec": int(times["usage_usec"]) if "usage_usec" in times else None,
            "affinity": len(os.sched_getaffinity(0)), "cgroup_v2": known and (root/"cgroup.controllers").exists()}

def settings(db):
    with db.connect() as conn:
        return dict(conn.execute("SELECT profile,cpu,ram_gib,slots,deep_slots,priority,rate_mib FROM performance WHERE id=1").fetchone())

def _admin_ceiling():
    """Only deployment-provisioned env, never a browser parameter."""
    cpu=os.environ.get("XEL_ADMIN_CPU_MAX");ram=os.environ.get("XEL_ADMIN_RAM_MAX_GIB")
    if cpu is None and ram is None:return None
    try:
        c,m=float(cpu),float(ram)
        if not (math.isfinite(c) and math.isfinite(m) and 0.25<=c and 0.25<=m):raise ValueError()
        return c,m
    except (TypeError,ValueError):return None

def availability(observed):
    # A configured ceiling authorizes *requests* above the current cgroup
    # only after the administrator reapplies an independently reviewed limit.
    if os.environ.get('XEL_MANAGED_USB')=='1' and os.environ.get('XEL_HOST_CAPACITY'):
        cpu,ram,_=json.loads(os.environ['XEL_HOST_CAPACITY'])
        if os.getenv('XEL_COMBINED'):
            # VM memory is assigned separately. Virtual CPUs share the host scheduler.
            ram-=json.loads(os.environ['XEL_COMBINED'])[1]
        return cpu,ram
    ceiling=_admin_ceiling()
    if ceiling is not None:return min(observed["affinity"],ceiling[0]),ceiling[1]
    max_cpu = min(observed["affinity"], observed["cpu"] if observed["cpu"] is not None else 2)
    max_mem = observed["memory_bytes"]/GIB if observed["memory_bytes"] is not None else 4
    return max_cpu, max_mem

def resource_envelope(prefs,admin_cpu,admin_ram_gib):
    """JSON Compose override; does not launch containers or change host cgroups.
    Administrator chooses ceilings independently, and observed caps are
    separately read back after a stopped-service restart.
    """
    if not (math.isfinite(admin_cpu) and math.isfinite(admin_ram_gib) and
            .25<=admin_cpu and .25<=admin_ram_gib):
        raise ValueError("Invalid administrator resource ceiling")
    cpu,ram=prefs["cpu"],prefs["ram_gib"]
    if not (.25<=cpu<=admin_cpu and .25<=ram<=admin_ram_gib):
        raise ValueError("Requested budget exceeds administrator ceiling")
    return {"services":{"web":{"cpus":cpu,"mem_limit":int(ram*GIB),
        "environment":{"XEL_ADMIN_CPU_MAX":str(admin_cpu),"XEL_ADMIN_RAM_MAX_GIB":str(admin_ram_gib)}}}}

def profiles(observed):
    if os.environ.get("XEL_MANAGED_USB")!="1":return PROFILES
    cpu,ram=availability(observed)
    return {name:(min(c,cpu),min(m,ram),j) for name,(c,m,j) in PROFILES.items()}


def request_limits(db):
    cpu,ram=availability(limits())
    prefs=settings(db)
    request=[min(prefs['cpu'],cpu),min(prefs['ram_gib'],ram)]
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w',dir=db.state,delete=False) as f:
        json.dump(request,f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,db.state/'resources.json')


def validate(data, observed):
    profile = data["profile"]
    choices=profiles(observed)
    if profile in choices:
        data = {**data, **dict(zip(("cpu","ram_gib","slots"), choices[profile]))}
    elif profile != "Custom":
        raise ValueError("Unknown resource profile")
    cpu, ram = availability(observed)
    managed=os.environ.get("XEL_MANAGED_USB")=="1"
    if not (0<data["cpu"]<=cpu and 0<data["ram_gib"]<=ram and (managed or min(data["cpu"],data["ram_gib"])>=.25)):
        raise ValueError(f"Choose up to {cpu} CPU cores and {ram:.2f} GiB on this server.")
    if not (1 <= data["deep_slots"] <= data["slots"] <= (2**63-1 if managed else MAX_SLOTS)) or (not managed and data["deep_slots"]!=1):
        raise ValueError("Invalid job or deep-scan slot count")
    if data["priority"] not in ("background","normal","high"):
        raise ValueError("Unknown queue priority")
    rate = data["rate_mib"]
    if rate is not None and not (math.isfinite(rate) and rate>0 and (managed or .25<=rate<=10000)):
        raise ValueError("Enter a positive rate, or leave it blank for unlimited speed." if managed else "Rate must be 0.25 to 10000 MiB/s")
    return data

def describe(db, observed=None):
    observed = limits() if observed is None else observed
    prefs = settings(db)
    max_cpu, max_mem = availability(observed)
    match = (observed["cpu"] == prefs["cpu"] and observed["memory_bytes"] == int(prefs["ram_gib"] * GIB) and observed["affinity"]>=prefs["cpu"])
    return {"requested": prefs, "kernel": observed,
            "hard_limits_match": match,
            "pending": not match,
            "note": ("Applying limits. Current usage is shown until verified." if not match and os.environ.get("XEL_MANAGED_USB")=="1" else
                     "Requested CPU and memory match the observed kernel ceilings." if match else
                     "CPU/RAM request is pending a stopped-service administrator resource-envelope apply and kernel read-back; app settings do not change host limits."),
            "profiles": {name: {"cpu": c,"ram_gib": m,"slots": j,"available": c<=max_cpu and m<=max_mem}
                         for name,(c,m,j) in profiles(observed).items()},
            "maximum": {"cpu":max_cpu,"ram_gib":max_mem,"slots":None if os.environ.get("XEL_MANAGED_USB")=="1" else MAX_SLOTS,"deep_slots":prefs["slots"] if os.environ.get("XEL_MANAGED_USB")=="1" else 1},
            "effective_slots": prefs["slots"], "effective_deep_slots": prefs["deep_slots"],
            "rate_scope":"Shared across USB copies, recovery and imaging. Blank means unlimited." if os.getenv('XEL_MANAGED_USB')=='1' else "The application rate applies to aggregate managed file-copy payload. Visible kernel io.max limits apply to named block devices across the cgroup; they do not prove a USB or SMB bandwidth cap. No application-enforced imaging/recovery rate."}

class CopyPacer:
    """Shared payload limiter for all copy workers. Bounded waiting and cancellation."""
    def __init__(self,db):
        self.db=db
        self.lock=threading.Lock()
        self.turn=threading.Condition(self.lock)
        self.queue=[]

    def wait(self,n,check):
        rate=settings(self.db)["rate_mib"]
        if rate is None:return
        # Reserve one live turn, never a future deadline for an entire queue.
        # A cancelled block leaves no debt and an edited rate reaches waiters.
        token=object()
        with self.turn:self.queue.append(token)
        try:
            while True:
                check()
                with self.turn:
                    if self.queue[0] is token:break
                    self.turn.wait(.05)
            rate=settings(self.db)["rate_mib"]
            while rate is not None and n>0:
                start=time.monotonic()
                until=start+min(.2,n/(rate*2**20))
                while time.monotonic()<until:
                    check()
                    time.sleep(min(.05,max(0,until-time.monotonic())))
                n-=(time.monotonic()-start)*rate*2**20
                if n>0:rate=settings(self.db)["rate_mib"]
        finally:
            with self.turn:
                self.queue.remove(token)
                self.turn.notify_all()


def overlap_available(db):
    """Check both app and guest before submitting another independent block."""
    kernel = limits()
    if any(kernel.get(key) is not None and kernel[key] <= 1 for key in ('cpu', 'affinity')):
        return False
    if memory_pressure(kernel):
        return False
    prefs = settings(db)
    if prefs.get('ram_gib') and memory_pressure(dict(kernel, memory_bytes=prefs['ram_gib'] * GIB)):
        return False
    return prefs['cpu'] > 1


class Overlap:
    """Compare local rates without sharing timing history across sources.

    After a material drop try serial execution. Stay serial if it helps,
    periodically sampling overlap again. Resource checks take precedence.
    """

    def __init__(self):
        self.parallel = True
        self.last = None
        self.elapsed = self.size = self.serial_seconds = 0

    def record(self, size, seconds):
        self.elapsed += seconds
        self.size += size
        if self.elapsed < 1:
            return
        rate = self.size / self.elapsed
        if self.parallel:
            if self.last is not None and rate < .8 * self.last:
                self.parallel = False
                self.serial_seconds = 0
        else:
            self.serial_seconds += self.elapsed
            if rate <= self.last or self.serial_seconds >= 5:
                self.parallel = True
        self.last = rate
        self.elapsed = self.size = 0
