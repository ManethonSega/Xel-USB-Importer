"""Private disposable-only descriptor acquisition. Never exposed to HTTP.

A trusted lab supervisor supplies an already-exclusive kernel read-only
loop FD, or a sealed generated fixture FD. A separately reviewed control
lease is required throughout. This is not arbitrary USB qualification.
"""
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile

from .native_reader import F_GET_SEALS, SEALS
from .c_source import verify_fd
from .devices import SourceDenied
from .native_acquisition import acquisition_passes, scope_readable
from .native_process import run, NativeReleaseUnconfirmed
from .tool_engines import ddrescue_argv, parse_ddrescue_map, tool, validate_rescue_domain

ENGINE="GNU ddrescue (reviewed disposable descriptor)"
MAX_SIZE=128*1024**2
DOMAIN=4*1024**2
MAX_SELECTED_DISK=8*1024**3
LARGE_WHOLE_DOMAIN=1024**3
LARGE_CHECKPOINT_CHUNK=16*1024**2

def capture_scope(size,sector,selection):
    """Fixed whole-disk or independently reviewed bounded logical byte scope."""
    if type(size) is not int or sector not in (512,4096) or size<=0 or size%sector:
        raise SourceDenied("Invalid reviewed source geometry")
    if selection is None:
        if size>MAX_SELECTED_DISK:raise SourceDenied("Full disposable acquisition exceeds qualified bound")
        return (0,size)
    if (type(selection) not in (tuple,list) or len(selection)!=2 or
            any(type(n) is not int for n in selection)):
        raise SourceDenied("Invalid selected capture domain")
    start,length=selection
    if (size>MAX_SELECTED_DISK or start<0 or length<=0 or length>MAX_SIZE or
            start%sector or length%sector or start+length>size):
        raise SourceDenied("Selected capture domain outside qualification")
    return (start,length)

def first_copy_domain(size,selection):
    # The original whole <=128 MiB and selected policies retain exact v1
    # geometry. New large whole captures use separately versioned windows.
    return LARGE_WHOLE_DOMAIN if selection is None and size>MAX_SIZE else DOMAIN

class ReleaseUnconfirmed(SourceDenied):
    """A trusted review cannot attest that all source holders ended."""

