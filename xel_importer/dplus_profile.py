"""Deployment entry point for independently reviewed D+ disposable acquisitions.

The read-only profile is supplied by the independent fixture supervisor, never
by a browser, a settings API, or the web service itself. Actual source and
destination receipts are still required by the helper. No raw FD is exposed.
"""
from pathlib import Path
import os
import re
import time
from .active_transfer import active as running_review, scanning
import threading
from dataclasses import dataclass

from . import storage
from .c_authority import CID, TOKEN, Ticket, record_token, trusted_json
from .devices import SourceDenied
from .dplus_adapter import DplusReviewedRegistry
from .dplus_hotplug import HotplugRequest
from .reviewed_imaging import CaptureAttempt

PROFILE = Path("/etc/xel-dplus-review/profile.json")


@dataclass(frozen=True)
class DeploymentReview:
    request: HotplugRequest
    epoch: str
    operator: int
    expires: float
    root: str
    parts: tuple
    parent: tuple
    import_review: tuple | None
    image_review: tuple | None
    image_rate: int | None
    recovery_folder: str | None = None

    @classmethod
    def parse(cls, row, *, include_expired=False):
        if not isinstance(row, dict) or set(row)-{"recovery_folder"} != {
            "version", "purpose", "request", "epoch", "operator", "root",
            "parts", "parent", "import", "image", "expires",
        } or type(row["version"]) is not int or row["version"] != 1 or row["purpose"] != "disposable-dplus-browser":
            raise ValueError("Invalid reviewed D+ deployment profile")
        request = HotplugRequest.parse(row["request"])
        if request.action != "add":
            raise ValueError("Reviewed attachment required")
        epoch, operator, root, parts, parent, expires = (row[k] for k in (
            "epoch", "operator", "root", "parts", "parent", "expires"))
        if (not isinstance(epoch, str) or not CID.fullmatch(epoch)
                or type(operator) is not int or not 0 < operator < 2**31
                or type(expires) not in (int,float) or not 0 < expires <= time.time()+900
                or not isinstance(root, str) or not TOKEN.fullmatch(root)
                or not isinstance(parts, list) or len(parts) > 512
                or not isinstance(parent, list) or len(parent) != 2
                or any(type(n) is not int or not 0 <= n < 2**63 for n in parent) or not parent[1]):
            raise ValueError("Invalid reviewed deployment scope")
        parts = tuple(storage.component(p) for p in parts)
        imp = row["import"]
        img = row["image"]
        if imp is not None:
            if not isinstance(imp, dict) or set(imp) != {"name", "preflight", "job"}:
                raise ValueError("Invalid reviewed import")
            if any(not isinstance(imp[k], str) or not TOKEN.fullmatch(imp[k]) for k in ("preflight", "job")) or imp["preflight"] == imp["job"]:
                raise ValueError("Distinct import receipts required")
            imp = (storage.component(imp["name"]), imp["preflight"], imp["job"])
        rate=None
        if img is not None:
            required={"name","job","receipt","image_hash","map_hash","domain","source_hash","retries"}
            if not isinstance(img, dict) or set(img) not in (required,required|{"max_read_rate"}):
                raise ValueError("Invalid reviewed imaging")
            if (not isinstance(img["source_hash"], str) or not re.fullmatch(r"[a-f0-9]{64}", img["source_hash"])
                    or type(img["retries"]) is not int or img["retries"] not in (0, 1, 2)
                    or img["domain"] is not None and not isinstance(img["domain"], list)):
                raise ValueError("Invalid independent image scope")
            rate=img.get("max_read_rate")
            if rate is not None and (type(rate) is not int or not 65536<=rate<=1024**3):
                raise ValueError("Invalid reviewed native read rate")
            attempt = CaptureAttempt(img["job"], img["receipt"], img["image_hash"], img["map_hash"],
                                     tuple(img["domain"]) if img["domain"] is not None else None)
            if (attempt.receipt==attempt.job)!=(attempt.image_hash is None):
                raise ValueError("Initial receipt or distinct retained-file digests required")
            img = (storage.component(img["name"]), attempt, img["source_hash"], img["retries"])
        if imp is None and img is None:
            raise ValueError("Independent job review required")
        if imp and img and (imp[0] == img[0] or {imp[1], imp[2]} & {img[1].job, img[1].receipt}):
            raise ValueError("Independent jobs must not collide")
        folder=storage.component(row["recovery_folder"]) if "recovery_folder" in row else None
        if folder and (not imp or img or folder.casefold()==imp[0].casefold()):
            raise ValueError('Separate recovery output and import-only review required')
        result=cls(request, epoch, operator, float(expires), root, parts, tuple(parent), imp, img, rate, folder)
        if not include_expired and time.time()>=expires and not running_review(result):
            raise ValueError('Expired D+ review')
        return result

    @classmethod
    def load(cls, path=None):
        row=trusted_json(PROFILE if path is None else path)
        if isinstance(row,dict) and row.get('version')==2:
            from .dplus_multi import MultiReview
            return MultiReview.parse(row)
        return cls.parse(row)

    def slot_pin(self,slot):
        from dataclasses import asdict
        import hashlib
        import json
        if not self.import_review or self.image_review:
            raise SourceDenied('Slot requires an independent import-only review')
        data=asdict(self)
        if self.recovery_folder is None:data.pop("recovery_folder")
        return hashlib.sha256(json.dumps([slot,data],sort_keys=True,
            separators=(',',':'),allow_nan=False).encode()).digest()

    def receipts(self):
        # A retained-image resume uses a new receipt, not the old job ID.
        jobs=set(self.import_review[1:] if self.import_review else ())
        if self.image_review:jobs.add(self.image_review[1].receipt)
        return frozenset(jobs)

    def ticket(self, connection, job, operator, root, observation, *, capture=False):
        jobs = ({self.image_review[1].receipt} if self.image_review else set()) if capture else set(self.import_review[1:] if self.import_review else ())
        if (connection, operator, root, observation) != (self.epoch, self.operator, self.root, record_token(self.request.record())) or job not in jobs:
            raise SourceDenied("Independent deployment review scope mismatch")
        return Ticket.parse(dict(connection=connection, job=job, operator=operator, destination=root, expires=self.expires), time.time())

    def parent_pin(self, db):
        # The independent profile pins the parent even before the operator's
        # destination grant. This does not grant access; the reviewed adapters
        # separately require an actual current operator grant at preflight.
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM roots WHERE id=?", (self.root,)).fetchone()
        if row is None or row["kind"] != "cifs":
            raise SourceDenied("Registered CIFS destination required")
        fd = storage.absolute_directory(row["path"])
        try:
            storage.validate_root(fd, row)
            mid = storage.mount_id(fd)
            for part in self.parts:
                next_fd = os.open(part, storage.DIR_FLAGS, dir_fd=fd)
                os.close(fd)
                fd = next_fd
                if storage.mount_id(fd) != mid:
                    raise SourceDenied("Nested destination mount denied")
            st = os.fstat(fd)
            if (st.st_dev, st.st_ino) != self.parent:
                raise SourceDenied("Independent destination parent changed")
            return self.parent, mid
        finally:
            os.close(fd)

    def compose(self, db, registry=None):
        record = self.request.record()
        created=registry is None
        registry = registry or DplusReviewedRegistry(db, record, epoch=self.epoch)
        try:
            if registry.inventory.record != record or registry.inventory.required_epoch != self.epoch:
                raise SourceDenied("Reviewed authority epoch changed")
            pin = self.parent_pin(db)
            if registry.inventory.epoch()!=self.epoch:
                raise SourceDenied("Independent D+ epoch unavailable")
            source, = registry.discover()
            imp = img = None
            if self.import_review:
                name, preflight, job = self.import_review
                imp = registry.reviewed_import(source, self.operator, self.root, self.parts, name, preflight, job, pin)
                imp.dplus_deployment_review=self
            if self.image_review:
                name, attempt, digest, retries = self.image_review
                img = registry.reviewed_image(source, self.operator, self.root, self.parts, name, attempt, digest, pin, retries)
            return registry, imp, img
        except BaseException:
            if created:registry.shutdown()
            raise

