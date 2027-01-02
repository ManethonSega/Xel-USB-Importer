"""Filesystem-aware named candidates from the repaired Unearth fork.

Only the existing saved-image worker may supply a detached TSK-approved slice.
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

from . import native_reader, native_recovery, engine_identity, verified_image
from .devices import SourceDenied
from .importer import portable_name, path_key
from .storage import StorageDenied

FORK = "https://github.com/ManethonSega/Unearth"
REVISION = "eaf4ab743142a1eaf8ec89fc6771d4b51aae9210"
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


def outputs(work, *, filesystem="ext4", references=(), inspection=False):
    """Verify the report for the independently identified volume type."""
    label=native_recovery.UNEARTH_LABELS.get(filesystem)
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
    try:
        rows = json.loads(native_recovery._read_regular(work / "report.json", 2*1024**2), object_pairs_hook=_strict_object)
    except (ValueError, UnicodeError) as exc:
        raise SourceDenied("Invalid Unearth report") from exc
    if not isinstance(rows, list) or len(rows) > native_recovery.MAX_NODES:
        raise SourceDenied("Unearth report count exceeds bound")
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
        alias = tuple(path_key(p) for p in parts)
        if alias in aliases:
            raise SourceDenied("Ambiguous Unearth candidate path")
        aliases.add(alias)
        if (row["recovered"] is False and row.get("sha256")=="" and row.get("method")=="metadata"
                and (row.get("status")=="skipped" or (ext and row.get("status")=="unverified"))):
            report_only+=1
            continue
        if (row["recovered"] != (not ext) or row.get("status") != ("unverified" if ext else "recovered")
                or (not ext and row["method"]!="metadata")
                or not 0 < row["size"] <= native_recovery.MAX_OUTPUT
                or not isinstance(row.get("sha256"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", row["sha256"])):
            raise SourceDenied("Unearth status, size or digest does not match the selected filesystem")
        if row["method"]=="content-correlated" and known.get(parts)!=(row["size"],row["sha256"]):
            raise SourceDenied("Unearth correlated candidate has no matching independent reference")
        if len(expected) >= native_recovery.MAX_FILES:
            raise SourceDenied("Excessive Unearth candidate count")
        expected[parts] = row
    if sum(row["size"] for row in expected.values()) > native_recovery.MAX_OUTPUT:
        raise SourceDenied("Unearth output exceeds aggregate bound")
    found = {}
    nodes = 0
    stack = [(named, ())]
    while stack:
        folder, parent = stack.pop()
        for p in folder.iterdir():
            nodes += 1
            if nodes > native_recovery.MAX_NODES:
                raise SourceDenied("Unearth staging entry limit exceeded")
            parts = _path("/".join((*parent, p.name)))
            st = p.lstat()
            if stat.S_ISDIR(st.st_mode):
                if not any(k[:len(parts)] == parts and len(k) > len(parts) for k in expected):
                    raise SourceDenied("Unexpected Unearth directory")
                stack.append((p, parts))
                continue
            if parts not in expected or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise SourceDenied("Unexpected or unsafe Unearth artifact")
            row = expected[parts]
            data = native_recovery._read_regular(p, row["size"])
            if len(data) != row["size"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise SourceDenied("Unearth candidate bytes do not match report")
            if ext and row["method"]=="metadata" and not inspection and any(data):
                raise SourceDenied("Nonzero metadata inspection bytes require explicit opt-in")
            found[parts] = (data,row["method"])
    if set(found) != set(expected):
        raise SourceDenied("Unearth report references missing exports")
    return Candidates(((parts,data,method) for parts,(data,method) in sorted(found.items())),report_only=report_only)


def combined(reader, *, references=(), inspection=False, volume_id=None, filesystem="ext4"):
    """Use TSK volume geometry and allocated paths; run Unearth only there."""
    references,inspection=options(references,inspection)
    fd = reader.fd
    streamed=type(fd) is verified_image.VerifiedImage
    if not reader.authorized() or reader.sector!=512:
        raise SourceDenied("Unearth requires an authorized 512-byte-sector saved image")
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
    volumes = [v for v in reader.inventory() if v.filesystem == filesystem and v.status == "readable"]
    if volume_id is not None:
        volumes = [v for v in volumes if v.id == volume_id]
    if len(volumes) != 1:
        raise SourceDenied("Unearth requires one matching readable image volume")
    v = volumes[0]
    start, length = v.slice.start, v.slice.length
    if start < 0 or length <= 0 or start % 512 or length % 512 or start+length > size:
        raise SourceDenied("Unearth extent outside sealed image")
    if streamed:
        rows=native_recovery.execute_unearth_stream(fd,v.slice,reader.authorized,filesystem=filesystem,references=references,inspection=inspection)
    else:
        data = native_reader._pread(fd, length, start)
        if len(data) != length or not reader.authorized():
            raise SourceDenied("Unearth volume snapshot interrupted")
        rows = native_recovery.execute("unearth", data, filesystem, reader.authorized,references=references,inspection=inspection)
    allocated = {tuple(path_key(p) for p in e.path) for e in v.entries}
    allocated_files = {tuple(path_key(p) for p in e.path) for e in v.entries if e.kind != "dir"}
    result = Candidates(report_only=getattr(rows,"report_only",0))
    for path, payload, method in rows:
        key=tuple(path_key(p) for p in path)
        if key in allocated or any(key[:n] in allocated_files for n in range(1,len(key))):
            raise SourceDenied("Unearth candidate aliases a TSK allocated path")
        result.append((v.id, path, payload, method))
    if not reader.authorized():
        raise SourceDenied("Saved image authorization changed")
    return result
