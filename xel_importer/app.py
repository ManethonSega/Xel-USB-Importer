"""Offline Run 2 web service; physical sources remain unavailable."""
from contextlib import asynccontextmanager
from dataclasses import asdict
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import threading
import time
import uuid
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import auth, storage
from .db import Database
from .devices import SyntheticAdapter, DisabledAdapter, SourceDenied
from .importer import ImportEngine, ImportDenied
from .imaging import ArchiveEngine

ASSETS = Path(__file__).parent / "static"
COOKIE = "xel_session"
TOOLS = ["ddrescue","mmls","fls","icat","testdisk","photorec"]

class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
class Login(Body):
    username: str = Field(max_length=128)
    password: str = Field(max_length=256)
class Folder(Body):
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list,max_length=512)
    name: str = Field(max_length=255)
class AccessRequest(Body):
    path: str = Field(min_length=1,max_length=2048)
class Sample(Body):
    root: str
    connection: str
    parts: list[str] = Field(default_factory=list,max_length=512)

class SourceAction(Body):
    connection: str = Field(max_length=128)
    decision: str = Field(max_length=32)

class ImportRequest(Body):
    connection: str = Field(max_length=128)
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list)
    name: str = Field(min_length=1,max_length=255)
    selection: list[list[str]] | None = None

class ResumeRequest(Body):
    connection: str = Field(max_length=128)

class ImageRequest(Body):
    connection: str = Field(max_length=128)
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list,max_length=512)
    name: str = Field(min_length=1,max_length=200)
    retries: int = Field(default=0,ge=0,le=2)
    chain: str | None = None

class ImageResume(ResumeRequest):
    retries: int = Field(default=0,ge=0,le=2)

class CompareImage(ResumeRequest):
    confirmed: bool = False

class Tags(Body):
    tags: list[str] = Field(default_factory=list,max_length=32)

class RegisterImage(Tags):
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list,max_length=512)
    filename: str = Field(max_length=255)
    label: str = Field(min_length=1,max_length=200)

class RecoverImage(Body):
    root: str = Field(max_length=128)
    parts: list[str] = Field(default_factory=list,max_length=512)
    name: str = Field(min_length=1,max_length=200)
    mode: str = Field(max_length=32)
    selection: list[str] | None = None
    types: list[str] = Field(default_factory=lambda:["pdf","png"],max_length=16)
    free_only: bool = True

class SpaceSetting(Body):
    min_free_bytes: int = Field(ge=0,le=2**60)

