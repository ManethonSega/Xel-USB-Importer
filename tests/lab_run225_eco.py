"""Measure one mounted mixed-tree import per method in the 1 CPU / 2 GiB scope."""
import json
import os
from pathlib import Path
import tempfile
import threading
import time

from lab_run225_scale import eco_counters, PAYLOAD_WORKLOADS, prepare_payload, digest


def staged_bytes(share):
    # The owned CIFS server root contains only generated fixtures. Staging
    # files may move to their verified destinations between list and stat.
    logical = allocated = 0
    for stage in share.glob('.xel-work-*'):
        for _, _, files, folder in os.fwalk(stage, follow_symlinks=False):
            for name in files:
                try:
                    info = os.stat(name,dir_fd=folder,follow_symlinks=False)
                except FileNotFoundError:
                    continue
                logical += info.st_size
                allocated += info.st_blocks * 512
    return logical, allocated


def run(trial,base,mount,share,uid,gid,evidence,method,workload):
    assert workload=='mounted-eco' and method in ('C','D+')
    name='payload-mixed-1gib'
    files,_,size,_=PAYLOAD_WORKLOADS[name]
    eco_counters()
    with tempfile.TemporaryDirectory(dir='/mnt') as work:
        image,expected=prepare_payload(Path(work),name)
        source=digest(image)
        (evidence/'expected.json').write_text(json.dumps(expected,sort_keys=True))
        before,_=eco_counters()
        start=time.monotonic()
        stop=threading.Event()
        readings=[]
        errors=[]
        def sample():
            try:
                while not stop.wait(.25):
                    readings.append(staged_bytes(share))
            except Exception as exc:
                errors.append(type(exc).__name__)
        observer=threading.Thread(target=sample,daemon=True)
        observer.start()
        success=False
        try:
            trial(base,mount,share,'full',uid,gid,evidence,mounted=True,dplus=method=='D+',
                  bench=(image,expected,source),scale=dict(files=files,bytes=size,sample='large-0.bin'))
            timing='browser-'+('dplus-' if method=='D+' else '')+'mounted-full-timing.json'
            record=json.loads((evidence/timing).read_text())
            assert record['mounted'] and record['verified_files']==files and record['bytes']==size
            success=True
        finally:
            stop.set()
            observer.join(5)
            after,peak=eco_counters()
            logical,allocated=map(max,zip(*(readings or [(0,0)])))
            result=dict(method=method,verified=success,unchanged=digest(image)==source,
                        source_sha256=source,peak_bytes=peak,cpu_s=after['cpu_s']-before['cpu_s'],
                        elapsed_s=time.monotonic()-start,samples=len(readings),errors=errors,
                        sampled_staging_bytes=logical,sampled_staging_allocated=allocated)
            print('RUN225_MIXED_ECO',json.dumps(result,sort_keys=True),flush=True)
            assert result['unchanged'] and not observer.is_alive() and not errors
            assert 0<peak<=2*2**30 and logical>0
