"""Model four independent readers. Per reader, serialize head moves and charge for seeks."""
from concurrent.futures import ThreadPoolExecutor
import hashlib,threading,os,statistics,time,tempfile,random
from pathlib import Path
from unittest.mock import patch
from xel_importer import managed_usb as usb

MIB=2**20
SIZE=12*MIB
DATA=[bytes([i])*SIZE for i in range(4)]
DIGEST=[hashlib.sha256(d).hexdigest() for d in DATA]


class Head:
    def __init__(self,index,slow):
        self.body=DATA[index]
        self.lock=threading.Lock()
        self.rate=100 if slow else 1000
        self.delay=.009 if slow else .0001
        self.position=self.total=self.seeks=0

    def read(self,offset,n):
        with self.lock:
            assert 0<=offset<offset+n<=SIZE
            move=offset!=self.position
            self.seeks+=int(move)
            time.sleep(self.delay*move+n/(self.rate*MIB))
            self.total+=n
            self.position=offset+n
            return self.body[offset:offset+n]


def trial(n,slow,slots):
    limits=dict(cpu=n,affinity=10,memory_bytes=2**30,memory_used=2**24)
    with tempfile.TemporaryDirectory() as work,patch.object(usb.performance,'limits',return_value=limits):
        readers=[Head(i,slow) for i in range(4)]
        fd=os.open(work,os.O_DIRECTORY)
        def run(i):
            action=('image','recover','copy','image')[i]
            job=dict(action=action,job=str(i)*32,total=SIZE,done=0)
            usb.verified_file(fd,str(i),SIZE,readers[i].read,job,lambda:True)
            assert job['done']==SIZE and job['digest']==DIGEST[i]
        try:
            t=time.monotonic()
            with ThreadPoolExecutor(slots) as pool:list(pool.map(run,range(4)))
            duration=time.monotonic()-t
        finally:os.close(fd)
        for i,reader in enumerate(readers):
            assert reader.total==SIZE and (Path(work)/str(i)).read_bytes()==reader.body
        return 48/duration,sum(r.seeks for r in readers)


if __name__=='__main__':
    cases=[(n,slow,slots) for n in (1,2,4,10) for slow in (False,True) for slots in (1,4)]
    results={k:[] for k in cases}
    rng=random.Random(236)
    print('sha256 per 12 MiB',*DIGEST)
    for rep in range(6):
        rng.shuffle(cases)
        for args in cases:
            rate,seeks=trial(*args)
            results[args].append(rate)
            print('trial',rep,*args,round(rate,3),'MiB/s','seeks',seeks,flush=True)
    for (n,slow,slots),rates in sorted(results.items()):
        print('budget',n,'slow',slow,'jobs',slots,'min median max',*[round(f(rates),2) for f in (min,statistics.median,max)])
