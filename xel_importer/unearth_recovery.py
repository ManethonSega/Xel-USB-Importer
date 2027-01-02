"""Filesystem-aware named candidates from the repaired Unearth fork.

Only the verified image or active drive reader may supply a TSK-approved slice.
The fork's report is untrusted; hashes attest exported bytes, not original data.
Packaged availability requires explicit experimental opt-in and verified staging.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat

from . import recovery_data, native_reader, native_recovery, engine_identity, verified_image
from .devices import SourceDenied
from .importer import portable_name, path_key
from .storage import StorageDenied

FORK = "https://github.com/ManethonSega/Unearth"
REVISION = "5f15ca28a38bddac2efa81af4ea7a3b293e5c605"
READABLE_REVISIONS = (REVISION, "71e3832cb77850eb000245ca5049434efaef6d66", "52b0d1fbfa1b27b75107fac9802430b043d8cff7", "eaf4ab743142a1eaf8ec89fc6771d4b51aae9210")
BACKEND = "tsk+unearth"
METHODS = ("metadata", "content-correlated")


PIN=Path("/opt/xel-importer/unearth-provenance.json")


def pinned_tool():
    binary=shutil.which("unearth")
    try:
        # The root-owned build manifest is generated from a verified git checkout.
        with PIN.open("rb") as f:
            raw=f.read(4097)
        if len(raw)>4096:raise SourceDenied("Unearth provenance exceeds bound")
        record=json.loads(raw,object_pairs_hook=_strict_object)
        if (not binary or engine_identity.status("unearth",binary)!="matches"
                or record!={"repository":FORK,"revision":REVISION,
                            "binary_sha256":engine_identity._entries(engine_identity.TOOL_HASHES)["unearth"][0]}):
            raise SourceDenied("Pinned Unearth build identity unavailable")
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise SourceDenied("Pinned Unearth build identity unavailable") from exc
    return binary


def available():
    if os.environ.get("XEL_EXPERIMENTAL_UNEARTH")!="1" or not native_recovery.available():
        return False
    try:
        pinned_tool()
        return True
    except SourceDenied:
        return False


def _path(raw):
    if not isinstance(raw, str) or not raw or len(raw) > 4096:
        raise SourceDenied("Invalid Unearth report path")
    parts = tuple(raw.split("/"))
    if len(parts) > 64:
        raise SourceDenied("Unearth candidate path depth exceeded")
    try:
        for part in parts:
            portable_name(part, 255)
    except (StorageDenied, UnicodeError) as exc:
        raise SourceDenied("Unsafe Unearth report path") from exc
    return parts


def _strict_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key]=value
    return result


def reference_options(references):
    """Bound and canonicalize independently supplied references, not source paths."""
    if type(references) not in (tuple,list) or len(references)>16:
        raise SourceDenied("At most 16 independent Unearth references")
    result=[];seen=set()
    for ref in references:
        if type(ref) is not str or len(ref)>4096:
            raise SourceDenied("Invalid Unearth reference")
        fields=ref.rsplit(":",2)
        if len(fields)!=3:
            raise SourceDenied("Use relative PATH:SIZE:SHA256 for Unearth references")
        path,size,digest=fields
        parts=_path(path)
        key=tuple(path_key(x) for x in parts)
        if (key in seen or not re.fullmatch(r"[a-zA-Z0-9._-]{1,124}\.txt",parts[-1])
                or not re.fullmatch(r"[1-9][0-9]{0,4}",size) or int(size)>65536
                or not re.fullmatch(r"[a-fA-F0-9]{64}",digest)):
            raise SourceDenied("Invalid or duplicate Unearth reference")
        seen.add(key);result.append(f"{path}:{size}:{digest.lower()}")
    if sum(len(r.encode("utf-8")) for r in result)>32768:
        raise SourceDenied("Unearth reference arguments exceed aggregate bound")
    return tuple(sorted(result))


def options(references=(), inspection=False):
    if type(inspection) is not bool:
        raise SourceDenied("Unearth inspection must be explicitly true or false")
    return reference_options(references),inspection


def policy(references=(), inspection=False):
    refs,inspection=options(references,inspection)
    return hashlib.sha256(json.dumps([REVISION,refs,inspection],ensure_ascii=True).encode()).hexdigest()


class Candidates(list):
    """Exportable bytes plus a non-selectable count from the fork report."""
    def __init__(self, iterable=(), *, report_only=0):
        super().__init__(iterable)
        self.report_only=report_only


def report_rows(path):
    """Incrementally decode a single array. Never interpret a partial tail as EOF."""
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"r",encoding="utf-8") as file:
        st=os.fstat(file.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
            raise SourceDenied("Unsafe Unearth report")
        decoder=json.JSONDecoder(object_pairs_hook=_strict_object)
        buf=""
        state="open"
        while True:
            if not buf:
                buf=file.read(65536)
                if not buf:break
            buf=buf.lstrip(" \t\n\r")
            if not buf:continue
            if state=="open" and buf[0]=="[":
                buf=buf[1:];state="first"
            elif state in ("first","next") and buf[0]=="{":
                while True:
                    try:
                        row,end=decoder.raw_decode(buf)
                        break
                    except json.JSONDecodeError:
                        chunk=file.read(65536)
                        if not chunk:raise
                        buf+=chunk
                yield row
                buf=buf[end:];state="after"
            elif state=="after" and buf[0]==",":
                buf=buf[1:];state="next"
            elif state in ("first","after") and buf[0]=="]":
                buf=buf[1:];state="end"
            else:raise SourceDenied("Invalid Unearth report structure")
        if state!="end":raise SourceDenied("Truncated Unearth report")


def validated_rows(path):
    try:yield from report_rows(path)
    except (ValueError,TypeError,UnicodeError,RecursionError,OSError) as exc:
        raise SourceDenied("Invalid Unearth report") from exc


def outputs(work, *, filesystem="ext4", references=(), inspection=False):
    """Verify the report for the independently identified volume type."""
    label=native_recovery.UNEARTH_LABELS.get(filesystem)
    # The fork reports ext2 and ext3 inode data as recovered. Only ext4
    # requires the separate unverified metadata inspection policy.
    ext=filesystem=="ext4"
    if not label or (not ext and (references or inspection)):
        raise SourceDenied("Invalid filesystem or Unearth inspection options")
    references,inspection=options(references,inspection)
    known={tuple(path.split("/")):(int(size),digest) for path,size,digest in (r.rsplit(":",2) for r in references)}
    work = Path(work)
    if {p.name for p in work.iterdir()} != {"named", "report.json"}:
        raise SourceDenied("Unexpected Unearth staging artifacts")
    named = work / "named"
    if not stat.S_ISDIR(named.lstat().st_mode):
        raise SourceDenied("Unsafe Unearth output directory")
    rows=validated_rows(work/"report.json")
    parents=set()
    expected = {}
    report_only=0
    aliases = set()
    for row in rows:
        # Exact fork recover.rs Volume::fs_label uses this generic token;
        # ext4 admission comes independently from TSK, not this label.
        if (not isinstance(row, dict) or row.get("filesystem") != label
                or type(row.get("volume_offset")) is not int or row["volume_offset"] != 0
                or row.get("method") not in METHODS
                or type(row.get("recovered")) is not bool
                or type(row.get("size")) is not int or row["size"] < 0):
            raise SourceDenied("Unexpected Unearth report provenance")
        parts = _path(row.get("path"))
        alias = parts if filesystem=="hfsx" else tuple(path_key(p) for p in parts)
        if alias in aliases:
            raise SourceDenied("Ambiguous Unearth candidate path")
        aliases.add(alias)
        if (row["recovered"] is False and row.get("sha256")=="" and row.get("method")=="metadata"
                and (row.get("status")=="skipped" or (ext and row.get("status")=="unverified"))):
            report_only+=1
            continue
        if (row["recovered"] != (not ext) or row.get("status") != ("unverified" if ext else "recovered")
                or (not ext and row["method"]!="metadata")
                or row["size"]<=0
                or not isinstance(row.get("sha256"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", row["sha256"])):
            raise SourceDenied("Unearth status, size or digest does not match the selected filesystem")
        if row["method"]=="content-correlated" and known.get(parts)!=(row["size"],row["sha256"]):
            raise SourceDenied("Unearth correlated candidate has no matching independent reference")
        parents.update(parts[:i] for i in range(1,len(parts)))
        expected[parts] = row
    found = {}
    stack = [(named, ())]
    while stack:
        folder, parent = stack.pop()
        for p in folder.iterdir():
            parts = _path("/".join((*parent, p.name)))
            st = p.lstat()
            if stat.S_ISDIR(st.st_mode):
                if parts not in parents:
                    raise SourceDenied("Unexpected Unearth directory")
                stack.append((p, parts))
                continue
            if parts not in expected or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise SourceDenied("Unexpected or unsafe Unearth artifact")
            row = expected[parts]
            if st.st_size!=row["size"]:raise SourceDenied("Unearth size does not match report")
            data = native_recovery._read_regular(p,None)
            if len(data) != row["size"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise SourceDenied("Unearth candidate bytes do not match report")
            if ext and row["method"]=="metadata" and not inspection and recovery_data.nonzero(data):
                raise SourceDenied("Nonzero metadata inspection bytes require explicit opt-in")
            found[parts] = (data,row["method"])
    if set(found) != set(expected):
        raise SourceDenied("Unearth report references missing exports")
    return Candidates(((parts,data,method) for parts,(data,method) in sorted(found.items())),report_only=report_only)


def combined(reader, *, references=(), inspection=False, volume_id=None, filesystem="ext4", discovered=None):
    """Use TSK volume geometry and allocated paths; run Unearth only there."""
    references,inspection=options(references,inspection)
    fd = reader.fd
    if type(fd) is native_reader.AuthorityStream and getattr(reader,"direct_channel",None) is not fd:
        raise SourceDenied("Direct scan approval required")
    streamed=type(fd) in (verified_image.VerifiedImage,native_reader.AuthorityStream)
    if not reader.authorized() or reader.sector not in (512,4096):
        raise SourceDenied("Unearth requires an authorized image or drive")
    if streamed:
        fd.check()
        size=fd.size
    elif (type(fd) is int and stat.S_ISREG(os.fstat(fd).st_mode)
            and fcntl.fcntl(fd,native_reader.F_GET_SEALS)&native_reader.SEALS==native_reader.SEALS
            and 0<os.fstat(fd).st_size<=native_recovery.MAX_INPUT):
        size=os.fstat(fd).st_size
    else:
        raise SourceDenied("Unearth requires a sealed or catalog-verified saved image")
    if filesystem not in native_recovery.UNEARTH_LABELS or (filesystem!="ext4" and (references or inspection)):
        raise SourceDenied("Unexpected Unearth volume type or options")
    inventory=(discovered,) if discovered is not None else reader.inventory()
    volumes = [v for v in inventory if v.filesystem == filesystem and v.status == "readable"]
    if volume_id is not None:
        volumes = [v for v in volumes if v.id == volume_id]
    if len(volumes) != 1:
        raise SourceDenied("Unearth requires one matching readable image volume")
    v = volumes[0]
    start, length = v.slice.start, v.slice.length
    if start < 0 or length <= 0 or start % reader.sector or length % reader.sector or start+length > size:
        raise SourceDenied("Unearth extent outside sealed image")
    if streamed:
        rows=native_recovery.execute_unearth_stream(fd,v.slice,reader.authorized,filesystem=filesystem,references=references,inspection=inspection)
    else:
        data = native_reader._pread(fd, length, start)
        if len(data) != length or not reader.authorized():
            raise SourceDenied("Unearth volume snapshot interrupted")
        rows = native_recovery.execute("unearth", data, filesystem, reader.authorized,references=references,inspection=inspection)
    # HFSX can carry case-distinct names. Keep the actual source names.
    # Destination collision checks still occur independently on export.
    def source_key(path):
        return tuple(path) if filesystem=="hfsx" else tuple(path_key(p) for p in path)
    allocated = {source_key(e.path) for e in v.entries}
    allocated_files = {source_key(e.path) for e in v.entries if e.kind != "dir"}
    result = Candidates(report_only=getattr(rows,"report_only",0))
    for path, payload, method in rows:
        key=source_key(path)
        if key in allocated or any(key[:n] in allocated_files for n in range(1,len(key))):
            raise SourceDenied("Unearth candidate aliases a TSK allocated path")
        result.append((v.id, path, payload, method))
    if not reader.authorized():
        raise SourceDenied("Saved image authorization changed")
    return result

def signatures(report,size,read,on_batch):
    """Verify every proposed source range independently before indexing it."""
    batch=[]
    for item in validated_rows(report):
        if not isinstance(item,dict):raise SourceDenied("Invalid signature record")
        start,n,ext,digest=(item.get(k) for k in ("offset","size","type","sha256"))
        if (type(start) is not int or type(n) is not int or start<0 or n<=0 or start+n>size
                or type(ext) is not str or not re.fullmatch(r"[a-zA-Z0-9_+.-]+",ext)
                or type(digest) is not str or not re.fullmatch("[0-9a-f]{64}",digest)):
            raise SourceDenied("Invalid signature range or type")
        proof=hashlib.sha256()
        for pos in range(start,start+n,1024**2):
            length=min(1024**2,start+n-pos)
            block=read(pos,length)
            if len(block)!=length:raise SourceDenied("Incomplete signature data")
            proof.update(block)
        if proof.hexdigest()!=digest:raise SourceDenied("Unearth signature does not match the source")
        batch.append((start,n,ext,digest))
        if len(batch)==64:
            on_batch(batch)
            batch=[]
    if batch:on_batch(batch)


def manifest(lines):
    """Independent content references. Each invocation consumes one streamed batch."""
    if not isinstance(lines,list):raise SourceDenied("Select a text manifest")
    by_content={}
    for line in lines:
        if not isinstance(line,str):raise SourceDenied("Invalid manifest entry")
        fields=line.rsplit(":",2)
        if (len(fields)!=3 or not re.fullmatch(r"[1-9][0-9]*",fields[1]) or
                len(fields[1])>19 or int(fields[1])>=2**63 or
                not re.fullmatch(r"[a-fA-F0-9]{64}",fields[2])):
            raise SourceDenied("Use one relative path, byte count and SHA-256 per line, separated by colons.")
        path,n,digest=fields
        _path(path)
        by_content.setdefault((int(n),digest.lower()),set()).add(path)
    return by_content


def match_manifest(c,run,lines):
    """Attach name evidence without rewriting original paths or selection keys."""
    index=manifest(lines)
    changed=0
    for key,raw in c.execute("SELECT key,entry FROM recovery_items_r5 WHERE run=?",(run,)):
        item=json.loads(raw)
        names=index.get((item["bytes"],item.get("sha256")))
        if not names:continue
        prior=set(item.get("reference_paths",[]))
        if names<=prior:continue
        item["reference_paths"]=sorted(prior|names)
        c.execute("UPDATE recovery_items_r5 SET entry=? WHERE run=? AND key=?",(json.dumps(item),run,key))
        changed+=1
    return changed
