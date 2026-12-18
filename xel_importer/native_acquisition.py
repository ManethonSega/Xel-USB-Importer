"""Managed GNU ddrescue for the known sealed demo medium only.

The authoritative retained map is a canonical GNU-style map derived from
actual engine extents. A stopped/failed invocation may leave uncommitted bytes;
they stay untried and are overwritten only by a later authorized resume.
"""
import hashlib
import os
from pathlib import Path
import tempfile

from . import native_reader, raw_fixture
from .native_process import run
from .tool_engines import ddrescue_argv, parse_ddrescue_map
from .devices import SourceDenied

ENGINE="GNU ddrescue (sealed demo medium)"

def enabled():
    return os.environ.get("XEL_NATIVE_IMAGING")=="1"

def capture(i,output,current_map,authorized):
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
            run(ddrescue_argv(source,output,mp,i["sector"],i["size"]),[source,output],work,
                authorized,graceful=True)
            if i["retries"]:
                run(ddrescue_argv(source,output,mp,i["sector"],i["size"],i["retries"],first=False),
                    [source,output],work,authorized,graceful=True)
            if not authorized():raise SourceDenied("Native acquisition permission revoked")
            if mp.stat().st_size>8*1024**2:raise SourceDenied("Native map exceeds bound")
            cv=parse_ddrescue_map(mp.read_text(encoding="ascii"),i["size"])
            os.fsync(output)
            rows=[]
            for offset,length,status in cv["extents"]:
                if offset%i["sector"] or length%i["sector"]:raise SourceDenied("Native map geometry invalid")
                for pos in range(offset,offset+length,raw_fixture.CHUNK):
                    n=min(raw_fixture.CHUNK,offset+length-pos);digest=None
                    if not authorized():raise SourceDenied("Native checkpoint permission revoked")
                    if status=="+":
                        payload=os.pread(output,n,pos)
                        if len(payload)!=n or payload!=data[pos:pos+n]:raise SourceDenied("Native image bytes differ from known demo medium")
                        digest=hashlib.sha256(payload).hexdigest()
                    rows.append({"offset":pos,"bytes":n,"status":status if status in ("+","-") else "?","hash":digest,
                                 "attempts":0 if status not in ("+","-") else 1})
            return rows
    finally:os.close(source)
