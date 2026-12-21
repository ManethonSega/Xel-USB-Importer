"""Managed GNU ddrescue for the known sealed demo medium only.

The authoritative retained map is a canonical GNU-style map derived from
actual engine extents. A stopped/failed invocation may leave uncommitted bytes;
its durably reserved copy domain may be attempted again only through the
explicitly authorized, lifetime-charged retry stage.
"""
import hashlib
import os
from pathlib import Path
import tempfile

from . import native_reader, raw_fixture
from .native_process import run
from .tool_engines import ddrescue_argv, parse_ddrescue_map, tool, validate_rescue_domain
from .devices import SourceDenied

ENGINE="GNU ddrescue (sealed demo medium)"
DEMO_DOMAIN=1048576

def enabled():
    return os.environ.get("XEL_NATIVE_IMAGING")=="1"

def scope_readable(extents,selection):
    start,length=selection;end=start+length
    return sum(max(0,min(pos+n,end)-max(pos,start)) for pos,n,status in extents if status=="+")


def acquisition_passes(size, domain, retry_budget, claim_retry, claim_copy, *, selection=None):
    start,total=(0,size) if selection is None else selection
    end=start+total;offset=start
    while offset<end:
        length=min(domain-offset%domain,end-offset)
        if claim_copy(offset,length):yield offset,length,0
        offset+=length
    for _ in range(retry_budget):
        reserved_pass=claim_retry()
        if not reserved_pass:break
        yield start,total,reserved_pass


def capture(i,output,current_map,authorized,claim_retry,claim_copy):
    if i["engine"]!=ENGINE or i["medium"] not in ("fixture-a","fixture-b"):
        raise SourceDenied("Native acquisition requires exact built-in demo medium")
    data=raw_fixture.whole_disk(i["medium"])
    if len(data)!=i["size"] or raw_fixture.sha(data)!=i["fingerprint"]:
        raise SourceDenied("Demo geometry or fingerprint changed")
    source=native_reader.seal_image(data)
    try:
        with tempfile.TemporaryDirectory(prefix="xel-ddrescue-") as directory:
            work=Path(directory);mp=work/"disk.map"
            mp.write_bytes(current_map)
            version=run([tool("ddrescue"),"--version"],[],work,authorized,limit=8192).decode("ascii").splitlines()[0]
            if not version.startswith("GNU ddrescue "):raise SourceDenied("Unexpected acquisition executable")
            # Scope each invocation; checkpoint before moving to the next range.
            # The map covers the full logical disk even for a restricted domain.
            previous=parse_ddrescue_map(current_map.decode("ascii"),i["size"],sector=i["sector"])
            unresolved=previous["readable_bytes"]!=i["size"]
            for offset,length,retry_pass in acquisition_passes(i["size"],DEMO_DOMAIN,i["retries"],lambda:unresolved and claim_retry(),claim_copy):
                run(ddrescue_argv(source,output,mp,i["sector"],i["size"],int(bool(retry_pass)),
                                  retry_pass==0,offset,length,reverse=retry_pass==2),[source,output],work,authorized,graceful=True)
                if not authorized():raise SourceDenied("Native acquisition permission revoked")
                if mp.stat().st_size>8*1024**2:raise SourceDenied("Native map exceeds bound")
                cv=parse_ddrescue_map(mp.read_text(encoding="ascii"),i["size"],sector=i["sector"])
                validate_rescue_domain(previous["extents"],cv["extents"],offset,length)
                unresolved=cv["readable_bytes"]!=i["size"]
                os.fsync(output)
                rows=[]
                for start,length,status in cv["extents"]:
                    for pos in range(start,start+length,raw_fixture.CHUNK):
                        n=min(raw_fixture.CHUNK,start+length-pos);digest=None
                        if not authorized():raise SourceDenied("Native checkpoint permission revoked")
                        if status=="+":
                            payload=os.pread(output,n,pos)
                            if len(payload)!=n or payload!=data[pos:pos+n]:raise SourceDenied("Native image bytes differ from known demo medium")
                            digest=hashlib.sha256(payload).hexdigest()
                        rows.append({"offset":pos,"bytes":n,"status":status if status in ("+","-") else "?","hash":digest,
                                     "attempts":0 if status not in ("+","-") else 1})
                yield rows,version,cv
                previous=cv
    finally:os.close(source)
