"""Run a single integrated actual-filesystem and scale test on each desktop target."""
from pathlib import Path
import gzip
import hashlib
import json
import shutil
import sys
import tempfile
import time

from xel_desktop.jobs import Workspace

def exercise(corpus):
    expected=b"Xel known native file corpus\n"
    with tempfile.TemporaryDirectory(prefix="xel-corpus-") as tmp:
        base=Path(tmp);out=base/"out";out.mkdir();ws=Workspace(base/"state")
        for name in ("fat32","ext4","ntfs","exfat","million","deep"):
            started=time.monotonic()
            src=base/(name+".raw")
            with gzip.open(corpus/(name+".img.gz"),"rb") as f,src.open("xb") as dest:
                shutil.copyfileobj(f,dest,1024**2)
            with src.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
            image=ws.register(src);ws.index(image)
            with ws.connect() as c:
                rows=c.execute("SELECT COUNT(*) FROM entries WHERE image=? AND deleted=0",(image,)).fetchone()[0]
            print(name,"indexed",rows,"rows",round(time.monotonic()-started,2),"seconds",flush=True)
            if name=="exfat":
                # Run 23 corpus contains an empty exFAT volume. Check actual
                # readable filesystem, not just a synthetic root row.
                top=ws.page(image)
                assert top and all(not row["problem"] for row in top)
                with src.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==digest
                continue
            term="record-0999-0998.txt" if name=="million" else "tail.txt" if name=="deep" else "sample.txt"
            matches=ws.page(image,search=term)
            assert matches,(name,"known sample missing")
            if name=="million":
                # Exactly one volume row plus the one million independent
                # source records. No synthetic system records are counted.
                assert rows==1000001,rows
            if name=="deep":
                assert any(len(json.loads(r["path"]))==602 for r in matches)
            else:
                job=ws.submit(image,out,selection=[matches[0]["id"]]);ws.run(job)
                assert ws.job(job)["status"]=="verified",ws.report(job)
                result=Path(ws.job(job)["output"])/"files"/Path(*json.loads(matches[0]["path"]))
                assert result.read_bytes()==(b"known:999" if name=="million" else expected)
            with src.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==digest
if __name__=="__main__":exercise(Path(sys.argv[1]))
