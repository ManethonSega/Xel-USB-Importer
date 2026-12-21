"""Diagnostic TestDisk/PhotoRec lab, not a generic recovery feature.

Run ONLY in standalone/test_image.sh's detached, no-device/no-network
container. Fixed generated inputs and sealed FDs; no operator input, repairs,
publication, host paths or generic CLI execution. Record tool output without
claiming a validated recovered partition or independent carving corpus.
"""
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile

from xel_importer import raw_fixture, native_recovery
from xel_importer.devices import SourceDenied
from xel_importer.native_reader import seal_image
from xel_importer.native_process import run
from xel_importer.tool_engines import tool, photorec_argv, regular_readonly

def fat16_layout(text,total):
    """Diagnostic only. Require a consistent CHS/LBA interpretation and
    reject disagreeing, out-of-bounds, or ambiguous FAT16 candidates."""
    geometry={(int(h),int(s)) for h,s in re.findall(r"\bCHS\s+\d+\s+(\d+)\s+(\d+)",text)}
    if len(geometry)!=1:return {"state":"geometry unavailable or ambiguous","candidates":[]}
    heads,sectors=next(iter(geometry))
    if not 1<=heads<=255 or not 1<=sectors<=63:return {"state":"invalid geometry","candidates":[]}
    candidates=set()
    for line in text.splitlines():
        # Only the fixed known FAT16 partition type in this disposable lab.
        m=re.fullmatch(r"\s*[>*PDL E-]*(?:\d+\s+[PDL E*]\s+)?FAT16(?:\s+(?:[<>]32M|LBA))?\s+([0-9 ]+)(?:\s*\[.*\])?\s*",line)
        if not m:continue
        fields=list(map(int,m[1].split()))
        if len(fields)==3 and (heads,sectors)==(1,1):
            start,end,count=fields
        elif len(fields)==7:
            c,h,s,c2,h2,s2,count=fields
            if h>=heads or h2>=heads or not 1<=s<=sectors or not 1<=s2<=sectors:continue
            start=(c*heads+h)*sectors+s-1
            end=(c2*heads+h2)*sectors+s2-1
        else:continue
        if start>0 and count>0 and end-start+1==count and end<total:candidates.add((start,count))
    return {"state":"one bounded candidate" if len(candidates)==1 else "discovery absent or ambiguous",
            "candidates":[list(v) for v in sorted(candidates)]}

def qualify():
    data=raw_fixture.whole_disk("fixture-b")
    digest=hashlib.sha256(data).hexdigest()
    result={"scope":"generated disposable diagnostics only","expected_partition":{
        "start_sector":raw_fixture.START,"sectors":raw_fixture.PART_SECTORS,"sector_bytes":512},
        "sha256":digest}
    with tempfile.TemporaryDirectory(prefix="xel-run20-discovery-") as tmp:
        work=Path(tmp);fd=seal_image(data)
        # Clear only the MBR partition entry on a generated COPY; the FAT
        # volume stays at the independently constructed original LBA.
        lost=bytearray(data);lost[446:510]=bytes(64);lost=bytes(lost)
        lost_digest=hashlib.sha256(lost).hexdigest();lost_fd=seal_image(lost)
        result["lost_partition_sha256"]=lost_digest
        try:
            # CGSecurity documented scripted analyze/search; deliberately omit
            # every write, repair, rebuild, MBR-code or delete command.
            try:
                out=run([tool("testdisk"),"/debug","/log","/cmd",regular_readonly(lost_fd),
                         "partition_i386,analyze,search"],[lost_fd],work,lambda:True,timeout=45,limit=2**20,file_limit=2**20)
                result["testdisk"]={"state":"executed; layout requires review","output":out.decode("utf-8","replace")[-16384:]}
            except (SourceDenied,RuntimeError,OSError) as exc:
                result["testdisk"]={"state":"blocked or unsuccessful","detail":str(exc)}
            log=work/"testdisk.log"
            if log.is_file() and not log.is_symlink() and log.stat().st_size<=2**20:
                content=log.read_text(errors="replace")
                result["testdisk"]["log_tail"]=content[-32768:]
                layout=fat16_layout(content,len(lost)//512)
                result["testdisk"]["layout_diagnostic"]=layout
                result["testdisk"]["matches_generated_geometry"]=layout["candidates"]==[[raw_fixture.START,raw_fixture.PART_SECTORS]]
            # Known fixture only. The container's private tmpfs bounds total
            # staging, and no engine-created path is published to an archive.
            records=[]
            for free_only in (True,False):
                prefix=work/("free" if free_only else "whole")
                row={"search":"free_only" if free_only else "whole_partition"}
                try:
                    run(photorec_argv(fd,prefix,["pdf","png"],free_only),[fd],work,lambda:True,
                        timeout=45,limit=2**20,file_limit=4*1024**2)
                    hashes=set()
                    for path in work.glob(prefix.name+".*/*"):
                        if path.is_file() and not path.is_symlink() and path.stat().st_nlink==1 and path.stat().st_size<=len(data):
                            hashes.add(hashlib.sha256(path.read_bytes()).hexdigest())
                    expected=[hashlib.sha256(data[e["offset"]:e["offset"]+e["bytes"]]).hexdigest()
                              for e in raw_fixture.signatures(data,["pdf","png"],free_only)]
                    row.update(state="executed; generated corpus only",expected_sha256=expected,
                               observed_sha256=sorted(hashes),fixture_candidates_match=all(x in hashes for x in expected))
                except (SourceDenied,RuntimeError,OSError) as exc:
                    row.update(state="blocked or unsuccessful",detail=str(exc))
                records.append(row)
            result["photorec"]=records
            result["source_unchanged"]=hashlib.sha256(os.pread(fd,len(data),0)).hexdigest()==digest
            result["lost_source_unchanged"]=hashlib.sha256(os.pread(lost_fd,len(lost),0)).hexdigest()==lost_digest
        finally:os.close(fd);os.close(lost_fd)
    from collections import Counter
    confined={}
    for mode in ("probe","layout","free","whole"):
        try:
            if mode=="probe":confined[mode]=native_recovery.execute("probe",b"known","probe")
            elif mode=="layout":
                text=native_recovery.execute("testdisk",lost,"layout")
                layout=fat16_layout(text,len(lost)//512)
                confined[mode]={"layout":layout,"matches":layout["candidates"]==[[raw_fixture.START,raw_fixture.PART_SECTORS]]}
            else:
                outputs=native_recovery.execute("photorec",data,mode)
                expected=[hashlib.sha256(data[e["offset"]:e["offset"]+e["bytes"]]).hexdigest()
                          for e in raw_fixture.signatures(data,["pdf","png"],mode=="free")]
                observed=[hashlib.sha256(payload).hexdigest() for _,payload in outputs]
                confined[mode]={"matches":Counter(expected)==Counter(observed),"expected":expected,"observed":observed}
        except (SourceDenied,RuntimeError,OSError,ValueError) as exc:confined[mode]={"state":"blocked or unsuccessful","detail":str(exc)}
    result["confined_native_candidate"]=confined
    print(json.dumps(result,indent=2))
    # Diagnostic engine failure/unknown layout is NOT a qualification PASS.
    # This milestone gates source preservation only; the report retains the
    # actual outcome of both candidate engines separately.
    return 0 if result["source_unchanged"] and result["lost_source_unchanged"] else 2

if __name__=="__main__":
    raise SystemExit(qualify())
