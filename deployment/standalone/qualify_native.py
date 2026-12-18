"""Real parser/copy qualification on generated regular disk images, not USB."""
import gzip
import hashlib
from pathlib import Path
import tempfile
import sys
from xel_importer import raw_fixture
from xel_importer.auth import password_hash
from xel_importer.db import Database
from xel_importer.native_demo import DemoAdapter
from xel_importer.native_reader import ImageReader,partitions,_run
from xel_importer.importer import ImportEngine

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
        adapter=DemoAdapter(db);engine=ImportEngine(db,adapter)
        try:
            datasets=[("fat16",raw_fixture.whole_disk("fixture-a"),{("DOCS","HELLO.TXT"):b"Saved on fixture-a\n"})]
            for fs,paths in (("fat32",{("Nested","sample.txt"):PAYLOAD}),("ext4",{("Nested","sample.txt"):PAYLOAD,(".hidden.txt",):b"hidden\n"}),
                             ("ntfs",{("sample.txt",):PAYLOAD}),("exfat",{})):
                with gzip.open(corpus/(fs+".img.gz"),"rb") as f:data=f.read(128*1024*1024+1)
                datasets.append((fs,data,paths))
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
                if fs in ("fat16","fat32","ext4"):require((root/fs/"volume-01"/("EMPTY" if fs=="fat16" else "Empty")).is_dir(),f"{fs} empty directory lost")
                require(hashlib.sha256(data).hexdigest()==digest,f"{fs} immutable input changed")
                require(adapter.status(source.id)["safe_to_remove"],"Native sample lease still busy")
                print(f"PASS: actual {fs} parser, {'file bytes' if expected else 'empty volume'}, verified import and immutable image")
        finally:engine.shutdown()

if __name__=="__main__":qualify(Path(sys.argv[1]))