def create_app(state: Path, mode="demo", origin="http://127.0.0.1:8765"):
    if mode not in ("demo","C","D+"):
        raise ValueError("Invalid mode")
    parsed = urlsplit(origin)
    if parsed.scheme not in ("http","https") or not parsed.hostname or parsed.path or parsed.username or parsed.query or parsed.fragment:
        raise ValueError("Origin must contain only scheme, host and optional port")
    secure = parsed.scheme == "https"
    if not secure and (mode != "demo" or parsed.hostname not in ("localhost","127.0.0.1","::1")):
        raise ValueError("HTTPS required outside loopback development")
    db = Database(state)
    limiter = threading.Lock()
    failed = []
    dummy = auth.password_hash(secrets.token_hex(16))

    @asynccontextmanager
    async def lifespan(app):
        with db.singleton():
            db.recover()
            app.state.adapter = SyntheticAdapter(db) if mode=="demo" else DisabledAdapter(mode)
            app.state.imports=ImportEngine(db,app.state.adapter)
            app.state.archives=ArchiveEngine(db,app.state.adapter,app.state.imports)
            try:
                yield
            finally:
                app.state.imports.shutdown()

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
        user=auth.lookup(db,request.cookies.get(COOKIE))
        if not user:
            raise HTTPException(401,"Sign in required")
        return user["id"]

    @app.exception_handler(storage.StorageDenied)
    @app.exception_handler(SourceDenied)
    async def denied(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=403)

    @app.exception_handler(ImportDenied)
    async def import_denied(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=409)

    @app.get("/")
    def index():
        return FileResponse(ASSETS/"index.html")
    @app.get("/assets/{name}")
    def asset(name: str):
        if name not in ("app.js","style.css"):
            raise HTTPException(404)
        return FileResponse(ASSETS/name)

    @app.post("/api/login")
    def login(payload: Login,response: Response):
        with limiter:
            now=time.monotonic()
            failed[:]=[t for t in failed if now-t<60]
            if len(failed)>=5:
                raise HTTPException(429,"Wait one minute before trying again")
            with db.connect() as conn:
                row=conn.execute("SELECT * FROM users WHERE username=?",(payload.username,)).fetchone()
            correct=auth.matches(payload.password,row["password_hash"] if row else dummy)
            if not row or not correct:
                failed.append(now)
                raise HTTPException(401,"Incorrect sign-in")
            failed.clear()
            token=auth.issue(db,row["id"])
        response.set_cookie(COOKIE,token,max_age=auth.SESSION_SECONDS,httponly=True,secure=secure,samesite="strict",path="/")
        return {"username":row["username"]}

    @app.post("/api/logout")
    def logout(request: Request,response: Response):
        auth.revoke(db,request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE,path="/",secure=secure,httponly=True,samesite="strict")
        return {"ok":True}

    @app.get("/api/setup")
    def setup(request: Request):
        uid=operator(request)
        with db.connect() as conn:
            roots=[dict(r) for r in conn.execute("SELECT roots.id,label FROM roots JOIN root_grants ON roots.id=root_id WHERE user_id=?",(uid,))]
        for r in roots:
            try:
                with storage.directory(db,uid,r["id"],[]) as (_,fd):
                    r["available"]=True
                    r["free_bytes"]=os.fstatvfs(fd).f_bavail*os.fstatvfs(fd).f_frsize
                    r["writable_hint"]=os.access(f"/proc/self/fd/{fd}",os.W_OK)
            except storage.StorageDenied:
                r["available"]=False
        with db.connect() as conn:
            schema=conn.execute("PRAGMA user_version").fetchone()[0]
        return {"mode":mode,"live_usb":False,"reason":"Run 3: synthetic import, imaging and recovery; physical USB access and production tools are unqualified",
                "roots":roots,"tools":{tool:bool(shutil.which(tool)) for tool in TOOLS},
                "schema":schema,"cpu_count":os.cpu_count(),"memory_bytes":os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE"),
                "synthetic_test":mode=="demo","transport":"https" if secure else "loopback development"}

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

    @app.get("/api/sources")
    def sources(request: Request):
        uid=operator(request)
        return {"sources":[{**asdict(c),**app.state.adapter.describe(c.id,uid)} for c in app.state.adapter.discover()],"live_usb":False}
    
    @app.post("/api/sources/decision")
    def source_decision(payload: SourceAction,request: Request):
        uid=operator(request)
        app.state.adapter.decide(payload.connection,uid,payload.decision)
        return app.state.adapter.describe(payload.connection,uid)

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
                        devices.label,devices.model,devices.serial,connection_details.device_id,
                        connection_details.reliable,connection_details.fingerprint
                        FROM connections JOIN connection_details ON connections.id=connection_details.connection_id
                        JOIN devices ON connection_details.device_id=devices.id
                        WHERE connections.attached=1 OR connections.id IN
                        (SELECT connection_id FROM source_events WHERE user_id=?)
                        OR connections.id IN(SELECT connection_id FROM jobs WHERE user_id=?)
                        ORDER BY connections.rowid DESC LIMIT 200""",(uid,uid))
            result=[]
            for row in rows:
                d=dict(row);d["connected"]=d["id"] in connected
                d["events"]=[dict(e) for e in conn.execute(
                    "SELECT kind,created FROM source_events WHERE connection_id=? AND (user_id=? OR user_id IS NULL) ORDER BY id",(d["id"],uid))]
                d["jobs"]=[dict(j) for j in conn.execute(
                    "SELECT id,state,operation FROM jobs WHERE user_id=? AND connection_id=?",(uid,d["id"]))]
                result.append(d)
        return {"connections":result}

    @app.get("/api/import-settings")
    def import_settings(request: Request):
        operator(request)
        with db.connect() as conn:
            return dict(conn.execute("SELECT min_free_bytes FROM import_settings WHERE id=1").fetchone())

    @app.post("/api/import-settings")
    def set_import_settings(payload: SpaceSetting,request: Request):
        operator(request)
        with db.connect() as conn:
            conn.execute("UPDATE import_settings SET min_free_bytes=? WHERE id=1",(payload.min_free_bytes,))
        return {"min_free_bytes":payload.min_free_bytes}

    @app.post("/api/imports/preflight")
    def import_preflight(payload: ImportRequest,request: Request):
        uid=operator(request)
        return app.state.imports.preview(uid,payload.connection,payload.root,payload.parts,payload.name,payload.selection)

    @app.post("/api/imports",status_code=202)
    def import_start(payload: ImportRequest,request: Request):
        uid=operator(request)
        job=app.state.imports.prepare(uid,payload.connection,payload.root,payload.parts,payload.name,payload.selection)
        app.state.imports.submit(job)
        return {"job":job}

    @app.get("/api/imports/{job}")
    def import_report(job: str,request: Request):
        return app.state.imports.report(operator(request),job)

    @app.post("/api/imports/{job}/resume",status_code=202)
    def import_resume(job: str,payload: ResumeRequest,request: Request):
        uid=operator(request)
        app.state.imports.resume(uid,job,payload.connection)
        app.state.imports.submit(job)
        return {"job":job}


    @app.post("/api/images/preflight")
    def image_preview(payload: ImageRequest,request: Request):
        return app.state.archives.preview(operator(request),payload.connection,payload.root,payload.parts,payload.name)

    @app.post("/api/images",status_code=202)
    def image_start(payload: ImageRequest,request: Request):
        engine=app.state.archives
        j=engine.prepare(operator(request),payload.connection,payload.root,payload.parts,payload.name,payload.retries,payload.chain)
        engine.submit(j)
        return {"job":j,"image":j}

    @app.get("/api/images")
    def image_library(request: Request,q: str=""):
        return {"images":app.state.archives.library(operator(request),q)}

    @app.post("/api/images/register",status_code=201)
    def image_register(payload: RegisterImage,request: Request):
        if any(len(tag)>80 for tag in payload.tags):raise ImportDenied("Tags must be at most 80 characters")
        j=app.state.archives.register(operator(request),payload.root,payload.parts,payload.filename,payload.label,payload.tags)
        return {"image":j}

    @app.post("/api/images/{j}/tags")
    def image_tags(j: str,payload: Tags,request: Request):
        if any(len(tag)>80 for tag in payload.tags):raise ImportDenied("Tags must be at most 80 characters")
        app.state.archives.tag(operator(request),j,payload.tags)
        return {"saved":True}

    @app.get("/api/images/{j}/inspect")
    def image_inspect(j: str,request: Request):
        return app.state.archives.inspect(operator(request),j)

    @app.post("/api/images/{j}/verify")
    def image_verify(j: str,request: Request):
        return app.state.archives.verify(operator(request),j)

    @app.post("/api/images/{j}/compare")
    def image_compare(j: str,payload: CompareImage,request: Request):
        return app.state.archives.compare(operator(request),j,payload.connection,payload.confirmed)

    @app.post("/api/images/{j}/stop")
    def image_stop(j: str,request: Request):
        return app.state.archives.stop(operator(request),j)

    @app.post("/api/images/{j}/resume",status_code=202)
    def image_resume(j: str,payload: ImageResume,request: Request):
        engine=app.state.archives
        engine.resume(operator(request),j,payload.connection,payload.retries)
        engine.submit(j)
        return {"job":j}

    @app.post("/api/images/{j}/recover",status_code=202)
    def image_recover(j: str,payload: RecoverImage,request: Request):
        engine=app.state.archives
        k=engine.prepare_recovery(operator(request),j,payload.root,payload.parts,payload.name,payload.mode,
                                  payload.selection,payload.types,payload.free_only)
        engine.submit(k)
        return {"job":k}

    @app.post("/api/images/{j}/continue-chain",status_code=202)
    def image_chain(j: str,request: Request):
        return {"job":app.state.archives.continue_chain(operator(request),j)}

    @app.get("/api/archive-jobs/{j}")
    def image_report(j: str,request: Request):
        return app.state.archives.report(operator(request),j)

    @app.get("/api/jobs")
    def jobs(request: Request):
        uid=operator(request)
        with db.connect() as conn:
            return [dict(r) for r in conn.execute("""SELECT jobs.id,jobs.operation,jobs.state,jobs.detail,jobs.created,COALESCE(imports.estimated_bytes,images.size,archive_tasks.byte_budget) AS estimated_bytes,COALESCE(imports.bytes_verified,archive_tasks.bytes_done) AS bytes_verified FROM jobs LEFT JOIN imports ON jobs.id=imports.job_id LEFT JOIN archive_tasks ON jobs.id=archive_tasks.job_id LEFT JOIN images ON jobs.id=images.job_id WHERE jobs.user_id=? ORDER BY jobs.created DESC LIMIT 100""",(uid,))]

    @app.post("/api/sample-test")
    def sample(payload: Sample,request: Request):
        uid=operator(request)
        if mode!="demo":
            raise HTTPException(409,"Only the synthetic setup test is available")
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
                    conn.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",(job,uid,payload.connection,payload.root,"/".join(payload.parts),"sample","running",time.time(),"Synthetic fixture"))
                    conn.execute("INSERT INTO outputs(job_id,relative_path) VALUES (?,?)",(job,name))
                data=adapter.read(payload.connection,lease,0,1024)
                with os.fdopen(os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd),"wb") as out:
                    out.write(data)
                    out.flush()
                    os.fsync(out.fileno())
                with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=fd),"rb") as saved:
                    actual=hashlib.sha256(saved.read()).hexdigest()
                expected=hashlib.sha256(data).hexdigest()
                with db.connect() as conn:
                    conn.execute("INSERT INTO manifests VALUES (?,?,?,?,?)",(job,name,len(data),expected,int(actual==expected)))
                    conn.execute("UPDATE jobs SET state=?,detail=? WHERE id=?",("completed" if actual==expected else "failed","Synthetic read-back matched" if actual==expected else "Checksum mismatch",job))
                return {"job":job,"verified":actual==expected,"file":name}
            except Exception:
                with db.connect() as conn:
                    conn.execute("UPDATE jobs SET state='failed',detail='Setup test interrupted; output retained' WHERE id=?",(job,))
                raise HTTPException(409,"Synthetic test failed; any output was retained")
            finally:
                adapter.close(payload.connection,lease)
    return app
