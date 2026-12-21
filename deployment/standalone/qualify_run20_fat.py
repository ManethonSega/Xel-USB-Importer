"""Partial Run 20.2 milestone: published DFTT FAT cases through the real writer.

This does not qualify deleted NTFS/ADS, unknown original contents, PhotoRec,
TestDisk, host media or the complete Run 20 gate. It runs only registered,
hash-pinned independent saved-image corpus bytes in an isolated test directory.
"""
import hashlib
import json
from pathlib import Path
import tempfile
import sys

from deployment.standalone.qualify_dftt import CASES, load_case, assess
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter
from xel_importer.imaging import ArchiveEngine
from xel_importer.importer import ImportEngine, ImportDenied

def matches(path,expected):
    a=tuple(component.casefold() for component in path)
    b=tuple(expected.casefold().split("/"))
    return len(a)==len(b) and all(x==y or (len(x)==len(y) and
        x[0] in "_?" and x[1:]==y[1:]) for x,y in zip(a,b))

def qualify(corpus):
    case=CASES[0]
    data=load_case(corpus,case)
    with tempfile.TemporaryDirectory(prefix="xel-run20-dftt-") as tmp:
        base=Path(tmp);db=Database(base/"state")
        root=base/"archive";root.mkdir();st=root.stat()
        with db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'fixture','qualification-only')")
            conn.execute("INSERT INTO roots VALUES('root','Disposable DFTT',?,'demo',NULL,?,?)",
                         (str(root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            conn.execute("UPDATE import_settings SET min_free_bytes=0")
        adapter=SyntheticAdapter(db);imports=ImportEngine(db,adapter)
        try:
            archives=ArchiveEngine(db,adapter,imports)
            path=root/"independent.img";path.write_bytes(data);path.chmod(0o400)
            image=archives.register(1,"root",[],path.name,case["id"],[])
            view=archives.inspect(1,image)
            results=[]
            for n,(name,length,md5,_,required) in enumerate(case["files"]):
                candidates=[e for e in view["entries"] if e["deleted"] and matches(e["path"][1:],name)]
                row={"file":name,"expected_bytes":length,"expected_md5":md5,"required_baseline":required,
                     "candidate_count":len(candidates)}
                payload=None
                if len(candidates)==1:
                    e=candidates[0];row.update(path=e["path"],mtime_ns=e["mtime_ns"],metadata_note=e["note"])
                    try:
                        output=f"recovery-{n}"
                        j=archives.prepare_recovery(1,image,"root",[],output,"metadata",[e["id"]])
                        archives.run_recovery(j);report=archives.report(1,j)
                        row.update(job=j,job_state=report["state"],detail=report["detail"],provenance=report["recovery_provenance"])
                        if report["state"]=="completed":
                            payload=(root/output/Path(*e["path"])).read_bytes()
                    except ImportDenied as exc:row["error"]=str(exc)
                row.update(assess(payload,length,md5));results.append(row)
            unchanged=hashlib.sha256(path.read_bytes()).hexdigest()==case["image_sha256"]
            result={"gate":"partial FAT app writer comparison only","case":case["id"],
                    "image_sha256":case["image_sha256"],"source_unchanged":unchanged,"results":results}
            print(json.dumps(result,indent=2))
            return 0 if unchanged and all(r["status"]=="exact" for r in results if r["required_baseline"]) else 2
        finally:imports.shutdown()

if __name__=="__main__":
    raise SystemExit(qualify(Path(sys.argv[1])))
