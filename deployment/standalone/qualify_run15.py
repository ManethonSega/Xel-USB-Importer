"""Offline standalone reviewed imaging qualification with real GNU ddrescue.

Generated sealed sources only. A separate CI lab uses actual kernel loops.
"""
import hashlib
import fcntl
import json
import os
import signal
import select
import subprocess
from pathlib import Path
import tempfile
import threading
import sys
import time
import uuid
from unittest.mock import patch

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
from xel_importer.tool_engines import run_cli,tool,parse_ddrescue_map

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
        return native.CaptureLease(native_reader.seal_image(payload),record,control,sha(payload),fixture=True,domain=a.domain,admission_check=allowed)
    adapter=ReviewedImageAdapter(db,record,cid,1,"root",(),name,attempt,sha(payload),
                                 source_current=lambda r:r==record,lease_factory=factory)
    with db.connect() as c:c.execute("INSERT OR IGNORE INTO source_grants VALUES(1,?)",(cid,))
    return adapter,broker

def record(n,payload):
    return BlockIdentity("sda","/sys/disposable/"+str(n),(8,n),30+n,len(payload),512,
                         "usb1/"+str(n+1),"Generated sealed fixture","lab",(),True,True,"DISPOSABLE_ONLY")

def wait(db,ids,manager=None,timeout=120,on_poll=None):
    deadline=time.monotonic()+timeout;overlap=0;native_overlap=0;peak=None
    while True:
        with db.connect() as c:
            states={j:c.execute("SELECT state FROM jobs WHERE id=?",(j,)).fetchone()[0] for j in ids}
        if manager:
            with manager.lock:overlap=max(overlap,len(manager.active))
            live={j:telemetry.snapshot(j)["active_native_processes"] for j in ids}
            native_overlap=max(native_overlap,sum(bool(count) for count in live.values()))
            if on_poll:on_poll(live)
            sample=performance.limits()["memory_used"]
            if sample is not None:peak=max(peak or 0,sample)
        if all(s not in ("queued","running") for s in states.values()):return states,overlap,native_overlap,peak
        if time.monotonic()>deadline:raise RuntimeError("Reviewed image queue timed out: "+str(states))
        time.sleep(.025)

def setup(db,adapters):
    imports=ImportEngine(db,None)
    archives=ArchiveEngine(db,ReviewedImageRouter(adapters),imports)
    manager=JobManager(db,imports,archives);imports.manager=manager
    with db.connect() as conn:conn.execute("UPDATE performance SET slots=2")
    return imports,archives,manager

def resource_measurement(before,after,elapsed,peak,require_envelope=False,sample_count=0):
    """Use actual cgroup v2 counters; missing counters do not prove a cap.

    See https://docs.kernel.org/6.1/admin-guide/cgroup-v2.html
    I/O totals are accounting, not an assertion that I/O limits are enforced.
    """
    cpu_start,cpu_end=before["cpu_usage_usec"],after["cpu_usage_usec"]
    cpu_delta=cpu_end-cpu_start if cpu_start is not None and cpu_end is not None else None
    cpu=cpu_delta/1e6/elapsed if cpu_delta is not None and cpu_delta>=0 and elapsed>0 else None
    oom={key:after["memory_events"][key]-before["memory_events"][key]
         for key in ("oom","oom_kill") if key in before["memory_events"] and key in after["memory_events"]}
    io_delta=None
    if before["io_bytes"] is not None and after["io_bytes"] is not None:
        io_delta={key:after["io_bytes"][key]-before["io_bytes"][key] for key in ("rbytes","wbytes")}
        if any(value<0 for value in io_delta.values()):io_delta=None
    if require_envelope:
        assert before["cgroup_v2"] and after["cgroup_v2"], (before,after)
        assert before["cpu"]==after["cpu"]==2 and before["memory_bytes"]==after["memory_bytes"]==4*2**30, (before,after)
        assert min(before["affinity"],after["affinity"])>=2,(before,after)
        assert cpu is not None and 0<cpu<=2.35,(cpu,elapsed)
        assert peak is not None and 0<peak<=4*2**30,peak
        assert oom=={"oom":0,"oom_kill":0},oom
    return {"seconds":round(elapsed,3),"aggregate_cpu_equivalents":None if cpu is None else round(cpu,3),
            "cpu_usage_delta_usec":cpu_delta if cpu is not None else None,
            "sampled_memory_bytes":peak,"poll_count":sample_count,"nominal_poll_sleep_seconds":.025,
            "kernel_cpu_cap":after["cpu"],"kernel_memory_cap":after["memory_bytes"],
            "cpu_affinity_before":before["affinity"],"cpu_affinity_after":after["affinity"],
            "memory_events_delta":oom,"cgroup_io_bytes_delta":io_delta,
            "io_accounting":"unavailable or reset" if io_delta is None else "observed counters",
            "require_envelope":require_envelope,"io_enforcement":"not qualified by counters",
            "workload":"paced qualification; CPU phase average, not saturation test"}


def native_identities(ids,executable):
    """Test-only sample of our own launched ddrescue children, not host processes."""
    with telemetry._lock:
        children=[list(telemetry._children.get(job,{}).values()) for job in ids]
    result=[]
    for group in children:
        if len(group)!=1:return None
        process,start=group[0]
        try:
            if (process.poll() is not None or telemetry._start(process.pid)!=start or
                    not os.path.samefile(f"/proc/{process.pid}/exe",executable)):
                return None
            result.append((process.pid,start))
        except (OSError,ValueError,IndexError):return None
    return tuple(result)


def kill_managed_child(job,executable,expected):
    """Test-only exact child signal via Linux pidfd; no numeric PID signal."""
    if len(expected)!=1 or native_identities([job],executable)!=expected:return None
    pid,start=expected[0]
    with telemetry._lock:
        process,tracked_start=telemetry._children.get(job,{}).get(pid,(None,None))
    if process is None or start!=tracked_start:return None
    try:fd=os.pidfd_open(pid)
    except ProcessLookupError:return None
    try:
        # Validate again after pinning the process. A denied pidfd syscall is
        # a qualification failure, never a request to weaken container policy.
        if native_identities([job],executable)!=expected:return None
        signal.pidfd_send_signal(fd,signal.SIGKILL)
        return process
    except ProcessLookupError:return None
    finally:os.close(fd)


def marker_payload(payload,number,offsets):
    # Add distinctive nonzero markers to a separate disposable overlap corpus.
    data=bytearray(payload)
    for pos in offsets:
        marker=hashlib.sha256(f"run19-overlap:{number}:{pos}".encode()).digest()*16
        data[pos:pos+512]=marker
    return bytes(data)

