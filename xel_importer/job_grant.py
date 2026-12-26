"""Single consumer job scope. Never cache job state or ACL decisions."""
from threading import RLock
import time
import os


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
