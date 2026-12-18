"""Run production tools exclusively against a disposable known raw image.

No access to a physical device or a user's files. Missing binaries remain
blocked. This script does not enable any application capabilities.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

from xel_importer import raw_fixture as fixture
from xel_importer.tool_engines import TOOLS,ddrescue_argv,parse_ddrescue_map,tsk_argv,photorec_argv,run_cli

def main():
    report={name:{"status":"blocked","reason":"Executable not available"} for name in TOOLS}
    raw=fixture.whole_disk("fixture-a")
    with tempfile.TemporaryDirectory() as work:
        work=Path(work);source=work/"disposable.img";source.write_bytes(raw);source.chmod(0o400)
        fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            if shutil.which("ddrescue"):
                out=os.open(work/"copy.img",os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
                mapfile=work/"copy.map"
                try:
                    run_cli(ddrescue_argv(fd,out,mapfile,512,fixture.CHUNK),[fd,out],work)
                    run_cli(ddrescue_argv(fd,out,mapfile,512,len(raw)),[fd,out],work)
                    cv=parse_ddrescue_map(mapfile.read_text(),len(raw))
                    assert cv["readable_bytes"]==len(raw) and (work/"copy.img").read_bytes()==raw
                    report["ddrescue"]={"status":"passed","reason":"Disposable regular-file acquisition and same-map continuation"}
                except Exception as exc:report["ddrescue"]={"status":"failed","reason":str(exc)}
                finally:os.close(out)
            if shutil.which("mmls"):
                try:
                    result=run_cli(tsk_argv("mmls",fd),[fd],work).stdout.decode(errors="replace")
                    assert "0000000032" in result or re.search(r"\b0*32\b",result)
                    report["mmls"]={"status":"passed","reason":"Fixture partition offset located"}
                except Exception as exc:report["mmls"]={"status":"failed","reason":str(exc)}
            if shutil.which("fls"):
                try:
                    live=run_cli(tsk_argv("fls",fd,offset=fixture.START),[fd],work).stdout.decode(errors="replace")
                    deleted=run_cli(tsk_argv("fls",fd,offset=fixture.START,deleted=True),[fd],work).stdout.decode(errors="replace")
                    assert "HELLO.TXT" in live and "OST.TXT" in deleted
                    report["fls"]={"status":"passed","reason":"Allocated and deleted entries located"}
                    if shutil.which("icat"):
                        line=next(l for l in live.splitlines() if "HELLO.TXT" in l)
                        inode=re.search(r"([0-9]+(?:-[0-9]+){0,2}):",line).group(1)
                        data=run_cli(tsk_argv("icat",fd,offset=fixture.START,inode=inode),[fd],work).stdout
                        assert data==b"Saved on fixture-a\n"
                        report["icat"]={"status":"passed","reason":"Extracted allocated fixture bytes"}
                except Exception as exc:
                    report["fls"]={"status":"failed","reason":str(exc)}
            if shutil.which("testdisk"):
                report["testdisk"]={"status":"present","reason":"Repair commands remain disabled; no write/repair operation tested"}
            if shutil.which("photorec"):
                try:
                    run_cli(photorec_argv(fd,work/"carved",["png"],True),[fd],work)
                    assert any(p.read_bytes()==fixture.png() for p in work.glob("carved.*/**/*.png"))
                    report["photorec"]={"status":"passed","reason":"Known unallocated PNG from disposable fixture"}
                except Exception as exc:report["photorec"]={"status":"failed","reason":str(exc)}
            assert source.read_bytes()==raw
        finally:os.close(fd)
    print(json.dumps(report,indent=2))
    return 0 if all(report[n]["status"]=="passed" for n in ("ddrescue","mmls","fls","icat","photorec")) else 2

if __name__=="__main__":raise SystemExit(main())
