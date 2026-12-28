"""Local desktop trust boundary. Regular files and reviewed destination directories only."""
import contextlib
import hashlib
import os
from pathlib import Path
import stat
import unicodedata

CHUNK = 1024 * 1024

class Denied(RuntimeError):
    pass

def stamp(st):
    if not st.st_ino:
        raise Denied("File identity unavailable")
    return [st.st_dev, st.st_ino]

def file_stamp(st):
    return [*stamp(st), st.st_size, st.st_mtime_ns, st.st_ctime_ns]

def ordinary(st):
    if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400:
        raise Denied("Symbolic links and reparse points are excluded")
    return st

def directory(path):
    p = Path(path)
    if not p.is_absolute() or ".." in p.parts:
        raise Denied("Choose an absolute directory")
    for item in reversed([p, *p.parents]):
        if not stat.S_ISDIR(ordinary(item.lstat()).st_mode):
            raise Denied("Directory unavailable")
    return p

def directory_stamp(path):
    p=directory(path)
    if os.name=="nt":
        from .winfiles import dir_identity
        return dir_identity(p)
    return stamp(p.lstat())

def handle_stamp(stream):
    if os.name=="nt":
        from .winfiles import fd_stamp
        return fd_stamp(stream)
    return file_stamp(os.fstat(stream.fileno()))

def handle_identity(stream):
    if os.name=="nt":
        from .winfiles import fd_identity
        return fd_identity(stream)
    return stamp(os.fstat(stream.fileno()))

def component(s):
    if (not isinstance(s, str) or not s or s in (".", "..") or
            any(ord(c) < 32 or 0xd800 <= ord(c) <= 0xdfff or c in '/\\<>:"|?*' for c in s)
            or s.endswith((" ", ".")) or len(s.encode("utf-8")) > 255
            or s.split(".")[0].upper() in {"CON","PRN","AUX","NUL","CONIN$","CONOUT$",
                             *("COM"+n for n in "123456789¹²³"), *("LPT"+n for n in "123456789¹²³")}):
        raise Denied("Name cannot safely be represented on both platforms")
    return s

def name_key(parts):
    return "/".join(unicodedata.normalize("NFC", p).casefold() for p in parts)

def hash_handle(f):
    f.seek(0)
    h = hashlib.sha256()
    for b in iter(lambda: f.read(CHUNK), b""):
        h.update(b)
    return h.hexdigest()

@contextlib.contextmanager
def read_file(path, expected=None):
    """Open only a regular file, verify identity and do not follow a final link."""
    p = Path(path)
    directory(p.parent)
    initial = ordinary(p.lstat())
    if not stat.S_ISREG(initial.st_mode):
        raise Denied("Only regular saved image files are supported")
    if os.name=="nt":
        from .winfiles import file
        with file(p) as f:
            before=handle_stamp(f)
            if expected is not None and before!=expected:
                raise Denied("Image identity or metadata changed")
            yield f
            if handle_stamp(f)!=before:
                raise Denied("Image changed during read")
            directory(p.parent)
            with file(p) as current:
                if handle_stamp(current)!=before:
                    raise Denied("Image path changed during read")
        return
    fd = os.open(p, os.O_RDONLY | getattr(os,"O_BINARY",0) |
                 getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_NONBLOCK",0))
    with os.fdopen(fd,"rb") as f:
        if file_stamp(os.fstat(f.fileno())) != file_stamp(initial):
            raise Denied("Image changed while opening")
        if expected is not None and file_stamp(initial) != expected:
            raise Denied("Image identity or metadata changed")
        yield f
        if file_stamp(os.fstat(f.fileno())) != file_stamp(initial):
            raise Denied("Image changed during read")
        if file_stamp(ordinary(p.lstat())) != file_stamp(initial):
            raise Denied("Image path changed during read")

def mkdir_new(path):
    directory(Path(path).parent)
    Path(path).mkdir(mode=0o700, exist_ok=False)
    return directory_stamp(path)

def publish(stage, target):
    """Never use replacement rename. Linux hard link and Windows exclusive rename."""
    if os.name == "nt":
        os.rename(stage, target)
    else:
        os.link(stage, target, follow_symlinks=False)
        # Keep the stage linked until its final publication evidence is durable.

def sync_directory(path):
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

@contextlib.contextmanager
def resume_stage(path, expected):
    """Writable handle ONLY for an existing app-created private stage, never source."""
    p=Path(path);directory(p.parent)
    if not stat.S_ISREG(ordinary(p.lstat()).st_mode):raise Denied("Invalid staging file")
    if os.name=="nt":
        from .winfiles import stage_file
        with stage_file(p) as f:
            if handle_identity(f)!=expected:raise Denied("Staging file identity changed")
            yield f
        return
    fd=os.open(p,os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    with os.fdopen(fd,"r+b") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode) or handle_identity(f)!=expected or stamp(ordinary(p.lstat()))!=expected:
            raise Denied("Staging file identity changed")
        yield f
