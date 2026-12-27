"""Non-root app worker for quota.py. Explicit lab-only timing gates; no simulated I/O."""
import errno
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import uuid

from xel_importer import raw_fixture, native_reader, destination_access, reviewed_native_acquisition as native
from xel_importer.auth import password_hash
from xel_importer.db import Database
from xel_importer.importer import ImportEngine
from xel_importer.imaging import ArchiveEngine
from xel_importer.native_demo import DemoAdapter
from xel_importer.reviewed_imaging import CaptureAttempt, ReviewedImageAdapter
from xel_importer.c_source import BlockIdentity
from xel_importer.import_grants import GrantBroker, Review, exact_writer_check
from xel_importer.storage import StorageDenied

def rendezvous(state):
    (state/"ready").touch(exist_ok=False)
    deadline=time.monotonic()+60
    while not (state/"continue").exists():
        if time.monotonic()>deadline:raise RuntimeError("Quota supervisor timed out")
        time.sleep(.025)

def db_setup(state,root):
    db=Database(state/"db")
    with db.connect() as c:
        c.execute("INSERT INTO users VALUES(1,'fixture',?)",(password_hash("quota-fixture-only"),))
        c.execute("INSERT INTO users VALUES(2,'admin',?)",(password_hash("quota-admin-only"),))
        c.execute("INSERT INTO user_roles VALUES(2,'admin')")
        c.execute("INSERT INTO roots VALUES('root','Scoped quota output',?,'cifs',?,NULL,NULL)",
                  (str(root),"//127.0.0.1/"+("scoped" if root.name=="client1-scoped" else "allowed")))
        request=c.execute("INSERT INTO folder_requests(user_id,requested,created) VALUES(1,?,?)",
                          (str(root),time.time())).lastrowid
        c.execute("UPDATE import_settings SET min_free_bytes=0")
    destination_access.decide(db,2,request,"approve","root")
    return db

def assert_interrupted(db,job,report):
    assert report["state"]=="interrupted",report
    with db.connect() as c:
        assert not c.execute("SELECT 1 FROM reservations WHERE job_id=?",(job,)).fetchone()
    print(json.dumps({"job_state":report["state"],"detail":report["detail"]}),flush=True)

def import_case(db,root,state,mode):
    adapter=DemoAdapter(db);source=adapter.attach_native();adapter.approve(source.id,1)
    engine=ImportEngine(db,adapter)
    try:
        parts=["rename-origin"] if mode=="rename" else []
        name="quota-import" if mode=="import" else mode+"-import"
        job=engine.prepare(1,source.id,"root",parts,name,None)
        assert not (root.joinpath(*parts,name)).exists()
        pause_at_write=mode in ("import","dataset-import","revoke-write","disconnect-write","scope-import")
        if pause_at_write:
            original=engine.pacer.wait
            fired=False
            def pause(n,check):
                nonlocal fired
                original(n,check)
                if not fired:
                    fired=True
                    # After the normal source/capacity checks, immediately
                    # before the real file write. No mocked errno or storage.
                    rendezvous(state)
            engine.pacer.wait=pause
        else:
            rendezvous(state)
        engine.run(job)
        if mode in ("positive","scope-import"):
            if pause_at_write:assert fired
            report=engine.report(1,job)
            assert report["state"]=="completed" and report["verified_files"]>0,report
            print("PASS: positive native import on ZFS-backed CIFS",flush=True)
            return
        if mode in ("revoke","revoke-write"):
            # Reports must not be accessible after revocation.
            with db.connect() as c:
                row=c.execute("SELECT state,detail FROM jobs WHERE id=?",(job,)).fetchone()
            try:engine.report(1,job)
            except StorageDenied:pass
            else:raise AssertionError("Revoked destination report remained accessible")
            report=dict(row)
        else:report=engine.report(1,job)
        assert_interrupted(db,job,report)
        if mode in ("disconnect","disconnect-write"):assert "Expected writable SMB share is not mounted" in report["detail"],report
        with db.connect() as c:
            assert not c.execute("SELECT 1 FROM manifests WHERE job_id=?",(job,)).fetchone()
        if pause_at_write:assert fired,"did not reach payload write"
        if mode in ("import","dataset-import"):
            assert fired,"did not reach payload write"
            assert any(token in report["detail"] for token in ("EDQUOT","ENOSPC",f"[Errno {errno.EDQUOT}]",f"[Errno {errno.ENOSPC}]")),report
        print("PASS: actual app import discarded incomplete verification; mode="+mode,flush=True)
    finally:engine.shutdown()

class Control:
    def __init__(self,broker,review):
        self.broker=broker;self.claim=broker.issue(*review.key,review.peer_uid)
    def check(self):assert self.broker.checks(self.claim)==(True,True)
    def close(self):return True

