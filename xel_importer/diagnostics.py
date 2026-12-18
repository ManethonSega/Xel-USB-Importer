"""Redacted health report constructed from a fixed allowlist, never raw logs/paths."""
import os
import json
from pathlib import Path
import re
import shutil
import time

from . import __version__, storage
from .db import MIGRATIONS
from .tool_engines import TOOLS

def activation(db,mode,adapter=None):
    with db.connect() as c:
        row=c.execute("SELECT activation_requested,generation FROM deployment WHERE id=1").fetchone()
    inventory=adapter.summary() if adapter is not None else None
    adapter_detail=("Linux guest metadata inventory: "+inventory["state"]+". Acquisition is not qualified."
                    if inventory else "No hardware-qualified source adapter is installed")
    return {"requested":bool(row[0]),"effective":False,"mode":mode,
            "state":"pending qualification" if row[0] else "disabled",
            "checks":[
                {"id":"adapter","passed":False,"detail":adapter_detail},
                {"id":"ownership","passed":False,"detail":"Dedicated controller or restricted helper and exclusive hardware ownership not verified"},
                {"id":"protection","passed":False,"detail":"Read-only block protection and source identity must be verified for each physical connection"},
                {"id":"destination","passed":False,"detail":"Real TrueNAS destination permissions and integration not qualified"}],
            "note":"Manual activation records intent only. It cannot grant physical access or bypass a safety check."}

def set_activation(db,mode,requested,adapter=None):
    with db.connect() as c:
        c.execute("UPDATE deployment SET activation_requested=? WHERE id=1",(int(requested),))
        c.execute("INSERT INTO maintenance_events(kind,created,detail) VALUES(?,?,?)",
                  ("activation-request",time.time(),"Enable requested; blocked by qualification" if requested else "Activation disabled"))
    return activation(db,mode,adapter)

# Fixed package names only. Do not execute arbitrary binaries or expose paths.
PACKAGE_INVENTORY=Path("/opt/xel-importer/licenses/inventory.json")
TOOL_PACKAGE={"ddrescue":"gddrescue","mmls":"sleuthkit","fls":"sleuthkit","icat":"sleuthkit",
              "testdisk":"testdisk","photorec":"testdisk","openssl":"openssl"}

def tool_versions(present):
    """Report packaged OS versions; do not infer versions from binary presence."""
    versions={}
    try:
        data=json.loads(PACKAGE_INVENTORY.read_text())
        for entry in data["os"]:
            name=entry["name"];version=entry["version"]
            if name in TOOL_PACKAGE.values() and isinstance(version,str) and re.fullmatch(r"[a-zA-Z0-9.+:~_-]{1,100}",version):
                versions[name]=version
    except (OSError,ValueError,TypeError,KeyError):pass
    return {tool:versions.get(package) if present.get(tool) else None for tool,package in TOOL_PACKAGE.items()}

def report(db,uid,mode,secure,adapter=None):
    with db.connect() as c:
        roots=[r[0] for r in c.execute("SELECT root_id FROM root_grants WHERE user_id=?",(uid,))]
        pending=c.execute("""SELECT COUNT(*) FROM root_review r JOIN root_grants g ON r.root_id=g.root_id
                            WHERE g.user_id=?""",(uid,)).fetchone()[0]
        approvals=c.execute("SELECT COUNT(*) FROM review_approvals WHERE user_id=?",(uid,)).fetchone()[0]
        checked=c.execute("PRAGMA user_version").fetchone()[0]
        reserved=c.execute("SELECT COALESCE(SUM(bytes),0) FROM reservations").fetchone()[0]
        floor=c.execute("SELECT min_free_bytes FROM import_settings WHERE id=1").fetchone()[0]
        counts={state:c.execute("SELECT COUNT(*) FROM jobs WHERE user_id=? AND state=?",(uid,state)).fetchone()[0]
                for state in ("queued","running","interrupted","completed","failed","cancelled")}
    available=0;writable_hint=0;usable=[]
    for root in roots:
        try:
            with storage.directory(db,uid,root,[]) as (_,fd):
                available+=1;writable_hint+=int(os.access(f"/proc/self/fd/{fd}",os.W_OK))
                fs=os.fstatvfs(fd);usable.append(max(0,fs.f_bavail*fs.f_frsize-reserved-floor))
        except (storage.StorageDenied,OSError):pass
    present={name:bool(shutil.which(name)) for name in (*TOOLS,"openssl")}
    issues=[]
    if mode!="demo":issues.append({"code":"HARDWARE_ADAPTER_BLOCKED","remedy":"Complete method-specific disposable-device qualification; do not connect original media."})
    if mode=="D+":issues.append({"code":"HELPER_UNAVAILABLE","remedy":"Restricted helper is only a disabled prototype; do not grant broad device permissions."})
    if checked!=len(MIGRATIONS):issues.append({"code":"SCHEMA_MISMATCH","remedy":"Stop service and restore a matching private backup or migrate a verified copy."})
    for name,value in present.items():
        if not value:issues.append({"code":"DEPENDENCY_"+name.upper()+"_MISSING","remedy":"Rebuild or reload the complete verified offline package. Fixture jobs are separate from native engines."})
    if pending:issues.append({"code":"ROOT_REVIEW_REQUIRED","remedy":"Administrator must review the exact configured root using stopped-service review-root."})
    if available<len(roots) or not roots:issues.append({"code":"DESTINATION_UNAVAILABLE","remedy":"Check authorized mount, SMB credentials and permissions; no local fallback is allowed."})
    if writable_hint<available:issues.append({"code":"DESTINATION_WRITE_HINT_FAILED","remedy":"Recheck share ACL and service identity; a write operation must still validate permissions."})
    if approvals:issues.append({"code":"SOURCE_APPROVAL_REVIEW_REQUIRED","remedy":"Reapprove the original medium after review; retained registry is not authorization."})
    if not secure:issues.append({"code":"DEVELOPMENT_HTTP","remedy":"Use trusted local HTTPS for non-demo access."})
    inventory=adapter.summary() if adapter is not None else None
    return {"format":1,"version":__version__,"mode":mode,"transport":"https" if secure else "local development",
            "schema":checked,"dependencies":present,"dependency_versions":tool_versions(present),
            "version_source":"Packaged OS inventory, not runtime binary attestation",
            "source_access":{"physical_approved_ports":0,"synthetic_approved_ports":2 if mode=="demo" else 0,
                             "physical_protection":"unverified","adapter":"synthetic" if mode=="demo" else "linux guest metadata" if inventory else "disabled",
                             "inventory":inventory},
            "native_live_engines_enabled":False,"activation":activation(db,mode,adapter),
            "destinations":{"authorized":len(roots),"available":available,"writable_hint":writable_hint,"pending_review":pending,"lowest_usable_bytes":min(usable) if usable else None},
            "source_approvals_pending_review":approvals,"job_counts":counts,"issues":issues,
            "retention":"No automatic deletion of originals, completed outputs, maps or partial work.",
            "scope":"Redacted: fixed codes, tool names, counts and release status; no identities, paths, credentials, raw errors or reports."}
