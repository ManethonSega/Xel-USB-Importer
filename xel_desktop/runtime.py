"""Cross-platform coordinator and durable per-job mutual exclusion."""
import contextlib
import os
from pathlib import Path
import subprocess
import sys
import time

from .jobs import Workspace
from .paths import Denied

@contextlib.contextmanager
def lock(path):
    with open(path,"a+b") as f:
        if os.name=="nt":
            import msvcrt
            if not f.tell():f.write(b"\0");f.flush()
            f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:
                yield False
                return
            try:yield True
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try:fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            try:yield True
            finally:fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def command(*args):
    if getattr(sys,"frozen",False):return [sys.executable,*args]
    return [sys.executable,"-m","xel_desktop",*args]

def start_worker(workspace,kind,*args):
    # No shell, elevation, inherited terminal, or runtime download.
    options={"stdin":subprocess.DEVNULL,"stdout":subprocess.DEVNULL,
             "stderr":subprocess.DEVNULL,"close_fds":True}
    if os.name=="nt":options["creationflags"]=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP
    else:options["start_new_session"]=True
    if getattr(sys,"xel_portable",False):
        # The child can outlive the one-file GUI and needs its own extraction.
        options["env"] = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    return subprocess.Popen(command("--state",str(workspace.state),kind,*args),**options)

def run_job(workspace,key):
    workspace.job(key)
    with lock(workspace.state/(key+".lock")) as acquired:
        if acquired:workspace.run(key)

def coordinate(workspace,*,idle_timeout=0):
    """Continue queued jobs without an open window. Fixed two-worker envelope."""
    with lock(workspace.state/"coordinator.lock") as acquired:
        if not acquired:return
        stop=workspace.state/"coordinator.stop"
        if stop.exists():stop.unlink()
        children={}
        last_work=time.monotonic()
        while True:
            # Remove completed children only after reap. A running job whose
            # process vanished may continue from the durable publication intent.
            children={k:p for k,p in children.items() if p.poll() is None}
            with workspace.connect() as c:
                candidates=list(c.execute("SELECT id,status,due,image FROM jobs WHERE status IN ('queued','running','waiting-source') ORDER BY due,id"))
            # A disconnected source waits without spawning a worker repeatedly.
            # Reopen still checks the exact baseline before any retained output.
            waiting=[r for r in candidates if r["status"]=="waiting-source" and r["due"]<=time.time()]
            if waiting:
                try:
                    from .live import list_sources
                    available={r["key"] for r in list_sources(workspace.state)}
                except (OSError,ValueError,RuntimeError,EOFError):available=set()
                with workspace.connect() as c:
                    for row in waiting:
                        source=workspace.live_source(row["image"])
                        if source and source["source_key"] in available:
                            c.execute("UPDATE jobs SET status='queued',due=? WHERE id=? AND status='waiting-source'",(time.time(),row["id"]))
                        else:c.execute("UPDATE jobs SET due=? WHERE id=? AND status='waiting-source'",(time.time()+5,row["id"]))
            active=set(children)
            stopping=stop.exists()
            for row in candidates:
                key=row["id"]
                if key in active:continue
                with lock(workspace.state/(key+".lock")) as free:
                    if not free:
                        active.add(key)
                        continue
                    if row["status"]=="running":
                        with workspace.connect() as c:
                            c.execute("UPDATE jobs SET status='queued',message='Resuming after worker exit' WHERE id=? AND status='running'",(key,))
            if stopping and not active:
                stop.unlink()
                return
            for row in candidates:
                key=row["id"]
                if stopping or len(active)>=2:break
                if key in active or row["due"]>time.time():continue
                if workspace.job(key)["status"]=="queued":
                    children[key]=start_worker(workspace,"--worker",key);active.add(key)
            if candidates or active:last_work=time.monotonic()
            elif idle_timeout and time.monotonic()-last_work>=idle_timeout:return
            time.sleep(.5)

def default_state():
    if getattr(sys,"xel_portable",False):
        return Path(os.environ["LOCALAPPDATA"])/"XelDesktop"/"portable-state"
    if os.name=="nt":
        return Path(os.environ["LOCALAPPDATA"])/"XelDesktop"/"state"
    return Path(os.environ.get("XDG_STATE_HOME",Path.home()/".local/state"))/"xel-desktop"