def qualify_inflight_death(base,root,db):
    """Kill only our exact active GNU capture after observable data progress.

    A test-only pace creates a reproducible window. The independent DB/map
    oracle must not credit bytes from the killed command.
    """
    cid,job=uuid.uuid4().hex,uuid.uuid4().hex
    name="inflight-death";scope=(0,native.DOMAIN)
    probes=(512*1024,2*1024**2,scope[1]-512)
    payload=marker_payload(raw_fixture.whole_disk("fixture-a"),12,(*probes,scope[1]))
    r=record(12,payload);image=root/name/"disk.img";mp=root/name/"disk.map"
    argv=native.ddrescue_argv;executable=tool("ddrescue")
    commands=[];killed=[]
    def paced(*args,**kwargs):
        command=argv(*args,**kwargs)
        assert f"--size={scope[1]}" in command and "--input-position=0" in command
        assert f"--output-position={scope[0]}" in command
        if "--no-trim" in command:
            assert "--no-scrape" in command and not any(opt.startswith("--retry-passes=") for opt in command)
            commands.append("copy")
        else:
            assert "--retry-passes=1" in command and ("--reverse" in command)==("retry" in commands)
            commands.append("retry")
        return [command[0],"--max-read-rate=524288",*command[1:]]
    def probe(pos):
        try:
            with image.open("rb") as f:return os.pread(f.fileno(),512,pos)
        except FileNotFoundError:return None
    def observer(pos):
        def observe(live):
            if not live[job] or killed and killed[-1][0]==pos:return
            own=native_identities([job],executable)
            if own is None or probe(pos)!=payload[pos:pos+512] or probe(probes[-1])!=bytes(512):return
            # A pidfd pins the exact tracked child; never signal a numeric PID.
            process=kill_managed_child(job,executable,own)
            if process is not None:killed.append((pos,process))
        return observe
    for stage,budget,kill_pos in (("initial",0,probes[0]),("no-free-replay",0,None),
                                 ("charged",1,probes[1]),("exhausted",1,None),("final",2,None)):
        attempt=CaptureAttempt(job,job,domain=scope) if stage=="initial" else CaptureAttempt(
            job,uuid.uuid4().hex,sha(image.read_bytes()),sha(mp.read_bytes()),domain=scope)
        a,b=fixture_adapter(db,root,r,cid,name,attempt,payload)
        issued=[];factory=a.lease_factory
        def observed_factory(*args):
            lease=factory(*args);issued.append(lease);return lease
        a.lease_factory=observed_factory
        imports,archives,manager=setup(db,[a])
        try:
            if stage=="initial":archives.prepare(1,cid,"root",[],name,0,reviewed_job=job)
            else:archives.resume(1,job,cid,budget,reviewed_attempt=attempt.receipt)
            if kill_pos is not None:
                # The probe to be observed must not already be present before
                # this invocation, including the later probe on the retry.
                if stage!="initial":assert probe(kill_pos)==bytes(512)
            with patch.object(native,"ddrescue_argv",side_effect=paced):
                archives.submit(job)
                states,*_=wait(db,[job],manager,timeout=60,on_poll=observer(kill_pos) if kill_pos is not None else None)
            report=archives.report(1,job)
            assert a.lease is None and not a.quarantined,report
            assert len(issued)==1 and issued[0].fd is None and issued[0].control.closed
            with db.connect() as conn:
                assert conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(a.connection.device,)).fetchone() is None
            assert telemetry.snapshot(job)["active_native_processes"]==0
            assert report["native_copy_domains_reserved"]==1,report
            if kill_pos is not None:
                assert report["image"]["sha256"] is None,report
                try:archives.verify(1,job)
                except ImportDenied:pass
                else:raise AssertionError("Interrupted invocation accepted as saved digest")
            else:
                verified=archives.verify(1,job)
                assert verified["matches"] and verified["map_matches"],verified
            expected_retry={"initial":0,"no-free-replay":0,"charged":1,"exhausted":1,"final":2}[stage]
            assert report["native_retry_passes_reserved"]==expected_retry,report
            if stage=="final":
                assert states[job]=="completed" and report["capture_domain"]["readable_bytes"]==scope[1],report
                assert image.read_bytes()==payload[:scope[1]]+bytes(len(payload)-scope[1])
                assert report["native_map_checkpoint"]["publication"]=="committed"
                parsed=parse_ddrescue_map(mp.read_text(encoding="ascii"),len(payload),sector=512)
                assert parsed["status_bytes"]["+"]==scope[1] and parsed["status_bytes"]["?"]==len(payload)-scope[1],parsed
            else:
                assert states[job]=="interrupted" and report["capture_domain"]["readable_bytes"]==0,report
                assert report["image"]["coverage"]["readable_bytes"]==0 and report["image"]["coverage"]["untried_bytes"]==len(payload),report
                # Physical bytes from an uncommitted command are not rescued.
                if kill_pos is not None:
                    assert killed and killed[-1][0]==kill_pos and killed[-1][1].returncode==-9,(stage,killed,report)
                    assert probe(kill_pos)==payload[kill_pos:kill_pos+512] and probe(probes[-1])==bytes(512)
                parsed=parse_ddrescue_map(mp.read_text(encoding="ascii"),len(payload),sector=512)
                assert parsed["status_bytes"]["?"]==len(payload) and parsed["readable_bytes"]==0,parsed
            assert commands==["copy"]+["retry"]*expected_retry,(stage,commands)
        finally:manager.shutdown();imports.shutdown();b.close()
        db=Database(db.state);db.recover()
    assert len(killed)==2
    print("PASS: actual GNU SIGKILL during copy and charged retry, fresh retained review, no free replay or excess retry, uncommitted bytes not recovered, final reviewed domain exact",flush=True)


def abrupt_fixture():
    scope=(0,native.DOMAIN)
    probes=(512*1024,scope[1]-512)
    data=marker_payload(raw_fixture.whole_disk("fixture-a"),19,(*probes,scope[1]))
    return scope,probes,data

