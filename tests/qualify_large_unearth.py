"""Actual registered 1 GiB NIST image, TSK geometry + verified broker + writer."""
import base64
import bz2
import hashlib
import json
from pathlib import Path
import tempfile
import sys

from xel_importer import native_recovery, unearth_recovery, recovery_scan
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter
from xel_importer.imaging import ArchiveEngine
from xel_importer.importer import ImportEngine, ImportDenied
from xel_importer.jobs import JobManager

ARCHIVE_SHA="1f98fc96dfc8fe8ae53f51be391f47fcb08065d9f94aafbaa9d6d479382b0cea"
IMAGE_SHA="855e7dfdc3a807beae3dadd519243f1c047d9a7bd2c08a4e70e7a8eda8f75901"
EXPECTED_SHA="ff736588517912e854040ac0616ffe966f6cb915fc1fce5247579ac3e6f7d2db"

def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def recovery_outputs():
    """Exercise the packaged engines, not report doubles, on disposable media."""
    import struct
    import zlib
    from xel_importer import native_reader,raw_fixture

    with native_reader.ImageReader(raw_fixture.whole_disk("fixture-a")) as reader:
        rows=unearth_recovery.combined(reader,filesystem="fat16",volume_id="volume-01")
        assert any(path==("_OST.TXT",) and data==b"Deleted but still recoverable on fixture-a\n"
                   for _,path,data,_ in rows), "Missing named FAT16 bytes"
    print("PASS: confined Unearth FAT16 named deleted data matched",flush=True)

    # A real, deleted, contiguous FAT16 RAW file exceeds the old 16 MiB
    # aggregate and per-file checks. Include an extensionless neighbour.
    total=49152
    disk=bytearray((raw_fixture.START+total+16)*512)
    original=raw_fixture.whole_disk('fixture-b')
    start=raw_fixture.START*512
    disk[:start+512]=original[:start+512]
    struct.pack_into('<I',disk,446+12,total)
    struct.pack_into('<H',disk,start+19,total)
    fat_sectors=192
    struct.pack_into('<H',disk,start+22,fat_sectors)
    for i in range(2):
        struct.pack_into('<HH',disk,start+(1+i*fat_sectors)*512,0xfff8,0xffff)
    root=start+(1+2*fat_sectors)*512
    first=root+raw_fixture.ROOT_SECTORS*512
    large=b'XEL RAW '+b'w'*(17*1024**2-8)
    second=b'no extension'
    disk[root:root+32]=raw_fixture.entry('LARGE.RAW',0x20,2,len(large),True)
    disk[root+32:root+64]=raw_fixture.entry('NOTYPE',0x20,2+len(large)//512,len(second),True)
    disk[first:first+len(large)]=large
    disk[first+len(large):first+len(large)+len(second)]=second
    with native_reader.ImageReader(bytes(disk)) as reader:
        rows=unearth_recovery.combined(reader,filesystem="fat16",volume_id="volume-01")
        assert {p:d for _,p,d,_ in rows}=={('_ARGE.RAW',):large,('_OTYPE',):second},[(p,len(d)) for _,p,d,_ in rows]
    print("PASS: confined Unearth 17 MiB RAW and extensionless bytes matched",flush=True)
    del rows,disk,large

    def chunk(tag,body):
        return struct.pack(">I",len(body))+tag+body+struct.pack(">I",zlib.crc32(tag+body))
    def picture(c):
        ihdr=struct.pack(">IIBBBBB",1400,1500,8,2,0,0,0)
        data=zlib.compress((b"\0"+bytes([c])*4200)*1500,level=0)
        return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",ihdr)+chunk(b"IDAT",data)+chunk(b"IEND",b"")
    expected=[picture(i) for i in (11,77,182)]
    disk=bytes(1024**2)+b"".join(d+bytes(1024**2+(-len(d))%512) for d in expected)
    batches=[]
    batches.append(native_recovery.execute("photorec",disk,"whole",on_batch=batches.append))
    print("PhotoRec batches", [[(ext,len(d)) for ext,d in b] for b in batches],flush=True)
    assert len(batches)>1 and all(sum(len(d) for _,d in b)<=native_recovery.MAX_OUTPUT for b in batches)
    assert sorted(d for b in batches for _,d in b)==sorted(expected)
    print("PASS: confined PhotoRec whole image preserved three PNGs across batches",flush=True)


def confined_tail(engine,scans,root):
    """Actual packaged tools on detached data beyond the old input limit."""
    from xel_importer import raw_fixture
    offset=128*1024**2
    tail=bytearray(raw_fixture.whole_disk("fixture-b"))
    tail[446:510]=bytes(64)
    disk=root/"lost-tail.img"
    with disk.open("xb") as f:
        f.seek(offset)
        f.write(tail)
    digest=sha(disk)
    job,key=engine.queue_register(1,"root",[],disk.name,"Lost FAT16 tail",[])
    engine.run_catalog(job)
    record=engine.image(1,key)
    assert record["hash"]==digest
    with engine._saved_reader(1,record) as reader:
        assert recovery_scan._lost_layout(reader,record["size"])==(offset//512+raw_fixture.START,raw_fixture.PART_SECTORS)
    scans.request(1,key,"start-native-whole")
    scans.thread.join(120)
    state=scans.request(1,key,"status")
    assert not state["running"] and not state["error"],state["error"]
    expected=hashlib.sha256(raw_fixture.png()).hexdigest()
    assert any(e["sha256"]==expected for e in state["entries"]),state["entries"]
    assert state["offset"]==record["size"] and sha(disk)==digest
    print("PASS: confined PhotoRec PNG and TestDisk FAT16 geometry beyond 128 MiB, unchanged source",flush=True)


def main(archive):
    archive=Path(archive)
    assert sha(archive)==ARCHIVE_SHA
    assert unearth_recovery.available()
    recovery_outputs()
    with tempfile.TemporaryDirectory(prefix="xel-large-unearth-") as tmp:
        base=Path(tmp);root=base/"archive";root.mkdir()
        image=root/"nist.dd";size=0;h=hashlib.sha256()
        with bz2.open(archive,"rb") as src,image.open("xb") as dst:
            for data in iter(lambda:src.read(4*1024**2),b""):
                size+=len(data);assert size<=1073742336
                h.update(data)
                if data.count(0)!=len(data):dst.write(data)
                else:dst.seek(len(data),1)
            dst.truncate(size)
        assert size==1073742336 and h.hexdigest()==IMAGE_SHA and sha(image)==IMAGE_SHA
        image.chmod(0o400)
        db=Database(base/"state")
        st=root.stat()
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'lab','fixture')")
            c.execute("INSERT INTO roots VALUES('root','Demo',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("UPDATE import_settings SET min_free_bytes=0")
        adapter=SyntheticAdapter(db);imports=ImportEngine(db,adapter)
        engine=ArchiveEngine(db,adapter,imports);jobs=JobManager(db,imports,engine)
        scans=recovery_scan.ScanService(engine,jobs)
        try:
            confined_tail(engine,scans,root)
            job,key=engine.queue_register(1,"root",[],image.name,"NIST DFR-01",[])
            engine.run_catalog(job)
            record=engine.image(1,key)
            assert record["hash"]==IMAGE_SHA and engine._chunks(record) is not None
            summary=next(i for i in engine.library(1) if i["id"]==key)
            assert summary["unearth_candidate_available"] and summary["native_recovery_available"]
            view=engine.inspect(1,key)
            assert any(e["path"][-1]=="Antares.txt" for e in view["entries"])
            scans.request(1,key,"start-unearth",references=(f"Botein.txt:712:{EXPECTED_SHA}",))
            scans.thread.join(120)
            state=scans.request(1,key,"status")
            assert not state["running"] and not state["error"],state
            e,=[e for e in state["entries"] if e["path"][-1]=="Botein.txt"]
            assert e["candidate_method"]=="content-correlated" and e["deleted"] is None
            assert state["unearth_reference_count"]==1 and not state["unearth_inspection"]
            assert e["reconstructed"] and e["sha256"]==EXPECTED_SHA and e["bytes"]==712
            assert "unearth-content-correlated" in e["path"]
            j=engine.prepare_recovery(1,key,"root",[],"output","carve",[e["id"]])
            engine.run_recovery(j)
            report=engine.report(1,j)
            assert report["state"]=="completed",report["detail"]
            assert report["recovery_candidate_methods"]==["content-correlated"]
            assert report["recovery_inspection_opt_in"] is False and report["recovery_candidate_policy"]==e["candidate_policy"]
            assert report["recovery_provenance"]=="unverified ext4 content-correlated candidate"
            assert sha(root.joinpath("output",*e["path"]))==EXPECTED_SHA
            assert sha(image)==IMAGE_SHA
            from unittest.mock import patch
            from xel_importer.verified_image import VerifiedImage
            checked=[]
            verify=VerifiedImage.verify_digest
            def tracked(fd,digest):
                checked.append(digest)
                return verify(fd,digest)
            with patch.object(VerifiedImage,'verify_digest',tracked):
                result=recovery_scan.preview(engine,1,key,"carve",e["id"],0)
            assert IMAGE_SHA in checked
            assert hashlib.sha256(base64.b64decode(result['data'])).hexdigest()==EXPECTED_SHA
            refused=engine.prepare_recovery(1,key,"root",[],"changed-output","carve",[e["id"]])
            # Change an unrelated byte near the end, preserving inode and size.
            image.chmod(0o600)
            with image.open("r+b") as f:
                offset=size-1
                f.seek(offset);old=f.read(1);f.seek(offset)
                f.write(bytes([old[0]^1]))
            image.chmod(0o400)
            engine.run_recovery(refused)
            changed=engine.report(1,refused)
            assert changed["state"]!="completed" and not (root/"changed-output").exists(),changed
            assert "before export" in changed["detail"],changed
            assert sha(root.joinpath("output",*e["path"]))==EXPECTED_SHA
            image.chmod(0o600)
            with image.open("r+b") as f:f.seek(offset);f.write(old)
            image.chmod(0o400)
            assert sha(image)==IMAGE_SHA
            print("LARGE_CACHE_MUTATION_REFUSED before destination creation",flush=True)
            print("LARGE_NIST_COMBINED "+json.dumps(dict(image_bytes=size,volume="volume-03",candidate=e,
                  source_unchanged=True,source_sha256=IMAGE_SHA,output_exact=True,report_provenance=report["recovery_provenance"])),flush=True)
        finally:
            scans.shutdown();jobs.shutdown();imports.shutdown()

if __name__=="__main__":main(sys.argv[1])
