"""Strict, disposable native-binary qualification. No physical devices.

The application remains gated separately. This proves CLI behavior on one FAT16
fixture, not general filesystem support, actual USB access or full integration.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from xel_importer import raw_fixture as fixture
from xel_importer.tool_engines import TOOLS,ddrescue_argv,parse_ddrescue_map,tsk_argv,photorec_argv,run_cli,tool

def require(condition,reason):
    if not condition:raise RuntimeError(reason)

def failure(exc):
    data={"status":"failed","reason":str(exc)}
    for name in ("stdout","stderr"):
        value=getattr(exc,name,None)
        if value:
            if isinstance(value,bytes):value=value.decode(errors="replace")
            data[name]=value[-2000:]
    return data

def address(listing,name):
    line=next(l for l in listing.splitlines() if name in l)
    match=re.search(r"([0-9]+(?:-[0-9]+){0,2}):",line)
    if not match:raise RuntimeError("TSK listing has no metadata address")
    return match.group(1)


def mark_preview_tool_presence(report):
    """The separate Run 21 qualifier exercises these parsers end to end."""
    for name in ("ffmpeg","ffprobe","raw-identify","dcraw_emu"):
        if shutil.which(name):
            report[name]={"status":"passed","reason":"Packaged executable present; confined derivative behavior is qualified separately"}


def qualify_large_bounded_domain(work):
    sector=4096
    offset=2**32+sector
    payload=bytes(range(256))*64
    end=offset+len(payload)
    size=end+sector
    source=work/"large-disposable.img"
    mapfile=work/"large-bounded.map"
    excluded={0:b"A"*sector,offset-sector:b"B"*sector,end:b"C"*sector}
    with source.open("wb") as handle:
        handle.truncate(size)
        for position,marker in excluded.items():
            handle.seek(position)
            handle.write(marker)
        handle.seek(offset)
        handle.write(payload)
    source.chmod(0o400)
    with source.open("rb") as handle:
        before=hashlib.file_digest(handle,"sha256").hexdigest()
        with (work/"large-bounded.img").open("x+b") as output:
            output.truncate(size)
            output.flush()
            src,out=handle.fileno(),output.fileno()
            mapfile.write_text(f"0 ? 1\n0 {size} ?\n",encoding="ascii")
            argv=ddrescue_argv(src,out,mapfile,sector,size,offset=offset,length=len(payload))
            run_cli(argv,[src,out],work)
            parsed=parse_ddrescue_map(mapfile.read_text(),size,sector=sector)
            expected=[(0,offset,"?"),(offset,len(payload),"+"),(end,sector,"?")]
            require(parsed["extents"]==expected,"Unexpected coverage outside the selected 64-bit domain")
            blocks=run_cli([tool("ddrescuelog"),f"--block-size={sector}","--list-blocks=+",str(mapfile)],[],work)
            require([int(block) for block in blocks.stdout.split()]==list(range(offset//sector,end//sector)),
                    "GNU ddrescuelog did not confirm the selected 64-bit sector range")
            require(os.pread(out,len(payload),offset)==payload,"Selected high-offset bytes differ")
            require(all(os.pread(out,sector,position)==bytes(sector) for position in excluded),
                    "Excluded source sentinels leaked into the output")
            stat=os.fstat(out)
            require(stat.st_size==size and stat.st_blocks*512<size,"Sparse logical and allocated size mismatch")
            handle.seek(0)
            require(hashlib.file_digest(handle,"sha256").hexdigest()==before,"Disposable source digest changed")
    return {"logical_bytes":size,"allocated_bytes":stat.st_blocks*512,
            "offset_bytes":offset,"rescued_bytes":len(payload),"source_sha256":before}

def main():
    report={name:{"status":"blocked","reason":"Executable not available"} for name in TOOLS}
    raw=fixture.whole_disk("fixture-a")
    large_metrics={}
    with tempfile.TemporaryDirectory() as work:
        work=Path(work);source=work/"disposable.img";source.write_bytes(raw);source.chmod(0o400)
        fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW)
        def check(name,callback,description):
            if not shutil.which(name):return
            try:
                callback()
                report[name]={"status":"passed","reason":description}
            except Exception as exc:report[name]=failure(exc)
        def ddrescue():
            out=os.open(work/"copy.img",os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
            mapfile=work/"copy.map"
            try:
                os.ftruncate(out,len(raw))
                mapfile.write_text(f"0 ? 1\n0 {len(raw)} ?\n",encoding="ascii")
                run_cli(ddrescue_argv(fd,out,mapfile,512,len(raw),length=fixture.CHUNK),[fd,out],work)
                require(mapfile.is_file() and os.pread(out,fixture.CHUNK,0)==raw[:fixture.CHUNK],"First-pass prefix/map mismatch")
                require(parse_ddrescue_map(mapfile.read_text(),len(raw),sector=512)["readable_bytes"]==fixture.CHUNK,
                        "First pass claimed bytes outside its domain")
                run_cli(ddrescue_argv(fd,out,mapfile,512,len(raw)),[fd,out],work)
                cv=parse_ddrescue_map(mapfile.read_text(),len(raw))
                require(cv["readable_bytes"]==len(raw) and (work/"copy.img").read_bytes()==raw,"Resumed full image or coverage mismatch")
            finally:os.close(out)
            large_metrics.update(qualify_large_bounded_domain(work))
        def ddrescuelog():
            require(report["ddrescue"]["status"]=="passed","Acquisition prerequisite failed")
            run_cli([tool("ddrescuelog"),"--done-status",str(work/"copy.map")],[],work)
        listings={}
        def mmls():
            result=run_cli(tsk_argv("mmls",fd),[fd],work).stdout.decode(errors="replace")
            require(any(re.search(r"\b0*32\b",line) and "FAT16" in line.upper() for line in result.splitlines()),"Expected FAT16 partition offset not found")
        def fls():
            listings["live"]=run_cli(tsk_argv("fls",fd,offset=fixture.START),[fd],work).stdout.decode(errors="replace")
            listings["deleted"]=run_cli(tsk_argv("fls",fd,offset=fixture.START,deleted=True),[fd],work).stdout.decode(errors="replace")
            require("HELLO.TXT" in listings["live"] and "OST.TXT" in listings["deleted"],"Expected live or deleted fixture entry missing")
        def icat():
            require(report["fls"]["status"]=="passed","TSK listing prerequisite failed")
            live=run_cli(tsk_argv("icat",fd,offset=fixture.START,inode=address(listings["live"],"HELLO.TXT")),[fd],work).stdout
            deleted=run_cli(tsk_argv("icat",fd,offset=fixture.START,inode=address(listings["deleted"],"OST.TXT"),deleted=True),[fd],work).stdout
            require(live==b"Saved on fixture-a\n","Allocated file bytes differ")
            require(deleted==b"Deleted but still recoverable on fixture-a\n","Deleted file bytes differ")
        def testdisk_version():
            # Only version detection is required: TestDisk repair is intentionally
            # never exposed, and TSK provides the read-only metadata recovery path.
            result=run_cli([shutil.which("testdisk"),"/version"],[],work)
            value=(result.stdout+result.stderr).decode(errors="replace")
            require("TestDisk" in value or "testdisk" in value.lower(),"TestDisk version not reported")
        def photorec():
            run_cli(photorec_argv(fd,work/"carved",["png"],True),[fd],work,timeout=90)
            require(any(p.is_file() and p.read_bytes()==fixture.png() for p in work.glob("carved.*/**/*.png")),"Expected exact unallocated PNG was not recovered")
        try:
            check("ddrescue",ddrescue,"Disposable full/resumed byte comparison and bounded high-offset acquisition on sparse media")
            check("ddrescuelog",ddrescuelog,"Independently confirmed complete map coverage")
            check("mmls",mmls,"Expected FAT16 partition offset")
            check("fls",fls,"Allocated and deleted entries located")
            check("icat",icat,"Allocated and deleted file bytes extracted exactly")
            check("testdisk",testdisk_version,"Actual executable version check only; repair deliberately not enabled")
            check("photorec",photorec,"Known unallocated PNG recovered and byte-compared")
            mark_preview_tool_presence(report)
            unchanged=source.read_bytes()==raw
        finally:os.close(fd)
    report["source_unchanged"]={"status":"passed" if unchanged else "failed","reason":"Original disposable image byte comparison"}
    if large_metrics:report["ddrescue"]["bounded_domain"]=large_metrics
    print(json.dumps(report,indent=2))
    return 0 if all(value["status"]=="passed" for value in report.values()) else 2

if __name__=="__main__":raise SystemExit(main())
