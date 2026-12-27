"""Stopped-service control-plane backup, restore and local deployment switching.

Archives/maps stay on their original storage; no file is re-bound by name.
Backup contains sensitive metadata/password hashes, not the archived media.
Only an administrator running the local CLI may use these functions.
"""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import time
from urllib.parse import quote

from .db import Database, MIGRATIONS, prepare_state, state_lock
from . import storage

DB_NAME="state.sqlite"
MANIFEST="backup.json"
MODES=("demo","C","D+")

def _sync_dir(path):
    fd=storage.absolute_directory(path)
    try:os.fsync(fd)
    finally:os.close(fd)

def _private_file(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
            raise RuntimeError("Backup file must be private, owned and regular")
        return fd
    except BaseException:os.close(fd);raise

def _read_db(path):
    return sqlite3.connect("file:"+quote(str(path),safe="/")+"?mode=ro",uri=True,timeout=5)

def _validate(conn):
    if conn.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:raise RuntimeError("Database integrity check failed")
    if conn.execute("PRAGMA foreign_key_check").fetchone():raise RuntimeError("Database references are inconsistent")
    version=conn.execute("PRAGMA user_version").fetchone()[0]
    if not 1<=version<=len(MIGRATIONS):raise RuntimeError("Unsupported backup database schema")
    return version

def _write_manifest(folder,data):
    with (folder/MANIFEST).open("x",encoding="utf-8") as out:
        os.chmod(folder/MANIFEST,0o600);json.dump(data,out,indent=2);out.write("\n");out.flush();os.fsync(out.fileno())
    _sync_dir(folder)

def _backup_locked(state,destination):
    # Reject backup paths within live state so no state or archived data is overwritten.
    state=Path(state).absolute();destination=Path(destination).absolute()
    if destination==state or state in destination.parents:
        raise RuntimeError("Choose a separate backup location, outside application state")
    parent=storage.absolute_directory(destination.parent)
    try:os.mkdir(destination.name,0o700,dir_fd=parent)
    finally:os.close(parent)
    raw=_private_file(state/DB_NAME);os.close(raw)
    target=destination/DB_NAME
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW,0o600);os.close(fd)
    src=_read_db(state/DB_NAME);dst=sqlite3.connect(target)
    try:
        version=_validate(src)
        src.backup(dst);dst.execute("PRAGMA journal_mode=DELETE")
        # A restore never inherits an authenticated browser or once-only source lease.
        dst.execute("DELETE FROM sessions");dst.execute("DELETE FROM source_grants")
        dst.commit();_validate(dst)
    finally:dst.close();src.close()
    with target.open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest();os.fsync(f.fileno())
    _write_manifest(destination,{"format":1,"schema":version,"database":DB_NAME,"sha256":digest,"bytes":target.stat().st_size,
                                 "created":time.time(),"scope":"control-plane-only"})
    _sync_dir(destination.parent)
    return destination

def backup(state,destination):
    state=Path(state).absolute()
    # Do NOT initialize/migrate the source before taking a pre-upgrade backup.
    if not (state/DB_NAME).is_file():raise RuntimeError("Existing application state is required")
    with state_lock(state):return _backup_locked(state,destination)

def _invalidate(conn,reason):
    conn.execute("""INSERT INTO events(job_id,kind,detail,created)
                    SELECT job_id,'resume-disabled','Restored or changed deployment',?
                    FROM events WHERE kind='resume-scope'""",(time.time(),))
    conn.execute("DELETE FROM sessions")
    conn.execute("DELETE FROM source_grants")
    conn.execute("UPDATE connections SET attached=0")
    conn.execute("""INSERT OR REPLACE INTO review_approvals(user_id,medium_id,fingerprint)
                    SELECT user_id,medium_id,fingerprint FROM medium_rules WHERE decision='allow'""")
    conn.execute("DELETE FROM medium_rules WHERE decision='allow'")
    conn.execute("INSERT OR REPLACE INTO root_review SELECT id,? FROM roots",(reason,))
    conn.execute("UPDATE deployment SET activation_requested=0,generation=generation+1 WHERE id=1")
    now=time.time()
    conn.execute("""INSERT INTO events(job_id,kind,detail,created)
                    SELECT id,'interrupted',?,? FROM jobs WHERE state IN ('queued','running')""",(reason,now))
    conn.execute("UPDATE jobs SET state='interrupted',detail=? WHERE state IN ('queued','running')",(reason,))
    conn.execute("UPDATE images SET status='interrupted' WHERE status IN ('queued','running')")
    conn.execute("UPDATE images SET status='index interrupted' WHERE status='indexing'")
    conn.execute("""UPDATE job_controls SET request=NULL,finished=?,speed=NULL,stage='interrupted',queue_reason=?
                    WHERE job_id IN (SELECT id FROM jobs WHERE state='interrupted') AND finished IS NULL""",(now,reason))
    from .db import release_reservations
    release_reservations(conn)
    conn.execute("INSERT INTO maintenance_events(kind,created,detail) VALUES(?,?,?)",("revalidation",now,reason))

