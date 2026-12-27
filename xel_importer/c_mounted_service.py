"""Opt-in disposable guest authority with automatic one-use import receipts."""
import contextlib
import os
import threading
import time
import hashlib
import json

from . import c_authority
from .c_profile import PROFILE_PATHS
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
        self.slots = {}
        self.closed = False
        for path in PROFILE_PATHS:
            retire_orphan(path, self.clear)

    @property
    def review(self):
        return self.slots[0][0] if 0 in self.slots else None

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
                if not a.journal.healthy() or a.journal.restart_blocked:
                    observed = {}
                retire = []
                for slot,(review,session) in self.slots.items():
                    cid = review.epoch
                    if cid not in observed or (not a._busy(observed[cid]) and
                            ((cid,review.job) in a.consumed or (cid,review.preflight) in a.scan_releases
                             or time.time() >= review.expires)):
                        retire.append(slot)
            for slot in retire:
                self.slots.pop(slot)[1].close()
            claimed = {r.epoch for r,_ in self.slots.values()}
            for cid,record in sorted(observed.items(), key=lambda item:item[1].port):
                if cid in claimed:
                    continue
                with a.lock:
                    if a._busy(record):
                        continue
                slot = next((i for i in range(len(PROFILE_PATHS)) if i not in self.slots), None)
                if slot is None:
                    break
                folder = name if name and len(observed)==1 else suggested_name(record)
                session = contextlib.ExitStack()
                try:
                    review = session.enter_context(guest_review(a,cid,self.target,self.operator,folder,slot=slot))
                except SourceDenied:
                    with a.lock:
                        if (a.health=='disposable-qualification' and a.journal.healthy()
                                and not a.journal.restart_blocked
                                and (a.current.get(cid)!=record or a._busy(record))):
                            continue
                    raise
                self.slots[slot]=(review,session)

    def close(self):
        with self.lock, contextlib.ExitStack() as cleanup:
            self.closed = True
            for _,session in self.slots.values():
                cleanup.callback(session.close)
            self.slots.clear()


if __name__ == '__main__':
    if not os.environ.get('XEL_C_DISPOSABLE_MOUNT_STATE'):
        raise SourceDenied('Explicit disposable mounted configuration required')
    c_authority.serve(admission_factory=GuestAdmission)
