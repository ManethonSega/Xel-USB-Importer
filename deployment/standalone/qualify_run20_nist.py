"""Test-only NIST CFTT DFR-01 image comparison, no modification.
Expected bytes derived only from independently documented file sectors, sizes
and no-overwrite declaration, not from TSK's candidate locations."""
from pathlib import Path
import bz2, hashlib, json, sys, tempfile, time
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter
from xel_importer.importer import ImportEngine
from xel_importer.imaging import ArchiveEngine
from xel_importer.recovery_scan import preview

CASES={
 "xfat":(139919,65536000,"4ce2864c1ab4353fb26fc3bd7d5a2ec8fb90cfccaa14e26aef646305efb1ddc5",
         "bb3755982959e189d7cfc7a4819553406e5c64e67a11d6b875ea1d4f23fa745b",
         [(1,"Betelgeuse.txt",2392,4396)]),
 "ext":(2277386,1073742336,"1f98fc96dfc8fe8ae53f51be391f47fcb08065d9f94aafbaa9d6d479382b0cea",
        "855e7dfdc3a807beae3dadd519243f1c047d9a7bd2c08a4e70e7a8eda8f75901",
        [(1,"Bellatrix.txt",7231,712),(2,"Bunda.txt",658406,712),(3,"Botein.txt",1319378,712)])
}
def filehash(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def qualify(kind,path):
    limit,maxsize,compressed_sha,raw_sha,truth=CASES[kind]
    if path.stat().st_size!=limit or filehash(path)!=compressed_sha:
        raise ValueError("Reference archive changed")
    with tempfile.TemporaryDirectory(prefix="xel-nist-dfr01-") as temp:
        base=Path(temp);root=base/"archive";root.mkdir();st=root.stat()
        image=root/"independent.dd";total=0
        with bz2.open(path,"rb") as f,image.open("xb") as target:
            for block in iter(lambda:f.read(4*1024**2),b""):
                total+=len(block)
                if total>maxsize:raise ValueError("Image exceeds expected bound")
                target.write(block)
        image.chmod(0o400);before=filehash(image)
        if total!=maxsize or before!=raw_sha:raise ValueError("Raw reference image changed")
        db=Database(base/"state")
        with db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'fixture','qualification-only')")
            conn.execute("INSERT INTO roots VALUES('root','Disposable NIST',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            conn.execute("UPDATE import_settings SET min_free_bytes=0")
        adapter=SyntheticAdapter(db);imports=ImportEngine(db,adapter)
        result={"case":"NIST DFR-01 "+kind,"archive_sha256":filehash(path),"image_sha256":before,"image_size":total,
                "reference":"https://cfreds-archive.nist.gov/dfr-images/setup-july-10-2012.pdf", "cases":[]}
        try:
            a=ArchiveEngine(db,adapter,imports)
            then=time.monotonic()
            if total>128*1024**2:
                job,i=a.queue_register(1,"root",[],image.name,kind,[]);a.run_catalog(job)
                report=a.report(1,job);assert report["state"]=="completed",report["detail"]
            else:i=a.register(1,"root",[],image.name,kind,[])
            result["registration_seconds"]=round(time.monotonic()-then,3)
            then=time.monotonic()
            view=a.inspect(1,i);result["inspection_seconds"]=round(time.monotonic()-then,3)
            result["partitions"]=view["partitions"];result["modes"]=view["modes"]
            result["allocated_paths"]=[e["path"] for e in view["entries"] if not e["deleted"]]
            result["deleted_paths"]=[e["path"] for e in view["entries"] if e["deleted"]]
            for n,(part,name,sector,size) in enumerate(truth):
                with image.open("rb") as f:
                    f.seek(sector*512);expected=f.read(size)
                c=[e for e in view["entries"] if e["deleted"] and e["path"][-1].casefold()==name.casefold() and e["path"][0]==f"volume-{part:02}"]
                row={"expected_volume":part,"name":name,"published_size":size,"published_sector":sector,"expected_sha256_from_documented_extent":hashlib.sha256(expected).hexdigest(),
                     "expected_prefix_hex":expected[:32].hex(),"candidate_count":len(c),"state":"unavailable"}
                if len(c)==1:
                    entry=c[0]
                    try:
                        import base64
                        pv=preview(a,1,i,"metadata",entry["id"],0)
                        row["preview_matches"]=base64.b64decode(pv["data"])==expected
                        row["metadata_address"]=entry.get("metadata_address")
                        row["mtime_ns"]=entry["mtime_ns"]
                        j=a.prepare_recovery(1,i,"root",[],f"recovered-{n}","metadata",[entry["id"]]);a.run_recovery(j)
                        r=a.report(1,j);row["job_state"]=r["state"];row["detail"]=r["detail"]
                        if r["state"]=="completed":
                            got=(root/f"recovered-{n}"/Path(*entry["path"])).read_bytes()
                            row.update(state="exact" if got==expected else "different",output_bytes=len(got),output_sha256=hashlib.sha256(got).hexdigest())
                    except Exception as exc:row["detail"]=str(exc)
                result["cases"].append(row)
        except Exception as exc:result["error"]=str(exc)
        finally:imports.shutdown()
        result["source_unchanged"]=filehash(image)==before
        return result
if __name__=="__main__":
    if len(sys.argv)!=3 or sys.argv[1] not in CASES:raise SystemExit("Require fixed xfat or ext case and pinned archive path")
    result=qualify(sys.argv[1],Path(sys.argv[2]))
    print(json.dumps(result,indent=2))
    if not result["source_unchanged"] or result.get("error"):raise SystemExit(2)
    if sys.argv[1]=="xfat" and (len(result["cases"])!=1 or any(r["state"]!="exact" or not r.get("preview_matches") for r in result["cases"])):
        raise SystemExit(2)
    # Ext2/ext3 and deleted ext4 unavailability is diagnostic, not support.

