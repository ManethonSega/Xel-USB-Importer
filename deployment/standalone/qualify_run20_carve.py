"""Test-only DFTT #11 PhotoRec diagnostic in a separate no-device container.

This is not generic recovery admission or publication. The corrupted FAT32
boot sector does not establish a trusted free-space map, so test whole raw
partition only. Compare exact known JPEG/PDF bytes and corrupted JPEG negative.
"""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import zipfile

from xel_importer.devices import SourceDenied
from xel_importer import native_recovery
from xel_importer.native_reader import seal_image
from xel_importer.native_process import run
from xel_importer.tool_engines import tool, regular_readonly

ARCHIVE_SHA="0c5e850a29f5811a4861a8d75404f7c45ab1b4526981414c7f86d223d5a71b67"
IMAGE_SHA="83585232e908529286f1ff04c43b4d858604875c733183a9e3b44a07ff818d26"
# https://dftt.sourceforge.net/test11/index.html (Nick Mikus, GPL test image)
CASES=(
    ("lin_1.2.pdf",1399508,"e026ec863410725ba1f5765a1874800d",True),
    ("nlin_14.pdf",122434,"5b3e806e8c9c06a475cd45bf821af709",True),
    ("paul.jpg",29885,"37a49f97ed279832cd4f7bd002c826a2",True),
    ("pumpkin.jpg",444314,"6c9859e5121ff54d5d6298f65f0bf3b3",True),
    ("shark.jpg",99298,"d83428b8742a075b57b0dc424cd297c4",True),
    ("haxor2.jpg",24367,"84e1dceac2eb127fef5bfdcb0eae324b",False),
)

def load(path):
    if path.stat().st_size!=11596213:raise ValueError("Unexpected independent archive size")
    with path.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=ARCHIVE_SHA:raise ValueError("DFTT #11 ZIP hash mismatch")
        with zipfile.ZipFile(f) as z:
            m=z.getinfo("11-carve-fat/11-carve-fat.dd")
            if m.file_size!=64979456:raise ValueError("DFTT #11 image size mismatch")
            data=z.read(m)
    if hashlib.sha256(data).hexdigest()!=IMAGE_SHA or hashlib.md5(data).hexdigest()!="0069813c892a462f88dc6d376624f7d9":
        raise ValueError("DFTT #11 source hash mismatch")
    return data

def artifacts(work):
    results=[];total=0
    for folder in work.iterdir():
        if not folder.name.startswith("carved.") or folder.is_symlink() or not folder.is_dir():continue
        for path in folder.iterdir():
            st=path.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:raise ValueError("Native candidate not a single regular file")
            total+=st.st_size
            if len(results)>=10000 or total>128*1024**2:raise ValueError("Candidate staging inventory exceeded lab limits")
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
            with os.fdopen(fd,"rb") as f:
                opened=os.fstat(f.fileno())
                if (opened.st_dev,opened.st_ino,opened.st_size,opened.st_nlink)!=(st.st_dev,st.st_ino,st.st_size,1):
                    raise ValueError("Candidate identity changed")
                data=f.read(st.st_size+1)
                if len(data)!=st.st_size:raise ValueError("Candidate changed during diagnostic read")
            results.append({"name":path.name,"bytes":len(data),"md5":hashlib.md5(data).hexdigest(),
                            "sha256":hashlib.sha256(data).hexdigest()})
    return results

