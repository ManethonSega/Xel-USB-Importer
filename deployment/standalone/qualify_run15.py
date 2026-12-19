"""Offline standalone reviewed imaging qualification with real GNU ddrescue.

Generated sealed sources only. A separate CI lab uses actual kernel loops.
"""
import hashlib
import os
from pathlib import Path
import tempfile
import threading
import time
import uuid

from qualify_run14 import make_db
from xel_importer import native_reader,raw_fixture,performance,telemetry,reviewed_native_acquisition as native
from xel_importer.c_source import BlockIdentity
from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.import_grants import GrantBroker,Review,exact_writer_check
from xel_importer.importer import ImportEngine,ImportDenied
from xel_importer.imaging import ArchiveEngine
from xel_importer.jobs import JobManager
from xel_importer.reviewed_imaging import CaptureAttempt,ReviewedImageAdapter,ReviewedImageRouter

def sha(data):return hashlib.sha256(data).hexdigest()

class Control:
    """Generated lab receipt control; no block or path operations."""
    def __init__(self,broker,review):
        self.broker=broker;self.claim=broker.issue(*review.key,review.peer_uid);self.closed=False
    def check(self):
        if self.closed or self.broker.checks(self.claim)!=(True,True):raise SourceDenied("Independent review revoked")
    def close(self):
        self.closed=True
        return True

def fixture_adapter(db,root,record,cid,name,attempt,payload,*,barrier=None,release=True):
    review=Review(cid,attempt.receipt,1,"root",(),name,os.getuid(),time.time()+300)
    # Test process runs unprivileged, independent review records are supplied
    # separately; this is not a production authority service.
    st=root.stat();ident=(st.st_dev,st.st_ino)
    grant=dict(kind="demo",path=str(root),device=st.st_dev,inode=st.st_ino)
    broker=GrantBroker([review],[review],lambda r:True,lambda r:exact_writer_check(r,grant,ident,ident))
    def factory(a,allowed):
        if not allowed():raise SourceDenied("Local application grant unavailable")
        control=Control(broker,review)
        if not release:control.close=lambda:False
        if barrier:barrier.wait(30)
        return native.CaptureLease(native_reader.seal_image(payload),record,control,sha(payload),fixture=True)
    adapter=ReviewedImageAdapter(db,record,cid,1,"root",(),name,attempt,sha(payload),
                                 source_current=lambda r:r==record,lease_factory=factory)
    with db.connect() as c:c.execute("INSERT OR IGNORE INTO source_grants VALUES(1,?)",(cid,))
    return adapter,broker

def record(n,payload):
    return BlockIdentity("sda","/sys/disposable/"+str(n),(8,n),30+n,len(payload),512,
                         "usb1/"+str(n+1),"Generated sealed fixture","lab",(),True,True,"DISPOSABLE_ONLY")

def wait(db,ids,manager=None,timeout=120):
    deadline=time.monotonic()+timeout;overlap=0;native_overlap=0;peak=0
    while True:
        with db.connect() as c:
            states={j:c.execute("SELECT state FROM jobs WHERE id=?",(j,)).fetchone()[0] for j in ids}
        if manager:
            with manager.lock:overlap=max(overlap,len(manager.active))
            native_overlap=max(native_overlap,sum(bool(telemetry.snapshot(j)["active_native_processes"]) for j in ids))
            peak=max(peak,performance.limits()["memory_used"] or 0)
        if all(s not in ("queued","running") for s in states.values()):return states,overlap,native_overlap,peak
        if time.monotonic()>deadline:raise RuntimeError("Reviewed image queue timed out: "+str(states))
        time.sleep(.025)

def setup(db,adapters):
    imports=ImportEngine(db,None)
    archives=ArchiveEngine(db,ReviewedImageRouter(adapters),imports)
    manager=JobManager(db,imports,archives);imports.manager=manager
    with db.connect() as conn:conn.execute("UPDATE performance SET slots=2")
    return imports,archives,manager

