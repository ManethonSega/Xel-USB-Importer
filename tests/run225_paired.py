"""Balanced whole-workflow diagnostics. Independent server verification is mandatory."""
import hashlib
import json
from pathlib import Path
import time
from qualify_run18_rsync import advise_cold,manifest,prepare


def order(index):
    if type(index) is not int or index not in range(4):raise ValueError('Unknown comparison pair')
    return (index in (1,2), (True,False) if index in (1,3) else (False,True))


def fixture(area,cold):
    prepare(area)
    image=area/'source.img'
    expected=json.loads((area/'expected.json').read_text())
    actual=hashlib.sha256(image.read_bytes()).hexdigest()
    assert actual==(area/'image.sha256').read_text()
    if cold:advise_cold(image)
    return image,expected,actual


def oracle(output,expected):
    assert [p.name for p in output.iterdir()]==['volume-01']
    actual=manifest(output/'volume-01')
    if actual!=expected:
        differing=[p for p in sorted(set(actual)|set(expected)) if actual.get(p)!=expected.get(p)]
        raise AssertionError('Independent server manifest mismatch: '+repr(differing[:5]))


def counters():
    membership=Path('/proc/self/cgroup').read_text().splitlines()
    path,=[line[3:] for line in membership if line.startswith('0::')]
    group=Path('/sys/fs/cgroup')/path.lstrip('/')
    quota,period=map(int,(group/'cpu.max').read_text().split())
    memory=int((group/'memory.max').read_text())
    assert quota==2*period and memory==4*2**30
    cpu=dict(line.split() for line in (group/'cpu.stat').read_text().splitlines())
    io={'rbytes':0,'wbytes':0}
    for line in (group/'io.stat').read_text().splitlines():
        for item in line.split()[1:]:
            k,v=item.split('=')
            if k in io:io[k]+=int(v)
    return dict(cpu_s=int(cpu['usage_usec'])/1e6,**io),int((group/'memory.peak').read_text())


def paired(trial,base,mount,share,uid,gid,evidence,method,index):
    assert method in ('C','D+')
    cold,routes=order(index)
    # Reuse the same source image and same server with distinct fresh roots.
    image,manifest_expected,digest=fixture(base,cold)
    for mounted in routes:
        label='rsync' if mounted else 'tsk'
        row=dict(method=method,pair=index,route=label,order=routes.index(mounted)+1,
                 cache='eviction-advised' if cold else 'pre-read',source_sha256=digest)
        before,_=counters()
        started=time.monotonic()
        try:
            if hashlib.sha256(image.read_bytes()).hexdigest()!=digest:raise ValueError('Source changed before trial')
            if cold:advise_cold(image)
            started=time.monotonic()
            trial(base,mount,share,'full',uid,gid,evidence,mounted=mounted,dplus=method=='D+',
                  bench=(image,manifest_expected,digest))
            name='browser-'+('dplus-' if method=='D+' else '')+('mounted-' if mounted else '')+'full'
            metrics=json.loads((evidence/(name+'-timing.json')).read_text())
            assert metrics['mounted']==mounted and metrics['verified_files']==33 and metrics['bytes']==33579034
            row.update(metrics,status='verified')
        except Exception as exc:
            row.update(status='failed',failure=type(exc).__name__)
            raise
        finally:
            row['launch_through_oracle_s']=time.monotonic()-started
            after,peak=counters()
            row['pair_scope_memory_peak_bytes']=peak
            row['scope_delta']={k:after[k]-before[k] for k in before}
            print('RUN225_PAIRED '+json.dumps(row,sort_keys=True),flush=True)
            with (base/'paired.jsonl').open('a') as file:print(json.dumps(row),file=file)
