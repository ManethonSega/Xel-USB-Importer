"""Opt-in disposable guest authority with automatic one-use import receipts."""
import contextlib
import os
import threading
import time
import hashlib
import json

from . import c_authority
from .c_profile import PROFILE
from .devices import SourceDenied
from .review_session import guest_review, retire_orphan


def suggested_name(record):
    # A stable folder suggestion only. The continuation path independently
    # requires matching contents and retained identities under a fresh worker receipt.
    material=[record.port,record.model,record.serial_hint,record.size,record.sector]
    return 'USB-'+hashlib.sha256(json.dumps(material).encode()).hexdigest()[:20]


class GuestAdmission:
    def __init__(self, authority):
        targets = authority.config.destinations
        if (len(targets) != 1 or len(targets[0].operators) != 1 or not authority.journal
                or not authority.mounted_layout or not authority.mounted_layout.automatic):
            raise SourceDenied('One configured operator, CIFS archive and mounted guest required')
        self.authority = authority
        self.target = targets[0]
        self.operator = self.target.operators[0]
        self.lock = threading.Lock()
        self.session = contextlib.ExitStack()
        self.review = None
        self.closed = False
        retire_orphan(PROFILE, self.clear)

    def clear(self):
        a = self.authority
        with a.lock:
            return (a.journal.healthy() and not a.journal.restart_blocked
                    and not a.journal.holders and not a.leases)

    def refresh(self, *, name=None):
        with self.lock:
            if self.closed:
                return
            a = self.authority
            with a.lock:
                observed = {cid: r for cid, r in a.current.items() if r.eligible and r.read_only}
            if self.review is not None:
                with a.lock:
                    consumed=(self.review.epoch,self.review.job) in a.consumed
                if self.review.epoch in observed:
                    if not consumed and time.time()<self.review.expires:return
                    if not self.clear():return
                self.session.close()
                self.review = None
            if len(observed) != 1 or not self.clear():
                return
            cid = next(iter(observed))
            self.review = self.session.enter_context(
                guest_review(a, cid, self.target, self.operator, name or suggested_name(observed[cid])))

    def close(self):
        with self.lock:
            self.closed = True
            self.session.close()


if __name__ == '__main__':
    if not os.environ.get('XEL_C_DISPOSABLE_MOUNT_STATE'):
        raise SourceDenied('Explicit disposable mounted configuration required')
    c_authority.serve(admission_factory=GuestAdmission)
