"""Reviewed disposable import grants. No web-controlled policy or device paths.

The authority process owns two independent immutable review sets. Only an
exact peer/job/connection/operator/root match may consume both. The supplied
callbacks must be owned by the independent authority, not the web process.
No production service enables this broker yet.
"""
from dataclasses import dataclass
import os
import threading
import time

from .c_authority import Ticket, TOKEN, CID
from .devices import SourceDenied
from .storage import component

@dataclass(frozen=True)
class Review:
    connection: str
    job: str
    operator: int
    root: str
    parts: tuple
    name: str
    peer_uid: int
    expires: float

    def __post_init__(self):
        if (not CID.fullmatch(self.connection) or not TOKEN.fullmatch(self.job)
                or not TOKEN.fullmatch(self.root) or type(self.operator) is not int
                or self.operator <= 0 or type(self.peer_uid) is not int or self.peer_uid <= 0
                or type(self.parts) is not tuple or len(self.parts)>512
                or type(self.expires) not in (int,float)):
            raise ValueError("Malformed independent review")
        for p in (*self.parts,self.name):component(p)
        if not time.time()-900 < self.expires <= time.time()+900:
            raise ValueError("Review deadline outside disposable window")

    @property
    def key(self):
        return self.connection,self.job,self.operator,self.root

    @property
    def ticket(self):
        return Ticket(*self.key,self.expires)

class GrantBroker:
    """Issue matching source and destination receipts automatically, once.

    Source reviews and writer reviews must be independently supplied by a
    trusted supervisor. Matching both is necessary, never sufficient: each
    callback rechecks live policy. Epoch/expiry and issued claim are pinned.
    Restart discards live receipts; a new authority connection is mandatory.
    """
    def __init__(self,source_reviews,destination_reviews,source_current,destination_current,*,clock=time.time):
        def index(rows):
            rows=tuple(rows)
            if not 1<=len(rows)<=256 or any(type(r) is not Review for r in rows):
                raise ValueError("Bounded independent reviews required")
            result={r.key:r for r in rows}
            if len(result)!=len(rows) or len({r.job for r in rows})!=len(rows):
                raise ValueError("Duplicate reviewed job")
            return result
        self._source=index(source_reviews)
        self._destination=index(destination_reviews)
        self._source_current=source_current
        self._destination_current=destination_current
        self._clock=clock
        self._issued={}
        self._revoked_source=set()
        self._revoked_dest=set()
        self._closed=False
        self._lock=threading.RLock()

    def _active(self,review,side):
        if self._closed or review is None or not self._clock()<review.expires<=self._clock()+900:
            return False
        if review.job in (self._revoked_source if side=="source" else self._revoked_dest):
            return False
        try:
            return (self._source_current if side=="source" else self._destination_current)(review) is True
        except Exception:
            return False

    def issue(self,connection,job,operator,root,peer_uid,*,capture=False):
        if capture:raise SourceDenied("Import-only review cannot authorize capture")
        if type(operator) is not int or type(peer_uid) is not int:
            raise SourceDenied("Malformed peer or operator")
        key=connection,job,operator,root
        with self._lock:
            s,d=self._source.get(key),self._destination.get(key)
            if (s is None or s!=d or s.peer_uid!=peer_uid or job in self._issued
                    or not self._active(s,"source") or not self._active(d,"destination")):
                raise SourceDenied("Independent reviewed source and writer receipts required")
            claim=s.ticket
            self._issued[job]=claim
            return claim

    def checks(self,claim):
        with self._lock:
            if self._closed or self._issued.get(claim.job)!=claim:
                return False,False
            key=claim.connection,claim.job,claim.operator,claim.destination
            return self._active(self._source.get(key),"source"),self._active(self._destination.get(key),"destination")

    def revoke(self,job,side):
        with self._lock:
            if side not in ("source","destination"):raise ValueError("Unknown grant side")
            (self._revoked_source if side=="source" else self._revoked_dest).add(job)

    def close(self):
        with self._lock:self._closed=True

def exact_writer_check(review,root,root_identity,parent_identity):
    """Call under the separately scoped writer's OS identity.

    Verify configured exact mount, same parent identity, no nested mount or
    symlink and local writability. Filesystem write/flush and fsync failures
    still have to stop the actual copy; access() is not an ACL proof.
    """
    from . import storage
    fd=None
    try:
        fd=storage.absolute_directory(root["path"])
        storage.validate_root(fd,root)
        st=os.fstat(fd)
        if (st.st_dev,st.st_ino)!=root_identity:return False
        mid=storage.mount_id(fd)
        for part in review.parts:
            n=os.open(component(part),storage.DIR_FLAGS,dir_fd=fd)
            os.close(fd);fd=n
            if storage.mount_id(fd)!=mid:return False
        st=os.fstat(fd)
        return (st.st_dev,st.st_ino)==parent_identity and os.access(f"/proc/self/fd/{fd}",os.W_OK|os.X_OK,effective_ids=True)
    except (OSError,ValueError,storage.StorageDenied):
        return False
    finally:
        if fd is not None:os.close(fd)
