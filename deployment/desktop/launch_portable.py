"""Self-contained Windows application. The GUI never requests elevation."""
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import time


def trial():
    """Run only against fresh synthetic data in the packaged process."""
    import tkinter as tk
    from xel_desktop.jobs import Workspace
    from xel_desktop.runtime import start_worker
    from xel_desktop.selftest import exercise
    from xel_desktop.ui import Desktop

    with tempfile.TemporaryDirectory(prefix="Xel portable trial ") as folder:
        base = Path(folder)
        ws = Workspace(base/"state")
        exercise(ws)
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda *exc: errors.append(exc)
        app = Desktop(root, ws, smoke=True)
        root.update()
        app.sample()
        deadline = time.monotonic()+70
        while app.pending and time.monotonic()<deadline:
            root.update()
            time.sleep(.04)
        assert not errors and app.page==2 and app.image and app.rows, (errors,app.status.get())
        target = base/"archive"
        target.mkdir()
        job = ws.submit(app.image,target)
        root.destroy()
        app.pool.shutdown()
        worker = start_worker(ws,"--coordinator")
        try:
            while ws.job(job)["status"] in ("queued","running") and time.monotonic()<deadline:
                time.sleep(.25)
            row = ws.job(job)
            assert row["status"]=="verified", row["message"]
            dest = Path(row["output"])/"files"/"volume-2"/"DOCS"/"HELLO.TXT"
            assert dest.read_bytes()==b"Saved on fixture-a\n"
        finally:
            with (ws.state/"coordinator.stop").open("a"):
                pass
            worker.wait(timeout=45)
        assert worker.returncode==0


if __name__=="__main__":
    multiprocessing.freeze_support()
    sys.xel_portable = True
    if sys.argv[1:]==["--portable-trial"]:
        try:
            trial()
        except BaseException:
            import traceback
            with open("trial-error.txt","x",encoding="utf-8") as log:
                traceback.print_exc(file=log)
            sys.exit(1)
    else:
        from xel_desktop.__main__ import main
        main()

