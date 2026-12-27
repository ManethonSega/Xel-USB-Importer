"""Short, process-local renewal for an admitted import or connected scan.

No ticket issuer uses this to admit a job. Initial preflight, one-use acquisition
and job start still require unexpired receipts. Nothing survives process exit.
"""
from contextlib import contextmanager
import threading
import time

from .devices import SourceDenied

_lock=threading.Lock()
_operations={}
GAP=60


def job_id(review):
    return review.job if hasattr(review,'job') else review.import_review[2]


def native_review(broker,cid,job,operator,root,*,scan=False):
    # A legacy ticket, preview, capture or combined image permission cannot
    # roll over into a long-running file import.
    if broker is None:return None
    from .c_profile import CDeploymentGrantBroker
    from .dplus_profile import DeploymentGrantBroker
    if type(broker) not in (CDeploymentGrantBroker,DeploymentGrantBroker):return None
    with broker.lock:
        item=broker.issued.get(job)
        if not item or job in broker.revoked:return None
        claim,review=item[:2]
        if (review is None or getattr(review,'image_review',None) or
                (claim.connection,claim.job,claim.operator,claim.destination)!=(cid,job,operator,root)
                or review.epoch!=cid):
            return None
        if scan:
            if not review.recovery_folder:return None
            receipt=review.preflight if hasattr(review,'preflight') else review.import_review[1]
            return review if receipt==job else None
        return review if job_id(review)==job else None


def _live(job):
    entry=_operations.get(job)
    if entry and time.monotonic()>=entry[1]:
        del _operations[job]
        return None
    return entry


def active(review):
    if review is None or getattr(review,'image_review',None):return False
    with _lock:
        item=_live(job_id(review))
        return item is not None and item[0]==review


def scanning(review):
    with _lock:
        item=_live(job_id(review))
        return item is not None and item[0]==review and item[3] is True


def pulse(review):
    if review is None:return
    with _lock:
        item=_live(job_id(review))
        if not item or item[0]!=review:raise SourceDenied('Transfer renewal interrupted')
        item[1]=time.monotonic()+GAP


def intent_running(job,operator,cid,stamp):
    with _lock:
        item=_live(job)
        return item is not None and item[2]==(operator,cid,stamp)


def preserve_intent(operator,cid,expiry):
    with _lock:
        return any(item and item[2] and item[2][:2]==(operator,cid) and item[2][2][0]==expiry
                   for item in (_live(job) for job in tuple(_operations)))


@contextmanager
def transfer_scope(review, intent=None, *, scan=False):
    if review is None:
        yield
        return
    job=job_id(review)
    with _lock:
        if (getattr(review,'image_review',None) or not time.time()<review.expires
                or _live(job) is not None or intent is not None and not time.time()<intent[2][0]):
            raise SourceDenied('Expired or duplicate mounted transfer')
        item=[review,time.monotonic()+GAP,intent,scan]
        _operations[job]=item
    try:yield
    finally:
        with _lock:
            if _operations.get(job) is item:del _operations[job]
