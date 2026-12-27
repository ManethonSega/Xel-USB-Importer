"""Redacted health report constructed from a fixed allowlist, never raw logs/paths."""
import os
import json
from pathlib import Path
import re
import shutil
import time

from . import __version__, storage, performance
from .db import MIGRATIONS,record_settings_change
from .tool_engines import TOOLS
from .engine_identity import TOOL_HASHES, status as engine_status

def activation(db,mode,adapter=None):
    with db.connect() as c:
        row=c.execute("SELECT activation_requested,generation FROM deployment WHERE id=1").fetchone()
    inventory=adapter.summary() if adapter is not None else None
    if mode=="D+" and inventory is not None:
        enabled=inventory.get("enabled") is True
        manager=inventory.get("state","unavailable")
        authority=inventory.get("authority",{"state":"unavailable","protected":0})
        pending_release = not enabled and inventory.get("active_mapping") is True
        slots=manager=='reviewed-slots' or inventory.get('reviewed_slots') is True
        if slots or manager=='unavailable':
            # The live socket count cannot attest to release of earlier holders.
            with db.connect() as conn:
                pending_release=pending_release or (slots and manager in ('blocked','unavailable')) or bool(conn.execute(
                    "SELECT 1 FROM source_quarantine WHERE device_id LIKE 'c-reader-%' LIMIT 1").fetchone())
        protected=authority.get("protected",0)
        multiple=(slots and type(protected) is int and protected>1)
        return {"requested":bool(row[0]),"effective":enabled,"mode":mode,
                "state":manager,"release_unconfirmed":pending_release,
                "checks":[
                    {"id":"adapter","passed":manager not in ("unavailable","blocked"),
                     "detail":"D+ helper manager: "+manager+". Authority: "+authority["state"]+"."},
                    {"id":"ownership","passed":False,
                     "detail":"The isolated helper owns the mapping, but physical TrueNAS exclusivity still requires H01-H02."},
                    {"id":"protection","passed":multiple or protected==1,
                     "detail":f"{protected} reviewed read-only slot observations are active." if multiple
                              else "One exact kernel read-only mapping is active." if protected==1
                              else "No exact protected USB generation is active."},
                    {"id":"destination","passed":False,
                     "detail":"Real TrueNAS destination permissions and physical jobs still require target qualification."}],
                "note":("A source release is unconfirmed. Keep affected media attached for independent review."
                        if slots and pending_release else
                        "Disposable slots are supervised independently. Connection loss does not confirm release."
                        if manager=='reviewed-slots' else
                        "D+ is blocked: source release is unconfirmed. Keep the device attached and retry disable."
                        if pending_release else "D+ manager unavailable; source release is not verified."
                        if manager=="unavailable" else "D+ is enabled and waiting for an eligible USB device."
                        if enabled and manager=="waiting" else "D+ is blocked." if manager=="blocked"
                        else "D+ is enabled." if enabled else "D+ is disabled.")}
    adapter_detail=(("Linux guest inventory: " if mode=="C" else "D+ helper: ")+inventory["state"]
                    +(". Guest authority: " if mode=="C" else ". Restricted authority: ")
                    +inventory["authority"]["state"]+". Acquisition is not qualified."
                    if inventory else "No hardware-qualified source adapter is installed")
    return {"requested":bool(row[0]),"effective":False,"mode":mode,
            "state":"pending qualification" if row[0] else "disabled",
            "checks":[
                {"id":"adapter","passed":False,"detail":adapter_detail},
                {"id":"ownership","passed":False,"detail":"Dedicated controller or restricted helper and exclusive hardware ownership not verified"},
                {"id":"protection","passed":False,"detail":"Read-only block protection and source identity must be verified for each physical connection"},
                {"id":"destination","passed":False,"detail":"Reviewed native import is a private disposable lab path only; real TrueNAS destination permissions and physical jobs not qualified"}],
            "note":"Manual activation records intent only. It cannot grant physical access or bypass a safety check."}


