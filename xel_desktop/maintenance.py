"""Portable stopped desktop metadata backup and restore, without archive writes."""
from contextlib import ExitStack, closing
from pathlib import Path
import hashlib
import json
import os
import sqlite3

from . import paths
from .jobs import Workspace
from .runtime import lock

def checksum(path):
    with paths.read_file(path) as f:return paths.hash_handle(f)

def backup(ws,target):
    target=Path(target).absolute()
    if ws.state==target or ws.state in target.parents:
        raise paths.Denied("Choose a backup directory outside application state")
    with ExitStack() as stack:
        # The coordinator lock excludes scheduling. Known worker and index locks
        # exclude jobs and inventories in progress. Backup via SQLite's consistent
        # snapshot API even if a separate window is reading the catalogue.
        if not stack.enter_context(lock(ws.state/"coordinator.lock")):
            raise paths.Denied("Stop the job coordinator before backup")
        with ws.connect() as c:
            keys=[r[0] for r in c.execute("SELECT id FROM jobs")]
            images=[r[0] for r in c.execute("SELECT id FROM images")]
        for name in [*(k+".lock" for k in keys),*(i+".index.lock" for i in images),
                     *(i+".scan.lock" for i in images)]:
            if not stack.enter_context(lock(ws.state/name)):
                raise paths.Denied("A desktop task is still active")
        paths.mkdir_new(target)
        db=target/"desktop.sqlite3"
        with ws.connect() as c:
            with closing(sqlite3.connect(db)) as copy:
                c.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                    raise paths.Denied("Backup database did not pass integrity check")
        with (target/"receipt.json").open("x",encoding="utf-8") as file:
            json.dump({"format":"xel-desktop-1","sha256":checksum(db)},file)
        return target

def restore(source,target):
    source=paths.directory(Path(source).absolute())
    target=Path(target).absolute()
    with paths.read_file(source/"receipt.json") as f:receipt=json.load(f)
    if receipt.get("format")!="xel-desktop-1":
        raise paths.Denied("Unknown backup format")
    db=source/"desktop.sqlite3"
    paths.mkdir_new(target)
    out=target/"desktop.sqlite3"
    with paths.read_file(db) as f:
        if paths.hash_handle(f)!=receipt["sha256"]:
            raise paths.Denied("Backup checksum mismatch")
        f.seek(0)
        with out.open("xb") as result:
            for buf in iter(lambda:f.read(paths.CHUNK),b""):result.write(buf)
            result.flush();os.fsync(result.fileno())
    if checksum(out)!=receipt["sha256"]:
        raise paths.Denied("Restored database checksum mismatch")
    with closing(sqlite3.connect(out)) as c, c:
        if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise paths.Denied("Backup database invalid")
        # Never resume restored work before the operator's fresh review.
        c.execute("UPDATE jobs SET status='paused',message='Restored backup. Review source and destination before resuming.' WHERE status IN ('queued','running','interrupted','waiting-source')")
        c.execute("UPDATE images SET status='incomplete' WHERE status='indexing'")
    return Workspace(target)
