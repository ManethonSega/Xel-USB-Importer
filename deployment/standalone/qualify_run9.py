"""Actual native large-image and mixed-queue tests in an offline container.

Creates only disposable sparse files and output directories. Synchronization
gates make overlap/revocation reproducible; they never replace engine reads.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from unittest.mock import patch

from xel_importer import native_acquisition, native_reader, performance, raw_fixture, telemetry, verified_image
from xel_importer.auth import password_hash
from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.imaging import ArchiveEngine
from xel_importer.importer import ImportEngine
from xel_importer.jobs import JobManager
from xel_importer.native_demo import DemoAdapter

def require(test,detail):
    if not test:raise RuntimeError(detail)

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        while block:=f.read(4*1024**2):h.update(block)
    return h.hexdigest()

def envelope():
    with tempfile.TemporaryDirectory() as tmp:
        db=Database(Path(tmp))
        with db.connect() as c:c.execute("UPDATE performance SET profile='Eco',cpu=1,ram_gib=2,slots=1")
        prefs=performance.settings(db);config=performance.resource_envelope(prefs,2,4)
        assert config["services"]["web"]["cpus"]==1 and config["services"]["web"]["mem_limit"]==2*2**30
        observed=performance.describe(db)
        assert observed["hard_limits_match"],observed
        print("PASS: alternate administrator envelope 1 CPU / 2 GiB observed by actual independent offline container")

def main():
    with tempfile.TemporaryDirectory(prefix="xel-r9-") as tmp:
        base=Path(tmp);db=Database(base/"state")
        roots={k:base/k for k in ("alpha","beta")}
        for p in roots.values():p.mkdir()
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'lab',?)",(password_hash("run9-fixture-only"),))
            for k,p in roots.items():
                st=p.stat();c.execute("INSERT INTO roots VALUES(?,?,?,'demo',NULL,?,?)",(k,k,str(p),st.st_dev,st.st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,?)",(k,))
            c.execute("UPDATE import_settings SET min_free_bytes=0")
            c.execute("UPDATE performance SET slots=2")
        adapter=DemoAdapter(db);imports=ImportEngine(db,adapter);archives=ArchiveEngine(db,adapter,imports)
        manager=None;release=threading.Event()
        try:
            path=roots["beta"]/"large-fat.img"
            with path.open("wb") as f:
                f.write(raw_fixture.whole_disk("fixture-b"))
                f.truncate(native_reader.MAX_IMAGE+4096)
            original=digest(path)
            j,image=archives.queue_register(1,"beta",[],path.name,"Large saved FAT",[])
            archives.run_catalog(j)
            require(archives.report(1,j)["state"]=="completed","Large registration failed")
            row=archives.image(1,image)
            require(archives._chunks(row) is not None and row["hash"]==original,"Verified chunk manifest missing")
            scan=archives.inspect(1,image)
            require(scan["supported"] and "metadata" in scan["modes"],f"Large verified parser failed: {scan['partitions']}")
            require(any("Catalog-verified chunk stream" in v["status"] for v in scan["partitions"]),"Large-image provenance status mislabeled")
            normal=next(e for e in scan["entries"] if not e["deleted"] and e["path"][-1]=="HELLO.TXT")
            deleted=next(e for e in scan["entries"] if e["deleted"] and e["path"][-1].endswith("OST.TXT"))
            j=archives.prepare_recovery(1,image,"beta",[],"single-native","metadata",[deleted["id"]])
            start=time.monotonic();archives.run_recovery(j);single_time=time.monotonic()-start
            require(archives.report(1,j)["state"]=="completed",archives.report(1,j))
            require((roots["beta"]/"single-native"/Path(*deleted["path"])).read_bytes()==b"Deleted but still recoverable on fixture-b\n","Large deleted-byte mismatch")
            require(digest(path)==original,"Large source changed")
            print(f"PASS: actual verified large-image chunk-stream FAT browse and detached deleted-file recovery; {path.stat().st_size} bytes, unchanged SHA-256; one job {single_time:.3f}s")

            # Alter a cataloged part of the image and ensure its former digest
            # cannot authorize this data. Restore original test bytes explicitly.
            with path.open("r+b") as f:f.seek(510);f.write(b"XX")
            try:archives.inspect(1,image)
            except SourceDenied:pass
            else:raise RuntimeError("Changed catalog chunk was admitted")
            with path.open("r+b") as f:f.seek(510);f.write(b"\x55\xaa")
            require(digest(path)==original,"Disposable fixture restoration mismatch")
            print("PASS: modified catalog chunk rejected before native parsing")

            a=next(s for s in adapter.discover() if s.medium=="fixture-a");adapter.approve(a.id,1)
            acq=archives.prepare(1,a.id,"alpha",[],"image-overlap")
            rec=archives.prepare_recovery(1,image,"beta",[],"extract-overlap","extract",[normal["id"]])
            verify=archives.queue_verify(1,image)
            entered_a=threading.Event();entered_b=threading.Event()
            capture=native_acquisition.capture;ready=native_reader.ReadChannel.ready
            def gated_capture(*args,**kwargs):
                for result in capture(*args,**kwargs):
                    entered_a.set()
                    if not release.wait(25):raise RuntimeError("Imaging gate timeout")
                    yield result
            def gated_ready(channel,selector,events,reserve=None):
                # Preserve the actual broker's cumulative reservation before
                # synchronizing the two native jobs; never bypass the bound.
                ready(channel,selector,events,reserve)
                if telemetry.current_job.get()==rec and channel.response and not entered_b.is_set():
                    entered_b.set()
                    if not release.wait(25):raise RuntimeError("Recovery gate timeout")
            before=performance.limits();wall=time.monotonic()
            manager=JobManager(db,imports,archives)
            with patch.object(native_acquisition,"capture",gated_capture),patch.object(native_reader.ReadChannel,"ready",gated_ready):
                for task in (acq,rec,verify):manager.submit(task)
                require(entered_a.wait(20) and entered_b.wait(20),"Actual native jobs did not overlap")
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    with db.connect() as c:r=c.execute("SELECT queue_reason FROM job_controls WHERE job_id=?",(verify,)).fetchone()
                    if r and r[0]=="Waiting for saved image":break
                    time.sleep(.025)
                else:raise RuntimeError("Same saved image verification was not queued")
                live=telemetry.snapshot(rec)
                require(live["active_native_processes"]>=1,live)
                peak=performance.limits()
                # Revoke just one independent destination. The other native
                # parser keeps working and its queued verification follows.
                with db.connect() as c:c.execute("DELETE FROM root_grants WHERE root_id='alpha' AND user_id=1")
                release.set()
                deadline=time.monotonic()+45
                while time.monotonic()<deadline:
                    with db.connect() as c:states={r["id"]:r["state"] for r in c.execute("SELECT id,state FROM jobs WHERE id IN (?,?,?)",(acq,rec,verify))}
                    if all(states.get(k) not in ("queued","running") for k in (acq,rec,verify)):break
                    time.sleep(.025)
                else:raise RuntimeError("Mixed native queue deadline")
                require(states=={acq:"interrupted",rec:"completed",verify:"completed"},states)
            elapsed=time.monotonic()-wall;after=performance.limits()
            require((roots["alpha"]/"image-overlap"/"disk.img").is_file(),"Interrupted image not retained")
            require((roots["beta"]/"extract-overlap"/Path(*normal["path"])).read_bytes()==b"Saved on fixture-b\n","Independent extraction byte mismatch")
            require(digest(path)==original,"Source mutated during overlap")
            cpu=(after["cpu_usage_usec"]-before["cpu_usage_usec"])/1e6/elapsed if after["cpu_usage_usec"] is not None and before["cpu_usage_usec"] is not None else None
            if after["cpu"] is not None and cpu is not None:require(cpu<=after["cpu"]+.35,(cpu,after))
            print("PASS: actual managed ddrescue and verified native extraction overlap; third same-image verify queued; root revoke interrupted only imaging and retained partial output")
            print("MEASURE: "+json.dumps({"elapsed_seconds":round(elapsed,3),"aggregate_cpu_equivalents":None if cpu is None else round(cpu,3),"sampled_memory_bytes":peak["memory_used"],"kernel_cpu_cap":after["cpu"],"kernel_memory_cap":after["memory_bytes"],"active_native_child":live},sort_keys=True))
        finally:
            release.set()
            if manager:manager.shutdown()
            imports.shutdown()

if __name__=="__main__":
    import sys
    envelope() if "--envelope" in sys.argv else main()
