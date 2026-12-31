"""Descriptor-relative traversal of operator-authorized roots on Linux.

Real roots must be the exact CIFS mountpoint and source registered by the installer.
Never use a directory that has become a local fallback after a share disconnect.
"""
import contextlib
import errno
import json
import os
import re
import stat
import uuid
from pathlib import Path

DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC

class StorageDenied(Exception):
    pass

def component(name):
    if not isinstance(name, str) or not name or name in (".", "..") or any(c in name for c in "/\\\x00"):
        raise StorageDenied("Invalid folder component")
    return name

def absolute_directory(path):
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise StorageDenied("Invalid configured root")
    fd = os.open("/", DIR_FLAGS)
    try:
        for part in path.parts[1:]:
            next_fd = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except BaseException:
        os.close(fd)
        raise

def mount_id(fd):
    # Fresh kernel snapshot on every call; never cache the fd or its mount ID.
    # fdinfo's mount identifier is decimal ASCII, so avoid Path/text overhead.
    with open(f"/proc/self/fdinfo/{fd}", "rb") as info:
        lines = info.read().splitlines()
    for line in lines:
        if line.startswith(b"mnt_id:"):
            return int(line.split()[1])
    raise StorageDenied("Mount identity unavailable")

def unescape_mount(value):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), value)

def mount_records(only=None):
    # Filter by the exact decimal field before decoding unrelated mounts.
    prefix=None if only is None else str(only)+" "
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        if prefix is not None and not line.startswith(prefix):continue
        left, right = line.split(" - ", 1)
        fields, fs = left.split(), right.split()
        yield int(fields[0]), unescape_mount(fields[4]), fs[0], unescape_mount(fs[1]), fields[5].split(",")

def validate_root(fd, root):
    if os.fstatvfs(fd).f_flag & os.ST_RDONLY: raise StorageDenied("Destination filesystem is read-only")
    if root["kind"] == "demo":
        st = os.fstat(fd)
        if (st.st_dev, st.st_ino) != (root["device"], root["inode"]):
            raise StorageDenied("Development root was replaced")
    elif root["kind"] == "zfs":
        expected = (mount_id(fd),root["path"],"zfs",root["source"])
        if not any(r[:4]==expected and "rw" in r[4] for r in mount_records(expected[0])):
            raise StorageDenied("The selected TrueNAS dataset is offline or was replaced.")
    elif root["kind"] == "cifs":
        expected = (mount_id(fd), root["path"], "cifs", root["source"])
        if not any(r[:4] == expected and "rw" in r[4] for r in mount_records(expected[0])):
            raise StorageDenied("Expected writable SMB share is not mounted")
    else:
        raise StorageDenied("Unknown destination type")

def grant_snapshot(conn,user,root_id):
    row = conn.execute("""SELECT roots.* FROM roots JOIN root_grants ON roots.id=root_id
                       WHERE user_id=? AND roots.id=?""",(user,root_id)).fetchone()
    if row is None:
        raise StorageDenied("Destination is not authorized")
    if conn.execute("SELECT 1 FROM root_review WHERE root_id=?",(root_id,)).fetchone():
        raise StorageDenied("Restored destination requires administrator revalidation")
    result=dict(row)
    # Existing immutable audit IDs distinguish grant lifetimes without a
    # schema change or wall-clock comparison. Omit before first revoke for
    # compatibility with existing authorized records.
    epoch=conn.execute("""SELECT MAX(id) FROM destination_events
        WHERE user_id=? AND root_id=? AND kind='revoke'""",(user,root_id)).fetchone()[0]
    if epoch is not None:result["grant_revocation"]=epoch
    return result


def granted_root(db,user,root_id):
    with db.connect() as conn:
        conn.execute("BEGIN")
        return grant_snapshot(conn,user,root_id)


def same_archive_root(grant,saved):
    """Existing independently reauthorized archives retain physical identity.

    Active output jobs compare the complete grant snapshot, not this helper.
    """
    previous=json.loads(saved)
    return {k:v for k,v in grant.items() if k!="grant_revocation"}=={
        k:v for k,v in previous.items() if k!="grant_revocation"}


def require_grant_snapshot(conn,user,root_id,saved):
    if grant_snapshot(conn,user,root_id)!=json.loads(saved):
        raise StorageDenied("Destination grant lifetime changed; review required")