def set_activation(db,mode,requested,adapter=None,*,actor=None):
    if type(requested) is not bool:
        raise ValueError("Boolean activation state required")
    with db.connect() as c:
        before=bool(c.execute("SELECT activation_requested FROM deployment WHERE id=1").fetchone()[0])
    prior_helper=None
    helper_available=False
    result={}
    if mode=="D+" and adapter is not None:
        if not hasattr(adapter,"set_enabled"):
            raise RuntimeError("D+ helper manager unavailable")
        summary=adapter.summary()
        prior_helper=summary.get("enabled") is True
        helper_available=summary.get("state") != "unavailable"
        if not helper_available and summary.get('reviewed_slots') and not requested:
            try:adapter.set_enabled(False)
            except RuntimeError:pass  # Local revocation still applies. Never acknowledge release.
        if helper_available:
            result=adapter.set_enabled(requested)
            if result.get("enabled") is not requested:
                raise RuntimeError("D+ helper did not confirm requested state")
    try:
        with db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if not requested:
                c.execute("""INSERT INTO events(job_id,kind,detail,created)
                    SELECT j.id,'resume-disabled','Device access disabled',? FROM jobs j
                    JOIN events e ON e.job_id=j.id AND e.kind='resume-scope'
                    WHERE j.state IN ('queued','running','interrupted')""",(time.time(),))
            c.execute("UPDATE deployment SET activation_requested=? WHERE id=1",(int(requested),))
            detail=(("D+ helper enabled" if requested else
                     "D+ disabled; mapping release unconfirmed" if result.get("active") else
                     "D+ helper disabled and mapping revoked")
                    if helper_available else "D+ preference recorded; helper unavailable") if mode=="D+" else (
                    "Enable requested; blocked by qualification" if requested else "Activation disabled")
            c.execute("INSERT INTO maintenance_events(kind,created,detail) VALUES(?,?,?)",
                      ("activation-request",time.time(),detail))
            if actor is not None:
                record_settings_change(c,actor,"activation",{"requested":before},{"requested":requested})
    except BaseException:
        if mode=="D+" and adapter is not None and helper_available and prior_helper is not None and requested:
            # Never reactivate an attachment to roll back a failed preference
            # write after the user requested source revocation.
            try:adapter.set_enabled(prior_helper)
            except Exception:pass
        raise
    return activation(db,mode,adapter)

# Fixed package names only. Do not execute arbitrary binaries or expose paths.
PACKAGE_INVENTORY=Path("/opt/xel-importer/licenses/inventory.json")
TOOL_PACKAGE={"ddrescue":"gddrescue","ddrescuelog":"gddrescue","mmls":"sleuthkit","fls":"sleuthkit","icat":"sleuthkit",
              "testdisk":"testdisk","photorec":"testdisk","ffmpeg":"ffmpeg","ffprobe":"ffmpeg",
              "raw-identify":"libraw-bin","dcraw_emu":"libraw-bin","openssl":"openssl"}

def tool_versions(present):
    """Report packaged OS versions; do not infer versions from binary presence."""
    versions={}
    try:
        data=json.loads(PACKAGE_INVENTORY.read_text())
        for entry in [*data["os"], *data.get("media",[])]:
            name=entry["name"];version=entry["version"]
            if name in TOOL_PACKAGE.values() and isinstance(version,str) and re.fullmatch(r"[a-zA-Z0-9.+:~_-]{1,100}",version):
                versions[name]=version
    except (OSError,ValueError,TypeError,KeyError):pass
    return {tool:versions.get(package) if present.get(tool) else None for tool,package in TOOL_PACKAGE.items()}

def tool_integrity(present):
    return {name:engine_status(name,shutil.which(name) if present[name] else None,TOOL_HASHES) for name in present}

# Fixed target checklist; no user input, credentials or hardware identifiers.
# A local lab pass or an activation request must never change these values.
TARGET_CHECKS=(
    ("H01","Exclusive controller/helper and automatic source protection"),
    ("H02","Real USB detection, approval, revocation and release"),
    ("H03","TrueNAS dataset authorization and scoped account"),
    ("H04","Physical USB directory tree and checksum import"),
    ("H05","Physical imaging and damaged-range map continuity"),
    ("H06","Simultaneous physical jobs and correct-device resume"),
    ("H07","Actual target CPU, RAM and throughput"),
    ("H08","Target quota, disconnect and restart behavior"),
    ("H09","Independent recovery from a saved physical image"),
    ("H10","Offline LAN, mobile trust and reconnect on target"),
    ("H11","Target backup, restore and rollback"),
    ("H12","Stopped C/D+ migration and exclusive ownership"),
)