def qualify():
    with tempfile.TemporaryDirectory(prefix="xel-run15-") as tmp:
        base=Path(tmp);root=base/"output";root.mkdir();db=make_db(base/"state",root)
        data=[raw_fixture.whole_disk("fixture-a"),raw_fixture.whole_disk("fixture-b")]
        barrier=threading.Barrier(2);pairs=[];adapters=[];brokers=[]
        for n,payload in enumerate(data):
            cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="image-"+str(n)
            a,b=fixture_adapter(db,root,record(n,payload),cid,name,CaptureAttempt(job,job),payload,barrier=barrier)
            adapters.append(a);brokers.append(b);pairs.append((cid,job,name))
        imports,archives,manager=setup(db,adapters)
        try:
            for cid,job,name in pairs:
                try:archives.prepare(1,cid,"root",[],name)
                except (SourceDenied,ImportDenied):pass
                else:raise AssertionError("Private job accepted without exact ID")
                assert archives.preview(1,cid,"root",[],name,reviewed_job=job)["can_start"]
                archives.prepare(1,cid,"root",[],name,reviewed_job=job)
            with db.connect() as c:
                assert c.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]==2
            for cid,job,name in pairs:archives.submit(job)
            states,overlap,native_overlap,peak=wait(db,[p[1] for p in pairs],manager)
            assert overlap==2,states
            assert set(states.values())=={"completed"},[archives.report(1,p[1]) for p in pairs]
            for (_,job,name),payload in zip(pairs,data):
                assert (root/name/"disk.img").read_bytes()==payload
                report=archives.report(1,job);assert report["image"]["coverage"]["readable_bytes"]==len(payload)
                assert archives.verify(1,job)["map_matches"] is True
            print("PASS: actual GNU ddrescue on two sealed reviewed sources, one durable queue, exact images and maps",flush=True)
            print(f"MEASURE: shared queue active {overlap}; observed native-child overlap {native_overlap}; sampled cgroup memory {peak}",flush=True)
        finally:manager.shutdown();imports.shutdown();[b.close() for b in brokers]

        # Pause after an actual committed domain. Retain the output, restart
        # only the app DB, and require fresh reviewed exact retained digests.
        payload=data[0];r=record(3,payload);cid,job=uuid.uuid4().hex,uuid.uuid4().hex
        name="resume";a,b=fixture_adapter(db,root,r,cid,name,CaptureAttempt(job,job),payload)
        imports,archives,manager=setup(db,[a])
        original=a.capture_native
        def stop_after(*args):
            for rows,version in original(*args):
                yield rows,version
                archives.stop(1,job)
        a.capture_native=stop_after
        try:
            archives.prepare(1,cid,"root",[],name,reviewed_job=job);archives.submit(job)
            states,*_=wait(db,[job],manager)
            report=archives.report(1,job);assert states[job]=="interrupted",report
            assert 0<report["image"]["coverage"]["readable_bytes"]<len(payload),report
        finally:manager.shutdown();imports.shutdown();b.close()
        db=Database(db.state);db.recover()
        image=root/name/"disk.img";mp=root/name/"disk.map"
        attempt=CaptureAttempt(job,uuid.uuid4().hex,sha(image.read_bytes()),sha(mp.read_bytes()))
        a,b=fixture_adapter(db,root,r,cid,name,attempt,payload)
        imports,archives,manager=setup(db,[a])
        try:
            try:archives.resume(1,job,cid,1)
            except ImportDenied:pass
            else:raise AssertionError("Unreviewed resume allowed")
            with image.open("r+b") as f:f.seek(len(payload)-1);prior=f.read(1);f.seek(-1,2);f.write(bytes([prior[0]^1]))
            try:archives.resume(1,job,cid,1,reviewed_attempt=attempt.receipt)
            except (SourceDenied,ImportDenied):pass
            else:raise AssertionError("Changed retained image accepted")
            with image.open("r+b") as f:f.seek(-1,2);f.write(prior)
            archives.resume(1,job,cid,1,reviewed_attempt=attempt.receipt);archives.submit(job)
            states,*_=wait(db,[job],manager)
            assert states[job]=="completed",archives.report(1,job)
            assert image.read_bytes()==payload and archives.verify(1,job)["map_matches"] is True
            print("PASS: stopped native domain retained partial map, app restart, changed bytes refused, new reviewed resume completed")
        finally:manager.shutdown();imports.shutdown();b.close()

        # Permission revoke and failed release remain distinguishable.
        for n,fault in enumerate(("revoke","release","capacity"),4):
            cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name=fault
            a,b=fixture_adapter(db,root,record(n,payload),cid,name,CaptureAttempt(job,job),payload,release=fault!="release")
            imports,archives,manager=setup(db,[a])
            try:
                archives.prepare(1,cid,"root",[],name,reviewed_job=job)
                if fault=="revoke":b.revoke(job,"source")
                if fault=="capacity":
                    with db.connect() as c:c.execute("UPDATE import_settings SET min_free_bytes=9223372036854775807")
                archives.submit(job);states,*_=wait(db,[job],manager)
                assert states[job]!="completed",archives.report(1,job)
                if fault=="release":
                    with db.connect() as c:assert c.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(a.connection.device,)).fetchone()
                print("PASS: reviewed imaging "+fault+" refused completion; retained state")
            finally:
                manager.shutdown();imports.shutdown();b.close()
                with db.connect() as c:c.execute("UPDATE import_settings SET min_free_bytes=0")

if __name__=="__main__":qualify()
