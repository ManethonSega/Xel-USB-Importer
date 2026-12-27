"""Run from the checkout with PYTHONPATH=.:tests. Uses disposable sparse raw files."""
import argparse
import hashlib
from test_recovery_scan import RecoveryScan
from time import monotonic
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
parser=argparse.ArgumentParser()
parser.add_argument("--large",action="store_true",help="Scan 8 GiB plus one sector")
size=8*1024**3+512 if parser.parse_args().large else 1024**3
t=RecoveryScan()
t.setUp()
try:
    start=monotonic()
    disk=t.root/'test-long.img'
    marker=b'%PDF-fixture\n'
    end=b'\n%%EOF'
    chunk=b'a'*(1024**2)
    digest=hashlib.sha256(marker)
    with disk.open('xb') as f:
        f.seek(96*1024**2)
        f.write(marker)
        for _ in range(81):
            f.write(chunk)
            digest.update(chunk)
        f.write(end)
        digest.update(end)
        f.seek(size-512)
        f.write(b'%PDF-fixture%%EOF')
        f.truncate(size)
    raw=sha(disk)
    job,key=t.engine.queue_register(1,'root',[],disk.name,'large',[])
    t.engine.run_catalog(job)
    assert t.engine.image(1,key)['hash']==raw
    print('registered',raw,flush=True)
    t.service.request(1,key,'start')
    for _ in range(150):
        t.service.thread.join(10)
        if not t.service.thread.is_alive():break
        print("verified scan offset",t.service.request(1,key,"status")["offset"],flush=True)
    state=t.service.request(1,key,'status')
    assert not state['error'] and state['offset']==state['size']==size,state
    e,tail=state['entries']
    assert tail['offset']==size-512 and e['bytes']==81*1024**2+len(marker)+len(end)
    job=t.engine.prepare_recovery(1,key,'root',[],'Recovered','carve',[e['id']])
    t.engine.run_recovery(job)
    report=t.engine.report(1,job)
    assert report['state']=='completed',report['detail']
    assert sha(t.root/'Recovered'/e['path'][0])==digest.hexdigest()
    assert sha(disk)==raw
    print('PASS',e['bytes'],digest.hexdigest(),tail['offset'],round(monotonic()-start,1))
finally:
    t.doCleanups()