def image_case(db,root,state,mode):
    payload=raw_fixture.whole_disk("fixture-b");digest=hashlib.sha256(payload).hexdigest()
    cid,job=uuid.uuid4().hex,uuid.uuid4().hex
    rec=BlockIdentity("sda","/sys/disposable/quota-fixture",(8,0),1,len(payload),512,
                     "usb1/1","Generated sealed fixture","lab",(),True,True,"DISPOSABLE_ONLY")
    grant=dict(kind="cifs",path=str(root),source="//127.0.0.1/"+("scoped" if root.name=="client1-scoped" else "allowed"))
    st=root.stat();ident=st.st_dev,st.st_ino
    name={"image":"quota-image","image-control":"positive-image","image-payload":"payload-image",
          "scope-image":"scope-image"}[mode]
    review=Review(cid,job,1,"root",(),name,os.getuid(),time.time()+300)
    broker=GrantBroker([review],[review],lambda r:True,lambda r:exact_writer_check(r,grant,ident,ident))
    def factory(a,allowed):
        assert allowed()
        return native.CaptureLease(native_reader.seal_image(payload),rec,Control(broker,review),digest,fixture=True,admission_check=allowed)
    adapter=ReviewedImageAdapter(db,rec,cid,1,"root",(),name,CaptureAttempt(job,job),digest,
        source_current=lambda r:r==rec,lease_factory=factory)
    with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
    imports=ImportEngine(db,adapter);archives=ArchiveEngine(db,adapter,imports)
    original_run=native.run
    try:
        archives.prepare(1,cid,"root",[],name,reviewed_job=job)
        sync=archives._sync_map;fired=False;real_error=None
        def pause(fd,image):
            nonlocal fired,real_error
            if not fired:
                fired=True
                # Both output FDs created, real map write/fsync follows.
                rendezvous(state)
            try:return sync(fd,image)
            except OSError as exc:real_error=exc.errno;raise
        payload_attempt=False
        native_failure=None
        def payload_gate(argv,fds,work,authorized,**kwargs):
            nonlocal payload_attempt,native_failure
            if len(fds)==2 and not payload_attempt:
                first=True
                def before_launch():
                    nonlocal first,payload_attempt
                    okay=authorized()
                    if first and okay:
                        first=False;payload_attempt=True
                        rendezvous(state)
                    return okay
                try:return original_run(argv,fds,work,before_launch,**kwargs)
                except Exception as exc:native_failure=str(exc);raise
            return original_run(argv,fds,work,authorized,**kwargs)
        if mode=="image":archives._sync_map=pause
        elif mode in ("image-payload","scope-image"):native.run=payload_gate
        else:rendezvous(state)
        archives.run_image(job)
        report=archives.report(1,job)
        if mode in ("image-control","scope-image"):
            if mode=="scope-image":assert payload_attempt
            assert report["state"]=="completed" and report["image"]["sha256"]==digest,report
            assert report["image"]["coverage"]["readable_bytes"]==len(payload)
            print("PASS: positive real GNU ddrescue acquisition on ZFS-backed CIFS (sealed disposable descriptor)",flush=True)
            return
        assert_interrupted(db,job,report)
        if mode=="image":
            assert fired and real_error in (errno.EDQUOT,errno.ENOSPC), (real_error,report)
        else:
            assert payload_attempt and native_failure=="Native engine exited unsuccessfully",(native_failure,report)
            print("PASS: actual ddrescue payload process exited unsuccessfully under independently witnessed user quota",flush=True)
        assert report["image"]["status"]=="interrupted" and not report["image"]["protected_mode"]
        assert report["image"]["coverage"]["readable_bytes"]==0 and not report["image"]["sha256"]
        assert hashlib.sha256(payload).hexdigest()==digest
        print("PASS: actual app imaging interrupted; no false complete image or covered bytes",flush=True)
    finally:
        native.run=original_run
        imports.shutdown();broker.close()

def recovery_case(db,root,state,mode):
    """Stop at a real saved-image write while the second client changes storage."""
    from unittest.mock import patch
    from xel_importer import imaging, recovery_scan
    db.bind_mode("C" if mode.endswith("-C") else "D+")
    adapter=DemoAdapter(db)
    imports=ImportEngine(db,adapter)
    engine=ArchiveEngine(db,adapter,imports)
    try:
        png=raw_fixture.png()
        source=root/(mode+".img")
        data=(bytes(512)+png).ljust(1024**2,b"\0")
        with source.open("xb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        key=engine.register(1,"root",[],source.name,mode,[])
        from xel_importer.jobs import JobManager
        jobs=JobManager(db,imports,engine)
        service=recovery_scan.ScanService(engine,jobs)
        try:
            service.request(1,key,"start")
            service.thread.join(25)
            scan=service.request(1,key,"status")
            assert not scan["running"] and not scan["error"],scan
            entry,=scan["entries"]
        finally:
            service.shutdown()
            jobs.shutdown()
        job=engine.prepare_recovery(1,key,"root",[],mode,"carve",[entry["id"]])
        original=imaging.write_all
        def admitted(fd,payload,offset):
            assert payload==png and offset==0
            rendezvous(state)
            original(fd,payload,offset)
        with patch.object(imaging,"write_all",admitted):
            engine.run_recovery(job)
        report=engine.report(1,job)
        assert data==source.read_bytes()
        final=root/mode/entry["path"][0]
        if "-control-" in mode:
            assert report["state"]=="completed" and final.read_bytes()==png,report
        else:
            assert_interrupted(db,job,report)
            assert not report["entries"] and not final.exists(),report
        print("PASS: saved image intact, recovery result and independent output agree",mode,flush=True)
    finally:
        imports.shutdown()


def main(root,state,mode):
    if os.geteuid()==0 or root.name not in ("client1","client1-scoped","client1-mid") or not root.parent.name.startswith("xel-zfs-ci-") or state.parent!=root.parent:
        raise RuntimeError("Only non-root disposable quota lab worker")
    db=db_setup(state,root)
    if mode.startswith("restore-"):recovery_case(db,root,state,mode)
    elif mode in ("image","image-control","image-payload","scope-image"):image_case(db,root,state,mode)
    elif mode in ("positive","import","rename","revoke","disconnect","dataset-import","revoke-write","disconnect-write","competing","scope-import"):import_case(db,root,state,mode)
    else:raise RuntimeError("Unexpected qualification mode")

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
