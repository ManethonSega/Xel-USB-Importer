"""Experimental, bounded ext4 named candidates from the repaired Unearth fork.

Only the existing saved-image worker may supply a detached TSK-approved slice.
The fork's report is untrusted; hashes attest exported bytes, not original data.
No activation in the standard standalone package.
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
REVISION = "42531215e68450bb10534649e7713d43fcafa2f8"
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


def outputs(work):
    """Match all emitted files to unique, bounded, explicitly unverified rows."""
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
    aliases = set()
    for row in rows:
        # Exact fork recover.rs Volume::fs_label uses this generic token;
        # ext4 admission comes independently from TSK, not this label.
        if (not isinstance(row, dict) or row.get("filesystem") != "ext2/3/4"
                or type(row.get("volume_offset")) is not int or row["volume_offset"] != 0
                or row.get("method") not in METHODS
                or row.get("recovered") is not False
                or type(row.get("size")) is not int or row["size"] < 0):
            raise SourceDenied("Unexpected Unearth report provenance")
        parts = _path(row.get("path"))
        alias = tuple(path_key(p) for p in parts)
        if alias in aliases:
            raise SourceDenied("Ambiguous Unearth candidate path")
        aliases.add(alias)
        if row.get("status") == "skipped" and row.get("sha256") == "":
            continue
        if (row.get("status") != "unverified" or not 0 < row["size"] <= native_recovery.MAX_OUTPUT
                or not isinstance(row.get("sha256"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", row["sha256"])):
            raise SourceDenied("Unearth export is not a bounded unverified candidate")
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
            found[parts] = (data,row["method"])
    if set(found) != set(expected):
        raise SourceDenied("Unearth report references missing exports")
    return [(parts,data,method) for parts,(data,method) in sorted(found.items())]


def combined(reader):
    """Use TSK volume geometry and allocated paths; run Unearth only there."""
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
    volumes = [v for v in reader.inventory() if v.filesystem == "ext4" and v.status == "readable"]
    if len(volumes) != 1:
        raise SourceDenied("Unearth requires exactly one TSK-readable ext4 volume")
    v = volumes[0]
    start, length = v.slice.start, v.slice.length
    if start < 0 or length <= 0 or start % 512 or length % 512 or start+length > size:
        raise SourceDenied("Unearth extent outside sealed image")
    if streamed:
        rows=native_recovery.execute_unearth_stream(fd,v.slice,reader.authorized)
    else:
        data = native_reader._pread(fd, length, start)
        if len(data) != length or not reader.authorized():
            raise SourceDenied("Unearth volume snapshot interrupted")
        rows = native_recovery.execute("unearth", data, "ext4", reader.authorized)
    allocated = {tuple(path_key(p) for p in e.path) for e in v.entries}
    allocated_files = {tuple(path_key(p) for p in e.path) for e in v.entries if e.kind != "dir"}
    result = []
    for path, payload, method in rows:
        key=tuple(path_key(p) for p in path)
        if key in allocated or any(key[:n] in allocated_files for n in range(1,len(key))):
            raise SourceDenied("Unearth candidate aliases a TSK allocated path")
        result.append((v.id, path, payload, method))
    if not reader.authorized():
        raise SourceDenied("Saved image authorization changed")
    return result
