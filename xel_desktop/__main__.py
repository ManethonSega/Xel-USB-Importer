"""Native desktop launcher and ordinary-user background process entry."""
import argparse
import json
import multiprocessing
import sys
from pathlib import Path
from xel_desktop.jobs import Workspace
from xel_desktop.runtime import coordinate, default_state, run_job

def main():
    multiprocessing.freeze_support()
    p=argparse.ArgumentParser()
    p.add_argument("--state",type=Path,default=default_state())
    g=p.add_mutually_exclusive_group()
    g.add_argument("--coordinator",action="store_true")
    g.add_argument("--worker")
    g.add_argument("--smoke",action="store_true")
    g.add_argument("--self-test",action="store_true")
    g.add_argument("--backup",type=Path)
    g.add_argument("--restore",type=Path)
    g.add_argument("--stop-coordinator",action="store_true")
    g.add_argument("--list-protected-sources", action="store_true")
    opts=p.parse_args()
    if opts.restore:
        from xel_desktop.maintenance import restore
        restore(opts.restore,opts.state)
        return
    ws=Workspace(opts.state)
    if opts.backup:
        from xel_desktop.maintenance import backup
        backup(ws,opts.backup)
    elif opts.stop_coordinator:
        with (ws.state/"coordinator.stop").open("a"):pass
    elif opts.list_protected_sources:
        from xel_desktop.live import list_sources
        print(json.dumps(list_sources(ws.state)))
    elif opts.coordinator:coordinate(ws,idle_timeout=30 if getattr(sys,"xel_portable",False) else 0)
    elif opts.worker:run_job(ws,opts.worker)
    elif opts.self_test:
        from xel_desktop.selftest import exercise
        exercise(ws)
    else:
        import tkinter as tk
        from xel_desktop.ui import Desktop
        root=tk.Tk();Desktop(root,ws,smoke=opts.smoke)
        if opts.smoke:root.after(400,root.destroy)
        root.mainloop()

if __name__=="__main__":main()