def product_writer(data):
    """Actual generic saved-image queue, candidate preview and verified writer."""
    import base64,time
    from xel_importer.db import Database
    from xel_importer.devices import SyntheticAdapter
    from xel_importer.importer import ImportEngine
    from xel_importer.imaging import ArchiveEngine
    from xel_importer.jobs import JobManager
    from xel_importer import recovery_scan
    with tempfile.TemporaryDirectory(prefix="xel-dftt11-product-") as tmp:
        state=Path(tmp);root=state/"archive";root.mkdir();st=root.stat()
        db=Database(state)
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'xel','placeholder')")
            c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("UPDATE import_settings SET min_free_bytes=0")
        adapter=SyntheticAdapter(db);imports=ImportEngine(db,adapter);archives=ArchiveEngine(db,adapter,imports)
        jobs=JobManager(db,imports,archives);scans=recovery_scan.ScanService(archives,jobs)
        try:
            src=root/"independent.img";src.write_bytes(data)
            iid=archives.register(1,"root",[],src.name,"DFTT 11",[])
            scans.request(1,iid,"start-native-whole")
            deadline=time.monotonic()+120
            while True:
                scan=scans.request(1,iid,"status")
                if not scan["running"]:break
                if time.monotonic()>deadline:raise RuntimeError("Native scan deadline")
                time.sleep(.1)
            if scan["error"] or scan["offset"]!=len(data) or "native_payloads" in scan:raise RuntimeError(str(scan["error"]))
            entries=scan["entries"];payloads=recovery_scan.native_payloads(archives,1,archives.image(1,iid),entries)
            observed=[{"id":e["id"],"bytes":e["bytes"],"md5":hashlib.md5(payloads[e["id"]][:]).hexdigest(),"sha256":e["sha256"]} for e in entries]
            selected=[];cases=[]
            for name,length,digest,valid in CASES:
                exact=[p for p in observed if p["bytes"]==length and p["md5"]==digest]
                if bool(exact)!=valid:raise RuntimeError("Independent candidate ground truth mismatch: "+name)
                if valid:selected.extend(p["id"] for p in exact)
                cases.append({"file":name,"valid_original":valid,"exact_candidate_observed":bool(exact)})
            for key in selected:
                preview=recovery_scan.preview(archives,1,iid,"carve",key,0)
                if base64.b64decode(preview["data"])!=payloads[key][:recovery_scan.PREVIEW]:raise RuntimeError("Preview mismatch")
            job=archives.prepare_recovery(1,iid,"root",[],"selected","carve",selected);jobs.submit(job)
            deadline=time.monotonic()+120
            while True:
                report=archives.report(1,job)
                if report["state"] not in ("queued","running"):break
                if time.monotonic()>deadline:raise RuntimeError("Writer deadline")
                time.sleep(.1)
            if report["state"]!="completed" or report["recovery_engine"]!="photorec" or report["recovery_domain"]!="whole":raise RuntimeError(report["detail"])
            for entry in entries:
                if entry["id"] in selected and (root/"selected"/Path(*entry["path"])).read_bytes()!=payloads[entry["id"]][:]:
                    raise RuntimeError("Verified selected writer mismatch")
            if hashlib.sha256(src.read_bytes()).hexdigest()!=IMAGE_SHA:raise RuntimeError("Saved source changed")
            return {"state":"passed","cases":cases,"observed":observed,"selected_count":len(selected),"source_unchanged":True}
        finally:scans.shutdown();jobs.shutdown();imports.shutdown()

def qualify(path):
    data=load(path);fd=seal_image(data)
    result={"scope":"DFTT #11 independent whole-space diagnostic and generic saved-image writer",
            "image_sha256":IMAGE_SHA,"archive_sha256":ARCHIVE_SHA,
            "free_only":"not attempted: corrupted FAT boot sector, no trustworthy free-space map"}
    try:
        with tempfile.TemporaryDirectory(prefix="xel-dftt11-") as tmp:
            work=Path(tmp);payloads=[]
            try:
                run([tool("photorec"),"/log","/d",str(work/"carved"),"/cmd",regular_readonly(fd),
                     "partition_none,options,keep_corrupted_file_no,fileopt,everything,disable,jpg,enable,pdf,enable,wholespace,search"],
                    [fd],work,lambda:True,timeout=90,limit=2**20,file_limit=64*1024**2)
                payloads=artifacts(work)
                result["state"]="executed; compare outcomes individually"
            except (SourceDenied,RuntimeError,OSError,ValueError) as exc:
                result["state"]="blocked or unsuccessful";result["detail"]=str(exc)
            result["observed"]=payloads
            result["cases"]=[{"file":name,"length":length,"expected_md5":digest,"valid_original":valid,
                              "exact_candidate_observed":any(p["bytes"]==length and p["md5"]==digest for p in payloads)}
                             for name,length,digest,valid in CASES]
            result["source_unchanged"]=hashlib.sha256(os.pread(fd,len(data),0)).hexdigest()==IMAGE_SHA
    finally:os.close(fd)
    try:
        payloads=native_recovery.execute("photorec",data,"whole")
        hashes=[{"extension":ext,"bytes":len(payload),"md5":hashlib.md5(payload).hexdigest(),"sha256":hashlib.sha256(payload).hexdigest()} for ext,payload in payloads]
        result["confined_native_candidate"]={"state":"executed","observed":hashes,"cases":[{"file":name,"valid_original":valid,
            "exact_candidate_observed":any(p["bytes"]==length and p["md5"]==digest for p in hashes)} for name,length,digest,valid in CASES]}
    except (SourceDenied,RuntimeError,OSError,ValueError) as exc:
        result["confined_native_candidate"]={"state":"blocked or unsuccessful","detail":str(exc)}
    try:result["generic_saved_image_writer"]=product_writer(data)
    except Exception as exc:result["generic_saved_image_writer"]={"state":"failed or blocked","detail":str(exc)}
    print(json.dumps(result,indent=2))
    return 0 if result["source_unchanged"] and result["generic_saved_image_writer"]["state"]=="passed" else 2

if __name__=="__main__":
    raise SystemExit(qualify(Path(sys.argv[1])))
