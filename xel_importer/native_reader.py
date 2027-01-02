"""Bounded real filesystem worker for authorized saved and development images.

No HTTP-provided paths, kernel mounts, journal replay, raw device access, or
writes. The process receives only a sealed slice or a verified read channel.
Native parser output is validated before use; production C remains gated.
"""
from dataclasses import dataclass
from contextlib import nullcontext
import binascii
import fcntl
import hashlib
import stat
import sqlite3
from collections.abc import Sequence
from . import inventory_pages as pages
import os
from pathlib import Path
import selectors
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import time
import zlib

from .devices import SourceDenied
from .engine_identity import checked_tool
from . import telemetry
from .verified_image import VerifiedImage, IntegrityDenied
from .c_client import QualificationReader
from .native_process import NativeReleaseUnconfirmed

MAX_IMAGE=128*1024*1024
MAX_LIST=None  # Stream validated metadata separately from bounded payload reads.
SEALS=0x0001|0x0002|0x0004|0x0008 # Linux UAPI; some CPython builds omit the symbols
F_ADD_SEALS=getattr(fcntl,"F_ADD_SEALS",1033)
F_GET_SEALS=getattr(fcntl,"F_GET_SEALS",1034)

@dataclass(frozen=True)
class Slice:
    start:int
    length:int
    sector:int=512

@dataclass(frozen=True)
class NativeEntry:
    path:tuple[str,...]
    kind:str
    size:int
    mtime_ns:int|None
    atime_ns:int|None
    inode:int
    note:str=""
    attribute_id:int|None=None
    sequence:int|None=None
    stream_name:str|None=None
    path_uncertain:bool=False

@dataclass(frozen=True)
class NativeVolume:
    id:str
    label:str
    filesystem:str
    entries:Sequence[NativeEntry]
    slice:Slice
    size:int
    status:str="readable"
    reason:str="Sealed disposable image; userspace read-only parser"

def seal_image(data):
    if not isinstance(data,bytes) or not 512<=len(data)<=MAX_IMAGE or len(data)%512:
        raise SourceDenied("Development image size is invalid")
    fd=os.memfd_create("xel-sealed-image",os.MFD_ALLOW_SEALING|os.MFD_CLOEXEC)
    try:
        view=memoryview(data)
        while view:
            n=os.write(fd,view)
            view=view[n:]
        fcntl.fcntl(fd,F_ADD_SEALS,SEALS)
        if fcntl.fcntl(fd,F_GET_SEALS)&SEALS!=SEALS:raise SourceDenied("Could not seal source image")
        return os.open(f"/proc/self/fd/{fd}",os.O_RDONLY|os.O_CLOEXEC)
    finally:os.close(fd)

def seal_saved(fd,expected_size,expected_hash,authorized):
    """Stream a bounded pinned regular file into a sealed snapshot. Never
    parse mutable storage or consume a path from the browser. The stored SHA
    is the provenance anchor, not merely a fresh hash of changed content.
    """
    start=os.fstat(fd)
    if (not stat.S_ISREG(start.st_mode) or start.st_nlink!=1
        or fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY
        or start.st_size!=expected_size or not 512<=expected_size<=MAX_IMAGE
        or expected_size%512 or not expected_hash):
        raise SourceDenied("Saved image is not a bounded read-only regular file")
    identity=lambda st:(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_nlink)
    dest=os.memfd_create("xel-saved-image",os.MFD_ALLOW_SEALING|os.MFD_CLOEXEC)
    try:
        h=hashlib.sha256()
        for offset in range(0,expected_size,1048576):
            if not authorized():raise SourceDenied("Saved image permission revoked")
            block=os.pread(fd,min(1048576,expected_size-offset),offset)
            if len(block)!=min(1048576,expected_size-offset):raise SourceDenied("Saved image truncated")
            h.update(block)
            view=memoryview(block)
            while view:
                n=os.write(dest,view);view=view[n:]
        if (not authorized() or identity(os.fstat(fd))!=identity(start)
            or h.hexdigest()!=expected_hash):
            raise SourceDenied("Saved image changed or permission revoked")
        fcntl.fcntl(dest,F_ADD_SEALS,SEALS)
        if fcntl.fcntl(dest,F_GET_SEALS)&SEALS!=SEALS:raise SourceDenied("Saved image seal failed")
        return os.open(f"/proc/self/fd/{dest}",os.O_RDONLY|os.O_CLOEXEC)
    finally:os.close(dest)

class AuthorityStream:
    """Only the independently peer-checked qualification channel, never a path.

    Parser receives an inherited private socket. A failed authorization or
    read is fatal, not an ordinary unreadable-filesystem result.
    """
    def __init__(self,reader):
        if type(reader) is not QualificationReader:
            raise SourceDenied("Independent qualification reader required")
        self.reader=reader
        self.size=reader.record.size
        self.check()

    def check(self):
        try:self.reader.check()
        except SourceDenied as exc:raise IntegrityDenied("Authority session interrupted") from exc

    def read(self,offset,length):
        try:return self.reader.read(offset,length)
        except SourceDenied as exc:raise IntegrityDenied("Authority source range unavailable") from exc

    def close(self):
        if not self.reader.close():raise NativeReleaseUnconfirmed("Authority release unconfirmed")

def _stream(fd):
    return isinstance(fd,(VerifiedImage,AuthorityStream))

def _pread(fd,length,offset):
    return fd.read(offset,length) if _stream(fd) else os.pread(fd,length,offset)

def partitions(fd,sector=512):
    """Bound GPT and primary MBR partitions; refuse overlap/truncation/extended.
    GPT CRCs and primary/backup agreement are required. No guessed offsets.
    """
    size=fd.size if _stream(fd) else os.fstat(fd).st_size
    return partition_layout(lambda length,offset:_pread(fd,length,offset),size,sector)


