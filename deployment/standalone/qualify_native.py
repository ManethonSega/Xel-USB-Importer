"""Real parser/copy qualification on generated regular disk images, not USB."""
import gzip
import os
from unittest.mock import patch
import hashlib
import struct
import zlib
from pathlib import Path
import tempfile
import sys
from xel_importer import raw_fixture
from xel_importer.auth import password_hash
from xel_importer.db import Database
from xel_importer.native_demo import DemoAdapter
from xel_importer.native_reader import ImageReader,partitions,_run
from xel_importer.importer import ImportEngine
from xel_importer.imaging import ArchiveEngine

PAYLOAD=b"Xel known native file corpus\n"

def require(value,message):
    if not value:raise RuntimeError(message)

def qualify(corpus):
    with tempfile.TemporaryDirectory(prefix="xel-native-qualify-") as tmp:
        base=Path(tmp);db=Database(base/"state");root=base/"output";root.mkdir();st=root.stat()
        with db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(password_hash("package-fixture-only"),))
            conn.execute("INSERT INTO roots VALUES('root','Lab output',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            conn.execute("UPDATE import_settings SET min_free_bytes=0")
        adapter=DemoAdapter(db);engine=ImportEngine(db,adapter);archives=ArchiveEngine(db,adapter,engine)
        try:
            deep=tuple(f"long-directory-{i:02d}" for i in range(32))+("études-مرحبا.txt",)
            datasets=[("fat16",raw_fixture.whole_disk("fixture-a"),{("DOCS","HELLO.TXT"):b"Saved on fixture-a\n"})]
            for fs,paths in (("fat32",{("Nested","sample.txt"):PAYLOAD}),("ext4",{("Nested","sample.txt"):PAYLOAD,(".hidden.txt",):b"hidden\n",deep:PAYLOAD}),
                             ("ntfs",{("sample.txt",):PAYLOAD}),("exfat",{("Nested","sample.txt"):PAYLOAD} if (corpus/"exfat-populated").exists() else {})):
                with gzip.open(corpus/(fs+".img.gz"),"rb") as f:data=f.read(128*1024*1024+1)
                datasets.append((fs,data,paths))
            # Real native persistent protocol on immutable sealed FAT, including
            # deliberate bounded rotation and independent fresh EOF check.
            with ImageReader(datasets[0][1],persistent=True) as reader:
                volume=reader.inventory()[0];path=("DOCS","HELLO.TXT")
                payload=b"Saved on fixture-a\n"
                for index in range(65):
                    require(reader.read(volume.id,path,0,len(payload))==payload,"Persistent TSK payload mismatch")
                    if index==0:worker=reader.session
                    if index<64:require(reader.session is worker,"Unexpected read-process restart")
                require(reader.session is not worker and worker.process is None,"Bounded stream rotation/reap failed")
                require(reader.read(volume.id,path,len(payload),1)==b"" and reader.session is None,"Fresh independent EOF check failed")
            print("PASS: real TSK persistent frame exchange, bounded rotation, reaping and fresh EOF")
            # Real GPT with FAT32 and ext4 volumes. Both GPT copies/CRCs generated;
            # actual filesystem slices verified and copied below.
            imgs=[datasets[1][1],datasets[2][1]]
            starts=[2048,2048+len(imgs[0])//512+2048]
            total=starts[1]+len(imgs[1])//512+2048
            disk=bytearray(total*512)
            struct.pack_into("<B3sB3sII",disk,446,0,b"\0"*3,0xee,b"\0"*3,1,total-1)
            disk[510:512]=b"\x55\xaa"
            table=bytearray(512)
            for i,(start,img) in enumerate(zip(starts,imgs)):
                offset=i*128;table[offset:offset+16]=b"T"*16;table[offset+16:offset+32]=bytes([i+1])*16
                struct.pack_into("<QQ",table,offset+32,start,start+len(img)//512-1)
                disk[start*512:start*512+len(img)]=img
            for lba,other,where in [(1,total-1,2),(total-1,1,total-2)]:
                h=bytearray(512);h[:8]=b"EFI PART"
                struct.pack_into("<IIIIQQQQ",h,8,0x10000,92,0,0,lba,other,3,total-3)
                h[56:72]=b"G"*16;struct.pack_into("<QIII",h,72,where,4,128,zlib.crc32(table))
                struct.pack_into("<I",h,16,zlib.crc32(h[:92]));disk[lba*512:(lba+1)*512]=h
                disk[where*512:(where+1)*512]=table
            with ImageReader(bytes(disk)) as reader:
                vols=reader.inventory()
                require([v.filesystem for v in vols]==["fat32","ext4"],"GPT multi-volume parser mismatch")
                for v in vols:require(reader.read(v.id,("Nested","sample.txt"),0,len(PAYLOAD))==PAYLOAD,"GPT payload mismatch")
            source=adapter._attach_image(bytes(disk),"GPT native sample");adapter.approve(source.id,1)
            job=engine.prepare(1,source.id,"root",[],"gpt",None);engine.run(job)
            require(engine.report(1,job)["state"]=="completed","GPT multi-volume import not complete")
            for vid in ("volume-01","volume-02"):require((root/"gpt"/vid/"Nested"/"sample.txt").read_bytes()==PAYLOAD,"GPT copy mismatch")
            print("PASS: actual multi-volume GPT FAT32/ext4 image, both trees verified")
            # Exercise the actual saved-image catalog and detached archive path,
            # not only the raw parser API. Source is a registered file, not USB.
            path=root/"saved-gpt.img";path.write_bytes(disk)
            digest=hashlib.sha256(disk).hexdigest()
            j,im=archives.queue_register(1,"root",[],path.name,"Saved GPT",["lab"]);archives.run_catalog(j)
            require(archives.report(1,j)["state"]=="completed","Queued GPT registration failed")
            scan=archives.inspect(1,im)
            require(scan["supported"] and len([p for p in scan["partitions"] if isinstance(p["id"],int)])==2,"Saved GPT inventory failed")
            k=archives.prepare_recovery(1,im,"root",[],"saved-gpt-tree","extract");archives.run_recovery(k)
            report=archives.report(1,k)
            require(report["state"]=="completed",f"Saved GPT extraction failed: {report['detail']}")
            for vid in ("volume-01","volume-02"):require((root/"saved-gpt-tree"/vid/"Nested"/"sample.txt").read_bytes()==PAYLOAD,"Saved GPT byte mismatch")
            require(hashlib.sha256(path.read_bytes()).hexdigest()==digest,"Saved GPT input changed")
            print("PASS: queued registration and detached real GPT multi-volume extraction with immutable sealed snapshot")
            del disk,imgs
            # The changed trailing sector makes this a genuinely non-digest-known
            # image, while retaining the actual FAT table and deleted metadata.
            lost=bytearray(raw_fixture.whole_disk("fixture-b"));lost[-1]=123
            path=root/"saved-deleted.img";path.write_bytes(lost)
            j,im=archives.queue_register(1,"root",[],path.name,"Saved FAT deleted test",[]);archives.run_catalog(j)
            scan=archives.inspect(1,im)
            candidates=[e for e in scan["entries"] if e["deleted"] and e["path"][-1].endswith("OST.TXT")]
            require(len(candidates)==1,f"Native FAT deleted metadata not found: {scan['partitions']}")
            k=archives.prepare_recovery(1,im,"root",[],"saved-deleted-output","metadata",[candidates[0]["id"]]);archives.run_recovery(k)
            report=archives.report(1,k)
            require(report["state"]=="completed",f"Native FAT deleted extraction failed: {report['detail']}")
            require((root/"saved-deleted-output"/Path(*candidates[0]["path"])).read_bytes()==b"Deleted but still recoverable on fixture-b\n","Native FAT deleted bytes mismatch")
            require(path.read_bytes()==lost,"Deleted image mutated")
            print("PASS: non-digest-known sealed FAT deleted metadata and bytes recovered; saved image unchanged")
            # Stop after a real native engine domain has committed. Resume from
            # that saved map, not a simulator, and verify exact whole-disk bytes.
            from xel_importer.native_acquisition import ENGINE
            from xel_importer import native_acquisition
            ordinary=next(s for s in adapter.discover() if s.medium=="fixture-a")
            adapter.approve(ordinary.id,1)
            with patch.dict(os.environ,{"XEL_NATIVE_IMAGING":"1"}):
                j=archives.prepare(1,ordinary.id,"root",[],"native-stop-resume")
                orig=native_acquisition.capture
                def pause_after_domain(*args,**kwargs):
                    for rows,version,parsed in orig(*args,**kwargs):
                        yield rows,version,parsed
                        archives.stop(1,j)
                with patch.object(native_acquisition,"capture",side_effect=pause_after_domain):
                    archives.run_image(j)
                result=archives.report(1,j)
                require(result["state"]=="interrupted" and 0<result["image"]["coverage"]["readable_bytes"]<raw_fixture.SIZE,
                        f"Native partial checkpoint failed: {result['detail']}")
                require(archives.verify(1,j)["map_matches"],"Retained native map mismatch")
                adapter.approve(ordinary.id,1);archives.resume(1,j,ordinary.id,0);archives.run_image(j)
                result=archives.report(1,j)
                require(result["state"]=="completed" and result["image"]["engine"]==ENGINE,f"Native resume failed: {result['detail']}")
                require((root/"native-stop-resume"/"disk.img").read_bytes()==raw_fixture.whole_disk("fixture-a"),"Native resumed bytes differ")
                require(archives.verify(1,j)["map_matches"],"Completed native map mismatch")
                print("PASS: actual managed GNU ddrescue checkpoint, stop, retained map and resume; full image byte comparison")

            for fs,data,expected in datasets:
                digest=hashlib.sha256(data).hexdigest()
                with ImageReader(data) as reader:
                    if fs=="fat16":
                        require(_run(reader.fd,partitions(reader.fd)[0],["probe"],lambda:True,256)==b"XEL restricted parser probe passed\n","Native syscall filter probe failed")
                        print("PASS: native worker cannot open another file or write the sealed source")
                    [v]=reader.inventory()
                    require(v.status=="readable" and v.filesystem==fs,f"{fs} parser failed: {v.reason}, actual {v.filesystem}")
                    files={e.path:e for e in v.entries if e.kind=="file"}
                    for path,payload in expected.items():require(path in files and reader.read(v.id,path,0,len(payload))==payload,f"{fs} source corpus mismatch {path}")
                    require(all(e.kind!="unreadable" for e in v.entries),f"{fs} unreadable generated metadata")
                source=adapter._attach_image(data,"Native "+fs)
                adapter.approve(source.id,1)
                preview=engine.preview(1,source.id,"root",[],fs,None)
                require(preview["can_start"],f"{fs} preflight failed")
                job=engine.prepare(1,source.id,"root",[],fs,None)
                engine.run(job)
                report=engine.report(1,job)
                require(report["state"]=="completed",f"{fs} import failed: {report['detail']} {report['issues']}")
                for path,payload in expected.items():require((root/fs/"volume-01"/Path(*path)).read_bytes()==payload,f"{fs} output mismatch {path}")
                if fs in ("fat16","fat32","ext4") or fs=="exfat" and expected:require((root/fs/"volume-01"/("EMPTY" if fs=="fat16" else "Empty")).is_dir(),f"{fs} empty directory lost")
                require(hashlib.sha256(data).hexdigest()==digest,f"{fs} immutable input changed")
                require(adapter.status(source.id)["safe_to_remove"],"Native sample lease still busy")
                print(f"PASS: actual {fs} parser, {'file bytes' if expected else 'empty volume'}, verified import and immutable image")
        finally:engine.shutdown()

if __name__=="__main__":qualify(Path(sys.argv[1]))