class DeploymentGrantBroker:
    """Independent root policy profile authorizes the reviewed receipts.

    Legacy disposable tests retain their separate root-owned ticket files.
    The presence of an invalid profile never falls back to those files.
    A granted job pins the complete profile until its lease is released.
    """
    def __init__(self, path, config, source_ticket, destination_ticket, *, binding=None,slot_review=None):
        if binding is not None or slot_review is not None:
            from .dplus_generations import GenerationBinding
            if (type(binding) is not GenerationBinding or type(slot_review) is not DeploymentReview
                    or binding.request!=slot_review.request or not slot_review.import_review or slot_review.image_review):
                raise SourceDenied('Exact startup review required for slot helper')
        self.binding=binding
        self.slot_review=slot_review
        self.path = path
        self.config = config
        self.source_ticket = source_ticket
        self.destination_ticket = destination_ticket
        self.issued = {}
        self.revoked=set()
        self.pinned=slot_review
        self.profile_seen = False
        self.lock = threading.RLock()

    def _revoke(self, profile, job=None):
        if profile is not None:self.revoked.update(profile.receipts())
        elif job is not None:self.revoked.add(job)

    def _current(self):
        try:
            profile=DeploymentReview.load(self.path)
            if self.binding is not None:
                from .dplus_multi import MultiReview
                from .dplus_generations import GenerationBinding
                if type(self.binding) is not GenerationBinding or type(profile) is not MultiReview:
                    raise SourceDenied('D+ slot profile required')
                profile=next((r for b,r in profile.entries if b==self.binding),None)
                if profile!=self.slot_review:raise SourceDenied('D+ slot review changed or withdrawn')
            elif type(profile) is not DeploymentReview:
                raise SourceDenied('Dedicated slot helper required')
        except FileNotFoundError:
            if self.binding is not None or self.profile_seen or self.path.parent.exists():
                self.profile_seen=True
                self._revoke(self.pinned)
                raise SourceDenied("Deployment profile unavailable or revoked")
            return None
        except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):
            self.profile_seen=True
            self._revoke(self.pinned)
            raise
        self.profile_seen=True
        if self.pinned is not None and profile!=self.pinned:self._revoke(self.pinned)
        return profile

    def issue(self, connection, job, operator, root, peer_uid, *, capture=False):
        if peer_uid != self.config.peer_uid:
            raise SourceDenied("Unexpected deployment peer")
        with self.lock:
            if job in self.issued or job in self.revoked or len(self.issued) >= 256:
                raise SourceDenied("Deployment receipt already consumed or revoked")
            profile=self._current()
            if profile is None:
                ticket = Ticket.parse(self.source_ticket(), time.time())
                if (ticket.connection,ticket.job,ticket.operator,ticket.destination) != (connection,job,operator,root) or Ticket.parse(self.destination_ticket(),time.time()) != ticket:
                    raise SourceDenied("Independent receipts required")
            else:
                if job in self.revoked:
                    raise SourceDenied("Deployment receipt revoked")
                if not capture and profile.import_review:
                    _,preflight,worker=profile.import_review
                    if preflight in self.revoked or worker in self.revoked or (job==worker
                            and self.issued.get(preflight,(None,None,None))[1]!=profile):
                        raise SourceDenied("Exact companion preview unavailable or revoked")
                ticket = profile.ticket(connection,job,operator,root,self.config.observation,capture=capture)
            if not self.config.permits(ticket):
                raise SourceDenied("Independent destination policy denied")
            self.pinned=profile
            self.issued[job] = (ticket, profile, capture)
            return ticket

    def checks(self, claim):
        with self.lock:
            issued=self.issued.get(claim.job)
            if issued is None:return False,False
            ticket,profile,capture=issued
            try:
                ongoing=(not capture and profile is not None and profile.import_review is not None
                         and (claim.job==profile.import_review[2] and running_review(profile) and not scanning(profile)
                              or claim.job==profile.import_review[1] and scanning(profile)))
                valid=(ticket==claim and claim.job not in self.revoked
                       and (time.time()<claim.expires or ongoing) and self.config.permits(claim))
                if valid:
                    current=self._current()
                    if profile is None:
                        valid=(current is None and Ticket.parse(self.source_ticket(),time.time())==claim
                               and Ticket.parse(self.destination_ticket(),time.time())==claim)
                    else:
                        valid=(current==profile and claim.job not in self.revoked
                               and ((ongoing and self.config.observation==record_token(profile.request.record()))
                                    or current.ticket(claim.connection,claim.job,claim.operator,claim.destination,
                                                      self.config.observation,capture=capture)==claim))
            except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):
                valid=False
            if not valid:self._revoke(profile,claim.job)
            return valid,valid

    def capture_scope(self, job, review):
        """Intersect the independently owned native pin with the issued review."""
        with self.lock:
            claim, profile, capture = self.issued[job]
            if self.checks(claim)!=(True,True):raise SourceDenied("Independent capture receipt revoked")
            if not capture:
                raise SourceDenied("Import receipt cannot authorize native capture")
            if profile is None:
                return
            _, attempt, _, retries = profile.image_review
            domain = list(attempt.domain) if attempt.domain is not None else None
            if (not isinstance(review, dict) or review.get("domain") != domain
                    or review.get("retries") != retries
                    or review.get("max_read_rate") != profile.image_rate
                    or attempt.map_hash is not None and review.get("map_sha256") != attempt.map_hash):
                raise SourceDenied("Native pin differs from the deployment review")
