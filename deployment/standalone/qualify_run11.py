"""Packaged offline qualification of actual archive/corpus workflows.

All directories and source bytes are generated under a disposable temp root;
no network or physical devices are used.
"""
from pathlib import Path
import shutil
import tempfile

from xel_importer import acceptance_corpus, archive_portability, maintenance, storage
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter
from xel_importer.importer import ImportEngine
from xel_importer.imaging import ArchiveEngine
from xel_importer.diagnostics import target_qualification

def main():
    with tempfile.TemporaryDirectory(prefix="xel-r11-") as tmp:
        base=Path(tmp);db=Database(base/"state");db.bind_mode("demo")
        root=base/"archive";root.mkdir();st=root.stat()
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'lab','fixture')")
            c.execute("INSERT INTO roots VALUES('root','Fixture',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("UPDATE import_settings SET min_free_bytes=0")
        adapter=SyntheticAdapter(db);imports=ImportEngine(db,adapter);images=ArchiveEngine(db,adapter,imports)
        a=adapter.discover()[0]
        try:
            adapter.approve(a.id,1)
            job=imports.prepare(1,a.id,"root",[],"import",None);imports.run(job)
            assert imports.report(1,job)["state"]=="completed"
            adapter.approve(a.id,1)
            image=images.prepare(1,a.id,"root",[],"image");images.run_image(image)
            assert images.report(1,image)["state"]=="completed",images.report(1,image)["detail"]
            job=images.prepare_recovery(1,image,"root",[],"recovery","extract");images.run_recovery(job)
            assert images.report(1,job)["state"]=="completed",images.report(1,job)["detail"]
        finally:imports.shutdown()
        manifest=base/"manifest.json"
        data=archive_portability.write(db,"root",manifest,True)
        assert len(data["trees"])==2 and len(data["entries"])==2
        copied=base/"copied";shutil.copytree(root,copied)
        assert archive_portability.verify_copy(manifest,copied)>2
        backup=base/"backup";maintenance.backup(db.state,backup)
        new=base/"new";maintenance.restore(new,backup)
        restored=Database(new)
        try:archive_portability.build(restored,"root",True)
        except storage.StorageDenied:pass
        else:raise AssertionError("Restore accepted unreviewed archive")
        maintenance.review_root(restored,"root")
        assert archive_portability.build(restored,"root",True)==data
        extra=copied/"import"/"extra.txt";extra.write_bytes(b"retain this")
        try:archive_portability.verify_copy(manifest,copied)
        except RuntimeError:pass
        else:raise AssertionError("Copy with unexpected inventory was accepted")
        assert extra.read_bytes()==b"retain this"
        corpus=base/"corpus"
        acceptance_corpus.create(corpus,1)
        for label in acceptance_corpus.SOURCES:assert acceptance_corpus.verify(corpus/label,label,1)>10
        q=target_qualification()
        assert q["decision"]=="NO-GO" and all(c["status"]=="Not performed" for c in q["checks"])
        print("PASS: actual packaged completed import/recovery tree, image/map validation, independent copied bytes, clean restored root review, no automatic rebind, rejected extra tree, deterministic acceptance corpus and target NO-GO")

if __name__=="__main__":main()
