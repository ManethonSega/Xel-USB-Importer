"""Run 20.2 DFTT FAT and NTFS metadata cases through the real writer.

This retains the published 11 exact / 3 diagnostic cases, including a named
NTFS DATA stream exported as a separate portable file. Unknown original
contents, other filesystem metadata and generic recovery are not qualified.
Only registered, hash-pinned independent saved images in disposable trees.
"""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import sys

from deployment.standalone.qualify_dftt import CASES, load_case, assess
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter
from xel_importer.imaging import ArchiveEngine
from xel_importer.recovery_scan import preview
from xel_importer.importer import ImportEngine, ImportDenied

def matches(path,expected):
    a=tuple(component.casefold() for component in path)
    b=tuple(expected.casefold().split("/"))
    return len(a)==len(b) and all(x==y or (len(x)==len(y) and
        x[0] in "_?" and x[1:]==y[1:]) for x,y in zip(a,b))

def qualify_case(corpus,case):
    data=load_case(corpus,case)
    fat=case["id"]=="DFTT-6-FAT"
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
            for n,(name,length,md5,address,required) in enumerate(case["files"]):
                if fat:
                    candidates=[e for e in view["entries"] if e["deleted"] and matches(e["native_path"],name)]
                else:
                    base_name,_,stream=name.partition(":")
                    candidates=[e for e in view["entries"] if e["deleted"] and "/".join(e.get("native_path",[]))==base_name
                                and e.get("stream_name")== (stream or None)]
                row={"file":name,"expected_bytes":length,"expected_md5":md5,"required_baseline":required,
                     "candidate_count":len(candidates)}
                payload=None
                if len(candidates)==1:
                    e=candidates[0];row.update(path=e["path"],native_path=e["native_path"],mtime_ns=e["mtime_ns"],metadata_note=e["note"])
                    if address:
                        fields=address.split("-")
                        row.update(expected_metadata_address=address,metadata_address=e.get("metadata_address"),
                                   attribute_id=e.get("attribute_id"),stream_name=e.get("stream_name"),
                                   sequence=e.get("sequence"),path_uncertain=e.get("path_uncertain"))
                        if e.get("metadata_address")!=int(fields[0]) or len(fields)==3 and e.get("attribute_id")!=int(fields[2]):
                            row["status"]="metadata address mismatch";results.append(row);continue
                    try:
                        pv=preview(archives,1,image,"metadata",e["id"],0)
                        sample=base64.b64decode(pv["data"])
                        row["preview_matches_expected"]=assess(sample,length,md5)["status"]=="exact"
                        row["preview_sha256"]=hashlib.sha256(sample).hexdigest()
                        output=f"recovery-{n}"
                        j=archives.prepare_recovery(1,image,"root",[],output,"metadata",[e["id"]])
                        archives.run_recovery(j);report=archives.report(1,j)
                        row.update(job=j,job_state=report["state"],detail=report["detail"],provenance=report["recovery_provenance"])
                        if report["state"]=="completed":
                            payload=(root/output/Path(*e["path"])).read_bytes()
                    except ImportDenied as exc:row["error"]=str(exc)
                row.update(assess(payload,length,md5));results.append(row)
            unchanged=hashlib.sha256(path.read_bytes()).hexdigest()==case["image_sha256"]
            # DFTT #7 also has a stale orphan name sing2.dat with a
            # reused/non-directory parent; it must not be a known-path candidate.
            orphan_refused=fat or not any(e["deleted"] and e.get("native_path",[""])[-1].casefold()=="sing2.dat" for e in view["entries"])
            result={"case":case["id"],"image_sha256":case["image_sha256"],"source_unchanged":unchanged,
                    "partitions":view["partitions"],"modes":view["modes"],"stale_orphan_refused":orphan_refused,"results":results}
            return result
        finally:imports.shutdown()

def qualify(corpus):
    results=[qualify_case(corpus,case) for case in CASES]
    print(json.dumps({"gate":"DFTT FAT and NTFS metadata writer only","cases":results},indent=2))
    return 0 if all(case["source_unchanged"] and case["stale_orphan_refused"] and
                    all(r["status"]=="exact" and r["preview_matches_expected"] for r in case["results"] if r["required_baseline"]) and
                    all(r["candidate_count"]==1 and r["status"] in ("exact","different") and
                        r.get("sha256")==r.get("preview_sha256") for r in case["results"] if not r["required_baseline"])
                    for case in results) else 2

if __name__=="__main__":
    raise SystemExit(qualify(Path(sys.argv[1])))
