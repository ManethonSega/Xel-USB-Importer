"""Offline Run 7 web service; C discovers metadata, physical acquisition stays gated."""
import contextlib
from contextlib import asynccontextmanager
from dataclasses import asdict
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import threading
import time
import uuid
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, ConfigDict, StrictInt
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import auth, storage, destination_access
from .db import Database
from .devices import SyntheticAdapter, SourceDenied
from .dplus_adapter import DplusAdapter, DplusReviewedRegistry
from .dplus_profile import DeploymentReview
from .native_demo import DemoAdapter
from .c_adapter import CAdapter
from .importer import ImportEngine, ImportDenied, review_receipt
from .reviewed_import import ReviewedImportAdapter,ReviewedImports
from .reviewed_imaging import ReviewedImageAdapter, ReviewedImageIntentPending, renew_reviewed_image
from .reviewed_native_acquisition import ENGINE as REVIEWED_IMAGE_ENGINE
from .imaging import ArchiveEngine, NATIVE_ENGINES
from . import performance, diagnostics, telemetry, recovery_scan, recovery_catalog, media_preview
from .jobs import JobManager, schedule_time, csv_report, require_source_clear
from .tool_engines import TOOLS as NATIVE_TOOLS

ASSETS = Path(__file__).parent / "static"
COOKIE = "xel_session"
TOOLS = (*NATIVE_TOOLS,"xel-fs-reader")

class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
class Login(Body):
    username: str = Field(max_length=128)
    password: str = Field(max_length=256)
class Folder(Body):
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list)
    name: str = Field(max_length=255)
class DirectScan(Folder):
    local_time: str | None = Field(default=None,max_length=64)
    timezone: str | None = Field(default=None,max_length=128)
    connection: str = Field(max_length=128)
    confirm_healthy: bool = Field(strict=True)

class AccessRequest(Body):
    path: str = Field(min_length=1,max_length=2048)
class DestinationReview(Body):
    request_id: int = Field(gt=0)
    decision: str = Field(max_length=8)
    root: str | None = Field(default=None,max_length=128)
class DestinationRevoke(Body):
    user_id: int = Field(gt=0)
    root: str = Field(max_length=128)
class Sample(Body):
    root: str
    connection: str
    parts: list[str] = Field(default_factory=list)

class SourceAction(Body):
    connection: str = Field(max_length=128)
    decision: str = Field(max_length=32)

class SourceLabel(Body):
    connection: str = Field(max_length=128)
    label: str = Field(min_length=1,max_length=100)

class Scheduled(Body):
    local_time: str | None = Field(default=None,max_length=64)
    timezone: str | None = Field(default=None,max_length=128)

class ImportRequest(Scheduled):
    connection: str = Field(max_length=128)
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list)
    name: str = Field(min_length=1,max_length=255)
    selection: list[list[str]] | None = None

class InventoryWindow(Body):
    revision: str = Field(pattern='^[0-9a-f]{32}$')
    offset: StrictInt = Field(ge=0,le=2**53-1)
    folder: list[str]
    term: str = Field(max_length=512)
    recursive: bool
    sort: str = Field(pattern='^(path|name|size)$')

class InventoryRequest(ImportRequest):
    window: InventoryWindow | None = None
    page_size: StrictInt | None = Field(default=None,ge=1,le=256)
    cursor: str | None = Field(default=None,pattern='^[0-9a-f]{64}$')

class ImportStartRequest(ImportRequest):
    plan_id: str | None = Field(default=None,pattern='^[0-9a-f]{64}$')

class ResumeRequest(Body):
    connection: str = Field(max_length=128)

class ImageRequest(Scheduled):
    connection: str = Field(max_length=128)
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list)
    name: str = Field(min_length=1,max_length=200)
    retries: StrictInt = Field(default=0,ge=0,le=2)
    chain: str | None = None
    capture_domain: tuple[StrictInt,StrictInt] | None = None

class ImageResume(ResumeRequest):
    retries: StrictInt = Field(default=0,ge=0,le=2)

class CompareImage(ResumeRequest):
    confirmed: bool = False

class Tags(Body):
    tags: list[str] = Field(default_factory=list,max_length=32)

class RegisterImage(Tags):
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list)
    filename: str = Field(max_length=255)
    label: str = Field(min_length=1,max_length=200)
    sector: int = 512

class SearchOptions(Body):
    references: list[str] = Field(default_factory=list,max_length=16)
    inspection: bool = Field(default=False,strict=True)

class FilePreview(Body):
    mode: str = Field(max_length=16)
    entry: str = Field(default="",max_length=128)
    offset: int = Field(default=0,ge=0,le=2**63-1)

class MediaPreview(Body):
    mode: str = Field(max_length=16)
    entry: str = Field(min_length=1,max_length=128)

class RecoverImage(Scheduled):
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list)
    name: str = Field(min_length=1,max_length=200)
    mode: str = Field(max_length=32)
    selection: list[str] | None = None
    types: list[str] = Field(default_factory=lambda:["pdf","png"],max_length=16)
    free_only: bool = True

class CatalogSession(Body):
    name: str = Field(min_length=1,max_length=100)
    query: dict = Field(default_factory=dict)

class CatalogSessionDelete(Body):
    session: str = Field(min_length=32,max_length=32,pattern=r"^[a-f0-9]{32}$")

class NotificationAck(Body):
    notifications: list[int] = Field(default_factory=list,max_length=100)

class VMAllocation(Body):
    vcpus: StrictInt = Field(gt=0)
    cores: StrictInt = Field(gt=0)
    threads: StrictInt = Field(gt=0)
    memory: StrictInt = Field(gt=0)

class VMPlan(Body):
    before: VMAllocation
    after: VMAllocation

class PerformanceSetting(Body):
    profile: str = Field(max_length=32)
    cpu: float = Field(gt=0,allow_inf_nan=False)
    ram_gib: float = Field(gt=0,allow_inf_nan=False)
    slots: int = Field(ge=1)
    deep_slots: int = Field(default=1,ge=1)
    priority: str = Field(default="normal",max_length=16)
    rate_mib: float | None = Field(default=None,gt=0,allow_inf_nan=False)

class JobAction(Body):
    action: str = Field(max_length=16)

class RetryJob(Body):
    name: str = Field(min_length=1,max_length=200)
    connection: str | None = Field(default=None,max_length=128)

class ActivationSetting(Body):
    requested: bool

class SpaceSetting(Body):
    min_free_bytes: int = Field(ge=0,le=2**60)

def report_path(value,*,legacy_sample=False):
    """Decode a stored report path; older sample jobs used slash-separated text."""
    try:parts=json.loads(value)
    except (ValueError,TypeError):parts=None
    if isinstance(parts,list) and all(isinstance(part,str) for part in parts):return parts
    if legacy_sample and isinstance(value,str):return value.split("/") if value else []
    return []

