"""Production CLI contracts and disposable qualification helpers.

These functions are deliberately not exposed via HTTP. A future adapter must
establish actual whole-drive identity, block protection, process revocation,
and isolation before these commands can be connected to live media.
"""
import fcntl
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess

TOOLS=("ddrescue","mmls","fls","icat","testdisk","photorec")

def tool(name):
    if name not in TOOLS:raise ValueError("Unrecognized tool")
    path=shutil.which(name)
    if not path:raise RuntimeError(name+" is not bundled or installed")
    return path

def regular_readonly(fd):
    if not stat.S_ISREG(os.fstat(fd).st_mode) or fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:
        raise ValueError("Qualification requires an open read-only regular fixture file")
    return f"/proc/self/fd/{fd}"

def ddrescue_argv(source,output,progress,sector,size,retries=0,first=True,offset=0,length=None,*,reviewed_block=None):
    if reviewed_block is None:
        src=regular_readonly(source);source_size=os.fstat(source).st_size
    else:
        from .c_source import verify_fd
        if reviewed_block.reason!="LAB_ONLY" or not re.fullmatch(r"loop[0-9]+",reviewed_block.name):raise ValueError("Only disposable loop descriptor permitted")
        verify_fd(source,reviewed_block)
        if fcntl.fcntl(source,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:raise ValueError("Read-only block FD required")
        src=f"/proc/self/fd/{source}";source_size=reviewed_block.size
    ost=os.fstat(output);sst=os.fstat(source)
    if (not stat.S_ISREG(ost.st_mode) or ost.st_nlink!=1 or
        fcntl.fcntl(output,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDWR or
        (ost.st_dev,ost.st_ino)==(sst.st_dev,sst.st_ino)):
        raise ValueError("Output must be a distinct exclusive regular file")
    if sector not in (512,4096) or size<=0 or size%sector or size>source_size or retries not in (0,1,2):
        raise ValueError("Invalid fixture geometry or retry budget")
    progress=Path(progress)
    if not progress.is_absolute() or progress.is_symlink() or progress.exists() and not progress.is_file():
        raise ValueError("Map must be a private regular file path")
    length=size-offset if length is None else length
    if type(offset) is not int or type(length) is not int or offset<0 or length<=0 or offset%sector or length%sector or offset+length>size:
        raise ValueError("Invalid acquisition domain")
    opts=["--no-scrape"] if first else [f"--retry-passes={retries}"]
    # No --force, no raw output paths, no shell; reserved FD and private map.
    return [tool("ddrescue"),f"--sector-size={sector}",f"--size={length}",f"--input-position={offset}",*opts,src,f"/proc/self/fd/{output}",str(progress)]

def parse_ddrescue_map(text,size):
    """Parse documented map status and contiguous extent coverage, independently of digest."""
    rows=[];cursor=0
    data=[line.split() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if not data or len(data[0]) not in (2,3):raise ValueError("Missing or invalid map header")
    for parts in data[1:]:
        if len(parts)!=3:raise ValueError("Malformed map extent")
        start,length=int(parts[0],0),int(parts[1],0)
        if start!=cursor or length<=0 or parts[2] not in ("?","*","/","-","+"):raise ValueError("Invalid extent")
        rows.append((start,length,parts[2]));cursor+=length
    if cursor!=size:raise ValueError("Map does not cover logical source")
    return {"readable_bytes":sum(l for _,l,s in rows if s=="+"),"bad_bytes":sum(l for _,l,s in rows if s=="-"),
            "pending_bytes":sum(l for _,l,s in rows if s not in ("+","-")),"extents":rows}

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
