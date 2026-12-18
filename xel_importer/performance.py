"""Conservative resource discovery, explicit requested versus kernel-enforced caps."""
import json
import os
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

def limits(root=Path("/sys/fs/cgroup")):
    # Only the actual cgroup v2 hierarchy, never host-visible RAM as an asserted cap.
    membership = _read(Path("/proc/self/cgroup")) or ""
    rel = next((line[3:].lstrip("/") for line in membership.splitlines() if line.startswith("0::")), "")
    group = root / rel
    if not (group / "cpu.max").exists():
        group = root
    nodes = [group]
    while nodes[-1] != root and root in nodes[-1].parents:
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
    return {"cpu": cpus, "memory_bytes": ram, "memory_used": int(usage) if usage else None,
            "cpu_usage_usec": int(times["usage_usec"]) if "usage_usec" in times else None,
            "affinity": len(os.sched_getaffinity(0)), "cgroup_v2": (group / "cpu.max").exists()}

def settings(db):
    with db.connect() as conn:
        return dict(conn.execute("SELECT profile,cpu,ram_gib,slots,deep_slots,priority,rate_mib FROM performance WHERE id=1").fetchone())

def availability(observed):
    # The unqualified environment has a conservative software budget, not a hard cap.
    max_cpu = min(observed["affinity"], observed["cpu"] if observed["cpu"] is not None else 2)
    max_mem = observed["memory_bytes"]/GIB if observed["memory_bytes"] is not None else 4
    return max_cpu, max_mem

def validate(data, observed):
    profile = data["profile"]
    if profile in PROFILES:
        data = {**data, **dict(zip(("cpu","ram_gib","slots"), PROFILES[profile]))}
    elif profile != "Custom":
        raise ValueError("Unknown resource profile")
    cpu, ram = availability(observed)
    if not (0.25 <= data["cpu"] <= cpu and 0.25 <= data["ram_gib"] <= ram):
        raise ValueError("Profile exceeds the observed installation budget")
    if not (1 <= data["slots"] <= MAX_SLOTS and 1 <= data["deep_slots"] <= 1):
        raise ValueError("Invalid job or deep-scan slot count")
    if data["priority"] not in ("background","normal","high"):
        raise ValueError("Unknown queue priority")
    rate = data["rate_mib"]
    if rate is not None and not 0.25 <= rate <= 10000:
        raise ValueError("Rate must be 0.25 to 10000 MiB/s")
    return data

def describe(db, observed=None):
    observed = limits() if observed is None else observed
    prefs = settings(db)
    max_cpu, max_mem = availability(observed)
    match = (observed["cpu"] == prefs["cpu"] and observed["memory_bytes"] == int(prefs["ram_gib"] * GIB))
    return {"requested": prefs, "kernel": observed,
            "hard_limits_match": match,
            "pending": not match,
            "note": ("Requested CPU and memory match the observed kernel ceilings." if match else
                     "CPU/RAM request is pending administrator configuration of the guest service or container; no hard cap is claimed from app settings."),
            "profiles": {name: {"cpu": c,"ram_gib": m,"slots": j,"available": c<=max_cpu and m<=max_mem}
                         for name,(c,m,j) in PROFILES.items()},
            "maximum": {"cpu":max_cpu,"ram_gib":max_mem,"slots":MAX_SLOTS,"deep_slots":1},
            "effective_slots": prefs["slots"], "effective_deep_slots": prefs["deep_slots"],
            "rate_scope":"Aggregate managed file-copy payload only; image and recovery engines not rate-limited."}

class CopyPacer:
    """Shared payload limiter for all copy workers. Bounded waiting and cancellation."""
    def __init__(self,db):
        self.db=db
        self.lock=threading.Lock()
        self.until=0.0

    def wait(self,n,check):
        rate=settings(self.db)["rate_mib"]
        if rate is None:return
        with self.lock:
            self.until=max(time.monotonic(),self.until)+n/(rate*2**20)
            end=self.until
        while time.monotonic()<end:
            check()
            time.sleep(min(.05,max(0,end-time.monotonic())))