def create_app(state: Path, mode="demo", origin="http://127.0.0.1:8765", *, reviewed_c_lab=None,reviewed_dplus_lab=None):
    if mode not in ("demo","C","D+"):
        raise ValueError("Invalid mode")
    if reviewed_c_lab is not None and mode!="C" or reviewed_dplus_lab is not None and mode!="D+":
        raise ValueError("Disposable reviewed source requires its exact deployment mode")
    reviewed_lab=reviewed_c_lab if mode=="C" else reviewed_dplus_lab
    managed=mode in ("C","D+") and reviewed_lab is None and os.environ.get("XEL_MANAGED_USB")=="1"
    if managed:
        from . import managed_usb, recovery_workspace
    parsed = urlsplit(origin)
    if parsed.scheme not in ("http","https") or not parsed.hostname or parsed.path or parsed.username or parsed.query or parsed.fragment:
        raise ValueError("Origin must contain only scheme, host and optional port")
    secure = parsed.scheme == "https"
    if not secure and (mode != "demo" or parsed.hostname not in ("localhost","127.0.0.1","::1")):
        raise ValueError("HTTPS required outside loopback development")
    db = Database(state)
    limiter = threading.Lock()
    review_lock = threading.RLock()
    failed = {}
    client_attempts = {}
    dummy = auth.password_hash(secrets.token_hex(16))

    @asynccontextmanager
    async def lifespan(app):
        with db.singleton():
            if managed:managed_usb.align_storage(db,mode)
            db.bind_mode(mode)
            if mode in ('C','D+'):
                from .mounted_continuation import recover_released
                recover_released(db,method=mode)
            db.recover()
            app.state.reviewed_import=None
            app.state.reviewed_image=None
            app.state.deployment_profile=None
            app.state.c_revoked_receipts=set()
            app.state.dplus_revoked_receipts=set()
            app.state.dplus_pending_image=None
            app.state.dplus_pending_profile=None
            app.state.dplus_suspended_review=False
            if reviewed_lab is None:
                app.state.adapter = DemoAdapter(db) if mode=="demo" else CAdapter.from_guest(db) if mode=="C" else DplusAdapter()
            else:
                # Trusted Python-only composition. CLI, settings and HTTP cannot enable it.
                composition=reviewed_lab(db)
                if type(composition) is not tuple or len(composition) not in (2,3):
                    raise ValueError("Invalid trusted reviewed lab composition")
                adapter,reviewed=composition[:2]
                image_review=composition[2] if len(composition)==3 else None
                expected_adapter=CAdapter if mode=="C" else DplusReviewedRegistry
                if type(adapter) is not expected_adapter or adapter.db is not db or (reviewed is None and image_review is None):
                    raise ValueError("Exact disposable observation required")
                with adapter.lock:
                    observed=adapter.discover()
                    if reviewed is not None and (type(reviewed) is not ReviewedImportAdapter or reviewed.db is not db
                            or not reviewed.uses_registry_observation or reviewed.connection not in observed
                            or adapter.active.get(reviewed.connection.id)!=(reviewed.connection,reviewed.record)):
                        raise ValueError("Exact disposable import observation required")
                    if image_review is not None and (type(image_review) is not ReviewedImageAdapter or image_review.db is not db
                            or image_review.registry is not adapter or image_review.connection not in observed
                            or adapter.active.get(image_review.connection.id)!=(image_review.connection,image_review.record)):
                        raise ValueError("Exact disposable imaging observation required")
                app.state.adapter=adapter
                app.state.reviewed_import=reviewed
                app.state.reviewed_image=image_review
            if mode=="C" or reviewed_lab is not None: app.state.adapter.start()
            app.state.imports=ImportEngine(db,app.state.reviewed_import or app.state.adapter)
            app.state.archives=ArchiveEngine(db,app.state.reviewed_image or app.state.adapter,app.state.imports)
            app.state.jobs=JobManager(db,app.state.imports,app.state.archives)
            app.state.imports.manager=app.state.jobs
            # Private trusted lab composition: no settings, CLI or HTTP
            # route can install an independent review.
            app.state.renew_reviewed_image=None
            if app.state.reviewed_image is not None:
                def renew(fresh):
                    with app.state.jobs.lock:
                        app.state.reviewed_image=renew_reviewed_image(app.state.jobs,app.state.reviewed_image,fresh)
                app.state.renew_reviewed_image=renew
            if managed:
                app.state.usb=managed_usb.Workspace(db,app)
                app.state.recovery=recovery_workspace.Workspace(app)
                performance.request_limits(db)
            app.state.scans=recovery_scan.ScanService(app.state.archives,app.state.jobs)
            stopping=threading.Event()
            worker=None
            if mode in ('C','D+') and reviewed_lab is None:
                from .auto_resume import monitor
                refresh=refresh_c_review if mode=='C' else refresh_dplus_review
                worker=threading.Thread(target=monitor,args=(stopping,db,review_lock,refresh,app.state),
                                        name='xel-continue',daemon=True)
                worker.start()
            try:
                yield
            finally:
                stopping.set()
                if worker:worker.join()
                if managed:
                    app.state.recovery.shutdown()
                    app.state.usb.stop()
                app.state.scans.shutdown()
                app.state.jobs.shutdown()
                app.state.imports.shutdown()
                if isinstance(app.state.adapter,CAdapter): app.state.adapter.shutdown()

    app = FastAPI(title="Xel USB Importer",docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
    app.state.db = db
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[parsed.hostname])

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        if request.method not in ("GET","HEAD","OPTIONS"):
            if request.headers.get("origin") != origin or request.headers.get("x-xel-request") != "1":
                return JSONResponse({"detail":"Request origin or CSRF header missing"},status_code=403)
        if secure and request.url.scheme != "https":
            return JSONResponse({"detail":"HTTPS required"},status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
        return response

    def operator(request):
        if managed:return 1
        user=auth.lookup(db,request.cookies.get(COOKIE))
        if not user:
            raise HTTPException(401,"Sign in required")
        return user["id"]

    def administrator(request):
        uid=operator(request)
        if not destination_access.admin(db,uid):
            raise HTTPException(403,"Administrator required")
        return uid

    @app.exception_handler(storage.StorageDenied)
    @app.exception_handler(SourceDenied)
    async def denied(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=403)

    @app.exception_handler(ImportDenied)
    async def import_denied(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=409)

    @app.exception_handler(PermissionError)
    async def permission_denied(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=403)

    @app.exception_handler(ValueError)
    async def invalid_value(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=400)

    if managed:
        managed_usb.routes(app,db,administrator,mode)
        recovery_workspace.routes(app,administrator)

    def session_cookie(response,uid):
        lifetime=auth.SESSION_SECONDS
        token=auth.issue(db,uid,lifetime)
        response.set_cookie(COOKIE,token,max_age=lifetime,httponly=True,secure=secure,samesite="strict",path="/")

    @app.get("/")
    def index():
        if managed:return FileResponse(ASSETS/"usb.html")
        return FileResponse(ASSETS/"index.html")
    @app.get("/archive")
    def archive_page():
        return FileResponse(ASSETS/"index.html")
    @app.get("/assets/{name}")
    def asset(name: str):
        if name not in ("app.js","style.css","usb.js","usb.css","workspace.js","workspace.css","explorer.js","explorer.css","recovery.js","recovery.css"):
            raise HTTPException(404)
        return FileResponse(ASSETS/name)

    @app.post("/api/login")
    def login(payload: Login,response: Response,request: Request):
        if managed:raise HTTPException(404,"Direct local access is active")
        # Trust the server-observed peer only, never arbitrary forwarded headers.
        # Unknown accounts share a bounded bucket; a single bad account does
        # not lock every other operator out. Limit total peer work as well.
        peer=request.client.host if request.client else "unknown-peer"
        with limiter:
            now=time.monotonic()
            for buckets in (failed,client_attempts):
                for key in list(buckets):
                    recent=[t for t in buckets[key] if now-t<60]
                    if recent:buckets[key]=recent
                    else:del buckets[key]
            if (peer not in client_attempts and len(client_attempts)>=1024
                or len(client_attempts.get(peer,[]))>=30):
                raise HTTPException(429,"Wait one minute before trying again")
            client_attempts.setdefault(peer,[]).append(now)
            with db.connect() as conn:
                row=conn.execute("SELECT * FROM users WHERE username=?",(payload.username,)).fetchone()
            key=(peer,row["id"] if row else None)
            if (key not in failed and len(failed)>=4096 or len(failed.get(key,[]))>=5):
                raise HTTPException(429,"Wait one minute before trying again")
            correct=auth.matches(payload.password,row["password_hash"] if row else dummy)
            if not row or not correct:
                failed.setdefault(key,[]).append(now)
                raise HTTPException(401,"Incorrect sign-in")
            failed.pop(key,None)
            session_cookie(response,row["id"])
        return {"username":row["username"]}

    @app.post("/api/logout")
    def logout(request: Request,response: Response):
        auth.revoke(db,request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE,path="/",secure=secure,httponly=True,samesite="strict")
        return {"ok":True}

    def refresh_c_review():
        if mode!="C" or reviewed_lab is not None:return
        manager=app.state.jobs
        with review_lock,manager.lock:
            if manager.preview_source or manager.preview_image or manager.scanning:return
            with db.connect() as conn:
                busy={r[0] for r in conn.execute("SELECT connection_id FROM jobs WHERE state IN ('queued','running')")}

            from .mounted_continuation import recover_released
            recover_released(db,waiting_only=True,method='C')

            from .c_profile import guest_routes
            routes=guest_routes(db,app.state.adapter,app.state.reviewed_import,
                                app.state.c_revoked_receipts)
            if busy:
                before=app.state.reviewed_import
                def pinned(obj):
                    if obj is None:return {}
                    return obj.routes if isinstance(obj,ReviewedImports) else {obj.connection.id:obj}
                prior=pinned(before)
                updated=pinned(routes)
                if any(c not in prior or updated.get(c) is not prior[c] for c in busy):return
            app.state.imports.adapter=routes or app.state.adapter
            app.state.reviewed_import=routes
            app.state.deployment_profile=getattr(routes,'c_deployment_review',None)

    def refresh_dplus_review():
        if mode!="D+" or reviewed_lab is not None:return
        # A busy registry may refresh only unrelated slots while retaining
        # every queued and running source and its exact approval object.
        manager=app.state.jobs
        with review_lock,manager.lock:
            if manager.preview_source or manager.preview_image or manager.scanning:return
            with db.connect() as conn:
                busy={r[0] for r in conn.execute("SELECT connection_id FROM jobs WHERE state IN ('queued','running')")}
            from .mounted_continuation import recover_released
            recover_released(db,waiting_only=True)
            if busy or manager.active:
                from .dplus_multi import MultiReview
                prior=app.state.reviewed_import
                old=app.state.deployment_profile
                if not isinstance(prior,ReviewedImports) or type(old) is not MultiReview:return
                try:
                    fresh=DeploymentReview.load()
                    if type(fresh) is not MultiReview or fresh==old or not fresh.ready_since(old):return
                    if any(c not in prior.routes or prior.routes[c].slot not in fresh.entries for c in busy):return
                    if any(a.connection.device in {v[0] for v in manager.active.values()}
                           and a.slot not in fresh.entries for a in prior.routes.values()):return
                    retained={t for pair in old.entries if pair in fresh.entries for t in pair[1].receipts()}
                    revoked=app.state.dplus_revoked_receipts
                    revoked.update(old.receipts()-retained)
                    if fresh.receipts()&revoked or len(revoked)>=768:return
                    _,updated,_=fresh.compose(db,app.state.adapter,prior)
                    if any(updated.routes.get(c) is not prior.routes[c] for c in busy):return
                    app.state.reviewed_import=app.state.imports.adapter=updated
                    app.state.deployment_profile=fresh
                except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied,ImportDenied):
                    return
                return

            revoked=app.state.dplus_revoked_receipts
            def retained_stopped_image():
                # Preserve a revoked context only in this live registry, never
                # create intent or trust an interrupted row as authorization.
                previous=app.state.reviewed_image
                registry=app.state.adapter
                if (type(previous) is not ReviewedImageAdapter or type(registry) is not DplusReviewedRegistry
                        or previous.registry is not registry or previous.db is not db
                        or manager.archives.adapter is not previous or manager.stopping):return False
                with previous.lock:
                    if (not previous.used or previous.lease is not None or previous.quarantined
                            or previous.grant is None or previous._intent_stamp is None):return False
                    try:
                        if previous.source_current(previous.record) is not True or not previous._registry_current():return False
                        with db.connect() as conn:
                            require_source_clear(conn,previous.connection.device)
                            row=conn.execute("""SELECT jobs.state,jobs.connection_id,jobs.root_id,images.status,
                                images.id AS image_id,images.device,images.inode,images.map_device,images.map_inode,
                                images.root_id AS image_root,images.parts,images.filename,images.medium,
                                images.fingerprint,images.source_fingerprint,images.size,images.sector,images.engine,
                                images.root_identity AS image_grant,archive_tasks.image_id AS task_image,
                                archive_tasks.parent_device,archive_tasks.parent_inode,archive_tasks.parent_parts,archive_tasks.name,
                                archive_tasks.root_identity AS task_grant,archive_tasks.mode,archive_tasks.selection,
                                archive_tasks.output_device,archive_tasks.output_inode
                                FROM jobs JOIN images ON images.job_id=jobs.id
                                JOIN archive_tasks ON archive_tasks.job_id=jobs.id
                                WHERE jobs.id=? AND jobs.user_id=? AND images.user_id=? AND jobs.operation='image'""",
                                (previous.attempt.job,previous.operator,previous.operator)).fetchone()
                        return (row is not None and row['state']=='interrupted'
                                and row['status'] in ('interrupted','partial')
                                and all(row[k] is not None for k in ('device','inode','map_device','map_inode','output_device','output_inode'))
                                and row['image_id']==row['task_image']==previous.attempt.job
                                and (row['medium'],row['source_fingerprint'],row['fingerprint'],row['size'],row['sector'],row['engine'])==
                                    (previous.connection.medium,previous.connection.fingerprint,previous.expected_digest,previous.record.size,previous.record.sector,REVIEWED_IMAGE_ENGINE)
                                and row['mode']=='image' and json.loads(row['selection'] or 'null')==(list(previous.attempt.domain) if previous.attempt.domain is not None else None)
                                and json.loads(row['image_grant'])==json.loads(row['task_grant'])==previous.grant
                                and tuple(json.loads(row['parts']))==(*previous.parts,previous.name) and row['filename']=='disk.img'
                                and (row['connection_id'],row['root_id'],row['image_root'])==
                                    (previous.connection.id,previous.root,previous.root)
                                and (row['parent_device'],row['parent_inode'])==previous.parent
                                and tuple(json.loads(row['parent_parts']))==previous.parts and row['name']==previous.name)
                    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,SourceDenied,storage.StorageDenied,ImportDenied):return False

            def clear_review(*,retain_paused=False,reset_intent=False):
                old_profile=app.state.deployment_profile
                if old_profile is not None:revoked.update(old_profile.receipts())
                pending_profile=app.state.dplus_pending_profile
                if pending_profile is not None:revoked.update(pending_profile.receipts())
                old=app.state.adapter
                app.state.reviewed_import=None
                app.state.dplus_pending_image=None
                app.state.dplus_pending_profile=None
                if retain_paused and retained_stopped_image():
                    # No old authorization remains. Keep the continuously
                    # observed connection and stopped archive adapter solely
                    # to renew a distinct, exact, independently issued receipt.
                    previous=app.state.reviewed_image
                    revoked.add(previous.attempt.receipt)
                    try:
                        if not app.state.dplus_suspended_review or reset_intent:
                            # Intent granted before withdrawal is not a new
                            # operator decision for the next independent review.
                            old.decide(previous.connection.id,previous.operator,"revoke")
                    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,SourceDenied,storage.StorageDenied):
                        pass # discard the retained context on uncertainty
                    else:
                        app.state.imports.adapter=old
                        app.state.dplus_suspended_review=True
                        return
                if isinstance(old,DplusReviewedRegistry):old.shutdown()
                app.state.adapter=DplusAdapter()
                app.state.imports.adapter=app.state.adapter
                app.state.archives.adapter=app.state.adapter
                app.state.reviewed_image=None
                app.state.deployment_profile=None
                app.state.dplus_suspended_review=False

            if app.state.dplus_suspended_review and not retained_stopped_image():clear_review()
            pending=app.state.dplus_pending_profile
            app.state.dplus_pending_image=None
            app.state.dplus_pending_profile=None
            try:profile=DeploymentReview.load()
            except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):
                if pending is not None:revoked.update(pending.receipts())
                if app.state.deployment_profile is not None:clear_review(retain_paused=True,reset_intent=pending is not None)
                return
            if pending is not None and pending!=profile:
                revoked.update(pending.receipts())
                # Every previously pending receipt owns only its own
                # operator intent, including direct A-to-B renewals.
                previous=app.state.reviewed_image
                try:app.state.adapter.decide(previous.connection.id,previous.operator,"revoke")
                except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error,SourceDenied,storage.StorageDenied):clear_review()
            old_profile=app.state.deployment_profile
            if profile==old_profile:
                if app.state.dplus_suspended_review:return
                imp=app.state.reviewed_import;img=app.state.reviewed_image
                if (imp is not None and (profile.receipts() if isinstance(imp,ReviewedImports) else {imp.preflight_job,imp.import_job})&revoked
                        or img is not None and img.attempt.receipt in revoked):clear_review()
                return
            if isinstance(app.state.reviewed_import,ReviewedImports) and old_profile is not None:
                from .dplus_multi import MultiReview
                if type(profile) is MultiReview and type(old_profile) is MultiReview:
                    if not profile.ready_since(old_profile):return
                    retained={token for pair in old_profile.entries if pair in profile.entries
                              for token in pair[1].receipts()}
                    revoked.update(old_profile.receipts()-retained)
                    if profile.receipts()&revoked or len(revoked)>=768:
                        clear_review()
                        return
                    try:
                        _,imports,_=profile.compose(db,app.state.adapter,app.state.reviewed_import)
                    except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied,ImportDenied):
                        clear_review()
                        return
                    app.state.imports.adapter=app.state.reviewed_import=imports
                    app.state.deployment_profile=profile
                    return
            if old_profile is not None:
                revoked.update(old_profile.receipts())
                # Keep the paused image adapter only for private renewal.
                # Old import receipts must never reach another admission.
                app.state.reviewed_import=None
                app.state.imports.adapter=app.state.adapter
            previous=app.state.reviewed_image
            # A paused image must preserve the exact registry and old adapter
            # until a fresh independent retained-file review and operator
            # authorization are both available. Never silently rebind it.
            renewing=(previous is not None and profile.image_review is not None
                      and profile.image_review[1].job==previous.attempt.job
                      and profile.image_review[1].receipt!=previous.attempt.receipt)
            try:
                if renewing:
                    if profile.image_review[1].receipt in revoked or len(revoked)>=768:return
                    if not app.state.dplus_suspended_review and previous.used:
                        # Direct renewal is a withdrawal of A too. Revoke
                        # intent even if an operator clicked once before B was
                        # independently observed, then keep the exact private
                        # stopped context for this new pending review.
                        clear_review(retain_paused=True,reset_intent=True)
                        if app.state.reviewed_image is not previous:
                            revoked.update(profile.receipts())
                            return
                    app.state.dplus_pending_profile=profile
                    _,_,fresh=profile.compose(db,app.state.adapter)
                    # The pending adapter describes the new review only, for
                    # the operator to renew intent. It cannot admit any job.
                    try:app.state.reviewed_image=renew_reviewed_image(manager,previous,fresh)
                    except ReviewedImageIntentPending:
                        app.state.dplus_pending_image=fresh
                        app.state.dplus_pending_profile=profile
                        return
                    # The prior import companion receipts cannot be revived
                    # by changing the independent retained-image review.
                    app.state.reviewed_import=None
                    app.state.imports.adapter=app.state.adapter
                    app.state.deployment_profile=profile
                    app.state.dplus_pending_profile=None
                    app.state.dplus_suspended_review=False
                    return
                if profile.image_review is not None and profile.image_review[1].receipt!=profile.image_review[1].job:
                    if app.state.dplus_suspended_review and profile.image_review[1].receipt not in revoked:
                        # A distinct retained-job scope cannot borrow this
                        # suspended registry or leave it indefinitely pinned.
                        revoked.update(profile.receipts())
                        clear_review()
                    return
                if profile.receipts()&revoked or len(revoked)>=768:
                    if old_profile is not None and not app.state.dplus_suspended_review:clear_review()
                    return
                registry,imp,img=profile.compose(db)
                if app.state.deployment_profile is not None:clear_review()
                registry.start()
                app.state.adapter=registry
                app.state.reviewed_import=imp
                app.state.reviewed_image=img
                app.state.imports.adapter=imp or registry
                app.state.archives.adapter=img or registry
                app.state.deployment_profile=profile
                app.state.dplus_suspended_review=False
            except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied,ImportDenied):
                if (not renewing or app.state.dplus_suspended_review) and app.state.deployment_profile is not None:clear_review()
                return

    def active_image_review():
        image=app.state.reviewed_image
        if image is not None and not app.state.dplus_suspended_review and image.attempt.receipt not in app.state.dplus_revoked_receipts:
            return image
        return None

    def require_current_image_review():
        if app.state.reviewed_image is not None and active_image_review() is None:
            raise ImportDenied("Fresh independent retained image review and operator intent required")

    @app.get("/api/setup")
    def setup(request: Request):
        uid=operator(request)
        refresh_c_review()
        refresh_dplus_review()
        with db.connect() as conn:
            roots=[dict(r) for r in conn.execute("SELECT roots.id,label FROM roots JOIN root_grants ON roots.id=root_id WHERE user_id=?",(uid,))]
        labels=managed_usb.locations() if managed else {}
        for r in roots:
            r["label"]=labels.get(r["id"],r["label"])
            try:
                with storage.directory(db,uid,r["id"],[]) as (_,fd):
                    r["available"]=True
                    r["free_bytes"]=os.fstatvfs(fd).f_bavail*os.fstatvfs(fd).f_frsize
                    r["writable_hint"]=os.access(f"/proc/self/fd/{fd}",os.W_OK)
            except (OSError,storage.StorageDenied):
                r["available"]=False
        with db.connect() as conn:
            schema=conn.execute("PRAGMA user_version").fetchone()[0]
            reserved=conn.execute("SELECT COALESCE(SUM(bytes),0) FROM reservations").fetchone()[0]
            floor=conn.execute("SELECT min_free_bytes FROM import_settings WHERE id=1").fetchone()[0]
        for r in roots:
            if r["available"]:r["usable_bytes"]=max(0,r["free_bytes"]-reserved-floor)
        image_review=active_image_review()
        pending_image=app.state.dplus_pending_image
        import_review=app.state.reviewed_import
        return {"mode":mode,"managed_usb":managed,"live_usb":managed,"reason":"Open Connected drives for live status." if managed else "Manual activation is available as a request in Settings. Physical USB access and production workers are not qualified.",
                "roots":roots,"reserved_bytes":reserved,"minimum_free_bytes":floor,"tools":{tool:bool(shutil.which(tool)) for tool in TOOLS},
                "schema":schema,"cpu_count":os.cpu_count(),"memory_bytes":os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE"),
                "synthetic_test":mode=="demo","native_sample":mode=="demo" and bool(shutil.which("xel-fs-reader")),
                "reviewed_c_import":import_review is not None and import_review.operator==uid,
                "reviewed_c_imaging":image_review is not None and image_review.operator==uid,
                "reviewed_c_imaging_pending":pending_image is not None and pending_image.operator==uid,
                "transport":"https" if secure else "loopback development"}

    @app.get("/api/diagnostics")
    def diagnostic_report(request: Request,download: bool=False):
        uid=operator(request)
        data=diagnostics.report(db,uid,mode,secure,app.state.adapter if mode in ("C","D+") else None)
        if managed:managed_usb.diagnostic_snapshot(data,app.state.usb,mode)
        if download:
            return JSONResponse(data,headers={"Content-Disposition":"attachment; filename=xel-diagnostics.json"})
        return data

    @app.get("/api/activation")
    def activation_status(request: Request):
        operator(request)
        return diagnostics.activation(db,mode,app.state.adapter if mode in ("C","D+") else None)

    @app.post("/api/activation")
    def activation_setting(payload: ActivationSetting,request: Request):
        uid=administrator(request)
        return diagnostics.set_activation(db,mode,payload.requested,app.state.adapter if mode in ("C","D+") else None,actor=uid)

    @app.get("/api/folders")
    def folders(request: Request,root: str,parts: str=""):
        uid=operator(request)
        path=parts.split("/") if parts else []
        return {"folders":storage.list_folders(db,uid,root,path)}

    @app.post("/api/folders",status_code=201)
    def folder(payload: Folder,request: Request):
        uid=operator(request)
        storage.create_folder(db,uid,payload.root,payload.parts,payload.name)
        return {"created":True}

    @app.post("/api/folder-requests",status_code=201)
    def request_folder(payload: AccessRequest,request: Request):
        uid=operator(request)
        with db.connect() as conn:
            conn.execute("INSERT INTO folder_requests(user_id,requested,created) VALUES (?,?,?)",(uid,payload.path,time.time()))
        return {"status":"Awaiting administrator review"}

    @app.get("/api/destination-access")
    def destination_requests(request: Request):
        return destination_access.overview(db,operator(request))

    @app.post("/api/destination-access/review")
    def review_destination(payload: DestinationReview,request: Request):
        destination_access.decide(db,operator(request),payload.request_id,payload.decision,payload.root)
        return {"reviewed":True}

    @app.post("/api/destination-access/revoke")
    def revoke_destination(payload: DestinationRevoke,request: Request):
        destination_access.revoke(db,operator(request),payload.user_id,payload.root)
        return {"revoked":True}

    @app.post("/api/demo/native-source",status_code=201)
    def native_source(request: Request):
        operator(request)
        if mode!="demo":raise SourceDenied("Native sample is available only in demo mode")
        c=app.state.adapter.attach_native()
        return {"connection":c.id}

    @app.get("/api/sources")
    def sources(request: Request):
        uid=operator(request)
        refresh_c_review()
        refresh_dplus_review()
        adapter=app.state.adapter
        if isinstance(adapter,CAdapter):
            observations=adapter.sources(uid)
            reviewed=app.state.reviewed_import
            if reviewed is not None and reviewed.operator==uid:
                for source in observations:
                    route = reviewed.routes.get(source["id"]) if isinstance(reviewed, ReviewedImports) else reviewed
                    if route is None or source["id"] != route.connection.id:
                        continue
                    source["reviewed_c_import"] = True
                    if route.automatic_parent:
                        with db.connect() as conn:
                            if route.automatic_owner is not None or conn.execute(
                                    "SELECT 1 FROM jobs WHERE id=? AND user_id=? AND state IN ('queued','running')",
                                    (route.import_job,uid)).fetchone():
                                source["automatic_continuation"] = True
                    # A display hint only. The queue still checks the exact
                    # connection, operator, destination, selection and grant.
                    if source["authorization"] == "once":
                        try:
                            grant = storage.granted_root(db, uid, route.root)
                        except storage.StorageDenied:
                            continue
                        if route.grant is None or route.grant == grant:
                            source["reviewed_folder"] = route.name
                            if not route.preflight_used and not route.automatic_parent:
                                from .direct_recovery import recovery_folder
                                scan_folder=recovery_folder(route)
                                if scan_folder:source["direct_scan"]=scan_folder
            active=active_image_review()
            image=active or app.state.dplus_pending_image
            if image is not None and image.operator==uid:
                for source in observations:
                    if source["id"]==image.connection.id:
                        source["reviewed_c_imaging"]=active is not None
                        source["reviewed_c_imaging_pending"]=active is None
                        source["reviewed_capture_domain"]=image.attempt.domain
                        source["reviewed_retry_budget"]=image.reviewed_retries
                        source["reviewed_resume_job"]=image.attempt.job if image.attempt.receipt!=image.attempt.job else None
            return {"sources":observations,"live_usb":False,"candidate_only":True,"inventory":adapter.summary(refresh=False)}
        return {"sources":[{**asdict(c),**adapter.describe(c.id,uid)} for c in adapter.discover()],"live_usb":False,"candidate_only":False}
    
    @app.post("/api/sources/decision")
    def source_decision(payload: SourceAction,request: Request):
        uid=operator(request)
        # Revocation must not wait behind a synchronous inventory/preview
        # holding review_lock. Use one registry snapshot for the decision.
        if mode!="D+" or payload.decision!="once":
            adapter=app.state.adapter
            adapter.decide(payload.connection,uid,payload.decision)
            return adapter.describe(payload.connection,uid)
        with review_lock,app.state.jobs.lock:
            manager=app.state.jobs
            # No other job can start or profile refresh be deferred between
            # sampling a pending review and recording renewed intent.
            refresh_dplus_review()
            prior=app.state.reviewed_image
            if (app.state.dplus_suspended_review or app.state.dplus_pending_profile is not None
                    or prior is not None and prior.attempt.receipt in app.state.dplus_revoked_receipts):
                pending=app.state.dplus_pending_image
                if (pending is None or (pending.operator,pending.connection.id)!=(uid,payload.connection)
                        or manager.active or manager.preview_source or manager.preview_image or manager.scanning or manager.stopping):
                    raise SourceDenied("Fresh independent retained image review required")
                with db.connect() as conn:
                    if conn.execute("SELECT 1 FROM jobs WHERE state IN ('queued','running') LIMIT 1").fetchone():
                        raise SourceDenied("Finish active work before renewing retained review")
            adapter=app.state.adapter
            adapter.decide(payload.connection,uid,payload.decision)
            return adapter.describe(payload.connection,uid)

    @app.post("/api/sources/release")
    def source_release(payload: ResumeRequest,request: Request):
        operator(request)
        app.state.adapter.release(payload.connection)
        return {"released":True,"note":"Synthetic source released"}

    @app.post("/api/demo/reconnect")
    def reconnect(payload: ResumeRequest,request: Request):
        operator(request)
        if mode!="demo" or payload.connection not in ("fixture-a","fixture-b"):
            raise HTTPException(409,"Only built-in synthetic sources may be reconnected")
        adapter=app.state.adapter
        port,label=("demo-1","Sample USB A") if payload.connection=="fixture-a" else ("demo-2","Sample USB B")
        for c in adapter.discover():
            if c.port==port:
                raise HTTPException(409,"Release the currently connected sample first")
        c=adapter.attach(port,payload.connection,label)
        return {"source":c.id}
    
    @app.get("/api/sources/{connection}/inventory")
    def source_inventory(connection: str,request: Request):
        uid=operator(request)
        return app.state.imports.inventory(uid,connection)

    @app.get("/api/device-history")
    def device_history(request: Request):
        uid=operator(request)
        connected={c.id for c in app.state.adapter.discover()}
        with db.connect() as conn:
            rows=conn.execute("""SELECT connections.id,connections.medium_id,connections.port,connections.attached,
                        COALESCE(device_labels.label,devices.label) AS label,devices.model,devices.serial,connection_details.device_id,
                        connection_details.reliable,connection_details.fingerprint
                        FROM connections JOIN connection_details ON connections.id=connection_details.connection_id
                        JOIN devices ON connection_details.device_id=devices.id
                        LEFT JOIN device_labels ON device_labels.device_id=devices.id AND device_labels.user_id=?
                        WHERE connections.attached=1 OR connections.id IN
                        (SELECT connection_id FROM source_events WHERE user_id=?)
                        OR connections.id IN(SELECT connection_id FROM jobs WHERE user_id=?)
                        ORDER BY connections.rowid DESC LIMIT 200""",(uid,uid,uid))
            result=[]
            for row in rows:
                d=dict(row);d["connected"]=d["id"] in connected
                d["events"]=[dict(e) for e in conn.execute(
                    "SELECT kind,created FROM source_events WHERE connection_id=? AND (user_id=? OR user_id IS NULL) ORDER BY id",(d["id"],uid))]
                d["jobs"]=[dict(j) for j in conn.execute(
                    "SELECT id,state,operation FROM jobs WHERE user_id=? AND connection_id=?",(uid,d["id"]))]
                result.append(d)
        return {"connections":result}

    @app.post("/api/device-label")
    def device_label(payload: SourceLabel,request: Request):
        uid=operator(request)
        label=payload.label.strip()
        if not label or any(not ch.isprintable() for ch in label):
            raise HTTPException(422,"Enter a printable label of 1 to 100 characters")
        with db.connect() as conn:
            row=conn.execute("""SELECT d.device_id FROM connection_details d JOIN connections c ON d.connection_id=c.id
                WHERE c.id=? AND (c.attached=1 OR c.id IN (SELECT connection_id FROM source_events WHERE user_id=?)
                OR c.id IN (SELECT connection_id FROM jobs WHERE user_id=?))""",(payload.connection,uid,uid)).fetchone()
            if row is None:
                raise SourceDenied("Unknown device registry entry")
            conn.execute("""INSERT INTO device_labels(user_id,device_id,label) VALUES(?,?,?)
                ON CONFLICT(user_id,device_id) DO UPDATE SET label=excluded.label""",(uid,row[0],label))
            conn.execute("INSERT INTO source_events(connection_id,user_id,kind,detail,created) VALUES(?,?,?,?,?)",
                         (payload.connection,uid,"label-updated","Private reader label updated",time.time()))
        return {"label":label}

    @app.get("/api/import-settings")
    def import_settings(request: Request):
        operator(request)
        with db.connect() as conn:
            return dict(conn.execute("SELECT min_free_bytes FROM import_settings WHERE id=1").fetchone())

    @app.post("/api/import-settings")
    def set_import_settings(payload: SpaceSetting,request: Request):
        from .db import record_settings_change
        uid=administrator(request)
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            before=dict(conn.execute("SELECT min_free_bytes FROM import_settings WHERE id=1").fetchone())
            conn.execute("UPDATE import_settings SET min_free_bytes=? WHERE id=1",(payload.min_free_bytes,))
            record_settings_change(conn,uid,"space",before,{"min_free_bytes":payload.min_free_bytes})
        return {"min_free_bytes":payload.min_free_bytes}

    @app.post("/api/recovery/connected",status_code=202)
    def scan_connected(payload: DirectScan,request: Request):
        from .direct_recovery import submit
        uid=operator(request)
        with review_lock:
            refresh_c_review()
            refresh_dplus_review()
            return {"job":submit(app.state.imports,uid,payload,start_options=schedule(payload))}

    @app.post("/api/imports/preflight")
    def import_preflight(payload: ImportRequest,request: Request):
        uid=operator(request)
        with review_lock:
            refresh_c_review()
            refresh_dplus_review()
            reviewed=app.state.reviewed_import
            if reviewed is not None:
                reviewed.bind_preview_scope(payload.connection,uid,payload.root,payload.parts,payload.name)
                route=reviewed.choose(payload.connection) if isinstance(reviewed,ReviewedImports) else reviewed
                route.check_start_time(schedule(payload)["not_before"])
            result=app.state.imports.preview(uid,payload.connection,payload.root,payload.parts,payload.name,payload.selection)
            if reviewed is not None and result.get('plan_id'):
                route.preview_start=(payload.local_time,payload.timezone)
            return result

    @app.post("/api/imports/inventory")
    def reviewed_inventory(payload: InventoryRequest,request: Request):
        uid=operator(request)
        with review_lock:
            refresh_c_review()
            refresh_dplus_review()
            reviewed=app.state.reviewed_import
            if reviewed is None:raise ImportDenied("Disposable reviewed import unavailable")
            adapter=reviewed.choose(payload.connection) if isinstance(reviewed,ReviewedImports) else reviewed
            if payload.window is not None and (payload.cursor is not None or payload.page_size!=256):
                raise ImportDenied('Invalid browser page')
            if payload.cursor is not None or payload.window is not None:
                if payload.page_size is None:raise ImportDenied('Page size required with cursor')
                adapter.validate_request(payload.connection,uid,payload.root,payload.parts,payload.name)
            else:
                adapter.bind_preview_scope(payload.connection,uid,payload.root,payload.parts,payload.name)
            if payload.page_size is not None:
                return app.state.imports.inventory_page(uid,payload.connection,payload.page_size,payload.cursor,payload.window)
            return app.state.imports.inventory(uid,payload.connection)

    def schedule(payload):
        return {"not_before":schedule_time(payload.local_time,payload.timezone),
                "local_time":payload.local_time,"timezone":payload.timezone}

    @app.post("/api/imports",status_code=202)
    def import_start(payload: ImportStartRequest,request: Request):
        uid=operator(request)
        with review_lock:
            if payload.plan_id is not None:
                receipt=review_receipt(payload.plan_id,uid,payload.connection,payload.root,
                                       payload.parts,payload.name,payload.selection,payload.local_time,payload.timezone)
                with db.connect() as conn:
                    prior=conn.execute('''SELECT j.id,ctl.job_id FROM jobs j JOIN events e ON e.job_id=j.id
                        LEFT JOIN job_controls ctl ON ctl.job_id=j.id WHERE j.user_id=? AND j.connection_id=? AND j.root_id=? AND j.operation='import'
                        AND e.kind='reviewed-plan' AND e.detail=? LIMIT 2''',
                        (uid,payload.connection,payload.root,receipt)).fetchall()
                if len(prior)>1:raise ImportDenied("Ambiguous import receipt")
                if prior:
                    if prior[0][1] is None:raise ImportDenied("Job registration incomplete. Check the report.")
                    return {"job":prior[0][0]}
            refresh_c_review()
            refresh_dplus_review()
            opts=schedule(payload)
            reviewed=app.state.reviewed_import
            job_id=None
            plan=payload.plan_id
            if reviewed is not None:
                job_id=reviewed.reviewed_job_for(payload.connection,uid,payload.root,payload.parts,payload.name,payload.selection)
                route=reviewed.choose(payload.connection) if isinstance(reviewed,ReviewedImports) else reviewed
                # A legacy start still needs the latest live preview on this
                # exact route and goes through the same atomic registration.
                plan=route.require_plan(plan)
                if route.preview_start!=(payload.local_time,payload.timezone):
                    raise ImportDenied("Start time changed. Preview the import again.")
                route.check_start_time(opts["not_before"])
            elif plan is not None:raise ImportDenied("Reviewed plan unavailable. Preview again.")
            job=app.state.imports.prepare(uid,payload.connection,payload.root,payload.parts,payload.name,payload.selection,
                                          reviewed_job=job_id,reviewed_plan=plan,start_options=opts if plan and opts["not_before"] is not None else None)
            if plan is None:app.state.imports.submit(job,**opts)
            return {"job":job}

    @app.get("/api/imports/{job}")
    def import_report(job: str,request: Request,offset: int=0):
        return app.state.imports.report(operator(request),job,offset)

    @app.post("/api/imports/{job}/resume",status_code=202)
    def import_resume(job: str,payload: ResumeRequest,request: Request):
        uid=operator(request)
        if app.state.reviewed_import is not None:
            raise ImportDenied("Disposable reviewed imports require a fresh review after interruption")
        with app.state.jobs.lock:
            row=app.state.imports._owned(uid,job)
            if row["state"] in ("queued","running") and row["connection_id"]==payload.connection:return {"job":job}
            if job in app.state.jobs.active:raise ImportDenied("Worker is still releasing its source; retry shortly")
            app.state.imports.resume(uid,job,payload.connection)
            app.state.imports.submit(job)
        return {"job":job}


    def image_review_scope(payload,uid):
        require_current_image_review()
        reviewed=app.state.reviewed_image
        if reviewed is None:
            if payload.capture_domain is not None:raise ImportDenied("Selected acquisition requires independent review")
            return None
        if payload.local_time is not None or payload.timezone is not None:
            raise ImportDenied("Start imaging during the current drive approval")
        if payload.chain is not None and (payload.chain!="metadata" or payload.capture_domain is not None):
            raise ImportDenied("Automatic metadata recovery needs a complete disk image")
        reviewed.bind_preview_scope(payload.connection,uid,payload.root,payload.parts,payload.name,
                                    payload.retries,payload.capture_domain)
        return reviewed

    @app.post("/api/images/preflight")
    def image_preview(payload: ImageRequest,request: Request):
        uid=operator(request)
        with review_lock:
            refresh_dplus_review()
            reviewed=image_review_scope(payload,uid)
            result=app.state.archives.preview(uid,payload.connection,payload.root,payload.parts,payload.name,
                                             reviewed_job=reviewed.attempt.job if reviewed else None)
            if reviewed is not None:reviewed.record_preview(payload.retries,payload.capture_domain,payload.chain)
            return result

    @app.post("/api/images",status_code=202)
    def image_start(payload: ImageRequest,request: Request):
        uid=operator(request)
        with review_lock:
            refresh_dplus_review()
            engine=app.state.archives
            reviewed=image_review_scope(payload,uid);opts=schedule(payload)
            j=engine.prepare(uid,payload.connection,payload.root,payload.parts,payload.name,payload.retries,payload.chain,
                             reviewed_job=reviewed.attempt.job if reviewed else None)
            engine.submit(j,**opts)
            return {"job":j,"image":j}

    @app.get("/api/images")
    def image_library(request: Request,q: str=""):
        return {"images":app.state.archives.library(operator(request),q)}

    @app.post("/api/images/register",status_code=201)
    def image_register(payload: RegisterImage,request: Request):
        if any(len(tag)>80 for tag in payload.tags):raise ImportDenied("Tags must be at most 80 characters")
        j=app.state.archives.register(operator(request),payload.root,payload.parts,payload.filename,payload.label,payload.tags,payload.sector)
        return {"image":j}

    @app.post("/api/images/register-job",status_code=202)
    def image_register_job(payload: RegisterImage,request: Request):
        if any(len(tag)>80 for tag in payload.tags):raise ImportDenied("Tags must be at most 80 characters")
        engine=app.state.archives
        job,image=engine.queue_register(operator(request),payload.root,payload.parts,payload.filename,payload.label,payload.tags,payload.sector)
        engine.submit(job)
        return {"job":job,"image":image}

    @app.post("/api/images/{j}/verify-job",status_code=202)
    def image_verify_job(j: str,request: Request):
        engine=app.state.archives
        job=engine.queue_verify(operator(request),j)
        engine.submit(job)
        return {"job":job,"image":j}

    @app.post("/api/images/{j}/tags")
    def image_tags(j: str,payload: Tags,request: Request):
        if any(len(tag)>80 for tag in payload.tags):raise ImportDenied("Tags must be at most 80 characters")
        app.state.archives.tag(operator(request),j,payload.tags)
        return {"saved":True}

    def image_preview_slot(uid,j,*,media=False):
        from .native_reader import MAX_IMAGE
        record=app.state.archives.image(uid,j)
        storage.granted_root(db,uid,record["root_id"])
        if managed or record["size"]>MAX_IMAGE:
            return app.state.jobs.large_preview(j)
        # Keep the existing small-image guard. Large images own independent
        # reservations and private per-request media workers.
        return preview_lock if media else contextlib.nullcontext()

    @app.post("/api/images/{j}/search/{action}")
    def search(j: str, action: str, request: Request, payload: SearchOptions | None = None, page: int = 0):
        if action not in ("start","pause","status","start-native-whole","start-native-free","start-unearth"):
            raise HTTPException(400,"Unknown search action")
        return app.state.scans.request(operator(request),j,action,page=page,**(payload.model_dump() if payload else {}))

    preview_lock = threading.Lock()

    @app.post("/api/images/{j}/preview")
    def preview_file(j: str, payload: FilePreview, request: Request):
        uid=operator(request)
        with image_preview_slot(uid,j,media=True):
            return recovery_scan.preview(app.state.archives,uid,j,payload.mode,payload.entry,payload.offset)

    @app.post("/api/images/{j}/media-preview")
    def preview_media(j: str,payload:MediaPreview,request:Request):
        uid=operator(request)
        with image_preview_slot(uid,j,media=True):
            refresh_catalog(uid,j,slot=False)
            record=recovery_catalog.entry(db,uid,j,payload.entry)
            image=app.state.archives.image(uid,j);grant=json.dumps(storage.granted_root(db,uid,image["root_id"]),sort_keys=True)
            binding=(image["hash"],image["root_id"])
            result=recovery_scan.preview(app.state.archives,uid,j,payload.mode,payload.entry,0)
            data=base64.b64decode(result["data"],validate=True)
            if result["bytes"]!=len(data):raise ImportDenied("Bounded media preview requires the complete saved file")
            def authorized():
                try:
                    current=app.state.archives.image(uid,j)
                    with db.connect() as conn:storage.require_grant_snapshot(conn,uid,current["root_id"],grant)
                    return (current["hash"],current["root_id"])==binding
                except Exception:return False
            output=media_preview.generate(data,record["name"],authorized)
            if not authorized():raise ImportDenied("Saved image access changed during media preview")
            return output

    def refresh_catalog(uid,j,*,slot=True):
        image=app.state.archives.image(uid,j)
        with db.connect() as conn:
            scan=conn.execute("SELECT updated FROM recovery_scans WHERE image_id=? AND digest=?",(j,image["hash"])).fetchone()
        source_key=hashlib.sha256(json.dumps([image["hash"],scan[0] if scan else None],separators=(",",":")).encode()).hexdigest()
        if recovery_catalog.fresh(db,uid,j,source_key):return
        with (image_preview_slot(uid,j) if slot else contextlib.nullcontext()):
            inspected=app.state.archives.inspect(uid,j)
        checkpoint=recovery_scan.load(app.state.archives,image)
        signature=checkpoint["entries"]
        entries={entry["id"]:entry for entry in inspected.get("entries",[])}
        entries.update({entry["id"]:entry for entry in signature})
        ordered=[entries[key] for key in sorted(entries)]
        revision=hashlib.sha256(json.dumps(ordered,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
        state={"entries":ordered}
        if checkpoint.get("paged"):
            state.update(scan_digest=image["hash"],scan_count=checkpoint["total"])
            revision=hashlib.sha256((revision+source_key).encode()).hexdigest()
        recovery_catalog.replace(db,uid,j,revision,state,source_key)

    @app.get("/api/images/{j}/catalog")
    def catalog_search(j:str,request:Request,q:str="",types:str="",deleted:bool|None=None,
                       reconstructed:bool|None=None,min_bytes:int|None=None,max_bytes:int|None=None,
                       modified_after:int|None=None,path:str="",limit:int=50,offset:int=0):
        uid=operator(request);refresh_catalog(uid,j)
        return recovery_catalog.search(db,uid,j,query=q,types=[x for x in types.split(",") if x],deleted=deleted,
            reconstructed=reconstructed,min_bytes=min_bytes,max_bytes=max_bytes,modified_after=modified_after,
            path=path,limit=limit,offset=offset)

    @app.get("/api/images/{j}/catalog/sessions")
    def catalog_sessions(j:str,request:Request):
        return {"sessions":recovery_catalog.sessions(db,operator(request),j)}

    @app.post("/api/images/{j}/catalog/sessions",status_code=201)
    def catalog_session_save(j:str,payload:CatalogSession,request:Request):
        return {"session":recovery_catalog.save_session(db,operator(request),j,payload.name,payload.query)}

    @app.post("/api/images/{j}/catalog/sessions/delete")
    def catalog_session_delete(j:str,payload:CatalogSessionDelete,request:Request):
        uid=operator(request);recovery_catalog.delete_session(db,uid,j,payload.session)
        return {"deleted":True}

    @app.post("/api/images/{j}/discover")
    def image_discover(j: str,request: Request):
        uid=operator(request)
        return recovery_scan.discover_layout(app.state.archives,app.state.jobs,uid,app.state.archives.image(uid,j))

    @app.get("/api/images/{j}/inspect")
    def image_inspect(j: str,request: Request):
        uid=operator(request)
        with image_preview_slot(uid,j):return app.state.archives.inspect(uid,j,browse=request.query_params.get('browse')=='1')

    @app.post("/api/images/{j}/verify")
    def image_verify(j: str,request: Request):
        return app.state.archives.verify(operator(request),j)

    @app.post("/api/images/{j}/compare")
    def image_compare(j: str,payload: CompareImage,request: Request):
        uid=operator(request)
        with review_lock:
            refresh_dplus_review()
            require_current_image_review()
            with app.state.jobs.lock:
                if app.state.jobs.active:raise ImportDenied("Wait for active work before comparing an original source")
                return app.state.archives.compare(uid,j,payload.connection,payload.confirmed)

    @app.post("/api/images/{j}/stop")
    def image_stop(j: str,request: Request):
        return app.state.jobs.action(operator(request),j,"pause")

    @app.post("/api/images/{j}/resume",status_code=202)
    def image_resume(j: str,payload: ImageResume,request: Request):
        uid=operator(request)
        with review_lock:
            refresh_c_review()
            refresh_dplus_review()
            engine=app.state.archives
            with app.state.jobs.lock:
                row=engine.image(uid,j);task=engine._task(j)
                # The managed archive has no sample source picker. Reuse only
                # this job's binding. resume() still checks the live grant,
                # source geometry, fingerprint, map and destination.
                connection=payload.connection
                retries=payload.retries
                if managed and not connection and app.state.reviewed_image is None:
                    connection=task["connection_id"]
                    retries=row["retries"]
                if task["state"] in ("queued","running") and task["connection_id"]==connection and row["retries"]==retries:return {"job":j}
                if j in app.state.jobs.active:raise ImportDenied("Worker is still releasing its source; retry shortly")
                require_current_image_review()
                reviewed=app.state.reviewed_image
                if reviewed is not None:
                    if reviewed.attempt.job!=j or reviewed.attempt.receipt==j:
                        raise ImportDenied("Fresh independent retained image review required")
                    reviewed.bind_preview_scope(payload.connection,uid,task["root_id"],json.loads(task["parent_parts"]),
                                                task["name"],payload.retries,reviewed.attempt.domain)
                engine.resume(uid,j,connection,retries,
                              reviewed_attempt=reviewed.attempt.receipt if reviewed else None)
                engine.submit(j)
            return {"job":j}

    @app.post("/api/images/{j}/recover",status_code=202)
    def image_recover(j: str,payload: RecoverImage,request: Request):
        engine=app.state.archives
        opts=schedule(payload)
        uid=operator(request)
        with (contextlib.nullcontext() if payload.mode=="carve" else image_preview_slot(uid,j)):
            k=engine.prepare_recovery(uid,j,payload.root,payload.parts,payload.name,payload.mode,
                                      payload.selection,payload.types,payload.free_only)
        engine.submit(k,**opts)
        return {"job":k}

    @app.post("/api/images/{j}/continue-chain",status_code=202)
    def image_chain(j: str,request: Request):
        uid=operator(request)
        with image_preview_slot(uid,j):return {"job":app.state.archives.continue_chain(uid,j)}

    @app.get("/api/archive-jobs/{j}")
    def image_report(j: str,request: Request):
        return app.state.archives.report(operator(request),j)

    @app.get("/api/history/search")
    def history_search(request:Request,q:str="",states:str="",operations:str="",limit:int=50,offset:int=0):
        return recovery_catalog.history(db,operator(request),query=q,states=[x for x in states.split(",") if x],
                                        operations=[x for x in operations.split(",") if x],limit=limit,offset=offset)

    @app.get("/api/notifications")
    def notification_list(request:Request,unread:bool=True):
        return {"notifications":recovery_catalog.notifications(db,operator(request),unread=unread)}

    @app.post("/api/notifications/ack")
    def notification_ack(payload:NotificationAck,request:Request):
        recovery_catalog.acknowledge(db,operator(request),payload.notifications);return {"saved":True}

    # Resource requests live only for this process. A new boot cannot replay
    # a previous resize. Only the signed TrueNAS inventory supplies VM identity.
    app.state.vm_request=None
    app.state.vm_growth=False

    def resource_status():
        data=performance.describe(db)
        if managed and os.environ.get('XEL_HOST_CAPACITY'):
            data['physical']=json.loads(os.environ['XEL_HOST_CAPACITY'])[2]
        if managed and os.environ.get('XEL_VM_BUDGET'):
            cpu,ram=json.loads(os.environ['XEL_VM_BUDGET'])
            data['guest']=dict(cpu=cpu,ram_gib=ram,physical=data.get('physical'))
        with app.state.jobs.lock:
            jobs=app.state.jobs
            data["active_jobs"]=len(jobs.active)+len(jobs.usb_active)
            data["active_large_previews"]=sum(not key.startswith("usb:") for key in jobs.preview_images)
            data["active_source_previews"]=int(jobs.preview_source is not None)
            if managed:
                data['active_source_previews']+=len(app.state.usb.views)
                host=getattr(app.state,'vm_state',{})
                data['vm']=host.get('vm')
                data['vm_feedback']=feedback=host.get('feedback') or {}
                pending=app.state.vm_request
                if pending and pending['id']==feedback.get('id'):
                    app.state.vm_request=None
                data['vm_request']=app.state.vm_request
                if not data['pending']:app.state.vm_growth=False
                data['vm_growth']=app.state.vm_growth
        data["slot_change_pending"]=data["active_jobs"]+data["active_large_previews"]+data["active_source_previews"]>data["effective_slots"]
        return data

    @app.get("/api/performance")
    def performance_status(request: Request):
        operator(request)
        return resource_status()

    @app.post("/api/performance/vm")
    def vm_save(payload: VMPlan,request:Request):
        administrator(request)
        if not managed or (mode!='C' and not os.getenv('XEL_COMBINED')):
            raise ImportDenied('This setup uses no Xel virtual machine.')
        with app.state.jobs.lock:
            data=resource_status()
            vm=data.get('vm')
            plan=payload.model_dump()
            if not vm or vm!=plan['before']:
                raise ImportDenied('VM settings changed or are unavailable. Review the current values.')
            target=plan['after']
            if vm==target:raise ImportDenied('The VM already has these settings.')
            def processors(v):return v['vcpus']*v['threads']*v['cores']
            if mode=='C':
                p=data['requested']
                if not data.get('guest'):raise ImportDenied('Waiting for VM memory details.')
                overhead=max(0,vm['memory']-int(data['guest']['ram_gib']*1024))
                if processors(target)<p['cpu'] or target['memory']-overhead<p['ram_gib']*1024:
                    raise ImportDenied('Lower app limits first or allow enough VM memory for the guest system.')
            elif target['memory']/1024+data['requested']['ram_gib']>data['maximum']['ram_gib']+vm['memory']/1024:
                raise ImportDenied('Reader VM and Xel memory exceed this server’s capacity.')
            app.state.vm_request=dict(plan,id=uuid.uuid4().hex)
        return resource_status()

    @app.post("/api/performance")
    def performance_save(payload: PerformanceSetting,request: Request):
        from .db import record_settings_change
        uid=administrator(request)
        values=payload.model_dump()
        if managed and "deep_slots" not in payload.model_fields_set:values["deep_slots"]=values["slots"]
        try:data=performance.validate(values,performance.limits())
        except ValueError as exc:raise ImportDenied(str(exc))
        with app.state.jobs.lock,db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            before=dict(conn.execute("SELECT profile,cpu,ram_gib,slots,deep_slots,priority,rate_mib FROM performance WHERE id=1").fetchone())
            if managed:
                kernel=performance.limits()
                current=kernel['memory_bytes']
                if current and data['ram_gib']*2**30<current:
                    if app.state.jobs.active or app.state.jobs.usb_active or app.state.jobs.preview_active:
                        raise ImportDenied("Finish active transfers before reducing RAM.")
                    used=(kernel['memory_used'] or 0)-(kernel.get('reclaimable_cache') or 0)
                    if used>data['ram_gib']*2**30:
                        raise ImportDenied("Choose more RAM than the app is currently using.")
            conn.execute("""UPDATE performance SET profile=:profile,cpu=:cpu,ram_gib=:ram_gib,slots=:slots,
                          deep_slots=:deep_slots,priority=:priority,rate_mib=:rate_mib WHERE id=1""",data)
            record_settings_change(conn,uid,"performance",before,data)
        if managed:
            # Apply live limits inside a C guest. An increase past its current
            # capacity must come from a fresh operator request, never just boot.
            with app.state.jobs.lock:
                performance.request_limits(db)
                app.state.vm_growth=mode=='C'
        app.state.jobs.wake.set()
        return resource_status()

    @app.get("/api/jobs")
    def jobs(request: Request):
        uid=operator(request)
        now=time.time()
        with db.connect() as conn:
            rows=conn.execute("""SELECT jobs.id,jobs.operation,jobs.state,jobs.detail,jobs.created,jobs.connection_id,
                jobs.root_id,jobs.relative_path,COALESCE(media.label,saved.label) AS source_label,connections.port AS source_port,
                CASE WHEN jobs.operation='image' AND archive_tasks.selection IS NOT NULL AND archive_tasks.selection<>'null' THEN json_extract(archive_tasks.selection,'$[1]')
                     WHEN jobs.operation='recovery' THEN archive_tasks.payload_bytes
                     ELSE COALESCE(imports.estimated_bytes,images.size,saved.size) END AS estimated_bytes,
                COALESCE(imports.bytes_verified,archive_tasks.bytes_done) AS bytes_verified,
                job_controls.started,job_controls.finished,job_controls.request,job_controls.not_before,
                job_controls.local_time,job_controls.timezone,job_controls.queue_reason,job_controls.stage,
                job_controls.progress_at,job_controls.speed,job_controls.progress_bytes,archive_tasks.mode,
                images.engine AS image_engine,native_checkpoints.publish_state AS map_publication,
                (SELECT COUNT(*) FROM import_issues WHERE import_issues.job_id=jobs.id AND severity='error')+
                (SELECT COUNT(*) FROM image_ranges WHERE image_id=jobs.id AND status='-') AS errors
                FROM jobs LEFT JOIN imports ON jobs.id=imports.job_id LEFT JOIN archive_tasks ON jobs.id=archive_tasks.job_id
                LEFT JOIN images ON jobs.id=images.job_id LEFT JOIN images saved ON saved.id=archive_tasks.image_id LEFT JOIN job_controls ON jobs.id=job_controls.job_id
                LEFT JOIN connections ON jobs.connection_id=connections.id LEFT JOIN media ON connections.medium_id=media.id
                LEFT JOIN native_checkpoints ON native_checkpoints.image_id=images.id
                WHERE jobs.user_id=? AND jobs.root_id IN(SELECT root_id FROM root_grants WHERE user_id=?)
                AND jobs.root_id NOT IN(SELECT root_id FROM root_review)
                AND (saved.id IS NULL OR (saved.root_id IN(SELECT root_id FROM root_grants WHERE user_id=jobs.user_id)
                     AND saved.root_id NOT IN(SELECT root_id FROM root_review)))
                ORDER BY CASE WHEN jobs.state IN ('running','queued') THEN 0 ELSE 1 END,
                CASE WHEN jobs.state IN ('running','queued') THEN job_controls.queue_order END,jobs.created DESC"""+('' if managed else ' LIMIT 200'),(uid,uid))
            result=[]
            for row in rows:
                d=dict(row)
                d["destination"]=report_path(d.pop("relative_path"),legacy_sample=d["operation"]=="sample")
                d["elapsed_seconds"]=max(0,(d["finished"] or now)-d["started"]) if d["started"] else None
                if d["state"]!="running" or not d["progress_at"] or now-d["progress_at"]>5:d["speed"]=None
                # Work units are not interchangeable with physical device I/O.
                d["work_label"]={"image":"rescued","register":"hashed","verify":"hashed","import":"verified","recovery":"verified output"}.get(d["operation"],"processed")
                if d["operation"]=="image" and d["image_engine"] in NATIVE_ENGINES:
                    # Cheap queue snapshot; detailed report validates the actual map.
                    d["work_label"]="journaled readable"
                    if d["map_publication"]!="committed" and d["bytes_verified"]:
                        d["bytes_verified"]=None;d["errors"]=None
                    if d["map_publication"]=="pending":
                        d["bytes_verified"]=None;d["errors"]=None
                    # Checkpoint rate is not a continuous source throughput measurement.
                    d["speed"]=None
                if d['operation']=='direct':
                    d['work_label']='saved candidate bytes'
                    if d['state']=='interrupted':
                        from .auto_resume import waiting
                        if waiting(conn,d['id']):d['automatic_continuation']=True
                    d['bytes_verified']=conn.execute('SELECT COALESCE(SUM(bytes),0) FROM manifests WHERE job_id=? AND verified=1',(d['id'],)).fetchone()[0]
                d["work_bytes"]=d["bytes_verified"]
                if d['operation']=='import':
                    from .db import reviewed_import_history
                    if reviewed_import_history(conn,d['id']):d['reviewed_import']=True
                    if d['state']=='interrupted':
                        from .auto_resume import waiting
                        if waiting(conn,d['id']):d['automatic_continuation']=True
                if d['state']=='running' and d['operation']=='import':
                    from .manifest_store import publication_progress
                    mounted=publication_progress(conn,uid,d['id'])
                    if mounted is not None:
                        d['mounted_progress']=mounted
                        d['work_bytes']=mounted['bytes']
                        d['work_label']='published'
                        d['speed']=None
                        if d['stage']=='copying and verifying mounted files' and mounted['pending']:
                            d['stage']='verifying and publishing mounted files'
                d["eta_seconds"]=None
                if (d["state"]=="running" and d["operation"] in ("register","verify") and d["stage"]=="hashing saved image"
                    and d["speed"] and d["speed"]>0 and d["estimated_bytes"] is not None and d["work_bytes"] is not None):
                    # Only an estimated remaining hash phase, never end-to-end.
                    d["eta_seconds"]=max(0,d["estimated_bytes"]-d["work_bytes"])/d["speed"]
                d["native_io"]=telemetry.snapshot(d["id"])
                d["alert"]=(("Reviewed scope complete" if d["operation"]=="image" else "Verified completion") if d["state"]=="completed" else
                    "Partial or failed: review report" if d["state"]=="failed" else
                    "Review required: "+d["detail"] if d["state"]=="interrupted" else
                    "Cancelled; retained output" if d["state"]=="cancelled" else d["queue_reason"])
                if d["operation"]=="direct" and d["state"]=="completed":d["alert"]=d["detail"]
                result.append(d)
            return result

    @app.post("/api/jobs/{j}/action")
    def job_action(j: str,payload: JobAction,request: Request):
        return app.state.jobs.action(operator(request),j,payload.action)

    def owned_job(uid,j):
        with db.connect() as conn:
            row=conn.execute("SELECT * FROM jobs WHERE id=? AND user_id=?",(j,uid)).fetchone()
        if not row:raise ImportDenied("Unknown or unauthorized job")
        storage.granted_root(db,uid,row["root_id"])
        return dict(row)

    @app.post("/api/jobs/{j}/retry",status_code=202)
    def job_retry(j: str,payload: RetryJob,request: Request):
        uid=operator(request)
        row=owned_job(uid,j)
        if row["state"] not in ("interrupted","failed","cancelled"):raise ImportDenied("Retry requires an unsuccessful terminal job")
        imports=app.state.imports;archives=app.state.archives
        if row["operation"]=="import":
            from .db import reviewed_import_history
            with db.connect() as conn:
                if app.state.reviewed_import is not None or reviewed_import_history(conn,j):
                    raise ImportDenied("Disposable reviewed imports require a fresh review before retry")
            t=imports._owned(uid,j)
            c,_,_=app.state.adapter.inspect(payload.connection or t["connection_id"],uid)
            if (c.medium,c.fingerprint)!=(t["medium_id"],t["fingerprint"]):raise ImportDenied("Retry requires the original approved medium")
            k=imports.prepare(uid,payload.connection or t["connection_id"],t["root_id"],json.loads(t["destination_parts"]),payload.name,json.loads(t["selection"]))
        elif row["operation"]=="image":
            if app.state.reviewed_image is not None:
                raise ImportDenied("Disposable reviewed imaging requires a fresh independent review before retry")
            t=archives._task(j);i=archives.image(uid,j)
            c,info=archives._source(uid,payload.connection or t["connection_id"])
            if (c.medium,c.fingerprint,info["fingerprint"])!=(i["medium"],i["source_fingerprint"],i["fingerprint"]):raise ImportDenied("Retry requires the original approved medium")
            k=archives.prepare(uid,payload.connection or t["connection_id"],t["root_id"],json.loads(t["parent_parts"]),payload.name,i["retries"],i["chain"])
        elif row["operation"]=="recovery":
            t=archives._task(j);opt=json.loads(t["selection"])
            with image_preview_slot(uid,t["image_id"]):
                k=archives.prepare_recovery(uid,t["image_id"],t["root_id"],json.loads(t["parent_parts"]),payload.name,t["mode"],opt["ids"],opt["types"],opt["free_only"],parent=t["parent_job"],retry_of=j)
        else:raise ImportDenied("Unsupported retry operation")
        app.state.jobs.submit(k,retry_of=j)
        return {"job":k}

    @app.get("/api/jobs/{j}/report")
    def job_report(j: str,request: Request,format: str="json",summary: bool=False):
        uid=operator(request);row=owned_job(uid,j)
        if format not in ("json","csv","text"):raise ImportDenied("Unknown report format")
        if row["operation"]=="import":report=app.state.imports.report(uid,j,export=None if summary else format)
        elif row["operation"] in ("image","recovery","register","verify"):report=app.state.archives.report(uid,j)
        elif row["operation"] in ("sample","direct"):
            with db.connect() as conn:
                manifest=[dict(m) for m in conn.execute("SELECT relative_path,bytes,sha256,verified FROM manifests WHERE job_id=?",(j,))]
                events=[dict(e) for e in conn.execute("SELECT kind,detail,created FROM events WHERE job_id=? ORDER BY id",(j,))]
            entries=[{"path":report_path(m["relative_path"],legacy_sample=True),"bytes":m["bytes"],
                      "sha256":m["sha256"],"status":"verified" if m["verified"] else "mismatch"}
                     for m in manifest]
            report={"id":j,"state":row["state"],"detail":row["detail"],"operation":row["operation"],
                    "destination":[row["root_id"],*report_path(row["relative_path"],legacy_sample=True)],
                    "entries":entries,"events":events,"verified_files":sum(e["status"]=="verified" for e in entries),
                    "bytes_verified":sum(e["bytes"] for e in entries if e["status"]=="verified")}
            if row["operation"]=="direct":
                report["candidates"]=next((int(e["detail"]) for e in events if e["kind"]=="candidates"),None)
                report["saved_files"]=len(entries)
                report["warning"]="Output bytes checked. Original deleted contents may have been overwritten."
                for e in entries:e["status"]="possible deleted file"
        else:raise ImportDenied("No detailed report for this operation")
        with db.connect() as conn:
            control=conn.execute("SELECT * FROM job_controls WHERE job_id=?",(j,)).fetchone()
            duplicates=[]
            if row["operation"]=="import":
                for d in conn.execute("""SELECT a.relative_path AS path,b.relative_path AS other_path,b.job_id,a.bytes,a.sha256
                    FROM manifests a JOIN manifests b ON a.bytes=b.bytes AND a.sha256=b.sha256
                    JOIN jobs bj ON bj.id=b.job_id JOIN root_grants rg ON rg.root_id=bj.root_id AND rg.user_id=bj.user_id
                    WHERE a.job_id=? AND a.verified=1 AND b.verified=1 AND bj.user_id=?
                    AND bj.operation='import' AND NOT EXISTS (SELECT 1 FROM root_review rr WHERE rr.root_id=bj.root_id)
                    AND (a.job_id<>b.job_id OR a.relative_path<>b.relative_path)
                    ORDER BY a.relative_path,b.job_id,b.relative_path LIMIT 1001""",(j,uid)):
                    duplicates.append({**dict(d),"path":json.loads(d["path"]),"other_path":json.loads(d["other_path"])})
        report["provenance"]={"user_id":uid,"created":row["created"],"operation":row["operation"],"source_connection":row["connection_id"],
                              "controls":dict(control) if control else None}
        report["duplicates"]=duplicates[:1000]
        report["duplicates_truncated"]=len(duplicates)>1000
        if "_export" in report:
            stream,grant=report.pop("_export")
            def chunks():
                with stream:
                    if format=="csv":yield csv_report(report,section="header").encode()
                    else:
                        if format=="text":yield (report["state"]+": "+report["detail"]+chr(10)).encode()
                        yield json.dumps(report,ensure_ascii=False).encode()[:-1]
                    while chunk:=stream.read(512*1024):
                        if storage.granted_root(db,uid,row["root_id"])!=grant:
                            raise storage.StorageDenied("Report access withdrawn")
                        yield chunk
                    if format=="csv":yield csv_report(report,section="footer").encode()
                    else:yield b"}"
            return StreamingResponse(chunks(),media_type={"json":"application/json","csv":"text/csv","text":"text/plain"}[format],
                      headers={"Content-Disposition":f'attachment; filename="xel-{j}.{format}"'})
        if format=="json":return report
        if format=="csv":return Response(csv_report(report),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="xel-{j}.csv"'})
        if format=="text":return Response(f"{report['state']}: {report['detail']}\n"+json.dumps(report,ensure_ascii=False,indent=2),media_type="text/plain")
        raise ImportDenied("Unknown report format")

    @app.post("/api/sample-test")
    def sample(payload: Sample,request: Request):
        uid=operator(request)
        if mode!="demo":
            raise HTTPException(409,"Only the synthetic setup test is available")
        with app.state.jobs.lock:
            with db.connect() as conn:
                if app.state.jobs.active or conn.execute("SELECT 1 FROM jobs WHERE state IN ('queued','running')").fetchone():
                    raise ImportDenied("Wait for queued or active work before running the setup test")
            root=storage.granted_root(db,uid,payload.root)
            if root["kind"]!="demo":
                raise HTTPException(403,"Synthetic test requires a development root")
            adapter=app.state.adapter
            job=uuid.uuid4().hex
            name="sample-"+job+".txt"
            # This one explicit action approves one built-in fixture for the setup test.
            with storage.directory(db,uid,payload.root,payload.parts) as (_,fd):
                adapter.approve(payload.connection,uid)
                lease=adapter.open_readonly(payload.connection,uid)
                try:
                    with db.connect() as conn:
                        conn.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",(job,uid,payload.connection,payload.root,json.dumps(payload.parts),"sample","running",time.time(),"Synthetic fixture"))
                        conn.execute("INSERT INTO outputs(job_id,relative_path) VALUES (?,?)",(job,name))
                        conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,?)",(job,"started","Synthetic setup test started",time.time()))
                    data=adapter.read(payload.connection,lease,0,1024)
                    with os.fdopen(os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd),"wb") as out:
                        out.write(data)
                        out.flush()
                        os.fsync(out.fileno())
                    with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd),"rb") as saved:
                        actual=hashlib.sha256(saved.read()).hexdigest()
                    expected=hashlib.sha256(data).hexdigest()
                    with db.connect() as conn:
                        conn.execute("INSERT INTO manifests VALUES (?,?,?,?,?)",(job,json.dumps([name]),len(data),expected,int(actual==expected)))
                        conn.execute("UPDATE jobs SET state=?,detail=? WHERE id=?",("completed" if actual==expected else "failed","Synthetic read-back matched" if actual==expected else "Checksum mismatch",job))
                    with db.connect() as conn:
                        conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,?)",(job,"completed" if actual==expected else "failed","Synthetic read-back matched" if actual==expected else "Checksum mismatch",time.time()))
                    return {"job":job,"verified":actual==expected,"file":name}
                except Exception:
                    with db.connect() as conn:
                        conn.execute("UPDATE jobs SET state='failed',detail='Setup test interrupted; output retained' WHERE id=?",(job,))
                    raise HTTPException(409,"Synthetic test failed; any output was retained")
                finally:
                    adapter.close(payload.connection,lease)
    return app
