"""Production CLI contracts and disposable qualification helpers.

These functions are deliberately not exposed via HTTP. A future adapter must
establish actual whole-drive identity, block protection, process revocation,
and isolation before these commands can be connected to live media.
"""
import fcntl
import os
from pathlib import Path
import re
import stat
import subprocess

from .engine_identity import checked_tool

TOOLS=("ddrescue","ddrescuelog","mmls","fls","icat","testdisk","photorec",
       "ffmpeg","ffprobe","raw-identify","dcraw_emu")

def tool(name):
    if name not in TOOLS:raise ValueError("Unrecognized tool")
    return checked_tool(name)

def regular_readonly(fd):
    if not stat.S_ISREG(os.fstat(fd).st_mode) or fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:
        raise ValueError("Qualification requires an open read-only regular fixture file")
    return f"/proc/self/fd/{fd}"

def ddrescue_argv(source,output,progress,sector,size,retries=0,first=True,offset=0,length=None,*,reviewed_block=None,reverse=False,dplus_dynamic=False):
    if reviewed_block is None:
        src=regular_readonly(source);source_size=os.fstat(source).st_size
    else:
        from .c_source import verify_fd
        allowed_loop=reviewed_block.reason=="LAB_ONLY" and re.fullmatch(r"loop[0-9]+",reviewed_block.name)
        allowed_dplus=(dplus_dynamic is True and reviewed_block.reason=="DOCKER_HOTPLUG_AUTHORIZED"
                       and reviewed_block.name=="sdz")
        if not (allowed_loop or allowed_dplus):raise ValueError("Only exact reviewed block descriptor permitted")
        verify_fd(source,reviewed_block)
        if fcntl.fcntl(source,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:raise ValueError("Read-only block FD required")
        if sector!=reviewed_block.sector:raise ValueError("Reviewed block sector geometry changed")
        src=f"/proc/self/fd/{source}";source_size=reviewed_block.size
    ost=os.fstat(output);sst=os.fstat(source)
    if (not stat.S_ISREG(ost.st_mode) or ost.st_nlink!=1 or
        fcntl.fcntl(output,fcntl.F_GETFL)&(os.O_ACCMODE|os.O_APPEND)!=os.O_RDWR or
        (ost.st_dev,ost.st_ino)==(sst.st_dev,sst.st_ino)):
        raise ValueError("Output must be a distinct exclusive regular file")
    if sector not in (512,4096) or size<=0 or size%sector or size!=source_size or size!=ost.st_size or retries not in (0,1,2):
        raise ValueError("Invalid source or output geometry, or retry budget")
    progress=Path(progress)
    if not progress.is_absolute() or progress.is_symlink() or progress.exists() and not progress.is_file():
        raise ValueError("Map must be a private regular file path")
    length=size-offset if length is None else length
    if type(offset) is not int or type(length) is not int or offset<0 or length<=0 or offset%sector or length%sector or offset+length>size:
        raise ValueError("Invalid acquisition domain")
    opts=["--no-trim","--no-scrape"] if first else [f"--retry-passes={retries}"]
    if reverse:opts.append("--reverse")
    # No --force, no raw output paths, no shell; reserved FD and private map.
    return [tool("ddrescue"),f"--sector-size={sector}",f"--size={length}",f"--input-position={offset}",
            f"--output-position={offset}",*opts,src,f"/proc/self/fd/{output}",str(progress)]

def _map_offset(value):
    if re.fullmatch(r"0[xX][0-9a-fA-F]{1,16}", value):
        return int(value, 16)
    if re.fullmatch(r"0[0-7]{1,21}", value):
        return int(value, 8)
    if re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
        return int(value, 10)
    raise ValueError("Invalid map offset or extent length")


def parse_ddrescue_map(text, size, *, sector=1):
    """Validate a GNU rescue map against the reviewed logical source geometry."""
    if type(size) is not int or sector not in (1, 512, 4096) or not 0 < size < 2**63 or size % sector:
        raise ValueError("Invalid source geometry for map")
    lines = (re.split(r"(?:^|[ \t]+)#", line, maxsplit=1)[0].split() for line in text.split("\n"))
    data = (parts for parts in lines if parts)
    header = next(data, ())
    if len(header) not in (2, 3):
        raise ValueError("Missing or invalid map header")
    position = _map_offset(header[0])
    phase = header[1]
    current_pass = header[2] if len(header) == 3 else "1"
    if (position > size or phase not in ("?", "*", "%", "/", "-", "+")
            or not re.fullmatch(r"[1-9][0-9]{0,9}", current_pass) or int(current_pass) > 2**31-1):
        raise ValueError("Invalid rescue position, phase or pass")

    rows = []
    cursor = 0
    totals = dict.fromkeys(("?", "*", "/", "-", "+"), 0)
    for parts in data:
        if len(parts) != 3:
            raise ValueError("Malformed map extent")
        start, length = _map_offset(parts[0]), _map_offset(parts[1])
        status = parts[2]
        if start != cursor or not 0 < length <= size-cursor or length % sector or status not in totals:
            raise ValueError("Invalid map extent or sector geometry")
        rows.append((start, length, status))
        cursor += length
        totals[status] += length
    if cursor != size:
        raise ValueError("Map does not cover logical source")
    return {"readable_bytes": totals["+"], "bad_bytes": totals["-"],
            "pending_bytes": totals["?"] + totals["*"] + totals["/"], "extents": rows,
            "phase": (position, phase, int(current_pass)), "status_bytes": totals}


def validate_rescue_domain(before, after, offset, length):
    """Allow GNU coalescing while requiring unchanged status outside the pass."""
    def clipped(rows, lower, upper):
        sections = []
        if lower>=upper:return sections
        for start, count, status in rows:
            if start>=upper:break
            left, right = max(lower,start), min(upper,start+count)
            if left>=right:continue
            if sections and sections[-1][1:]==(left,status):
                sections[-1]=(sections[-1][0],right,status)
            else:
                sections.append((left,right,status))
        return sections

    end = offset+length
    last_start,last_length,_ = before[-1]
    for lower,upper in ((0,offset),(end,last_start+last_length)):
        if clipped(before,lower,upper)!=clipped(after,lower,upper):
            raise ValueError("Native map coverage changed outside the active acquisition domain")


def tsk_argv(name,fd,sector=512,offset=0,inode=None,deleted=False):
    src=regular_readonly(fd)
    if name not in ("mmls","fls","icat") or sector not in (512,4096) or offset<0 or offset*sector>=os.fstat(fd).st_size:
        raise ValueError("Invalid TSK operation or partition offset")
    base=[tool(name),"-i","raw","-b",str(sector)]
    if name=="mmls":return [*base,src]
    base+=["-o",str(offset)]
    if name=="fls":return [*base,"-r","-p","-d" if deleted else "-u",src]
    if not isinstance(inode,str) or not re.fullmatch(r"[0-9]+(?:-[0-9]+){0,2}",inode):
        raise ValueError("Invalid TSK metadata address")
    return [*base,*(["-r"] if deleted else []),src,inode]

def photorec_argv(fd,destination,types,free_only,partition=1):
    src=regular_readonly(fd);dest=Path(destination)
    if not dest.is_absolute() or not dest.parent.is_dir() or dest.exists() or dest.is_symlink():
        raise ValueError("PhotoRec requires a new output prefix in a private directory")
    if not types or any(t not in ("pdf","png","jpg") for t in types) or not 1<=partition<=4:
        raise ValueError("Unknown type or partition")
    opts=["partition_i386","fileopt","everything","disable"]
    for t in sorted(set(types)):opts.extend((t,"enable"))
    opts.extend((str(partition),"freespace" if free_only else "wholespace","search"))
    return [tool("photorec"),"/d",str(dest),"/cmd",src,",".join(opts)]

def run_cli(argv,fds,work,timeout=60,stdout=subprocess.PIPE):
    return subprocess.run(argv,pass_fds=tuple(fds),cwd=work,env={**os.environ,"LC_ALL":"C","HOME":str(work),"TERM":"xterm"},
                          stdin=subprocess.DEVNULL,stdout=stdout,stderr=subprocess.PIPE,timeout=timeout,check=True)
