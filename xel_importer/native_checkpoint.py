"""Exact GNU native map journal, with a legacy three-state coverage projection.

SQLite commits a pending record before updating the independently pinned map
file. Only exact old/new map bytes are attributable; unknown/torn content is
retained and refused. Readable image ranges must validate before publication.
"""
import hashlib
import json
import os
import re

from .importer import ImportDenied, identity
from .tool_engines import parse_ddrescue_map

MAX_MAP_BYTES=8*1024**2


def sha(data):return hashlib.sha256(data).hexdigest()


def encode_map(image,parsed):
    position,status,number=parsed["phase"]
    lines=["# Xel canonical GNU ddrescue extent checkpoint",
           "# image "+image["id"]+" source "+image["fingerprint"],
           "# current_pos current_status current_pass",f"0x{position:X} {status} {number}","# pos size status"]
    lines.extend(f"0x{pos:X} 0x{length:X} {state}" for pos,length,state in parsed["extents"])
    data=("\n".join(lines)+"\n").encode("ascii")
    if len(data)>MAX_MAP_BYTES:raise ImportDenied("Native checkpoint map exceeds bound")
    return data


def _project(extents):
    result=[]
    for pos,length,status in extents:
        status=status if status in "+-" else "?"
        if result and result[-1][2]==status:
            last,n,_=result[-1];result[-1]=(last,n+length,status)
        else:result.append((pos,length,status))
    return result


def binding(image,rows,parsed):
    cursor=0;summary=[];extents=[]
    for row in rows:
        pos,n,status,digest=row["offset"],row["bytes"],row["status"],row["hash"]
        if (pos!=cursor or n<=0 or n%image["sector"] or status not in ("?","+","-") or
                (status=="+" and not (isinstance(digest,str) and re.fullmatch(r"[a-f0-9]{64}",digest))) or
                (status!="+" and digest is not None)):
            raise ImportDenied("Native checkpoint range binding invalid")
        cursor+=n;extents.append((pos,n,status));summary.append((pos,n,status,digest))
    if cursor!=image["size"] or _project(extents)!=_project(parsed["extents"]):
        raise ImportDenied("Native checkpoint projection differs from exact map")
    return sha(json.dumps(summary,separators=(",",":")).encode())


def read_map(fd):
    before=os.fstat(fd);size=before.st_size
    if not 0<size<=MAX_MAP_BYTES:raise ImportDenied("Retained native map length invalid")
    data=os.pread(fd,size,0)
    after=os.fstat(fd)
    if len(data)!=size or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
        raise ImportDenied("Retained native map changed")
    return data


def retained_binding(image,record):
    expected=(image["device"],image["inode"],image["map_device"],image["map_inode"],image["root_identity"],image["size"],image["sector"])
    actual=tuple(record[k] for k in ("image_device","image_inode","map_device","map_inode","root_identity","size","sector"))
    if actual!=expected:raise ImportDenied("Native checkpoint destination identity changed")


def validate_record(image,rows,record):
    retained_binding(image,record)
    data=record["map_data"]
    if not isinstance(data,bytes) or not 0<len(data)<=MAX_MAP_BYTES or sha(data)!=record["map_sha256"]:
        raise ImportDenied("Native checkpoint map digest invalid")
    try:parsed=parse_ddrescue_map(data.decode("ascii"),image["size"],sector=image["sector"])
    except (ValueError,UnicodeError) as exc:raise ImportDenied("Native checkpoint map invalid") from exc
    if (parsed["phase"]!=(record["phase_position"],record["phase_status"],record["phase_pass"]) or
            binding(image,rows,parsed)!=record["range_sha256"]):
        raise ImportDenied("Native checkpoint phase or range digest invalid")
    return data


def validate_files(image,rows,record,image_fd,map_fd,authorized):
    if (identity(image_fd)!= (image["device"],image["inode"]) or identity(map_fd)!=(image["map_device"],image["map_inode"]) or
            os.fstat(image_fd).st_size!=image["size"]):
        raise ImportDenied("Native checkpoint file identity or size changed")
    validate_record(image,rows,record)
    for row in rows:
        if not authorized():raise ImportDenied("Native checkpoint publication permission revoked")
        if row["status"]=="+" and sha(os.pread(image_fd,row["bytes"],row["offset"]))!=row["hash"]:
            raise ImportDenied("Native checkpoint retained readable bytes changed")


def validate_previous(rows,new_rows,image_fd,authorized):
    """Previous rescued extents cannot regress or adopt altered bytes."""
    rescued=[(r["offset"],r["offset"]+r["bytes"]) for r in new_rows if r["status"]=="+"]
    idx=0
    for row in rows:
        if row["status"]!="+":continue
        pos=row["offset"];end=pos+row["bytes"]
        while idx<len(rescued) and rescued[idx][1]<=pos:idx+=1
        cursor=pos;k=idx
        while k<len(rescued) and rescued[k][0]<=cursor<rescued[k][1]:
            cursor=rescued[k][1]
            if cursor>=end:break
            k+=1
        if not authorized():raise ImportDenied("Native checkpoint permission revoked")
        if cursor<end or sha(os.pread(image_fd,row["bytes"],pos))!=row["hash"]:
            raise ImportDenied("Previously committed readable range changed or regressed")
