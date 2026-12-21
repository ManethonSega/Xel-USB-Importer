"""Hosted disposable kernel-journal qualification for the actual combined path."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

from xel_importer import native_recovery, unearth_recovery, recovery_scan
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter, SourceDenied
from xel_importer.imaging import ArchiveEngine
from xel_importer.importer import ImportEngine, ImportDenied
from xel_importer.storage import StorageDenied
from xel_importer.jobs import JobManager


def sha(data):
    return hashlib.sha256(data).hexdigest()


def qualify(base, fixture, original, expected, label, inspection=False):
    root=base/"archive"
    root.mkdir()
    path=root/"input.dd"
    shutil.copyfile(fixture,path)
    path.chmod(0o400)
    before=sha(path.read_bytes())
    # Independent engine on the exact same regular-file bytes, under confinement.
    standalone=native_recovery.execute("unearth",path.read_bytes(),"ext4",inspection=inspection)
    assert standalone==([(("journal.txt",),expected,"metadata")] if inspection else []), (label,[(x,sha(y),m) for x,y,m in standalone])
    db=Database(base/"state")
    st=root.stat()
    with db.connect() as c:
        c.execute("INSERT INTO users VALUES(1,'lab','fixture')")
        c.execute("INSERT INTO roots VALUES('root','Demo',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
        c.execute("INSERT INTO root_grants VALUES(1,'root')")
        c.execute("UPDATE import_settings SET min_free_bytes=0")
    adapter=SyntheticAdapter(db)
    imports=ImportEngine(db,adapter)
    archives=ArchiveEngine(db,adapter,imports)
    jobs=JobManager(db,imports,archives)
    scans=recovery_scan.ScanService(archives,jobs)
    try:
        key=archives.register(1,"root",[],path.name,label,[])
        view=archives.inspect(1,key)
        anchor,=[e for e in view["entries"] if e["kind"]=="file" and e["path"][-1]=="anchor"]
        assert not any(e["path"][-1]=="journal.txt" for e in view["entries"])
        j=archives.prepare_recovery(1,key,"root",[],"TSK-output","extract",[anchor["id"]])
        archives.run_recovery(j)
        report=archives.report(1,j)
        assert report["state"]=="completed",report["detail"]
        assert root.joinpath("TSK-output",*anchor["path"]).read_bytes()==original
        scans.request(1,key,"start-unearth",inspection=inspection)
        scans.thread.join(120)
        state=scans.request(1,key,"status")
        assert not state["running"] and not state["error"],state
        assert state["unearth_inspection"] is inspection
        if not inspection:
            assert not state["entries"] and state["unearth_report_only"]>=1 and standalone.report_only>=1
            assert sha(path.read_bytes())==before
            try:
                scans.request(1,key,"start-unearth",inspection=True)
            except ImportDenied:pass
            else:raise AssertionError("Completed default search reused as inspection")
            with db.connect() as c:c.execute("DELETE FROM root_grants WHERE user_id=1 AND root_id='root'")
            try:scans.request(1,key,"status")
            except (ImportDenied,StorageDenied,SourceDenied):pass
            else:raise AssertionError("Revoked grant did not deny report access")
            print("COMBINED_REPORT_ONLY "+json.dumps(dict(case=label,source_unchanged=True,source_sha256=before,
                tsk_anchor_sha256=sha(original),inspection=False,report_only=state["unearth_report_only"],
                standalone_exports=len(standalone),combined_exports=len(state["entries"]),revoked_grant_refused=True)),flush=True)
            return
        e,=state["entries"]
        assert e["path"][-1]=="journal.txt" and e["sha256"]==sha(expected)
        assert e["source_revision"]==unearth_recovery.REVISION and e["candidate_method"]=="metadata"
        assert e["candidate_engine"]==unearth_recovery.BACKEND and not e["reconstructed"]
        assert "unverified" in e["note"] and "native_payloads" not in state
        j=archives.prepare_recovery(1,key,"root",[],"combined-output","carve",[e["id"]])
        archives.run_recovery(j)
        report=archives.report(1,j)
        assert report["state"]=="completed",report["detail"]
        assert report["recovery_engine"]==unearth_recovery.BACKEND
        assert report["recovery_provenance"]=="unverified ext4 named candidate"
        assert report["recovery_source_revision"]==unearth_recovery.REVISION
        assert report["recovery_inspection_opt_in"] is True and report["recovery_candidate_policy"]==e["candidate_policy"]
        output_path=root.joinpath("combined-output",*e["path"])
        actual=output_path.read_bytes()
        assert actual==expected and sha(path.read_bytes())==before
        try:
            archives.prepare_recovery(1,key,"root",[],"combined-output","carve",[e["id"]])
        except (ImportDenied,StorageDenied,SourceDenied):
            pass
        else:
            raise AssertionError("Existing output was not refused")
        assert output_path.read_bytes()==actual
        with db.connect() as c:
            c.execute("DELETE FROM root_grants WHERE user_id=1 AND root_id='root'")
        try:
            scans.request(1,key,"status")
        except (ImportDenied,StorageDenied,SourceDenied):
            pass
        else:
            raise AssertionError("Revoked grant did not deny candidate access")
        assert sha(path.read_bytes())==before
        print("COMBINED_RESULT "+json.dumps(dict(case=label,source_sha256=before,
              source_unchanged=True,existing_output_refused=True,revoked_grant_refused=True,tsk_anchor_sha256=sha(original),
              standalone_unearth_sha256=sha(standalone[0][1]),combined_sha256=sha(actual),
              matches_known_original=actual==original,provenance=report["recovery_provenance"])),flush=True)
    finally:
        scans.shutdown()
        jobs.shutdown()
        imports.shutdown()


def main(fork):
    # The source of this fixture generator is pinned and checked out by CI.
    sys.path.insert(0,str(Path(fork).resolve()/"tests/xel"))
    from qualify_journal_recovery import make_fixture, BLOCK_SIZE
    assert unearth_recovery.available(), "Expected dedicated confined stage and manifest"
    assert all(native_recovery.execute("probe",b"known","probe").values())
    with tempfile.TemporaryDirectory(prefix="xel-combined-") as tmp:
        base=Path(tmp);fixtures=base/"fixture";fixtures.mkdir()
        image,_,_,payload,blocks,_,_=make_fixture(fixtures)
        clean=base/"clean";clean.mkdir()
        qualify(clean,image,payload,None,"kernel-journal-default")
        inspect=base/"clean-inspect";inspect.mkdir()
        qualify(inspect,image,payload,payload,"kernel-journal-inspection",True)
        altered=base/"overwritten.dd";shutil.copyfile(image,altered)
        overwritten=b"X"*len(payload)
        with altered.open("r+b") as f:
            for n in blocks:
                f.seek(n*BLOCK_SIZE);f.write(b"X"*BLOCK_SIZE)
        corrupt=base/"corrupt";corrupt.mkdir()
        qualify(corrupt,altered,payload,None,"overwritten-default")
        inspect=base/"corrupt-inspect";inspect.mkdir()
        qualify(inspect,altered,payload,overwritten,"overwritten-inspection",True)


if __name__=="__main__":
    main(sys.argv[1])