def abrupt_worker(base,cid,job):
    """Own disposable native job; parent verifies the actual live child."""
    assert os.getuid()>0 and base.name.startswith("xel-run19-abrupt-")
    root=base/"output";db=Database(base/"state")
    scope,probes,payload=abrupt_fixture();name="abrupt-worker"
    a,b=fixture_adapter(db,root,record(19,payload),cid,name,CaptureAttempt(job,job,domain=scope),payload)
    imports,archives,manager=setup(db,[a])
    argv=native.ddrescue_argv
    def paced(*args,**kwargs):
        command=argv(*args,**kwargs)
        assert "--no-trim" in command and "--no-scrape" in command
        return [command[0],"--max-read-rate=262144",*command[1:]]
    emitted=False
    def observe(live):
        nonlocal emitted
        if emitted or not live[job]:return
        child=native_identities([job],tool("ddrescue"))
        if child is None:return
        try:
            with (root/name/"disk.img").open("rb") as f:
                if os.pread(f.fileno(),512,probes[0])!=payload[probes[0]:probes[0]+512] or os.pread(f.fileno(),512,probes[1])!=bytes(512):return
        except FileNotFoundError:return
        emitted=True
        print("RUN19-ABRUPT-READY "+json.dumps({"job":job,"child":child[0],"source_sha256":sha(payload)}),flush=True)
    try:
        archives.prepare(1,cid,"root",[],name,0,reviewed_job=job)
        with patch.object(native,"ddrescue_argv",side_effect=paced):
            archives.submit(job)
            wait(db,[job],manager,timeout=40,on_poll=observe)
        raise RuntimeError("Supervisor did not kill a live reviewed worker")
    finally:manager.shutdown();imports.shutdown();b.close()

def qualify_abrupt_worker():
    """Actual process death, native kernel PDEATHSIG and durable quarantine.

    Only own generated sealed fixture, no Docker mount or new capability.
    Success requires the actual native child to die without supervisor signal.
    This proves application-process restart, not OS reboot or raw USB replug.
    """
    assert os.getuid()>0
    scope,probes,payload=abrupt_fixture()
    cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="abrupt-worker"
    with tempfile.TemporaryDirectory(prefix="xel-run19-abrupt-") as tmp:
        base=Path(tmp);root=base/"output";root.mkdir();db=make_db(base/"state",root)
        proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"--abrupt-worker",str(base),cid,job],
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        worker_fd=native_fd=None
        def exact_child(pid,start):
            fields=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
            return int(fields[1])==proc.pid and fields[19]==start and os.path.samefile(f"/proc/{pid}/exe",tool("ddrescue"))
        try:
            worker_fd=os.pidfd_open(proc.pid)
            readable,_,_=select.select([proc.stdout],[],[],25)
            assert readable,"No real native acquisition observed"
            line=proc.stdout.readline().strip()
            assert line.startswith("RUN19-ABRUPT-READY "),line
            ready=json.loads(line.split(" ",1)[1])
            assert ready["job"]==job and ready["source_sha256"]==sha(payload)
            pid,start=ready["child"]
            assert type(pid) is int and pid>1 and exact_child(pid,start)
            native_fd=os.pidfd_open(pid)
            assert exact_child(pid,start) and proc.poll() is None
            watcher=select.poll();watcher.register(native_fd,select.POLLIN)
            assert not watcher.poll(0),"Native child exited before crash injection"
            with db.connect() as c:
                assert c.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()[0]=="running"
            # Signal only the exact pinned worker, NEVER the native child on a
            # successful test. Prove the existing PR_SET_PDEATHSIG.
            signal.pidfd_send_signal(worker_fd,signal.SIGKILL)
            assert proc.wait(timeout=5)==-9
            assert watcher.poll(5000),"Native child did not die with worker"
            image=root/name/"disk.img";mp=root/name/"disk.map"
            actual=image.read_bytes()
            assert actual[probes[0]:probes[0]+512]==payload[probes[0]:probes[0]+512]
            assert actual[probes[1]:probes[1]+512]==bytes(512)
            parsed=parse_ddrescue_map(mp.read_text(encoding="ascii"),len(payload),sector=512)
            assert parsed["readable_bytes"]==0 and parsed["status_bytes"]["?"]==len(payload)
            retained=(sha(actual),sha(mp.read_bytes()))
        finally:
            # Failed gate may clean up only the two exact pinned own processes.
            if worker_fd is not None:
                if proc.poll() is None:signal.pidfd_send_signal(worker_fd,signal.SIGKILL);proc.wait(timeout=5)
                os.close(worker_fd)
            elif proc.poll() is None:proc.wait(timeout=60)  # fail closed; no numeric signal fallback
            if native_fd is not None:
                watcher=select.poll();watcher.register(native_fd,select.POLLIN)
                if not watcher.poll(0):
                    signal.pidfd_send_signal(native_fd,signal.SIGKILL)
                    assert watcher.poll(5000),"Unconfirmed native cleanup"
                os.close(native_fd)
            proc.stdout.close()
        db=Database(base/"state");db.recover()
        from xel_importer.jobs import require_source_clear
        r=record(19,payload)
        with db.connect() as c:
            assert c.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()[0]=="interrupted"
            assert c.execute("SELECT COUNT(*) FROM source_grants WHERE connection_id=?",(cid,)).fetchone()[0]==0
            key=c.execute("SELECT device_id FROM connection_details WHERE connection_id=?",(cid,)).fetchone()[0]
            assert c.execute("SELECT reason FROM source_quarantine WHERE device_id=?",(key,)).fetchone()
            try:require_source_clear(c,key)
            except ImportDenied as exc:assert "release unconfirmed" in str(exc)
            else:raise AssertionError("Restart cleared uncertain holder")
        attempt=CaptureAttempt(job,uuid.uuid4().hex,*retained,domain=scope)
        a,b=fixture_adapter(db,root,r,cid,name,attempt,payload)
        imports,archives,manager=setup(db,[a])
        try:
            report=archives.report(1,job)
            assert report["state"]=="interrupted" and report["image"]["sha256"] is None
            assert report["native_copy_domains_reserved"]==1 and report["native_retry_passes_reserved"]==0
            assert not report["image"]["coverage"] or report["image"]["coverage"]["readable_bytes"]==0
            try:archives.resume(1,job,cid,1,reviewed_attempt=attempt.receipt)
            except (SourceDenied,ImportDenied) as exc:assert "release unconfirmed" in str(exc) or "Reviewed source or destination unavailable" in str(exc)
            else:raise AssertionError("Fresh review alone cleared crash quarantine")
            assert not a.used and a.lease is None
            assert (sha(image.read_bytes()),sha(mp.read_bytes()))==retained
        finally:manager.shutdown();imports.shutdown();b.close()
    print("PASS: actual application worker SIGKILL during GNU acquisition; exact native child exited via parent-death control; durable retained map, copy reservation and quarantine after fresh application restart",flush=True)