class CaptureLease:
    """Owns the exact transferred FD, not a path. Explicitly private lab only."""
    def __init__(self, fd, record, control, expected_digest, *, fixture=False, domain=None, admission_check=None):
        self.fd=fd;self.record=record;self.control=control
        self.expected_digest=expected_digest;self.fixture=fixture;self.tainted=False;self.domain=domain
        try:
            if not record.eligible or not record.read_only:
                raise SourceDenied("Disposable acquisition geometry outside qualification")
            capture_scope(record.size,record.sector,domain)
            if domain is not None and type(domain) is not tuple:raise SourceDenied("Immutable capture domain required")
            if not isinstance(expected_digest,str) or not re.fullmatch(r"[a-f0-9]{64}",expected_digest):
                raise SourceDenied("Trusted disposable source digest required")
            if (record.size>MAX_SIZE and not callable(admission_check)) or (admission_check is not None and not callable(admission_check)):
                raise SourceDenied("Large reviewed capture requires live admission check")
            def check_admission():
                self.check()
                if admission_check is not None and admission_check() is not True:
                    raise SourceDenied("Reviewed capture admission revoked")
            check_admission()
            if fixture:
                h=hashlib.sha256()
                for off in range(0,record.size,DOMAIN):
                    check_admission()
                    n=min(DOMAIN,record.size-off);chunk=os.pread(fd,n,off)
                    if len(chunk)!=n:raise SourceDenied("Sealed fixture read incomplete")
                    h.update(chunk)
                if h.hexdigest()!=expected_digest:raise SourceDenied("Sealed fixture fingerprint changed")
            check_admission()
        except BaseException:
            self.close()
            raise

    def check(self):
        if self.fd is None or self.tainted:raise SourceDenied("Reviewed capture lease unavailable")
        self.control.check()
        if fcntl.fcntl(self.fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:
            raise SourceDenied("Source descriptor is not read-only")
        st=os.fstat(self.fd)
        if self.fixture:
            seals=SEALS
            if (not stat.S_ISREG(st.st_mode) or st.st_size!=self.record.size or
                    fcntl.fcntl(self.fd,F_GET_SEALS)&seals!=seals):
                raise SourceDenied("Source is not the sealed disposable fixture")
        else:
            if self.record.reason!="LAB_ONLY" or not re.fullmatch(r"loop[0-9]+",self.record.name):
                raise SourceDenied("Only independently allocated disposable loops are qualified")
            verify_fd(self.fd,self.record)
        return True

    def close(self):
        if self.fd is not None:
            fd,self.fd=self.fd,None
            os.close(fd)
        # Control release is separate from FD close. A native child whose
        # exit cannot be confirmed quarantines this connection for review.
        try:confirmed=self.control.close() is True
        except Exception as exc:raise ReleaseUnconfirmed("Worker source release could not be confirmed") from exc
        if self.tainted or not confirmed:
            raise ReleaseUnconfirmed("Worker source release could not be confirmed")
        return True

def _checkpoint_rows(output,parsed,previous,sector,authorized,chunk=1048576):
    # Revalidate previously committed bytes before trusting a fresh map.
    # No reread of the original. Full-known-source digest is checked by ArchiveEngine.
    old={r["offset"]:r for r in previous if r["status"]=="+"}
    rows=[]
    for start,length,status in parsed["extents"]:
        if start%sector or length%sector:raise SourceDenied("Native map geometry invalid")
        step=chunk if status=="+" else length
        for pos in range(start,start+length,step):
            n=min(step,start+length-pos);digest=None
            if not authorized():raise SourceDenied("Capture checkpoint revoked")
            if status=="+":
                payload=os.pread(output,n,pos)
                if len(payload)!=n:raise SourceDenied("Captured image truncated")
                digest=hashlib.sha256(payload).hexdigest()
            rows.append({"offset":pos,"bytes":n,"status":status if status in ("+","-") else "?",
                         "hash":digest,"attempts":int(status in ("+","-"))})
    # Coalescing by ddrescue may change extent boundaries. Validate the old
    # bytes independently and ensure all previously rescued bytes stay rescued.
    rescued=[(r["offset"],r["offset"]+r["bytes"]) for r in rows if r["status"]=="+"]
    idx=0
    for pos,r in old.items():
        end=pos+r["bytes"]
        while idx<len(rescued) and rescued[idx][1]<=pos:idx+=1
        cursor=pos;k=idx
        while k<len(rescued) and rescued[k][0]<=cursor<rescued[k][1]:
            cursor=rescued[k][1]
            if cursor>=end:break
            k+=1
        if not authorized():raise SourceDenied("Capture checkpoint revoked")
        if cursor<end or hashlib.sha256(os.pread(output,r["bytes"],pos)).hexdigest()!=r["hash"]:
            raise SourceDenied("Previously verified range changed or regressed")
    return rows

def capture(lease,image,output,current_map,previous,authorized,claim_retry,claim_copy):
    """Run actual GNU ddrescue in bounded domains; commit only clean invocations."""
    if image["engine"]!=ENGINE or image["size"]!=lease.record.size or image["sector"]!=lease.record.sector or image["fingerprint"]!=lease.expected_digest:
        raise SourceDenied("Reviewed imaging identity changed")
    from .dplus_capture import DplusCaptureLease
    remote=type(lease) is DplusCaptureLease
    def check():
        return authorized() is True and lease.check() is True
    with tempfile.TemporaryDirectory(prefix="xel-reviewed-ddrescue-") as directory:
        work=Path(directory);mp=work/"disk.map";mp.write_bytes(current_map)
        try:
            version=None
            if not remote:
                version=run([tool("ddrescue"),"--version"],[],work,check,limit=8192).decode("ascii").splitlines()[0]
                if not version.startswith("GNU ddrescue "):raise SourceDenied("Unexpected acquisition executable")
            prior_map=parse_ddrescue_map(current_map.decode("ascii"),image["size"],sector=image["sector"])
            scope=capture_scope(image["size"],image["sector"],lease.domain)
            validate_rescue_domain([(0,image["size"],"?")],prior_map["extents"],*scope)
            unresolved=scope_readable(prior_map["extents"],scope)!=scope[1]
            for offset,length,retry_pass in acquisition_passes(image["size"],first_copy_domain(image["size"],lease.domain),image["retries"],lambda:unresolved and claim_retry(),claim_copy,selection=scope):
                if remote:
                    raw,version=lease.run_pass(output,mp.read_bytes(),offset,length,retry_pass,check)
                    if not version.startswith("GNU ddrescue "):raise SourceDenied("Unexpected helper engine")
                    mp.write_bytes(raw)
                else:
                    argv=ddrescue_argv(lease.fd,output,mp,image["sector"],image["size"],
                        int(bool(retry_pass)),retry_pass==0,offset,length,
                        reviewed_block=None if lease.fixture else lease.record,reverse=retry_pass==2)
                    # Only this reviewed positional write gets a larger child file
                    # size ceiling; other tools retain their existing bound.
                    run(argv,[lease.fd,output],work,check,graceful=True,file_limit=max(256*1024**2,offset+length))
                if not check() or mp.stat().st_size>8*1024**2:raise SourceDenied("Native map unavailable or oversized")
                parsed=parse_ddrescue_map(mp.read_text(encoding="ascii"),image["size"],sector=image["sector"])
                validate_rescue_domain(prior_map["extents"],parsed["extents"],offset,length)
                unresolved=scope_readable(parsed["extents"],scope)!=scope[1]
                os.fsync(output)
                rows=_checkpoint_rows(output,parsed,previous,image["sector"],check,
                    LARGE_CHECKPOINT_CHUNK if first_copy_domain(image["size"],lease.domain)==LARGE_WHOLE_DOMAIN else 1048576)
                yield rows,version,parsed
                previous=rows
                prior_map=parsed
        except NativeReleaseUnconfirmed:
            lease.tainted=True
            raise
