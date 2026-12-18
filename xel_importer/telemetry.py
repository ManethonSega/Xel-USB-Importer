"""Live native-child counters, distinct from durable job progress.
Linux /proc/PID/io counters describe active child work, not USB throughput.
No process paths, args, device names, or unowned job IDs are returned.
"""
import contextlib
import contextvars
import os
from pathlib import Path
import threading

current_job=contextvars.ContextVar("current_job",default=None)
_lock=threading.Lock()
_children={}

@contextlib.contextmanager
def worker_scope(job):
    token=current_job.set(job)
    try:yield
    finally:current_job.reset(token)

def _start(pid):
    # /proc/PID/stat field 22, after the process name (which can contain spaces).
    return (Path("/proc")/str(pid)/"stat").read_text().rsplit(")",1)[1].split()[19]

def attach(process):
    job=current_job.get()
    if job is None:return
    try:start=_start(process.pid)
    except (OSError,ValueError,IndexError):return
    with _lock:_children.setdefault(job,{})[process.pid]=(process,start)

def detach(process):
    job=current_job.get()
    if job is None:return
    with _lock:
        group=_children.get(job,{})
        group.pop(process.pid,None)
        if not group:_children.pop(job,None)

def snapshot(job):
    with _lock:children=list(_children.get(job,{}).values())
    result={"active_native_processes":0,"sampled_native_processes":0,
            "rchar":None,"wchar":None,"read_bytes":None,"write_bytes":None}
    for process,start in children:
        if process.poll() is not None:continue
        result["active_native_processes"]+=1
        try:
            if _start(process.pid)!=start:continue
            raw=(Path("/proc")/str(process.pid)/"io").read_text()
            values={k:int(v) for k,v in (line.split(":",1) for line in raw.splitlines())}
            if process.poll() is not None or _start(process.pid)!=start:continue
            for key in ("rchar","wchar","read_bytes","write_bytes"):
                if key not in values:raise ValueError("Missing I/O counter")
            for key in ("rchar","wchar","read_bytes","write_bytes"):
                result[key]=(result[key] or 0)+values[key]
            result["sampled_native_processes"]+=1
        except (OSError,ValueError,IndexError):continue
    return result