def qualify_large_selected(base,root,db,require_envelope=False):
    """Actual managed acquisition above 4 GiB, only a small reviewed domain."""
    offset=4*1024**3+4096;payload=bytes(range(256))*64
    selection=(offset,len(payload));size=offset+len(payload)+8192
    source=os.memfd_create("run19-generated-sparse",os.MFD_ALLOW_SEALING|os.MFD_CLOEXEC)
    ro=None;manager=imports=broker=None;controls=[]
    def digest(fd):
        h=hashlib.sha256()
        for pos in range(0,size,4*1024**2):
            length=min(4*1024**2,size-pos);data=os.pread(fd,length,pos)
            assert len(data)==length
            h.update(data)
        return h.hexdigest()
    try:
        os.ftruncate(source,size)
        for pos,marker in ((0,b"A"*512),(offset-512,b"B"*512),(offset+len(payload),b"C"*512),(size-512,b"D"*512)):
            assert os.pwrite(source,marker,pos)==len(marker)
        assert os.pwrite(source,payload,offset)==len(payload)
        fcntl.fcntl(source,native_reader.F_ADD_SEALS,native_reader.SEALS)
        ro=os.open(f"/proc/self/fd/{source}",os.O_RDONLY|os.O_CLOEXEC)
        os.close(source);source=None
        expected=digest(ro)
        r=BlockIdentity("sda","/sys/disposable/sparse",(8,21),51,size,512,
                        "usb1/22","Generated sparse sealed fixture","lab",(),True,True,"DISPOSABLE_ONLY")
        cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="large-selected"
        attempt=CaptureAttempt(job,job,domain=selection)
        review=Review(cid,job,1,"root",(),name,os.getuid(),time.time()+300)
        st=root.stat();ident=(st.st_dev,st.st_ino)
        grant=dict(kind="demo",path=str(root),device=st.st_dev,inode=st.st_ino)
        broker=GrantBroker([review],[review],lambda review:True,lambda review:exact_writer_check(review,grant,ident,ident))
        def factory(a,allowed):
            if a!=attempt or not allowed():raise SourceDenied("Independent selected scope denied")
            control=Control(broker,review);controls.append(control)
            return native.CaptureLease(os.dup(ro),r,control,expected,fixture=True,domain=a.domain,admission_check=allowed)
        adapter=ReviewedImageAdapter(db,r,cid,1,"root",(),name,attempt,expected,source_current=lambda record:record==r,lease_factory=factory)
        with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
        imports,archives,manager=setup(db,[adapter])
        with db.connect() as c:c.execute("UPDATE import_settings SET min_free_bytes=9223372036854775807")
        try:archives.preview(1,cid,"root",[],name,reviewed_job=job)
        except ImportDenied:pass
        else:raise AssertionError("Insufficient selected-capture capacity admitted")
        finally:
            with db.connect() as c:c.execute("UPDATE import_settings SET min_free_bytes=0")
        preview=archives.preview(1,cid,"root",[],name,reviewed_job=job)
        assert preview["capture_domain"]==list(selection) and preview["size"]==size and preview["required_bytes"]>size
        # A higher retry allowance must not launch work outside or reread a healthy selection.
        archives.prepare(1,cid,"root",[],name,2,reviewed_job=job)
        before=performance.limits();started=time.monotonic()
        archives.submit(job);states,_,_,peak=wait(db,[job],manager)
        after=performance.limits()
        if require_envelope:
            assert before["cpu"]==after["cpu"]==2 and before["memory_bytes"]==after["memory_bytes"]==4*2**30
            assert peak is not None and 0<peak<=4*2**30
            assert all(after["memory_events"][key]==before["memory_events"][key] for key in ("oom","oom_kill"))
        report=archives.report(1,job);assert states[job]=="completed",report["detail"]
        cv=report["image"]["coverage"]
        assert report["image"]["status"]=="partial" and cv["readable_bytes"]==len(payload) and cv["untried_bytes"]==size-len(payload),report
        assert report["capture_domain"]==dict(offset=offset,bytes=len(payload),readable_bytes=len(payload),excluded_bytes=size-len(payload))
        assert report["native_retry_passes_reserved"]==0 and report["native_copy_domains_reserved"]==1
        assert report["native_map_checkpoint"]["publication"]=="committed"
        image=root/name/"disk.img";mp=root/name/"disk.map"
        with image.open("rb") as f:
            assert os.fstat(f.fileno()).st_size==size
            assert os.pread(f.fileno(),len(payload),offset)==payload
            for pos in (0,offset-512,offset+len(payload),size-512):
                assert os.pread(f.fileno(),512,pos)==bytes(512)
            image_digest=digest(f.fileno())
        assert image_digest==report["image"]["sha256"] and image_digest!=expected
        assert report["output_allocated_bytes"]==image.stat().st_blocks*512
        assert len(payload)<=report["output_allocated_bytes"]<size
        parsed=parse_ddrescue_map(mp.read_text(encoding="ascii"),size,sector=512)
        assert parsed["extents"]==[(0,offset,"?"),(offset,len(payload),"+"),(offset+len(payload),size-offset-len(payload),"?")]
        output=run_cli([tool("ddrescuelog"),"--block-size=512","--list-blocks=+",str(mp)],[],base)
        assert [int(n) for n in output.stdout.split()]==list(range(offset//512,(offset+len(payload))//512))
        assert len(controls)==1 and controls[0].closed and adapter.lease is None
        assert digest(ro)==expected
        try:archives.inspect(1,job)
        except ImportDenied:pass
        else:raise AssertionError("Partial selected capture admitted to recovery")
        print("PASS: actual managed >4 GiB selected GNU acquisition, exact bytes and map, independent sealed source unchanged and worker release confirmed")
        print("RUN19_LARGE_SELECTED "+json.dumps(dict(size=size,offset=offset,rescued=len(payload),allocated=report["output_allocated_bytes"],source_sha256=expected,image_sha256=image_digest,sampled_memory_bytes=peak,kernel_memory_cap=after["memory_bytes"],kernel_cpu_cap=after["cpu"],seconds=round(time.monotonic()-started,3))),flush=True)
    finally:
        if manager:manager.shutdown()
        if imports:imports.shutdown()
        if broker:broker.close()
        if source is not None:os.close(source)
        if ro is not None:os.close(ro)


def qualify_large_whole(base,root,db,require_envelope=False):
    """Actual full GNU copy, including all holes of a >4 GiB sealed input."""
    size=4*1024**3+4096
    marker_offsets=list(range(0,size,4*1024**2))
    markers={pos:hashlib.sha256(f"run19-full:{pos}".encode()).digest()*16 for pos in marker_offsets}
    source=os.memfd_create("run19-generated-full",os.MFD_ALLOW_SEALING|os.MFD_CLOEXEC)
    ro=None;manager=imports=broker=None;controls=[]
    def digest(fd):
        h=hashlib.sha256()
        for pos in range(0,size,4*1024**2):
            length=min(4*1024**2,size-pos);data=os.pread(fd,length,pos)
            assert len(data)==length
            h.update(data)
        return h.hexdigest()
    try:
        os.ftruncate(source,size)
        for pos,marker in markers.items():assert os.pwrite(source,marker,pos)==len(marker)
        fcntl.fcntl(source,native_reader.F_ADD_SEALS,native_reader.SEALS)
        ro=os.open(f"/proc/self/fd/{source}",os.O_RDONLY|os.O_CLOEXEC)
        os.close(source);source=None
        expected=digest(ro);source_allocated=os.fstat(ro).st_blocks*512
        assert 0<source_allocated<size
        r=BlockIdentity("sda","/sys/disposable/whole",(8,22),52,size,512,
                        "usb1/23","Generated full sealed fixture","lab",(),True,True,"DISPOSABLE_ONLY")
        cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="large-whole"
        attempt=CaptureAttempt(job,job)
        review=Review(cid,job,1,"root",(),name,os.getuid(),time.time()+600)
        st=root.stat();ident=(st.st_dev,st.st_ino)
        grant=dict(kind="demo",path=str(root),device=st.st_dev,inode=st.st_ino)
        broker=GrantBroker([review],[review],lambda review:True,lambda review:exact_writer_check(review,grant,ident,ident))
        def factory(a,allowed):
            if a!=attempt or not allowed():raise SourceDenied("Independent whole scope denied")
            control=Control(broker,review);controls.append(control)
            return native.CaptureLease(os.dup(ro),r,control,expected,fixture=True,admission_check=allowed)
        adapter=ReviewedImageAdapter(db,r,cid,1,"root",(),name,attempt,expected,source_current=lambda record:record==r,lease_factory=factory)
        with db.connect() as c:c.execute("INSERT INTO source_grants VALUES(1,?)",(cid,))
        imports,archives,manager=setup(db,[adapter])
        preview=archives.preview(1,cid,"root",[],name,reviewed_job=job)
        assert preview["capture_domain"] is None and preview["size"]==size and preview["required_bytes"]>size
        archives.prepare(1,cid,"root",[],name,2,reviewed_job=job)
        with db.connect() as c:
            assert c.execute("SELECT bytes FROM reservations WHERE job_id=?",(job,)).fetchone()[0]==preview["required_bytes"]
        before=performance.limits();started=time.monotonic()
        archives.submit(job);states,_,_,peak=wait(db,[job],manager,timeout=420)
        after=performance.limits()
        if require_envelope:
            assert before["cpu"]==after["cpu"]==2 and before["memory_bytes"]==after["memory_bytes"]==6*2**30
            assert peak is not None and 0<peak<=6*2**30
            assert all(after["memory_events"][key]==before["memory_events"][key] for key in ("oom","oom_kill"))
        report=archives.report(1,job);assert states[job]=="completed",report["detail"]
        cv=report["image"]["coverage"]
        assert report["image"]["status"]=="complete" and cv["readable_bytes"]==size,report
        assert cv["unreadable_bytes"]==cv["untried_bytes"]==0 and report["capture_domain"] is None
        assert report["native_retry_passes_reserved"]==0
        assert report["native_copy_domains_reserved"]==(size+native.LARGE_WHOLE_DOMAIN-1)//native.LARGE_WHOLE_DOMAIN
        assert report["native_map_checkpoint"]["publication"]=="committed"
        image=root/name/"disk.img";mp=root/name/"disk.map"
        with image.open("rb") as f:
            assert os.fstat(f.fileno()).st_size==size
            for pos,marker in markers.items():assert os.pread(f.fileno(),len(marker),pos)==marker
            image_digest=digest(f.fileno())
        assert image_digest==report["image"]["sha256"]==expected
        assert report["output_allocated_bytes"]==image.stat().st_blocks*512>=size
        assert not image.stat().st_mode&0o222 and not mp.stat().st_mode&0o222
        parsed=parse_ddrescue_map(mp.read_text(encoding="ascii"),size,sector=512)
        assert parsed["extents"]==[(0,size,"+")]
        run_cli([tool("ddrescuelog"),"--done-status",str(mp)],[],base)
        assert len(controls)==1 and controls[0].closed and adapter.lease is None
        assert digest(ro)==expected
        print("PASS: actual managed full >4 GiB GNU acquisition, all bytes/digest/map verified and independent holder released")
        print("RUN19_LARGE_WHOLE "+json.dumps(dict(size=size,rescued=cv["readable_bytes"],source_allocated=source_allocated,allocated=report["output_allocated_bytes"],source_sha256=expected,image_sha256=image_digest,sampled_memory_bytes=peak,kernel_memory_cap=after["memory_bytes"],kernel_cpu_cap=after["cpu"],seconds=round(time.monotonic()-started,3))),flush=True)
    finally:
        if manager:manager.shutdown()
        if imports:imports.shutdown()
        if broker:broker.close()
        if source is not None:os.close(source)
        if ro is not None:os.close(ro)


def qualify(require_envelope=False,include_large=True):
    with tempfile.TemporaryDirectory(prefix="xel-run15-") as tmp:
        base=Path(tmp);root=base/"output";root.mkdir();db=make_db(base/"state",root)
        data=[raw_fixture.whole_disk("fixture-a"),raw_fixture.whole_disk("fixture-b")]
        offsets=range(65536,min(native.DOMAIN,len(data[0])),65536)
        overlap_data=[marker_payload(payload,n,offsets) for n,payload in enumerate(data)]
        barrier=threading.Barrier(2);pairs=[];adapters=[];brokers=[]
        for n,payload in enumerate(overlap_data):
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
            # Test-only pacing and a first-command barrier make it possible to
            # observe two real data reads, not merely two queued jobs or --version.
            launch=threading.Barrier(2);assigned=threading.local();argv=native.ddrescue_argv
            overlap_proof=None;observation=None;sample_count=0
            ids=[p[1] for p in pairs];executable=tool("ddrescue")
            def paced_command(*args,**kwargs):
                command=argv(*args,**kwargs)
                if not getattr(assigned,"met",False):
                    launch.wait(25);assigned.met=True
                return [command[0],"--max-read-rate=1048576",*command[1:]]
            def observe(live):
                nonlocal overlap_proof,observation,sample_count
                sample_count+=1
                if overlap_proof is not None:return
                pair=native_identities(ids,executable) if all(live.values()) else None
                if pair is None:observation=None;return
                progress=[]
                for (_,_,name),payload in zip(pairs,overlap_data):
                    try:
                        with (root/name/"disk.img").open("rb") as output:
                            progress.append(sum(os.pread(output.fileno(),512,pos)==payload[pos:pos+512] for pos in offsets))
                    except FileNotFoundError:observation=None;return
                if native_identities(ids,executable)!=pair:observation=None;return
                if observation is None or observation[0]!=pair:
                    observation=(pair,progress,time.monotonic());return
                # Both exact children stayed live across the common sampled
                # interval, and both independently advanced their output probes.
                if all(new>old for new,old in zip(progress,observation[1])):
                    overlap_proof={"initial_matching_probes":observation[1],"final_matching_probes":progress,
                                   "observation_interval_seconds":round(time.monotonic()-observation[2],3),
                                   "probe_spacing_bytes":65536,"probe_length_bytes":512}
            before=performance.limits();wall=time.monotonic()
            with patch.object(native,"ddrescue_argv",side_effect=paced_command):
                for cid,job,name in pairs:archives.submit(job)
                states,overlap,native_overlap,peak=wait(db,[p[1] for p in pairs],manager,on_poll=observe)
            elapsed=time.monotonic()-wall;after=performance.limits()
            assert overlap==native_overlap==2 and overlap_proof is not None, (states,overlap,native_overlap,sample_count,observation is not None)
            measured=resource_measurement(before,after,elapsed,peak,require_envelope,sample_count)
            measured["overlap_proof"]=overlap_proof
            print("MEASURE: concurrent native data progress "+json.dumps(measured,sort_keys=True),flush=True)
            assert set(states.values())=={"completed"},[archives.report(1,p[1]) for p in pairs]
            for (_,job,name),payload in zip(pairs,overlap_data):
                assert (root/name/"disk.img").read_bytes()==payload
                report=archives.report(1,job);assert report["image"]["coverage"]["readable_bytes"]==len(payload)
                assert archives.verify(1,job)["map_matches"] is True
                run_cli([tool("ddrescuelog"),"--done-status",str(root/name/"disk.map")],[],base)
            print("PASS: actual GNU ddrescue on two sealed reviewed sources, one durable queue, exact images and maps",flush=True)
            print(f"MEASURE: shared queue active {overlap}; observed native-child overlap {native_overlap}; sampled cgroup memory {peak}",flush=True)
        finally:manager.shutdown();imports.shutdown();[b.close() for b in brokers]

        # Separate reviewed requests with the same stable physical-device
        # key must serialize even when their connection IDs differ.
        payload=data[0];r=record(2,payload);gate=threading.Event()
        class Hold:
            def wait(self,timeout):
                if not gate.wait(timeout):raise RuntimeError("Same-device queue admission timed out")
        pairs=[];adapters=[];brokers=[]
        for n in range(2):
            cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="same-device-"+str(n)
            a,b=fixture_adapter(db,root,r,cid,name,CaptureAttempt(job,job),payload,barrier=Hold() if n==0 else None)
            pairs.append((cid,job,name));adapters.append(a);brokers.append(b)
        imports,archives,manager=setup(db,adapters)
        try:
            for cid,job,name in pairs:archives.prepare(1,cid,"root",[],name,reviewed_job=job)
            archives.submit(pairs[0][1]);archives.submit(pairs[1][1])
            deadline=time.monotonic()+15
            while True:
                with db.connect() as c:
                    row=c.execute("SELECT queue_reason FROM job_controls WHERE job_id=?",(pairs[1][1],)).fetchone()
                if row and row[0]=="Waiting for physical source":break
                if time.monotonic()>deadline:raise RuntimeError("Same-device request not serialized")
                time.sleep(.025)
            # Exactly one active GNU capture and an unused shared slot.
            # A different previously registered physical key is the positive control.
            preview_proved=False;first=pairs[0][1]
            def check_preview(live):
                nonlocal preview_proved
                child=native_identities([first],executable) if live[first] else None
                if preview_proved or child is None:return
                with manager.lock:
                    if set(manager.active)!={first}:return
                    assert performance.settings(db)["slots"]==2
                    try:
                        with manager.source_preview(adapters[0].connection.device):pass
                    except ImportDenied:pass
                    else:raise AssertionError("Same physical source admitted beside active GNU reader")
                    with manager.source_preview("reviewed-"+str(record(0,payload).dev)):pass
                    preview_proved=native_identities([first],executable)==child
            def single_paced(*args,**kwargs):
                command=argv(*args,**kwargs)
                return [command[0],"--max-read-rate=1048576",*command[1:]]
            with patch.object(native,"ddrescue_argv",side_effect=single_paced):
                gate.set()
                states,*_=wait(db,[p[1] for p in pairs],manager,on_poll=check_preview)
            assert set(states.values())=={"completed"} and preview_proved,states
            print("PASS: actual GNU source exclusion with spare slot and independent preview key")
            print("PASS: distinct reviewed connection IDs with the same device identity serialized in the shared queue")
        finally:gate.set();manager.shutdown();imports.shutdown();[b.close() for b in brokers]

        # Pause after an actual committed domain. Retain the output, restart
        # only the app DB, and require fresh reviewed exact retained digests.
        payload=data[0];r=record(3,payload);cid,job=uuid.uuid4().hex,uuid.uuid4().hex
        name="resume";a,b=fixture_adapter(db,root,r,cid,name,CaptureAttempt(job,job),payload)
        imports,archives,manager=setup(db,[a])
        original=a.capture_native
        def stop_after(*args):
            for rows,version,parsed in original(*args):
                yield rows,version,parsed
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

        # Actual GNU invocation, followed by an injected exception precisely
        # between the durable SQLite commit and map publication. No process
        # kill or original device access; independent review must be renewed.
        cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="journal-restart"
        r=record(9,payload)
        a,b=fixture_adapter(db,root,r,cid,name,CaptureAttempt(job,job),payload)
        imports,archives,manager=setup(db,[a])
        publish=archives._publish_native_checkpoint
        def fail_pending(i,image,mp,authorized):
            record=archives._native_checkpoint(i)
            if record and record["publish_state"]=="pending":
                raise SourceDenied("Injected interruption after native journal commit")
            return publish(i,image,mp,authorized)
        try:
            archives.prepare(1,cid,"root",[],name,reviewed_job=job)
            with patch.object(archives,"_publish_native_checkpoint",side_effect=fail_pending):
                archives.submit(job);states,*_=wait(db,[job],manager)
            assert states[job]=="interrupted",archives.report(1,job)
            journal=archives._native_checkpoint(archives.image(1,job))
            image=root/name/"disk.img";mp=root/name/"disk.map"
            assert journal["publish_state"]=="pending" and sha(mp.read_bytes())==journal["prior_map_sha256"]
            assert sha(journal["map_data"])==journal["map_sha256"]!=journal["prior_map_sha256"]
            assert a.lease is None and not a.quarantined
        finally:manager.shutdown();imports.shutdown();b.close()
        db=Database(db.state);db.recover()
        attempt=CaptureAttempt(job,uuid.uuid4().hex,sha(image.read_bytes()),sha(mp.read_bytes()))
        a,b=fixture_adapter(db,root,r,cid,name,attempt,payload)
        imports,archives,manager=setup(db,[a])
        try:
            try:archives.resume(1,job,cid,0)
            except ImportDenied:pass
            else:raise AssertionError("Pending journal accepted without independent attempt")
            archives.resume(1,job,cid,0,reviewed_attempt=attempt.receipt);archives.submit(job)
            states,*_=wait(db,[job],manager)
            assert states[job]=="completed",archives.report(1,job)
            journal=archives._native_checkpoint(archives.image(1,job))
            assert journal["publish_state"]=="committed" and sha(mp.read_bytes())==journal["map_sha256"]
            assert image.read_bytes()==payload and archives.verify(1,job)["map_matches"] is True
            run_cli([tool("ddrescuelog"),"--done-status",str(mp)],[],base)
            print("PASS: actual GNU native journal commit, interrupted publication, independent fresh reviewed restart and exact map/image")
        finally:manager.shutdown();imports.shutdown();b.close()

        # Actual first-copy command returns, but its private native map is not
        # committed. On reboot do not repeat that reserved domain for free;
        # an independent review may permit a separately charged retry.
        cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="copy-reservation-restart"
        r=record(10,payload);a,b=fixture_adapter(db,root,r,cid,name,CaptureAttempt(job,job),payload)
        imports,archives,manager=setup(db,[a]);original_run=native.run
        invocations=[]
        def log_domain(argv,*args,**kwargs):
            if "--no-trim" in argv:
                assert "--no-scrape" in argv
                invocations.append(next(arg for arg in argv if arg.startswith("--input-position=")))
            return original_run(argv,*args,**kwargs)
        def stop_after_copy(argv,*args,**kwargs):
            result=log_domain(argv,*args,**kwargs)
            if "--no-trim" in argv:raise SourceDenied("Injected loss of first-copy checkpoint")
            return result
        try:
            archives.prepare(1,cid,"root",[],name,reviewed_job=job)
            with patch.object(native,"run",side_effect=stop_after_copy):
                archives.submit(job);states,*_=wait(db,[job],manager)
            report=archives.report(1,job)
            assert states[job]=="interrupted" and "Injected loss" in report["detail"],report
            assert report["native_copy_domains_reserved"]==1 and report["image"]["coverage"]["readable_bytes"]==0,report
            assert invocations==["--input-position=0"],invocations
        finally:manager.shutdown();imports.shutdown();b.close()
        db=Database(db.state);db.recover()
        image=root/name/"disk.img";mp=root/name/"disk.map"
        attempt=CaptureAttempt(job,uuid.uuid4().hex,sha(image.read_bytes()),sha(mp.read_bytes()))
        a,b=fixture_adapter(db,root,r,cid,name,attempt,payload)
        imports,archives,manager=setup(db,[a])
        try:
            archives.resume(1,job,cid,0,reviewed_attempt=attempt.receipt)
            with patch.object(native,"run",side_effect=log_domain):
                archives.submit(job);states,*_=wait(db,[job],manager)
            report=archives.report(1,job);coverage=report["image"]["coverage"]
            assert states[job]=="interrupted" and report["image"]["status"]=="partial",report
            assert coverage["readable_bytes"]==len(payload)-native.DOMAIN and report["native_retry_passes_reserved"]==0,report
            assert invocations==["--input-position=0",f"--input-position={native.DOMAIN}"],invocations
            assert report["native_copy_domains_reserved"]==2 and archives.verify(1,job)["map_matches"],report
        finally:manager.shutdown();imports.shutdown();b.close()
        db=Database(db.state);db.recover()
        attempt=CaptureAttempt(job,uuid.uuid4().hex,sha(image.read_bytes()),sha(mp.read_bytes()))
        a,b=fixture_adapter(db,root,r,cid,name,attempt,payload)
        imports,archives,manager=setup(db,[a])
        try:
            archives.resume(1,job,cid,1,reviewed_attempt=attempt.receipt)
            with patch.object(native,"run",side_effect=log_domain):
                archives.submit(job);states,*_=wait(db,[job],manager)
            report=archives.report(1,job)
            assert states[job]=="completed" and report["native_retry_passes_reserved"]==1,report
            assert invocations==["--input-position=0",f"--input-position={native.DOMAIN}"],invocations
            assert image.read_bytes()==payload and archives.verify(1,job)["map_matches"] is True
            run_cli([tool("ddrescuelog"),"--done-status",str(mp)],[],base)
            print("PASS: actual interrupted copy-only domain never replayed free; independent reviewed restart, unresolved map, separately charged retry completed")
        finally:manager.shutdown();imports.shutdown();b.close()

        # GNU ddrescue's own test-mode injects read errors without touching
        # physical media. Neither the web API nor acquisition accepts this
        # option; the qualification harness alone supplies its known map.
        cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="simulated-bad-sector"
        damaged_record=record(8,payload)
        a,b=fixture_adapter(db,root,damaged_record,cid,name,CaptureAttempt(job,job),payload)
        imports,archives,manager=setup(db,[a])
        bad=base/"ddrescue-test-mode.map"
        bad.write_text(f"0 ? 1\n0 512 +\n512 512 -\n1024 {len(payload)-1024} +\n")
        original_argv=native.ddrescue_argv
        original_run=native.run
        retry_invocations=[];copy_invocations=[]
        def simulated_errors(*args,**kwargs):
            argv=original_argv(*args,**kwargs)
            if "--no-trim" in argv:copy_invocations.append(next(arg for arg in argv if arg.startswith("--input-position=")))
            retry_invocations.extend((option,"--reverse" in argv) for option in argv[1:] if option.startswith("--retry-passes="))
            return [argv[0],"--test-mode="+str(bad),*argv[1:]]
        def interrupt_after_retry(argv,*args,**kwargs):
            result=original_run(argv,*args,**kwargs)
            if "--retry-passes=1" in argv:
                raise SourceDenied("Injected interruption after GNU retry exited, before checkpoint")
            return result
        try:
            archives.prepare(1,cid,"root",[],name,retries=2,reviewed_job=job)
            with patch.object(native,"ddrescue_argv",side_effect=simulated_errors), \
                    patch.object(native,"run",side_effect=interrupt_after_retry):
                archives.submit(job);states,*_=wait(db,[job],manager)
            report=archives.report(1,job)
            assert states[job]=="interrupted" and "Injected interruption" in report["detail"],report
            assert retry_invocations==[("--retry-passes=1",False)] and report["native_retry_passes_reserved"]==1,report
            assert len(copy_invocations)==2,copy_invocations
        finally:manager.shutdown();imports.shutdown();b.close()

        db=Database(db.state);db.recover()
        image=root/name/"disk.img";mp=root/name/"disk.map"
        attempt=CaptureAttempt(job,uuid.uuid4().hex,sha(image.read_bytes()),sha(mp.read_bytes()))
        a,b=fixture_adapter(db,root,damaged_record,cid,name,attempt,payload)
        imports,archives,manager=setup(db,[a])
        try:
            archives.resume(1,job,cid,2,reviewed_attempt=attempt.receipt)
            with patch.object(native,"ddrescue_argv",side_effect=simulated_errors):
                archives.submit(job);states,*_=wait(db,[job],manager)
            report=archives.report(1,job);coverage=report["image"]["coverage"]
            assert states[job]=="interrupted" and report["image"]["status"]=="partial",report
            assert coverage["unreadable_bytes"]==512 and coverage["readable_bytes"]==len(payload)-512,report
            assert archives.verify(1,job)["map_matches"] is True
            run_cli([tool("ddrescuelog"),"--compare-mapfile="+str(bad),str(root/name/"disk.map")],[],base)
            assert retry_invocations==[("--retry-passes=1",False),("--retry-passes=1",True)],retry_invocations
            assert report["native_retry_passes_reserved"]==2 and len(copy_invocations)==2,report
            try:archives.inspect(1,job)
            except ImportDenied:pass
            else:raise AssertionError("Incomplete image recovery allowed")
            print("PASS: actual GNU test-mode damage, two lifetime retry invocations across service restart, exact partial map, recovery blocked")
        finally:manager.shutdown();imports.shutdown();b.close()

        # Selected damage after a committed gentle copy, then a fresh
        # retained-file review and exactly one charged selected-only retry.
        cid,job=uuid.uuid4().hex,uuid.uuid4().hex;name="selected-damage"
        scope=(1024,4096);bad_pos=1536
        selected_payload=marker_payload(payload,11,range(scope[0]-512,scope[0]+scope[1]+512,512))
        selected_record=record(11,selected_payload)
        selected_bad=base/"ddrescue-selected-test-mode.map"
        selected_bad.write_text(f"0 ? 1\n0 {bad_pos} +\n{bad_pos} 512 -\n{bad_pos+512} {len(selected_payload)-bad_pos-512} +\n")
        commands=[]
        def selected_errors(*args,**kwargs):
            command=original_argv(*args,**kwargs)
            assert f"--input-position={scope[0]}" in command and f"--output-position={scope[0]}" in command and f"--size={scope[1]}" in command
            commands.append("copy" if "--no-trim" in command else "retry")
            return [command[0],"--test-mode="+str(selected_bad),*command[1:]]
        a,b=fixture_adapter(db,root,selected_record,cid,name,CaptureAttempt(job,job,domain=scope),selected_payload)
        imports,archives,manager=setup(db,[a])
        original_capture=a.capture_native
        def stop_selected(*args):
            for result in original_capture(*args):
                yield result
                archives.stop(1,job)
        a.capture_native=stop_selected
        try:
            archives.prepare(1,cid,"root",[],name,1,reviewed_job=job)
            with patch.object(native,"ddrescue_argv",side_effect=selected_errors):
                archives.submit(job);states,*_=wait(db,[job],manager)
            report=archives.report(1,job)
            assert states[job]=="interrupted" and commands==["copy"],report
            assert report["native_retry_passes_reserved"]==0 and report["native_map_checkpoint"]["publication"]=="committed"
            assert a.lease is None and not a.quarantined
        finally:manager.shutdown();imports.shutdown();b.close()
        db=Database(db.state);db.recover()
        image=root/name/"disk.img";mp=root/name/"disk.map"
        attempt=CaptureAttempt(job,uuid.uuid4().hex,sha(image.read_bytes()),sha(mp.read_bytes()),domain=scope)
        a,b=fixture_adapter(db,root,selected_record,cid,name,attempt,selected_payload)
        imports,archives,manager=setup(db,[a])
        try:
            archives.resume(1,job,cid,1,reviewed_attempt=attempt.receipt)
            with patch.object(native,"ddrescue_argv",side_effect=selected_errors):
                archives.submit(job);states,*_=wait(db,[job],manager)
            report=archives.report(1,job)
            assert states[job]=="interrupted" and report["image"]["status"]=="partial",report
            assert commands==["copy","retry"] and report["native_retry_passes_reserved"]==1
            assert report["native_copy_domains_reserved"]==1
            assert report["capture_domain"]["readable_bytes"]==scope[1]-512
            assert report["image"]["coverage"]["unreadable_bytes"]==512
            assert report["image"]["coverage"]["untried_bytes"]==len(payload)-scope[1]
            parsed=parse_ddrescue_map(mp.read_text(encoding="ascii"),len(payload),sector=512)
            assert parsed["extents"]==[(0,scope[0],"?"),(scope[0],bad_pos-scope[0],"+"),(bad_pos,512,"-"),
                (bad_pos+512,scope[0]+scope[1]-bad_pos-512,"+"),(scope[0]+scope[1],len(payload)-scope[0]-scope[1],"?")]
            assert archives.verify(1,job)["map_matches"] and a.lease is None and not a.quarantined
            saved=image.read_bytes()
            assert saved[scope[0]:bad_pos]==selected_payload[scope[0]:bad_pos] and saved[bad_pos+512:scope[0]+scope[1]]==selected_payload[bad_pos+512:scope[0]+scope[1]]
            assert saved[bad_pos:bad_pos+512]==bytes(512)!=selected_payload[bad_pos:bad_pos+512]
            assert saved[:scope[0]]==bytes(scope[0]) and saved[scope[0]+scope[1]:]==bytes(len(payload)-scope[0]-scope[1])
            print("PASS: actual GNU selected damage, committed gentle copy then fresh review, one charged bounded retry, exact partial map")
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

        qualify_inflight_death(base,root,db)
        qualify_abrupt_worker()
        if include_large:qualify_large_selected(base,root,db,require_envelope)

if __name__=="__main__":
    require_envelope="--require-envelope" in sys.argv
    if len(sys.argv)==5 and sys.argv[1]=="--abrupt-worker":
        abrupt_worker(Path(sys.argv[2]),sys.argv[3],sys.argv[4])
    elif "--large-whole-only" in sys.argv:
        with tempfile.TemporaryDirectory(prefix="xel-run19-whole-") as tmp:
            base=Path(tmp);root=base/"output";root.mkdir()
            qualify_large_whole(base,root,make_db(base/"state",root),require_envelope)
    elif "--large-selected-only" in sys.argv:
        with tempfile.TemporaryDirectory(prefix="xel-run19-large-") as tmp:
            base=Path(tmp);root=base/"output";root.mkdir()
            qualify_large_selected(base,root,make_db(base/"state",root),require_envelope)
    else:qualify(require_envelope,include_large="--skip-large-selected" not in sys.argv)
