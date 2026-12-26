"""Measure ordinary mounted HTTPS imports with independently generated ext4 workloads."""
import json
import os
from pathlib import Path
import contextlib
import tempfile
import threading
import time

from lab_run225_inventory_scale import prepare_payload,PAYLOAD_WORKLOADS,payload_specs
from qualify_run18_rsync import advise_cold,digest
from run225_paired import counters


def snapshot(db,job):
    # No names, tokens or file contents in diagnostics. Observe one database
    # snapshot and release it before the next browser poll or disk operation.
    with db.connect() as conn:
        conn.execute('BEGIN')
        phase=conn.execute('''SELECT j.state,c.stage FROM jobs j
            JOIN job_controls c ON c.job_id=j.id WHERE j.id=?''',(job,)).fetchone()
        if phase is None:return dict(state='before-job')
        counts=conn.execute('''SELECT status,COUNT(*) FROM import_plan_entries
            WHERE job_id=? AND revision=1 GROUP BY status''',(job,)).fetchall()
        return dict(state=phase[0],stage=phase[1],entries=dict(counts))


@contextlib.contextmanager
def observe_progress(db,job):
    start=time.monotonic()
    stop=threading.Event()
    def report():
        try:
            row=snapshot(db,job)
        except Exception as exc:
            row=dict(observation_error=type(exc).__name__)
        row['elapsed_s']=round(time.monotonic()-start,3)
        print('RUN225_SCALE_CHECKPOINT',json.dumps(row,sort_keys=True),flush=True)
    def sample():
        while not stop.wait(45):report()
    thread=threading.Thread(target=sample,daemon=True)
    thread.start()
    try:yield
    finally:
        stop.set()
        thread.join(timeout=8)
        report()


def eco_counters():
    path,=[line[3:] for line in Path('/proc/self/cgroup').read_text().splitlines() if line.startswith('0::')]
    group=Path('/sys/fs/cgroup')/path.lstrip('/')
    quota,period=map(int,(group/'cpu.max').read_text().split())
    assert quota==period and int((group/'memory.max').read_text())==2*2**30
    cpu=dict(line.split() for line in (group/'cpu.stat').read_text().splitlines())
    return dict(cpu_s=int(cpu['usage_usec'])/1e6),int((group/'memory.peak').read_text())


def run(trial,base,mount,share,uid,gid,evidence,method,workload):
    assert method in ('C','D+')
    if workload=='dual-eco':
        assert method=='D+'
        from lab_run225_simultaneous import simultaneous
        before,_=eco_counters()
        start=time.monotonic()
        simultaneous(base,mount,share,uid,gid,evidence)
        after,peak=eco_counters()
        print('RUN225_DUAL_ECO',json.dumps(dict(seconds=time.monotonic()-start,peak=peak,
            delta={k:after[k]-before[k] for k in before})),flush=True)
        return
    files,_,size,_=PAYLOAD_WORKLOADS[workload]
    sample=next(payload_specs(workload))[0][-1]
    scale=dict(files=files,bytes=size,sample=sample)
    row=dict(method=method,workload=workload,route='rsync',cache='pre-read',status='failed',**scale)
    with tempfile.TemporaryDirectory(prefix='xel-225-payload-',dir='/mnt') as temp:
        area=Path(temp)
        with tempfile.TemporaryDirectory(dir=area) as build:
            generated,expected=prepare_payload(Path(build),workload)
            image=area/'fixture.img'
            generated.rename(image)
        image.chmod(0o600)
        expected_hash=digest(image)
        row['source_sha256']=expected_hash
        from xel_importer.performance import limits
        row['memory_after_fixture']=limits()['memory_used']
        if workload=='payload-dense-over4gib':
            # Free only the clean cache of our generated file. Do not elide
            # the full source hash or change the shared admission threshold.
            with image.open('rb') as fixture:os.fsync(fixture.fileno())
            advise_cold(image)
            row['cache']='eviction-advised'
        row['memory_before_trial']=limits()['memory_used']
        (evidence/'expected.json').write_text(json.dumps(expected,sort_keys=True))
        before,_=counters()
        start=time.monotonic()
        try:
            trial(base,mount,share,'full',uid,gid,evidence,mounted=True,dplus=method=='D+',
                  bench=(image,expected,expected_hash),scale=scale)
            name='browser-'+('dplus-' if method=='D+' else '')+'mounted-full'
            metrics=json.loads((evidence/(name+'-timing.json')).read_text())
            assert metrics['mounted'] and metrics['verified_files']==files and metrics['bytes']==size
            row.update(metrics,status='verified')
        finally:
            row['launch_through_oracle_s']=time.monotonic()-start
            after,peak=counters()
            row['scope_peak_bytes']=peak
            row['memory_events']=limits()['memory_events']
            row['delta']={k:after[k]-before[k] for k in before}
            row['source_unchanged']=digest(image)==expected_hash
            print('RUN225_SCALE',json.dumps(row,sort_keys=True),flush=True)
            assert row['source_unchanged']
