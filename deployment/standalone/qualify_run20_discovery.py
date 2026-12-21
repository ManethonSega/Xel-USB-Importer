"""Diagnostic TestDisk/PhotoRec lab, not a generic recovery feature.

Run ONLY in standalone/test_image.sh's detached, no-device/no-network
container. Fixed generated inputs and sealed FDs; no operator input, repairs,
publication, host paths or generic CLI execution. Record tool output without
claiming a validated recovered partition or independent carving corpus.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile

from xel_importer import raw_fixture
from xel_importer.devices import SourceDenied
from xel_importer.native_reader import seal_image
from xel_importer.native_process import run
from xel_importer.tool_engines import tool, photorec_argv, regular_readonly

def qualify():
    data=raw_fixture.whole_disk("fixture-b")
    digest=hashlib.sha256(data).hexdigest()
    result={"scope":"generated disposable diagnostics only","expected_partition":{
        "start_sector":raw_fixture.START,"sectors":raw_fixture.PART_SECTORS,"sector_bytes":512},
        "sha256":digest}
    with tempfile.TemporaryDirectory(prefix="xel-run20-discovery-") as tmp:
        work=Path(tmp);fd=seal_image(data)
        try:
            # CGSecurity documented scripted analyze/search; deliberately omit
            # every write, repair, rebuild, MBR-code or delete command.
            try:
                out=run([tool("testdisk"),"/debug","/log","/cmd",regular_readonly(fd),
                         "partition_i386,analyze,search"],[fd],work,lambda:True,timeout=45,limit=2**20,file_limit=2**20)
                result["testdisk"]={"state":"executed; layout requires review","output":out.decode("utf-8","replace")[-16384:]}
            except (SourceDenied,RuntimeError,OSError) as exc:
                result["testdisk"]={"state":"blocked or unsuccessful","detail":str(exc)}
            log=work/"testdisk.log"
            if log.is_file() and not log.is_symlink() and log.stat().st_size<=2**20:
                result["testdisk"]["log_tail"]=log.read_text(errors="replace")[-32768:]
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
        finally:os.close(fd)
    print(json.dumps(result,indent=2))
    # Diagnostic engine failure/unknown layout is NOT a qualification PASS.
    # This milestone gates source preservation only; the report retains the
    # actual outcome of both candidate engines separately.
    return 0 if result["source_unchanged"] else 2

if __name__=="__main__":
    raise SystemExit(qualify())