def target_qualification():
    return {"decision":"NO-GO","source_authorized":False,
            "note":"No target-server acceptance evidence. Developer fixtures do not qualify physical access. Keep original media disconnected.",
            "methods":{"C":"Guest authority candidate; production access blocked","D+":"Static helper candidate; automatic hotplug and production access unavailable"},
            "checks":[{"id":key,"title":title,"status":"Not performed"} for key,title in TARGET_CHECKS]}

def report(db,uid,mode,secure,adapter=None):
    with db.connect() as c:
        roots=[r[0] for r in c.execute("SELECT root_id FROM root_grants WHERE user_id=?",(uid,))]
        pending=c.execute("""SELECT COUNT(*) FROM root_review r JOIN root_grants g ON r.root_id=g.root_id
                            WHERE g.user_id=?""",(uid,)).fetchone()[0]
        approvals=c.execute("SELECT COUNT(*) FROM review_approvals WHERE user_id=?",(uid,)).fetchone()[0]
        checked=c.execute("PRAGMA user_version").fetchone()[0]
        reserved=c.execute("SELECT COALESCE(SUM(bytes),0) FROM reservations").fetchone()[0]
        floor=c.execute("SELECT min_free_bytes FROM import_settings WHERE id=1").fetchone()[0]
        sample=c.execute("""SELECT 1 FROM jobs j JOIN manifests m ON j.id=m.job_id
                            WHERE j.user_id=? AND j.operation='sample' AND j.state='completed'
                            AND m.verified=1 AND m.bytes>0 AND length(m.sha256)=64 LIMIT 1""",(uid,)).fetchone()
        counts={state:c.execute("SELECT COUNT(*) FROM jobs WHERE user_id=? AND state=?",(uid,state)).fetchone()[0]
                for state in ("queued","running","interrupted","completed","failed","cancelled")}
    available=0;writable_hint=0;usable=[]
    for root in roots:
        try:
            with storage.directory(db,uid,root,[]) as (_,fd):
                available+=1;writable_hint+=int(os.access(f"/proc/self/fd/{fd}",os.W_OK))
                fs=os.fstatvfs(fd);usable.append(max(0,fs.f_bavail*fs.f_frsize-reserved-floor))
        except (storage.StorageDenied,OSError):pass
    present={name:bool(shutil.which(name)) for name in (*TOOLS,"openssl","xel-fs-reader")}
    integrity=tool_integrity(present)
    resources=performance.describe(db)
    try:
        fs=os.statvfs(db.state);state_free=fs.f_bavail*fs.f_frsize
        state_private=db.state.stat().st_uid==os.getuid() and not db.state.stat().st_mode&0o077
    except OSError:state_free=None;state_private=False
    issues=[]
    if not state_private or state_free is None or state_free<64*2**20:
        issues.append({"code":"STATE_STORAGE_REVIEW","remedy":"Stop intake; check SSD state ownership, private permissions and free space (64 MiB warning floor, not a capacity guarantee)."})
    if not resources["hard_limits_match"]:issues.append({"code":"RESOURCE_ENVELOPE_PENDING","remedy":"Review CPU/RAM requests, apply limits while stopped, restart and verify kernel ceilings."})
    if any(v in ("mismatch","unavailable") for v in integrity.values()):issues.append({"code":"TOOL_DIGEST_MISMATCH","remedy":"Stop native jobs and reload a trusted verified bundle; do not rely on an altered executable."})
    if usable and min(usable)==0:issues.append({"code":"DESTINATION_CAPACITY","remedy":"Review free space, reservations and the configured capacity floor."})
    if mode!="demo":issues.append({"code":"HARDWARE_ADAPTER_BLOCKED","remedy":"Complete method-specific disposable-device qualification; do not connect original media."})
    if mode=="D+":issues.append({"code":"HELPER_UNAVAILABLE","remedy":"Static read-only helper is a disposable lab candidate; automatic hotplug and target protection remain unverified. Do not grant broad device permissions."})
    if checked!=len(MIGRATIONS):issues.append({"code":"SCHEMA_MISMATCH","remedy":"Stop service and restore a matching private backup or migrate a verified copy."})
    for name,value in present.items():
        if not value:issues.append({"code":"DEPENDENCY_"+name.upper()+"_MISSING","remedy":"Rebuild or reload the complete verified offline package. Fixture jobs are separate from native engines."})
    if pending:issues.append({"code":"ROOT_REVIEW_REQUIRED","remedy":"Administrator must review the exact configured root using stopped-service review-root."})
    if available<len(roots) or not roots:issues.append({"code":"DESTINATION_UNAVAILABLE","remedy":"Check authorized mount, SMB credentials and permissions; no local fallback is allowed."})
    if writable_hint<available:issues.append({"code":"DESTINATION_WRITE_HINT_FAILED","remedy":"Recheck share ACL and service identity; a write operation must still validate permissions."})
    if approvals:issues.append({"code":"SOURCE_APPROVAL_REVIEW_REQUIRED","remedy":"Reapprove the original medium after review; retained registry is not authorization."})
    if not secure:issues.append({"code":"DEVELOPMENT_HTTP","remedy":"Use trusted local HTTPS for non-demo access."})
    inventory=adapter.summary() if adapter is not None else None
    def step(title,status,detail,link):
        return {"title":title,"status":status,"detail":detail,"link":link}
    ports=(inventory or {}).get("configured_ports",0)
    candidates=(inventory or {}).get("candidates",0)
    port_help=(f"{ports} configured ports, {candidates} observed drives. "
               + ("Connect test drives on separate approved ports. " if ports>=2 else
                  "Configure two separate USB ports for parallel testing. "))
    share_help=(f"{available} accessible destinations, {writable_hint} writable indications. "
                + (f"Least available space after reservations: {min(usable)//2**20} MiB. " if usable
                   else "Check the mounted share and your folder permission. "))
    setup=[
      step("Deployment and USB protection","Blocked","Mode "+mode+". "+port_help+"Physical access is unverified. Keep originals disconnected.","activation-panel"),
      step("HTTPS and local account","Review" if secure else "Blocked","Signed in over HTTPS. Confirm CA recognition on every browser independently." if secure else "Loopback development HTTP only. Install a trusted local certificate before LAN use.","diagnostics-panel"),
      step("SSD application state","Ready" if state_private and state_free is not None and state_free>=64*2**20 else "Review","Private state and free space checked. SSD placement and backups require administrator confirmation.","diagnostics-panel"),
      step("Archive share and permission","Review" if available and writable_hint and usable and min(usable)>0 else "Blocked",share_help+"Preview an import to check actual write access.","destinations"),
      step("CPU, memory and bundled tools","Blocked" if not all(present.values()) or any(v in ("mismatch","unavailable") for v in integrity.values()) else "Ready" if resources["hard_limits_match"] and all(v=="matches" for v in integrity.values()) else "Review","Compare requested versus enforced limits and tool fingerprints. Restart after stopped administrator changes.","settings-panel"),
      step("Disposable sample and reports","Review" if sample else "Pending","A setup sample passed read-back verification. Review its report before proceeding." if sample else "Run the sample in demo mode. For C and D+, check the disposable import report in History.","sample-panel" if mode=="demo" else "history-panel")]
    return {"format":1,"version":__version__,"mode":mode,"transport":"https" if secure else "local development",
            "schema":checked,"dependencies":present,"dependency_versions":tool_versions(present),"tool_integrity":integrity,
            "resources":{"requested_cpu":resources["requested"]["cpu"],"requested_ram_gib":resources["requested"]["ram_gib"],"observed_cpu":resources["kernel"]["cpu"],"observed_memory_bytes":resources["kernel"]["memory_bytes"],"match":resources["hard_limits_match"]},
            "state_storage":{"free_bytes":state_free,"private":bool(state_private)},"setup_steps":setup,
            "version_source":"Packaged OS and source inventory with separate executable checks",
            "source_access":{"physical_approved_ports":0,"synthetic_approved_ports":2 if mode=="demo" else 0,
                             "physical_protection":"unverified","adapter":"synthetic" if mode=="demo" else inventory["adapter"] if inventory else "disabled",
                             "inventory":inventory},
            "native_live_engines_enabled":False,"reviewed_native_import":"Private disposable lab only; unavailable for live USB","reviewed_native_imaging":"Reviewed disposable descriptor only; live USB imaging blocked","activation":activation(db,mode,adapter),"target_qualification":target_qualification(),
            "destinations":{"authorized":len(roots),"available":available,"writable_hint":writable_hint,"pending_review":pending,"lowest_usable_bytes":min(usable) if usable else None},
            "source_approvals_pending_review":approvals,"job_counts":counts,"issues":issues,
            "retention":"No automatic deletion of originals, completed outputs, maps or partial work.",
            "scope":"Redacted: fixed codes, tool names, counts and release status; no identities, paths, credentials, raw errors or reports."}

