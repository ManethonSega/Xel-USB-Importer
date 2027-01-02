"""Measure equal verified work under simulated CPU allowances. No production settings."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import resource
import statistics
import tempfile
import time
from unittest.mock import patch
from lab_r5_paired import previous,managed_usb

BUDGETS=(1,2,4,10)
ACTIONS=('copy','recover','image')
MIB=1024**2
REAL_WRITE=os.write


def trial(engine,action,cpu,delay,source,expected):
    limits=dict(cpu=cpu,affinity=10,memory_bytes=2**30,memory_used=2**24)
    traffic=[0,0]
    def read(pos,n):
        if delay:time.sleep(.010)
        traffic[0]+=n
        return source[pos:pos+n]
    def write(fd,data):
        if delay:time.sleep(.008)
        n=REAL_WRITE(fd,data)
        traffic[1]+=n
        return n
    row=dict(action=action,job='a'*32,total=len(source),done=0)
    with tempfile.TemporaryDirectory() as work, patch.object(engine.performance,'limits',return_value=limits):
        fd=os.open(work,os.O_DIRECTORY)
        try:
            with patch.object(engine.os,'write',write):
                start,used=time.monotonic(),time.process_time()
                engine.verified_file(fd,'file',len(source),read,row,lambda:True)
                elapsed=time.monotonic()-start
                cpu_time=time.process_time()-used
        finally:
            os.close(fd)
        assert traffic==[len(source)]*2
        assert row['done']==len(source) and row['digest']==expected
        assert (Path(work)/'file').read_bytes()==source
        return [elapsed,cpu_time,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                *traffic,len(source)/MIB/elapsed]


if __name__=='__main__':
    tools={'R5':previous('r5_transfer'),'R6':managed_usb}
    rng=random.Random(236)
    source=b''.join(bytes([n])*MIB for n in range(32))
    sha=hashlib.sha256(source).hexdigest()
    jobs=list(itertools.product(ACTIONS,BUDGETS,[False,True]))
    results={}
    print('shared writer, simulated operating limits, elapsed and CPU seconds, process high water KiB, source and destination bytes, MiB/s',sha)
    for rep in range(6):
        rng.shuffle(jobs)
        for action,cpu,delay in jobs:
            for tag in (list(tools) if rep%2 else list(reversed(tools))):
                key=action,cpu,'delay' if delay else 'local',tag
                values=trial(tools[tag],action,cpu,delay,source,sha)
                print('RAW',json.dumps([rep,*key,*values]),flush=True)
                results.setdefault(key,[]).append(values[-1])
    for key,values in sorted(results.items()):
        print('RATE',*key,*[round(f(values),2) for f in (min,statistics.median,max)])
