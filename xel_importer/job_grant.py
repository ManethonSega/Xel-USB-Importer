"""Single consumer job scope. Observe every database commit and live OS ACL."""
from contextlib import contextmanager, closing
import sqlite3
import stat
import threading
from threading import RLock
import time
import os


@contextmanager
def watch_commits(db):
    # Every writer has a different connection. This handle never starts a
    # transaction or holds a cursor between checks. Compare only versions
    # from this very connection. Scope must include any mutable local inputs.
    owner=threading.get_ident()
    pin=db.path.lstat()
    with closing(sqlite3.connect(db.path.as_uri()+'?mode=ro',uri=True,isolation_level=None)) as reader:
        prior=None
        def current(scope,check):
            nonlocal prior
            if threading.get_ident()!=owner:return check()
            st=db.path.lstat()
            if (not os.path.samestat(pin,st) or not stat.S_ISREG(st.st_mode)
                    or st.st_uid!=os.geteuid() or st.st_nlink!=1 or st.st_mode&0o077):
                raise RuntimeError('Worker state database changed')
            with closing(reader.execute('PRAGMA data_version')) as cursor:
                version=cursor.fetchone()[0]
            key=(scope,version)
            if prior==key:return True
            prior=None
            if check() is not True:return False
            # A concurrent commit during check invalidates this exact version
            # on the very next call, including after any blocking path walk.
            prior=key
            return True
        yield current


def writable(*fds):
    # Server-side enforcement still applies to every actual write.
    return all(os.access(f'/proc/self/fd/{fd}', os.W_OK | os.X_OK) for fd in fds)


def current_writer(root, parts, parent, mount):
    from . import storage
    from .importer import descend, identity, ImportDenied
    try:
        fd = storage.absolute_directory(root)
        try:
            with descend(fd, parts) as target:
                return storage.mount_id(target) == mount and identity(target) == parent and writable(target)
        finally:
            os.close(fd)
    except (OSError, ImportDenied, storage.StorageDenied):
        return False


class JobGrant:
    def __init__(self, live, walk, *, clock=time.monotonic):
        self._lock = RLock()
        self.live = live
        self.walk = walk
        self.clock = clock
        self.next_walk = None
        self.stopped = False

    def __call__(self, *, force=False):
        with self._lock:
            return self._check(force)

    def _check(self, force):
        if self.stopped:
            return False
        # A failed check, including an exception, ends this grant permanently.
        self.stopped = True
        if self.live() is not True:
            return False
        now = self.clock()
        if force or self.next_walk is None or now >= self.next_walk:
            if self.walk() is not True or self.live() is not True:
                return False
            self.next_walk = now + 0.050
        self.stopped = False
        return True


def before_write(authorized):
    if isinstance(authorized, JobGrant):
        return authorized(force=True)
    return authorized()