def restore(state,source,*,rollback_exact=False):
    """Verify a trusted, owner-private backup; never replace an existing state database."""
    state=Path(state).absolute();source=Path(source).absolute()
    if not source.is_dir():raise RuntimeError("Backup directory does not exist")
    source=prepare_state(source)
    mf=_private_file(source/MANIFEST)
    with os.fdopen(mf,"r",encoding="utf-8") as f:
        m=json.loads(f.read(8193))
    if m.get("format")!=1 or m.get("scope")!="control-plane-only" or m.get("database")!=DB_NAME:
        raise RuntimeError("Invalid backup manifest")
    if not isinstance(m.get("schema"),int) or not 1<=m["schema"]<=len(MIGRATIONS):
        raise RuntimeError("Unsupported backup schema")
    with state_lock(state):
        if any(p.name!="service.lock" for p in state.iterdir()):raise RuntimeError("Restore requires a clean state directory; existing data is not replaced")
        fd=_private_file(source/DB_NAME)
        # Verify exactly the bytes copied, then publish no-replace. No extraction of user-supplied paths.
        tmp_fd,tmp_name=tempfile.mkstemp(prefix=".restore-",dir=state)
        temp=Path(tmp_name)
        try:
            with os.fdopen(fd,"rb") as src,os.fdopen(tmp_fd,"wb") as dst:
                h=hashlib.sha256();size=0
                while chunk:=src.read(1024*1024):
                    h.update(chunk);size+=len(chunk);dst.write(chunk)
                dst.flush();os.fsync(dst.fileno())
            if (size,h.hexdigest())!=(m.get("bytes"),m.get("sha256")):
                raise RuntimeError("Backup checksum mismatch")
            with sqlite3.connect(temp) as c:
                version=_validate(c)
                if version!=m["schema"]:raise RuntimeError("Backup schema mismatch")
                c.execute("PRAGMA foreign_keys=ON")
                # Migrate staged database only; a failed migration never publishes state.
                if not rollback_exact:
                    for idx in range(version,len(MIGRATIONS)):
                        c.executescript("BEGIN IMMEDIATE;\n"+MIGRATIONS[idx]+f"\nPRAGMA user_version={idx+1}; COMMIT;")
                    _invalidate(c,"Restored state: review roots and source approvals")
                elif version>=6:
                    _invalidate(c,"Rollback restore: review roots and source approvals")
                else:
                    # An older runtime does not understand review tables; all source permissions
                    # are revoked and its per-operation destination checks still apply.
                    c.execute("DELETE FROM sessions");c.execute("DELETE FROM source_grants")
                    if version>=3:c.execute("DELETE FROM medium_rules WHERE decision='allow'")
                    c.execute("UPDATE jobs SET state='interrupted',detail='Rollback restore: review before resuming' WHERE state IN ('queued','running')")
                    c.execute("UPDATE connections SET attached=0");c.execute("DELETE FROM reservations")
                    if version>=4:c.execute("UPDATE images SET status='interrupted' WHERE status IN ('queued','running')")
                c.commit();_validate(c)
            raw=os.open(temp,os.O_RDONLY|os.O_NOFOLLOW)
            try:os.fsync(raw)
            finally:os.close(raw)
            os.link(temp,state/DB_NAME)
            _sync_dir(state)
        finally:
            # This is our private staging file, not any original, output or supplied backup.
            temp.unlink(missing_ok=True)
            _sync_dir(state)
    return state

def switch_mode(db,old,new,destination):
    if old not in MODES or new not in MODES or old==new:raise RuntimeError("Choose distinct supported deployment modes")
    with db.singleton():
        with db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT mode FROM deployment WHERE id=1").fetchone()[0]!=old:raise RuntimeError("Current deployment mode does not match")
            if c.execute("""SELECT 1 FROM source_events op WHERE op.kind='reviewed-preflight-start'
                    AND NOT EXISTS (SELECT 1 FROM source_events cl WHERE cl.connection_id=op.connection_id
                        AND cl.user_id=op.user_id AND cl.detail=op.detail
                        AND cl.kind='reviewed-preflight-released' AND cl.id>op.id) LIMIT 1""").fetchone():
                raise RuntimeError("Verify preflight worker release before changing deployment")
            # A stopped web process can leave a separate mounted worker alive.
            if c.execute("""SELECT 1 FROM events op WHERE op.kind='mounted-open'
                    AND NOT EXISTS (SELECT 1 FROM events cl WHERE cl.job_id=op.job_id
                        AND cl.kind='mounted-released' AND cl.id>op.id) LIMIT 1""").fetchone():
                raise RuntimeError("Verify mounted worker release before changing deployment")
            if c.execute("SELECT 1 FROM source_quarantine LIMIT 1").fetchone():
                raise RuntimeError("Confirm quarantined source release before changing deployment")
            if c.execute("SELECT 1 FROM jobs WHERE state='running' LIMIT 1").fetchone():
                raise RuntimeError("Stop active jobs and confirm release before changing deployment")
            _backup_locked(db.state,destination)
            _invalidate(c,"Stopped deployment change: review roots and source approvals")
            c.execute("UPDATE deployment SET mode=? WHERE id=1",(new,))
            c.execute("INSERT INTO maintenance_events(kind,created,detail) VALUES(?,?,?)",("switch",time.time(),old+" to "+new))

def review_root(db,root_id):
    """Validate the existing exact root; never rewrite IDs, mount paths or job inode bindings."""
    with db.singleton(),db.connect() as c:
        row=c.execute("SELECT * FROM roots WHERE id=?",(root_id,)).fetchone()
        if not row:raise RuntimeError("Unknown root")
        fd=storage.absolute_directory(row["path"])
        try:
            storage.validate_root(fd,dict(row))
            # Read-only status/ACL hint is not authoritative, actual operations recheck.
            if not os.access(f"/proc/self/fd/{fd}",os.W_OK):raise RuntimeError("Destination is not writable by the service identity")
        finally:os.close(fd)
        c.execute("DELETE FROM root_review WHERE root_id=?",(root_id,))
        c.execute("INSERT INTO maintenance_events(kind,created,detail) VALUES(?,?,?)",("root-reviewed",time.time(),"Configured root identity revalidated"))