@contextlib.contextmanager
def directory(db, user, root_id, parts):
    parts = tuple(parts)
    grant_session = contextlib.ExitStack()
    root_fd = fd = None
    try:
        db_stat = db.path.lstat()
        if not stat.S_ISREG(db_stat.st_mode):
            raise StorageDenied("Destination authorization database unavailable")
        conn = grant_session.enter_context(db.connect())

        def live_grant():
            # Reuse the connection, but release each SQLite read snapshot
            # before traversing the filesystem or checking the grant again.
            with conn:
                conn.execute("BEGIN")
                grant = grant_snapshot(conn, user, root_id)
            current_db = db.path.lstat()
            if not os.path.samestat(db_stat, current_db):
                raise StorageDenied("Destination authorization database changed")
            return grant

        root = live_grant()
        root_fd = absolute_directory(root["path"])
        validate_root(root_fd, root)
        fd = os.dup(root_fd)
        identity = mount_id(root_fd) if parts else None
        for part in parts:
            child = os.open(component(part), DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
            if mount_id(fd) != identity:
                raise StorageDenied("Nested mount is outside this destination")
        # Recheck the grant and mount before any operation using the pinned directory.
        if live_grant() != root:
            raise StorageDenied("Destination grant changed")
        validate_root(root_fd, root)
        # Rewalk the named path independently before handing a descriptor to
        # a caller. A pinned directory alone may have been renamed outside the
        # approved subtree. This is a detection check, not an atomic namespace
        # lock: real CIFS roots also require server-side namespace confinement.
        current_root = current = None
        try:
            current_root = absolute_directory(root["path"])
            validate_root(current_root, root)
            def same(a,b):
                sa,sb=os.fstat(a),os.fstat(b)
                return (sa.st_dev,sa.st_ino,mount_id(a))==(sb.st_dev,sb.st_ino,mount_id(b))
            if not same(current_root,root_fd):
                raise StorageDenied("Destination root changed")
            current = os.dup(current_root)
            for part in parts:
                child = os.open(component(part),DIR_FLAGS,dir_fd=current)
                os.close(current)
                current = child
                if mount_id(current)!=identity:
                    raise StorageDenied("Nested mount is outside this destination")
            # At the share root these are dup()s of the descriptors just
            # compared. Only descendants require an additional identity pair.
            if (parts and not same(current,fd)) or live_grant()!=root:
                raise StorageDenied("Destination ancestry or authorization changed")
            grant_session.close()
            yield root,current
        finally:
            if current is not None:os.close(current)
            if current_root is not None:os.close(current_root)
    except OSError as exc:
        raise StorageDenied("Destination unavailable or folder inaccessible ("+errno.errorcode.get(exc.errno,"I/O error")+")") from exc
    finally:
        try:
            grant_session.close()
        finally:
            if fd is not None:
                os.close(fd)
            if root_fd is not None:
                os.close(root_fd)

def list_folders(db, user, root_id, parts):
    with directory(db,user,root_id,parts) as (_, fd):
        result = []
        for name in os.listdir(fd):
            try:
                st = os.stat(name,dir_fd=fd,follow_symlinks=False)
                if stat.S_ISDIR(st.st_mode):
                    child = os.open(name,DIR_FLAGS,dir_fd=fd)
                    try:
                        if mount_id(child) == mount_id(fd):
                            result.append(name)
                    finally:
                        os.close(child)
            except OSError:
                continue
        return sorted(result, key=str.casefold)

def create_folder(db,user,root_id,parts,name):
    with directory(db,user,root_id,parts) as (_,fd):
        os.mkdir(component(name), mode=0o750,dir_fd=fd)


def probe_write(parent):
    """Test a tiny exclusive write as the running service identity.

    A successful probe is not a quota reservation or proof of future writes.
    Remove only the uniquely named, still-identical probe that we created.
    """
    name=".xel-preflight-"+uuid.uuid4().hex
    fd=None
    try:
        fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=parent)
        if os.write(fd,b"X")!=1:raise StorageDenied("Destination write probe was short")
        os.fsync(fd)
    finally:
        if fd is not None:
            try:
                own=os.fstat(fd)
                current=os.stat(name,dir_fd=parent,follow_symlinks=False)
                if (own.st_dev,own.st_ino)!=(current.st_dev,current.st_ino) or current.st_nlink!=1:
                    raise StorageDenied("Destination write probe changed; retained for review")
                os.unlink(name,dir_fd=parent)
                os.fsync(parent)
            finally:os.close(fd)


def walk_directories(root):
    """Drive nested directory generators without recursion. Each parent holds
    its verified child descriptor until descent finishes, including on failure.
    """
    from contextlib import ExitStack
    stack = [root]
    try:
        while stack:
            child = next(stack[-1], None)
            if child is None:
                stack.pop()
            else:
                stack.append(child)
    finally:
        with ExitStack() as cleanup:
            for current in stack:
                cleanup.callback(current.close)