def partition_layout(read,size,sector,*,numbered=False):
    """Parse only bounded layout metadata from an already-authorized reader."""
    if sector not in (512,4096):raise SourceDenied("Unsupported sector size")
    if type(size) is not int or size<sector or size%sector:raise SourceDenied("Invalid disk geometry")
    sectors=size//sector
    def exact(length,offset):
        if offset<0 or length<0 or offset+length>size:
            raise SourceDenied("Partition metadata outside source")
        data=read(length,offset)
        if type(data) is not bytes or len(data)!=length:
            raise SourceDenied("Short partition metadata read")
        return data
    first=exact(sector,0)
    def valid(start,count):
        if not start or not count or start+count>sectors:raise SourceDenied("Partition outside image")
        return Slice(start*sector,count*sector,sector)
    def check_overlap(items):
        ordered=sorted((s for _,s in items),key=lambda p:p.start)
        if any(a.start+a.length>b.start for a,b in zip(ordered,ordered[1:])):
            raise SourceDenied("Overlapping partitions")
        return tuple(items) if numbered else tuple(s for _,s in items)
    def gpt(lba):
        header=exact(sector,lba*sector)
        if header[:8]!=b"EFI PART":raise SourceDenied("Invalid GPT signature")
        rev,hs,crc,reserved=struct.unpack_from("<IIII",header,8)
        if rev!=0x10000 or not 92<=hs<=sector or reserved:raise SourceDenied("Invalid GPT header")
        copy=bytearray(header[:hs]);copy[16:20]=b"\0"*4
        if zlib.crc32(copy)!=crc:raise SourceDenied("GPT header checksum mismatch")
        own,other,lo,hi=struct.unpack_from("<QQQQ",header,24)
        table,n,entry,checksum=struct.unpack_from("<QIII",header,72)
        if own!=lba or other!= (sectors-1 if lba==1 else 1) or not 2<=lo<=hi<sectors-1:
            raise SourceDenied("Invalid GPT geometry")
        table_size=n*entry;table_blocks=(table_size+sector-1)//sector
        if not n or entry<128 or entry%8 or table<2 or table+table_blocks>sectors-1:
            raise SourceDenied("Invalid GPT table bounds")
        if (lba==1 and table+table_blocks>lo) or (lba!=1 and table<=hi):
            raise SourceDenied("GPT table overlaps usable data")
        checksum_seen=0
        allocated=[]
        digest=hashlib.sha256()
        # Batch adjacent records into one authorized read, retaining CRC and
        # primary/backup comparison even for large or extended records.
        batch=max(1,1024**2//entry)
        for i in range(0,n,batch):
            pos=table*sector+i*entry
            length=min(batch,n-i)*entry
            for at in range(0,length,1024**2):
                block=exact(min(1024**2,length-at),pos+at)
                checksum_seen=zlib.crc32(block,checksum_seen)
                digest.update(block)
                if at==0:
                    for offset in range(0,len(block),entry):
                        if any(block[offset:offset+16]):allocated.append((i+offset//entry,block[offset:offset+128]))
        if checksum_seen!=checksum:raise SourceDenied("GPT table checksum mismatch")
        return lo,hi,header[56:72],n,entry,allocated,digest.digest()
    if first[510:512]==b"\x55\xaa":
        mbr=[struct.unpack_from("<B3sB3sII",first,446+i*16) for i in range(4)]
        # Some FAT boot code occupies the bytes where an MBR would store
        # type 0xee. Only accept a plausible volume with in-bounds geometry.
        if first[0] in (0xeb,0xe9):
            bps=int.from_bytes(first[11:13],"little")
            fat=first[54:62] in (b"FAT12   ",b"FAT16   ") or first[82:90]==b"FAT32   "
            if first[3:11]==b"EXFAT   " and first[108] in (9,10,11,12):
                length=int.from_bytes(first[72:80],"little")<<first[108]
            elif bps in (512,1024,2048,4096) and first[13] and not first[13]&(first[13]-1):
                if fat:
                    length=(int.from_bytes(first[19:21],"little") or int.from_bytes(first[32:36],"little"))*bps
                elif first[3:11]==b"NTFS    ":
                    length=int.from_bytes(first[40:48],"little")*bps
                else:length=0
            else:length=0
            # A truncated whole filesystem can still contain readable data.
            # The slice always ends at the physical last byte.
            if sector<=length and (length<=size or fat or first[3:11] in (b"NTFS    ",b"EXFAT   ")):
                return check_overlap([(0,Slice(0,size,sector))])
        protective=any(p[2]==0xee for p in mbr)
        has_gpt=sectors>=4 and (protective or not any(p[2] for p in mbr)) and (exact(8,sector)==b"EFI PART" or
                                      protective and exact(8,size-sector)==b"EFI PART")
        if has_gpt:
            # Hybrid tables mirror some GPT entries. Only use the GPT data,
            # never merge two conflicting maps or use a protective span.
            tables=[]
            for lba in (1,sectors-1):
                try:tables.append(gpt(lba))
                except (IntegrityDenied,NativeReleaseUnconfirmed):raise
                except SourceDenied:
                    if os.environ.get("XEL_MANAGED_USB")!="1":raise
            if not tables:raise SourceDenied("Neither partition table can be read. You can still create a raw image.")
            primary=tables[0]
            if any(t!=primary for t in tables):raise SourceDenied("GPT primary and backup differ")
            lo,hi,_,n,entry,table,_=primary
            slices=[];ids=set()
            for i,e in table:
                if not any(e[:16]):continue
                if not any(e[16:32]) or e[16:32] in ids:raise SourceDenied("Invalid GPT partition identity")
                ids.add(e[16:32])
                start,end=struct.unpack_from("<QQ",e,32)
                if not lo<=start<=end<=hi:raise SourceDenied("GPT partition outside usable range")
                slices.append((i+1,valid(start,end-start+1)))
            if not slices:raise SourceDenied("No GPT partitions")
            return check_overlap(slices)
        if protective:
            mbr=[p if p[2]!=0xee else (0,b"",0,b"",0,0) for p in mbr]
            if not any(p[2] for p in mbr):
                raise SourceDenied("No readable partition table. Try a disk image or signature search.")
        if any(p[2] for p in mbr):
            items=[]
            for i,p in enumerate(mbr,1):
                if p[0] not in (0,0x80) or (p[2]==0 and (p[4] or p[5])):
                    raise SourceDenied("Invalid partition entry")
                if not p[2]:continue
                region=valid(p[4],p[5])
                if p[2] not in (5,15,0x85):
                    items.append((i,region))
                    continue
                base=at=p[4];end=base+p[5];seen=set()
                while True:
                    if at in seen or not base<=at<end:raise SourceDenied("Invalid extended partition chain")
                    seen.add(at)
                    block=exact(sector,at*sector)
                    if block[510:512]!=b"\x55\xaa":raise SourceDenied("Invalid extended partition")
                    start,count=struct.unpack_from("<II",block,454)
                    if not start or at+start+count>end:raise SourceDenied("Logical partition outside container")
                    items.append((4+len(seen),valid(at+start,count)))
                    if block[466]==0:break
                    if block[466] not in (5,15,0x85):raise SourceDenied("Invalid logical partition link")
                    at=base+struct.unpack_from("<I",block,470)[0]
            return check_overlap(items)
    return check_overlap([(0,Slice(0,size,sector))])

def flagged_volume(fd,s):
    """Recognize obvious locked/dirty filesystems before native traversal.
    A clean flag is not a health guarantee. NTFS volume state is checked inside
    the native worker; no actual original is accepted by this fixture reader.
    """
    header=_pread(fd,min(s.length,2048),s.start)
    if header[3:11]==b"-FVE-FS-" or header[:6]==b"LUKS\xba\xbe":
        return "locked","Encrypted volume; image first"
    if header[3:11]==b"EXFAT   " and len(header)>=108:
        if struct.unpack_from("<H",header,106)[0]&6:
            return "dirty","exFAT dirty or media failure flag; image first"
    if len(header)>=2048 and header[1080:1082]==b"\x53\xef":
        state=struct.unpack_from("<H",header,1082)[0]
        incompatible=struct.unpack_from("<I",header,1120)[0]
        if state!=1 or incompatible&4:return "dirty","ext filesystem not clean or requires journal recovery; image first"
    if len(header)>=512 and (header[54:62]==b"FAT16   " or header[82:90]==b"FAT32   "):
        bps=struct.unpack_from("<H",header,11)[0];reserved=struct.unpack_from("<H",header,14)[0]
        fat32=header[82:90]==b"FAT32   "
        width=4 if fat32 else 2
        where=reserved*bps+width
        if bps not in (512,1024,2048,4096) or not reserved or where+width>s.length:
            return "unreadable","Invalid FAT geometry"
        value=int.from_bytes(_pread(fd,width,s.start+where),"little")
        mask=0x0c000000 if fat32 else 0xc000
        if value&mask!=mask:return "dirty","FAT dirty or hard-error flag; image first"
    return None

# Byte and request limits for broker-backed parser processes (not decoded output).
# Preserve the existing per-exchange limit. Rotate an idle persistent parser
# before the next exchange if a full frame budget no longer fits. Inventory
# can walk many metadata entries, so its independent one-shot limit is larger.
BROKER_FRAME_LIMITS=(64*1024*1024,4096)
BROKER_SESSION_LIMITS=(256*1024*1024,16384)
BROKER_LIST_LIMITS=(1024*1024*1024,131072)


class BrokerBudget:
    def __init__(self,bytes_limit,calls_limit):
        self.bytes_left=bytes_limit;self.calls_left=calls_limit

    def admits(self,bytes_needed,calls_needed):
        return bytes_needed<=self.bytes_left and calls_needed<=self.calls_left

    def reserve(self,length):
        # ReadChannel has already validated the individual request. Charge
        # before any source read, including repeated reads of the same range.
        if not self.admits(length,1):raise SourceDenied("Native broker budget exceeded")
        self.bytes_left-=length;self.calls_left-=1


class ReadChannel:
    """Bounded private inherited socket. Nonblocking I/O and one in-flight
    request prevent a malformed child from stalling the supervisor."""
    REQUEST=struct.Struct("=QQ")
    def __init__(self,sock,source,slice_):
        self.socket=sock;self.source=source;self.slice=slice_
        self.socket.setblocking(False)
        self.request=bytearray();self.response=memoryview(b"")
    def ready(self,selector,events,reserve=None):
        if events&selectors.EVENT_READ:
            try:data=self.socket.recv(self.REQUEST.size-len(self.request))
            except BlockingIOError:return
            if not data:
                if self.request or self.response:raise SourceDenied("Native read channel truncated")
                selector.unregister(self.socket);return
            self.request.extend(data)
            if len(self.request)==self.REQUEST.size:
                offset,n=self.REQUEST.unpack(self.request);self.request.clear()
                if not 0<n<=1048576 or offset<self.slice.start or offset+n>self.slice.start+self.slice.length:
                    raise SourceDenied("Native parser requested bytes outside its partition")
                if reserve is not None:reserve(n)
                block=self.source.read(offset,n)
                if getattr(self,"media",False) and block is None:
                    self.response=memoryview(b"\x01")
                else:
                    if len(block)!=n:raise SourceDenied("Native verified byte response truncated")
                    self.response=memoryview(b"\x00"+block if getattr(self,"media",False) else block)
                selector.modify(self.socket,selectors.EVENT_WRITE,"broker")
        elif events&selectors.EVENT_WRITE:
            try:n=self.socket.send(self.response)
            except BlockingIOError:return
            if n<=0:raise SourceDenied("Native read channel closed")
            self.response=self.response[n:]
            if not self.response:selector.modify(self.socket,selectors.EVENT_READ,"broker")

class MarkerStream:
    """Only for the isolated NTFS marker subprocess. The supervisor enforces the slice."""
    def __init__(self,pipe,size):
        self.pipe=pipe
        self.size=size

    def read(self,offset,length):
        self.pipe.sendall(ReadChannel.REQUEST.pack(offset,length))
        data=bytearray()
        while len(data)<length:
            chunk=self.pipe.recv(length-len(data))
            if not chunk:raise SourceDenied('NTFS inspection channel closed')
            data.extend(chunk)
        return bytes(data)


def _run(fd,slice_,args,authorized,limit,timeout=35):
    if not authorized():raise SourceDenied("Source or destination permission revoked")
    try:binary=checked_tool("xel-fs-reader")
    except RuntimeError as exc:raise SourceDenied("Native filesystem reader executable is unavailable or unverified") from exc
    # The binary independently verifies FD seals OR the private inherited
    # channel's peer credentials. Never hand a mutable file descriptor to TSK.
    parent_sock=child_sock=None
    listing=bool(args) and args[0] in ("list","directory","deleted","deleted-ntfs","deleted-exfat")
    streaming=listing and limit is MAX_LIST
    pending=None
    managed=os.environ.get("XEL_MANAGED_USB")=="1"
    env={"LC_ALL":"C","TZ":"UTC","PATH":"/usr/bin:/bin","XEL_PARENT_PID":str(os.getpid())}
    if managed:env["XEL_MANAGED_USB"]="1"
    try:
        if _stream(fd) or (type(fd) is MarkerStream and args==('mount-ntfs-state',)):
            parent_sock,child_sock=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
            channel=ReadChannel(parent_sock,fd,slice_)
            budget=BrokerBudget(*(BROKER_LIST_LIMITS if listing else BROKER_FRAME_LIMITS))
            child_fd=child_sock.fileno();env["XEL_BROKER_SIZE"]=str(fd.size)
        else:child_fd=fd;channel=None
        argv=[binary,str(child_fd),str(slice_.start),str(slice_.length),str(slice_.sector),*map(str,args)]
        p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                           pass_fds=(child_fd,),start_new_session=True,env=env)
        try:
            if child_sock is not None:child_sock.close();child_sock=None
            telemetry.attach(p)
            output=bytearray()
            if streaming:
                pending=pages.spool()
                # Bound amplification by source geometry, time and private storage.
                budget_out=max(32*1024**2,slice_.length*8)
                next_check=pages.MEMORY_BYTES
            deadline=time.monotonic()+(max(timeout,300) if streaming else timeout)
            sink=pages.ListingSink(pending) if streaming else nullcontext()
            with selectors.DefaultSelector() as sel, sink as listing_output:
                sel.register(p.stdout,selectors.EVENT_READ,"stdout")
                if channel:sel.register(parent_sock,selectors.EVENT_READ,"broker")
                while sel.get_map() or p.poll() is None:
                    if not authorized():raise SourceDenied("Source or destination permission revoked during native read")
                    if not managed and time.monotonic()>deadline:raise SourceDenied("Native filesystem worker timed out")
                    if not sel.get_map():
                        # Wait for the process itself, never poll an empty
                        # selector for another 50 ms after both pipes close.
                        try:p.wait(timeout=.05)
                        except subprocess.TimeoutExpired:pass
                        continue
                    for key,events in sel.select(.05):
                        if key.data=="broker":channel.ready(sel,events,None if managed and listing else budget.reserve);continue
                        data=os.read(p.stdout.fileno(),65536)
                        if not data:sel.unregister(p.stdout);continue
                        if streaming:
                            length=listing_output.total+len(data)
                            if not managed and length>budget_out:raise SourceDenied("Native metadata exceeds source geometry budget")
                            if length>=next_check:
                                if pages.space(pages.private_storage())<4*1024**2:
                                    raise SourceDenied('Insufficient private space for inventory')
                                next_check=length+4*1024**2
                            listing_output.write(data)
                            continue
                        output.extend(data)
                        if len(output)>limit:raise SourceDenied("Native filesystem worker exceeded output bound")
                if p.returncode!=0:raise SourceDenied("Native reader refused, damaged or unsupported filesystem")
            if _stream(fd):fd.check()
            if not authorized():raise SourceDenied("Source or destination permission revoked")
            if streaming:
                pending.seek(0)
                result,pending=pending,None
                return result
            return bytes(output)
        finally:
            if p.poll() is None:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired as exc:raise NativeReleaseUnconfirmed("One-shot TSK release unconfirmed") from exc
            telemetry.detach(p)
            p.stdout.close()
    except (OSError,subprocess.SubprocessError) as exc:raise SourceDenied("Native reader unavailable or cleanup failed") from exc
    finally:
        if pending is not None:pending.close()
        if child_sock is not None:child_sock.close()
        if parent_sock is not None:parent_sock.close()


def ntfs_mount_marker(fd,slice_,authorized):
    """Independent bounded unprivileged parser check; no mount grant.

    Callers bind the checked byte channel and exact scope to their separate
    source authorization. A refusal, I/O failure or unknown marker propagates.
    """
    if os.geteuid()==0:
        raise SourceDenied('NTFS eligibility parser requires a non-root authority')
    result=_run(fd,slice_,('mount-ntfs-state',),authorized,64,timeout=35)
    if result!=b'XELNTFS-MOUNT-CLEAN-MARKER-1\n':
        raise SourceDenied('NTFS mount eligibility unproved')
    return 'clean'


class PersistentReadSession:
    """One bounded private parser process, for a single authorized slice.

    Source stays in the supervisor. No request may be retried after error.
    Per-exchange deadline is checked around the broker's existing bounded
    synchronous read, not claimed to interrupt kernel/SMB blocking calls.
    """
    REQUEST=struct.Struct("=QQQQ")
    RESPONSE=struct.Struct("=QQQQQ")
    BUDGET=64  # rotate before the child hard limit of 128 requests

    def __init__(self,source,slice_,authorized):
        self.source=source;self.slice=slice_;self.authorized=authorized
        self.process=None;self.parent=None;self.channel=None;self.count=0
        self.broker_budget=BrokerBudget(*BROKER_SESSION_LIMITS)
        self.closed=False

    def start(self):
        if self.closed or self.process is not None or not self.authorized():
            raise SourceDenied("Native stream authorization revoked or already started")
        source=self.source;slice_=self.slice
        child=None
        try:
            try:binary=checked_tool("xel-fs-reader")
            except RuntimeError as exc:raise SourceDenied("Native filesystem reader executable is unavailable or unverified") from exc
            env={"LC_ALL":"C","TZ":"UTC","PATH":"/usr/bin:/bin","XEL_PARENT_PID":str(os.getpid())}
            if _stream(source):
                self.parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
                self.channel=ReadChannel(self.parent,source,slice_)
                child_fd=child.fileno();env["XEL_BROKER_SIZE"]=str(source.size)
            else:child_fd=source
            self.process=subprocess.Popen([binary,str(child_fd),str(slice_.start),str(slice_.length),
                str(slice_.sector),"stream"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,pass_fds=(child_fd,),start_new_session=True,env=env)
            if child is not None:child.close();child=None
            os.set_blocking(self.process.stdin.fileno(),False)
            os.set_blocking(self.process.stdout.fileno(),False)
            # Avoid thousands of short pipe wakeups for a single bounded
            # response. The kernel may refuse sizing, so preserve the default.
            if hasattr(fcntl,'F_SETPIPE_SZ'):
                try:fcntl.fcntl(self.process.stdout.fileno(),fcntl.F_SETPIPE_SZ,1<<20)
                except OSError:pass
            telemetry.attach(self.process)
        except BaseException:
            self.close(abort=True)
            raise
        finally:
            if child is not None:child.close()

    def _check(self,deadline,*,verify=False):
        process=self.process
        if self.closed or process is None or process.poll() is not None or not self.authorized():
            raise SourceDenied("Native stream closed, exited or revoked")
        if verify and _stream(self.source):self.source.check()
        if self.closed or self.process is not process or process.poll() is not None:
            raise SourceDenied("Native stream exited during authorization")
        if time.monotonic()>=deadline:raise SourceDenied("Native stream deadline exceeded")

    def needs_rotation(self):
        return (self.count>=self.BUDGET or
                self.channel is not None and not self.broker_budget.admits(*BROKER_FRAME_LIMITS))

    def read(self,inode,offset,length,expected,timeout=35):
        p=self.process;deadline=time.monotonic()+timeout
        try:
            if (self.needs_rotation() or any(type(n) is not int for n in (inode,offset,length,expected))
                or not 0<=inode<2**63 or not 0<=offset<2**63 or not 0<=expected<=length<=1048576):
                raise SourceDenied("Invalid native stream request or exhausted rotation budget")
            token=secrets.randbits(64)
            pending=memoryview(self.REQUEST.pack(token,inode,offset,length))
            out=bytearray();goal=self.RESPONSE.size+expected
            frame_budget=BrokerBudget(*BROKER_FRAME_LIMITS)
            def reserve(n):
                self._check(deadline)
                frame_budget.reserve(n)
                self.broker_budget.reserve(n)
            self._check(deadline,verify=True)
            with selectors.DefaultSelector() as sel:
                sel.register(p.stdin,selectors.EVENT_WRITE,"input")
                sel.register(p.stdout,selectors.EVENT_READ,"output")
                if self.channel:sel.register(self.parent,selectors.EVENT_READ,"broker")
                while len(out)<goal or pending:
                    ready=sel.select(.05)
                    if not ready:self._check(deadline)
                    for key,events in ready:
                        # Recheck after each wait. For a broker request reserve()
                        # independently authorizes before fetching any bytes.
                        if key.data!="broker" or events&selectors.EVENT_WRITE:self._check(deadline)
                        if key.data=="input":
                            try:n=os.write(p.stdin.fileno(),pending)
                            except BlockingIOError:continue
                            if n<=0:raise SourceDenied("Native request pipe closed")
                            pending=pending[n:]
                            if not pending:sel.unregister(p.stdin)
                        elif key.data=="broker":
                            self.channel.ready(sel,events,reserve)
                            try:sel.get_key(self.parent)
                            except KeyError as exc:raise SourceDenied("Native stream broker closed") from exc
                            self._check(deadline)
                            # Deliver the newly authorized bytes immediately if
                            # possible. A partial write retains write interest.
                            if events&selectors.EVENT_READ and self.channel.response:
                                self.channel.ready(sel,selectors.EVENT_WRITE,reserve)
                        else:
                            if pending:raise SourceDenied("Unsolicited native stream response")
                            try:data=os.read(p.stdout.fileno(),min(1<<20,goal-len(out)+1))
                            except BlockingIOError:continue
                            if not data:raise SourceDenied("Native stream reply truncated")
                            out.extend(data)
                            if len(out)>goal:raise SourceDenied("Native stream reply exceeded frame")
                            if len(out)>=self.RESPONSE.size and self.RESPONSE.unpack_from(out)!=(token,inode,offset,length,expected):
                                raise SourceDenied("Native stream reply identity or length mismatch")
                if self.channel and (self.channel.request or self.channel.response):
                    raise SourceDenied("Native stream reply with incomplete broker exchange")
                if sel.select(0):raise SourceDenied("Unexpected pending native stream traffic")
                self._check(deadline,verify=True)
            self.count+=1
            return bytes(out[self.RESPONSE.size:])
        except BaseException:
            self.close(abort=True)
            raise

    def close(self,*,abort=False):
        # A successful exchange is not enough: close the command pipe and
        # require a clean terminal EOF with no unsolicited broker/output data.
        # On errors kill/reap; never treat an unreaped process as released.
        was_closed=self.closed;self.closed=True
        p=self.process
        if p is None:
            if self.parent is not None:self.parent.close();self.parent=None
            return
        try:
            if not abort and not was_closed:
                if p.poll() is not None:raise SourceDenied("Native stream exited before deliberate close")
                p.stdin.close()
                deadline=time.monotonic()+5
                with selectors.DefaultSelector() as sel:
                    sel.register(p.stdout,selectors.EVENT_READ,"output")
                    if self.parent is not None:sel.register(self.parent,selectors.EVENT_READ,"broker")
                    while sel.get_map() or p.poll() is None:
                        if time.monotonic()>deadline:raise SourceDenied("Native stream terminal deadline exceeded")
                        for key,_ in sel.select(.05):
                            try:data=os.read(key.fd,1)
                            except BlockingIOError:continue
                            if data:raise SourceDenied("Unexpected native stream terminal traffic")
                            sel.unregister(key.fileobj)
                if p.returncode!=0:raise SourceDenied("Native stream terminal exit failed")
        finally:
            if p.poll() is None:
                try:os.killpg(p.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired as exc:raise NativeReleaseUnconfirmed("Native stream release unconfirmed") from exc
            telemetry.detach(p)
            p.stdin.close();p.stdout.close();self.process=None
            if self.parent is not None:self.parent.close();self.parent=None



def _exfat_metadata(source,name,inode):
    # TSK 4.12 fatfs numbers 32-byte directory slots from 3 at the
    # exFAT cluster heap. A regular user file (0x85) may use the same
    # display name as TSK's allocated system structures.
    code={"$ALLOC_BITMAP":0x81,"$UPCASE_TABLE":0x82,"$VOLUME_GUID":0xa0,
          "$TEX_FAT":0xa1,"$ACCESS_CONTROL_TABLE":0xe2,"$EMPTY_VOLUME_LABEL":0x83}.get(name)
    if name.endswith(" (Volume Label Entry)"):code=0x83
    if code is None:return False
    fd,scope=source
    if scope.length<512 or scope.start<0 or inode<3:
        raise SourceDenied("Invalid exFAT metadata address")
    boot=_pread(fd,512,scope.start)
    if len(boot)!=512 or boot[3:11]!=b"EXFAT   " or not 9<=boot[108]<=12:
        raise SourceDenied("Invalid exFAT geometry")
    heap=int.from_bytes(boot[88:92],"little")<<boot[108]
    offset=heap+32*(inode-3)
    if not heap or offset+32>scope.length:
        raise SourceDenied("exFAT directory record outside partition")
    entry=_pread(fd,32,scope.start+offset)
    if len(entry)!=32:raise SourceDenied("Incomplete exFAT directory record")
    # The high bit denotes an in-use slot. TSK may also report the
    # formatter's reserved, unused GUID entry in an allocated directory.
    return (entry[0]&0x7f)==(code&0x7f)


def parse_listing(data,*,source=None,authorized=lambda:True,prefix=()):
    try:
        with pages.protocol(data) as (header,records,large):
            if not header.startswith(b"XEL1\t"):raise ValueError("Invalid native header")
            fs=header[5:].decode("ascii")
            if fs not in ("ntfs","exfat","fat32","fat16","fat12","ext2","ext3","ext4","hfs+","hfsx"):raise SourceDenied("Unsupported filesystem")
            note="Filesystem timestamps have limited precision" if fs!="ext4" else ""
            result=pages.Pages(note) if large else []
            directory={0:()};paths=set();buffered=[];references=0
            for idx,line in records:
                if idx%2048==0 and not authorized():raise SourceDenied("Inventory permission withdrawn")
                ident,parent,inode,kind,size,mtime,atime,name=line.split(b"\t")
                if int(ident)!=idx or (not large and int(parent) not in directory) or not 0<=int(inode)<2**63:
                    raise ValueError("Invalid parent or metadata address")
                name=binascii.unhexlify(name).decode("utf-8","strict")
                if not name or name in (".","..") or "/" in name or "\0" in name:
                    raise ValueError("Invalid path component")
                kind=kind.decode("ascii");size=int(size)
                if kind not in ("file","dir","link","special","unreadable","deleted") or not 0<=size<2**63 or kind not in ("file","deleted") and size:
                    raise ValueError("Invalid entry")
                if (source is not None and fs=="exfat" and int(parent)==0 and kind in ("file","unreadable","deleted")
                        and _exfat_metadata(source,name,int(inode))):
                    continue
                base=prefix if int(parent)==0 else result.parent(int(parent)) if large else directory[int(parent)]
                path=(*base,name)
                if path in paths:raise ValueError("Duplicate path")
                if os.environ.get("XEL_MANAGED_USB")!="1" and len(pages.key(path))>262144:raise ValueError("Expanded path exceeds manifest byte budget")
                # A tiny wire listing can expand into a very deep tree.
                # Spill before the tuple cache grows with the sum of depths.
                references+=len(path)
                if not large and references>262144:
                    result=pages.Pages(note)
                    for prior_id,prior in buffered:result.append(prior_id,prior)
                    large=True
                    paths.clear();directory.clear();buffered.clear()
                if not large:
                    paths.add(path)
                    if kind=="dir":directory[idx]=path
                def timestamp(x):
                    value=int(x)*10**9
                    return value if 0<value<2**63 else None
                m,a=timestamp(mtime),timestamp(atime)
                if m is None or a is None:m=a=None
                entry=NativeEntry(path,kind,size,m,a,int(inode),note)
                if large:result.append(idx,entry)
                else:
                    result.append(entry)
                    buffered.append((idx,entry))
            if not authorized():raise SourceDenied("Inventory permission withdrawn")
            return fs,result.seal() if large else tuple(result)
    except (ValueError,UnicodeError,OverflowError,sqlite3.Error,OSError) as exc:
        raise SourceDenied("Native inventory is malformed, ambiguous or could not be stored") from exc


def parse_ntfs_deleted(data,*,authorized=lambda:True):
    """Separate strict protocol for candidate MFT paths and DATA streams."""
    try:
        with pages.protocol(data) as (header,records,large):
            if header!=b"XELNTFS1":raise ValueError("Invalid NTFS header")
            note="Deleted MFT candidate; original integrity unknown"
            entries=pages.Pages(note,ntfs=True) if large else []
            paths=set();addresses=set();records_by_path={}
            def component(encoded):
                name=binascii.unhexlify(encoded).decode("utf-8","strict")
                if not name or name in (".","..") or any(c in name for c in ("/","\0",":")):
                    raise ValueError("Invalid metadata path component")
                return name
            def timestamp(raw):
                value=int(raw)*10**9
                return value if 0<value<2**63 else None
            for n,line in records:
                if n%2048==0 and not authorized():raise SourceDenied("Inventory permission withdrawn")
                ident,addr,seq,attr,size,mtime,atime,uncertain,path,stream=line.split(b"\t")
                addr,seq,attr,size=int(addr),int(seq),int(attr),int(size)
                if int(ident)!=n or not 16<=addr<2**63 or not 0<seq<2**32 or not 0<attr<2**16 or not 0<=size<2**63 or uncertain not in (b"0",b"1"):
                    raise ValueError("Invalid deleted NTFS address or geometry")
                components=tuple(component(x) for x in path.split(b"/"))
                stream_name=component(stream) if stream else None
                if len(components)>64 or (components,stream_name) in paths or (addr,seq,attr) in addresses:
                    raise ValueError("Ambiguous deleted NTFS metadata or attribute")
                entry=NativeEntry(components,"deleted",size,timestamp(mtime),timestamp(atime),addr,
                                  note,attr,seq,stream_name,uncertain==b"1")
                if large:entries.append(n,entry)
                else:
                    if records_by_path.setdefault(components,(addr,seq))!=(addr,seq):
                        raise ValueError("Multiple deleted records claim the same original path")
                    paths.add((components,stream_name));addresses.add((addr,seq,attr))
                    entries.append(entry)
            if not authorized():raise SourceDenied("Inventory permission withdrawn")
            return entries.seal() if large else tuple(entries)
    except (ValueError,UnicodeError,OverflowError,sqlite3.Error,OSError) as exc:
        raise SourceDenied("Malformed, ambiguous or unwritable deleted NTFS metadata") from exc


class ImageReader:
    """Exclusive bounded fixture session. Never accepts physical block devices."""
    def __init__(self,data,authorized=lambda:True,*,persistent=False):
        self.fd=seal_image(data);self.authorized=authorized
        self.volumes=();self.deleted={};self.deleted_volumes={};self.sector=512
        self.persistent=persistent;self.session=None;self.stream_failed=False;self.native_release_unconfirmed=False
    @classmethod
    def saved(cls,fd,size,digest,authorized,sector=512):
        if sector not in (512,4096) or size%sector:raise SourceDenied("Saved image sector geometry invalid")
        self=cls.__new__(cls)
        self.fd=seal_saved(fd,size,digest,authorized)
        self.authorized=authorized;self.volumes=();self.deleted={};self.deleted_volumes={};self.sector=sector
        self.persistent=False;self.session=None;self.stream_failed=False;self.native_release_unconfirmed=False
        return self
    @classmethod
    def verified(cls,fd,size,digests,authorized,sector=512):
        if sector not in (512,4096) or size%sector:raise SourceDenied("Saved image sector geometry invalid")
        self=cls.__new__(cls)
        self.fd=VerifiedImage(fd,size,digests,authorized)
        self.authorized=authorized;self.volumes=();self.deleted={};self.deleted_volumes={};self.sector=sector
        self.persistent=False;self.session=None;self.stream_failed=False;self.native_release_unconfirmed=False
        return self
    @classmethod
    def authority(cls,reader,authorized):
        if reader.record.sector not in (512,4096) or reader.record.size%reader.record.sector:
            raise SourceDenied("Authority source sector geometry invalid")
        self=cls.__new__(cls)
        self.fd=AuthorityStream(reader)
        self.authorized=authorized;self.volumes=();self.deleted={};self.deleted_volumes={};self.sector=reader.record.sector
        self.persistent=True;self.session=None;self.stream_failed=False;self.native_release_unconfirmed=False
        return self

    def _close_session(self):
        if self.session is not None:
            try:self.session.close()
            except NativeReleaseUnconfirmed:
                self.native_release_unconfirmed=True
                raise
            self.session=None

    def close(self):
        # A failed close must never leave this reader reusable.
        self.stream_failed=True
        self._close_session()
        if self.fd is not None:
            fd=self.fd
            if isinstance(fd,AuthorityStream):fd.close()
            elif not _stream(fd):os.close(fd)
            self.fd=None
        if self.native_release_unconfirmed:raise NativeReleaseUnconfirmed("Earlier TSK release unconfirmed")
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def use_recovered_slice(self,start,sectors):
        """One reviewed saved FAT16 partition candidate, never a live device."""
        verified = type(self.fd) is VerifiedImage
        if (self.fd is None or (_stream(self.fd) and not verified) or self.sector!=512 or
                type(start) is not int or type(sectors) is not int or start<=0 or sectors<=0):
            raise SourceDenied("Unsupported recovered partition input")
        size=self.fd.size if verified else os.fstat(self.fd).st_size
        if ((not verified and (size>MAX_IMAGE or fcntl.fcntl(self.fd,F_GET_SEALS)&SEALS!=SEALS)) or
                (start+sectors)*512>size or partitions(self.fd,512)!=(Slice(0,size,512),)):
            raise SourceDenied("Recovered partition overlaps a known layout or exceeds the verified image")
        header=_pread(self.fd,512,start*512)
        if len(header)!=512 or header[510:512]!=b"\x55\xaa" or header[54:62]!=b"FAT16   ":
            raise SourceDenied("Recovered candidate is not a recognizable FAT16 boot sector")
        bps=struct.unpack_from("<H",header,11)[0]
        direct=struct.unpack_from("<H",header,19)[0] or struct.unpack_from("<I",header,32)[0]
        if bps!=512 or direct!=sectors:raise SourceDenied("Recovered FAT16 geometry does not agree with candidate")
        self.recovered_slice=Slice(start*512,sectors*512,512)
    def probe_evidence(self):
        """Supplemental header evidence on the existing validated read handle.

        This opt-in diagnostic does not change inventory, authorize a mount,
        or choose an engine. Independent low-level type evidence is still
        required. No source path, executable or new dependency is accepted.
        """
        from .volume_probe import acquire_header_evidence
        self._close_session()
        if self.stream_failed or self.fd is None or not self.authorized():
            raise SourceDenied("Read handle closed or authorization revoked")
        size=self.fd.size if _stream(self.fd) else os.fstat(self.fd).st_size
        scopes=partitions(self.fd,self.sector)
        if not self.authorized():raise SourceDenied("Authorization revoked during probe")
        return tuple((s,acquire_header_evidence(
            lambda offset,length:_pread(self.fd,length,offset), start=s.start,
            length=s.length, source_size=size, sector=s.sector,
            authorized=self.authorized)) for s in scopes)

    def _index_grant(self):
        # Parsing can take longer than the peer's 15-second idle timeout.
        # Use the existing authenticated check, never extend the approval.
        last=time.monotonic()
        def valid():
            nonlocal last
            if not self.authorized():return False
            if isinstance(self.fd,AuthorityStream) and time.monotonic()-last>=3:
                self.fd.check()
                last=time.monotonic()
            return True
        return valid

    def _directory(self,s,folder):
        """Resolve names against allocated child records. Never accept a client inode."""
        address="root"
        seen=set()
        for level in range(len(folder)+1):
            fs,items=parse_listing(_run(self.fd,s,["directory",address],self.authorized,MAX_LIST),
                source=(self.fd,s) if not level else None,authorized=self._index_grant(),
                prefix=folder[:level])
            if level==len(folder):return fs,items
            address=next((e.inode for e in items if e.kind=="dir" and e.path==folder[:level+1]),None)
            if address is None or address in seen:raise SourceDenied("Folder unavailable or changed")
            seen.add(address)

    def inventory(self,folder=None):
        """None walks all files for search or transfer. A path reads its ancestors and one level."""
        self._close_session()
        self.deleted={};self.deleted_volumes={}
        if self.stream_failed:raise SourceDenied("Native stream previously failed")
        if self.fd is None or not self.authorized():raise SourceDenied("Read handle closed or authorization revoked")
        result=[]
        recovered=getattr(self,"recovered_slice",None)
        from . import iso_reader
        size=self.fd.size if _stream(self.fd) else os.fstat(self.fd).st_size
        whole=Slice(0,size,self.sector)
        iso=not recovered and iso_reader.present(self.fd,whole)
        try:
            slices=list((recovered,) if recovered else partitions(self.fd,self.sector))
        except (IntegrityDenied,NativeReleaseUnconfirmed):
            raise
        except SourceDenied:
            if not iso:raise
            slices=[]
        if iso and not any(s.start==0 for s in slices):
            slices.append(whole)
        for i,s in enumerate(slices,1):
            if not self.authorized():raise SourceDenied("Authorization revoked during inventory")
            vid=f"volume-{i:02d}"
            if folder and folder[0]!=vid:continue
            subpath=tuple(folder[1:]) if folder is not None else None
            flag=flagged_volume(self.fd,s)
            if flag:
                result.append(NativeVolume(vid,vid,"unknown",(),s,s.length,*flag));continue
            try:
                if not recovered and iso_reader.present(self.fd,s):
                    fs,entries="iso9660",iso_reader.inventory(self.fd,s,self.authorized,subpath)
                elif folder is not None:
                    fs,entries=self._directory(s,subpath)
                else:
                    fs,entries=parse_listing(_run(self.fd,s,["list"],self.authorized,MAX_LIST),source=(self.fd,s),authorized=self._index_grant())
                if recovered and fs!="fat16":raise SourceDenied("Recovered candidate filesystem differs")
                result.append(NativeVolume(vid,vid,fs,entries,s,s.length,reason=(
                    "Recovered FAT16 candidate; original partition table unknown; sealed read-only parser" if recovered else
                    "Independent disposable authority; userspace read-only parser" if isinstance(self.fd,AuthorityStream)
                    else "Catalog-verified chunk stream; userspace read-only parser" if _stream(self.fd)
                    else "Sealed image snapshot; userspace read-only parser")))
            except SourceDenied as exc:
                if isinstance(exc,NativeReleaseUnconfirmed):
                    self.native_release_unconfirmed=True
                    raise
                if isinstance(exc,IntegrityDenied):raise
                if _stream(self.fd):self.fd.check()
                if not self.authorized():raise
                result.append(NativeVolume(vid,vid,"unknown",(),s,s.length,"unreadable",str(exc)))
        self.volumes=tuple(result)
        return self.volumes
    def deleted_inventory(self):
        """Conservative FAT, NTFS and clean readable exFAT deleted metadata. Short-tail fallback is FAT16/32 only.

        A dirty/flagged volume is not retried. A failed allocated inventory
        is not promoted to readable because a candidate scan succeeds.
        """
        if isinstance(self.fd,AuthorityStream) and getattr(self,"direct_channel",None) is not self.fd:raise SourceDenied("Direct scan approval required")
        self._close_session()
        self.deleted={};self.deleted_volumes={}
        for v in self.volumes:
            if v.status=="unreadable":
                # Only the native reader's separate bounded FAT recovery
                # mode may validate this failed tree, never guess a layout.
                if flagged_volume(self.fd,v.slice):continue
            elif v.status!="readable" or v.filesystem not in ("fat12","fat16","fat32","ntfs","exfat"):
                continue
            try:
                if v.status=="readable" and v.filesystem=="ntfs":
                    fs="ntfs";entries=parse_ntfs_deleted(_run(self.fd,v.slice,["deleted-ntfs"],self.authorized,MAX_LIST),authorized=self._index_grant())
                else:
                    command="deleted-exfat" if v.status=="readable" and v.filesystem=="exfat" else "deleted"
                    fs,entries=parse_listing(_run(self.fd,v.slice,[command],self.authorized,MAX_LIST),authorized=self._index_grant())
            except SourceDenied as exc:
                if isinstance(exc,NativeReleaseUnconfirmed):
                    self.native_release_unconfirmed=True
                    raise
                if isinstance(exc,IntegrityDenied):raise
                if _stream(self.fd):self.fd.check()
                if not self.authorized() or v.status=="readable":raise
                continue
            if fs not in ("fat12","fat16","fat32","ntfs","exfat") or v.status=="readable" and fs!=v.filesystem or v.status!="readable" and fs not in ("fat16","fat32"):
                raise SourceDenied("Deleted inventory filesystem changed")
            self.deleted[v.id]=entries if isinstance(entries,pages.Pages) and entries.ntfs else tuple(e for e in entries if e.kind=="deleted")
            self.deleted_volumes[v.id]=v
        return self.deleted

    def read(self,volume,path,offset,length,deleted=False,attribute_id=None):
        if deleted and isinstance(self.fd,AuthorityStream) and getattr(self,"direct_channel",None) is not self.fd:raise SourceDenied("Direct scan approval required")
        if self.fd is None or type(offset) is not int or type(length) is not int or offset<0 or not 0<=length<=1048576:
            raise SourceDenied("Invalid native file read")
        v=self.deleted_volumes.get(volume) if deleted else next((v for v in self.volumes if v.id==volume and v.status=="readable"),None)
        values=(self.deleted.get(v.id,()) if deleted else v.entries) if v else ()
        entry=(values.find(tuple(path),attribute_id) if isinstance(values,pages.Pages) else
               next((e for e in values if e.path==tuple(path) and e.attribute_id==attribute_id),None))
        if not entry or entry.kind!=("deleted" if deleted else "file") or offset>entry.size:raise SourceDenied("Unlisted or nonregular native entry")
        expected=min(length,entry.size-offset)
        if self.stream_failed:raise SourceDenied("Native stream previously failed")
        try:
            # EOF/growth check must be fresh, not from TSK's persistent metadata cache.
            # Reuse one bounded parser for payload frames within an authorized
            # partition. Each terminal EOF/growth check still runs through the
            # independent one-shot parser below. Authority-backed EOF checks do
            # not drain the idle payload parser, allowing safe cross-file reuse.
            use_stream=self.persistent and not deleted and expected>0
            if v.filesystem=="iso9660":
                if not self.authorized():raise SourceDenied("Drive disconnected")
                data=_pread(self.fd,expected,v.slice.start+entry.inode+offset) if expected else b""
            elif use_stream:
                if self.session is not None and (self.session.slice!=v.slice or self.session.needs_rotation()):
                    self._close_session()
                if self.session is None:
                    self.session=PersistentReadSession(self.fd,v.slice,self.authorized)
                    self.session.start()
                data=self.session.read(entry.inode,offset,length,expected)
            else:
                keep_authority_payload_session=(self.persistent and not deleted and expected==0
                                                and isinstance(self.fd,AuthorityStream)
                                                and self.session is not None and self.session.slice==v.slice)
                if not keep_authority_payload_session:self._close_session()
                if deleted and entry.attribute_id is not None:
                    data=_run(self.fd,v.slice,["read-deleted-ntfs",entry.inode,entry.sequence,entry.attribute_id,offset,expected],self.authorized,expected)
                else:
                    command=("read-deleted-exfat" if v.filesystem=="exfat" else "read-deleted") if deleted else "read"
                    # The prior listing detected the family. Reopen fresh ext metadata
                    # for the terminal check without probing unrelated filesystems.
                    if (not deleted and expected==0 and length==1 and v.filesystem=='ext4'
                            and isinstance(self.fd,AuthorityStream)):
                        command='eof-ext4'
                    data=_run(self.fd,v.slice,[command,entry.inode,offset,length],self.authorized,expected)
            if len(data)!=expected:raise SourceDenied("Native read returned unexpected byte count")
            return data
        except BaseException as exc:
            if isinstance(exc,NativeReleaseUnconfirmed):self.native_release_unconfirmed=True
            if self.persistent:
                self.stream_failed=True
                if self.session is not None:self._close_session()
            raise
