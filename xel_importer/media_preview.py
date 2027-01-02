"""Bounded derivative previews for already-authorized saved-file bytes.

The worker receives a private copy, never a source device or host path.  FFmpeg
is restricted to inherited pipes so a crafted container cannot request local or
network resources.  The caller remains responsible for saved-image authority.
"""
import base64
import ctypes
import json
import os
from pathlib import Path, PurePath
import tempfile

from .devices import SourceDenied
from .engine_identity import checked_tool
from .importer import ImportDenied
from . import native_process

WORKER_SCRATCH=8*1024**2
RAW={"cr2","cr3","nef","arw","dng","raf","orf","rw2"}
MEDIA={"mov","avi","mp4","mkv","webm","mpeg","mpg","m4v","wmv","mts","m2ts","mp3","wav","aac","flac","m4a","ogg"}

def confinement_available():
    try:
        libc=ctypes.CDLL(None,use_errno=True);libc.syscall.restype=ctypes.c_long
        ctypes.CDLL("libseccomp.so.2")
        return libc.syscall(444,None,0,1)>=3
    except OSError:return False


def _extension(name):
    if type(name) is not str or len(name)>255 or PurePath(name).name!=name:
        raise ImportDenied("Invalid preview filename")
    return Path(name).suffix.lower().lstrip(".")


def _run(argv,fds,work,authorized,source,limit=WORKER_SCRATCH,*,preview_output=None):
    try:
        return native_process.run(argv,fds,work,authorized,timeout=30,limit=limit,file_limit=WORKER_SCRATCH,
                                  memory_limit=1024**3,confinement_path=source,preview_output=preview_output)
    except (RuntimeError,SourceDenied,OSError) as exc:
        raise ImportDenied("Bounded media preview is unavailable or the file is unsupported") from exc


def _png(source,work,authorized):
    fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        with tempfile.TemporaryFile(dir=work.parent) as picture:
            _run([checked_tool("ffmpeg"),"-v","error","-nostdin","-protocol_whitelist","pipe",
                "-i",f"pipe:{fd}","-frames:v","1","-vf","scale=640:-2:force_original_aspect_ratio=decrease",
                "-f","image2pipe","-vcodec","png","pipe:1"],[fd],work,authorized,source,preview_output=picture)
            if not picture.tell():raise ImportDenied("No preview frame was decoded")
            picture.seek(0)
            return picture.read()
    finally:os.close(fd)


def generate(data,name,authorized):
    """Return sanitized metadata and, when available, one bounded PNG frame."""
    return generate_blocks((data,),name,authorized)


def generate_blocks(blocks,name,authorized,state=None):
    if not confinement_available():raise ImportDenied("Media preview confinement is unavailable")
    ext=_extension(name)
    if ext not in RAW|MEDIA:raise ImportDenied("This file type has no bounded media preview")
    if not authorized():raise ImportDenied("Saved image access changed")
    with tempfile.TemporaryDirectory(prefix="xel-media-",dir=state) as temporary:
        root=Path(temporary);work=root/"work";work.mkdir(mode=0o700);source=root/"source.bin"
        fd=os.open(source,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC,0o600)
        try:
            for data in blocks:
                if not authorized():raise ImportDenied("Saved image access changed")
                if type(data) is not bytes or not data or os.write(fd,data)!=len(data):
                    raise ImportDenied("Private preview copy was incomplete")
            if not os.fstat(fd).st_size:raise ImportDenied("Empty preview file")
            os.fsync(fd)
        finally:os.close(fd)
        if ext in RAW:
            raw=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
            try:
                metadata=_run([checked_tool("raw-identify"),"-u",f"/proc/self/fd/{raw}"],[raw],work,authorized,source,256*1024)
                derivative=root/"derivative.input"
                with derivative.open("xb") as picture:
                    _run([checked_tool("dcraw_emu"),"-h","-W","-q","0","-o","1","-Z","-",f"/proc/self/fd/{raw}"],
                         [raw],work,authorized,source,preview_output=picture)
                    if not picture.tell():raise ImportDenied("RAW file has no decoded preview")
            finally:os.close(raw)
            png=_png(derivative,work,authorized)
            return {"engine":"LibRaw + FFmpeg","metadata":metadata.decode("utf-8","replace")[:4096],
                    "media_type":"image/png","data":base64.b64encode(png).decode("ascii")}
        source_fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            raw=_run([checked_tool("ffprobe"),"-v","error","-protocol_whitelist","pipe",
                "-show_entries","format=format_name,duration:stream=index,codec_type,codec_name,width,height,sample_rate,channels",
                "-of","json",f"pipe:{source_fd}"],[source_fd],work,authorized,source,1024*1024)
        finally:os.close(source_fd)
        try:report=json.loads(raw)
        except (json.JSONDecodeError,UnicodeDecodeError) as exc:raise ImportDenied("FFprobe returned invalid metadata") from exc
        streams=report.get("streams",[])
        if type(streams) is not list or len(streams)>32:raise ImportDenied("Media stream metadata exceeds bounds")
        clean={"format":{k:report.get("format",{}).get(k) for k in ("format_name","duration")},
               "streams":[{k:s.get(k) for k in ("index","codec_type","codec_name","width","height","sample_rate","channels")} for s in streams if type(s) is dict]}
        result={"engine":"FFmpeg/ffprobe","metadata":clean,"media_type":None,"data":None}
        if any(s.get("codec_type")=="video" for s in streams if type(s) is dict):
            png=_png(source,work,authorized);result.update(media_type="image/png",data=base64.b64encode(png).decode("ascii"))
        return result
