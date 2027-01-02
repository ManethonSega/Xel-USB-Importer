"""Use identical live and unallocated PNGs. Check native offsets before deduplication."""
import hashlib,os,json,tempfile
from pathlib import Path
from lab_r6_socket import command
from xel_importer import raw_fixture as f,unearth_recovery as ue
from xel_importer.devices import SourceDenied


def scope():
    disk=bytearray(f.whole_disk('fixture-a'))
    png=f.png()
    base=f.START*f.SECTOR
    live=f.cluster(3)
    free=f.cluster(7)
    disk[live:live+len(png)]=png
    disk[f.cluster(2)+64:f.cluster(2)+96]=f.entry('KNOWN.PNG',32,3,len(png))
    part=bytes(disk[base:base+f.PART_SECTORS*f.SECTOR])
    digest=hashlib.sha256(png).hexdigest()
    for verb,want in [('scan',[live,free]),('free',[free])]:
        hits=command(os.environ['UE6'],verb,part)
        offsets=[pos+base for pos,n,ext,h in hits if h==digest]
        assert offsets==want,(verb,hits)
        print('PASS',verb,'known PNG absolute starts',offsets)
    try:command(os.environ['UE6'],'free',bytes(1024**2))
    except RuntimeError as err:
        print('EXPECTED no allocation map',err)
    else:raise AssertionError('free scan widened to raw space')


def tail():
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)/'report.json'
        data=bytes(range(256))*8
        rows=[dict(offset=i,size=1,type='bin',sha256=hashlib.sha256(data[i:i+1]).hexdigest()) for i in range(1025)]
        path.write_text(json.dumps(rows)[:-1]+',{')
        got={}
        def commit(batch):
            for start,n,ext,proof in batch:got[start]=proof
        def scan():
            ue.signatures(path,len(data),lambda p,n:data[p:p+n],commit)
        try:scan()
        except SourceDenied:pass
        else:raise AssertionError('truncated report accepted')
        assert len(got)==1024
        path.write_text(json.dumps(rows))
        scan()
        assert got=={i:row['sha256'] for i,row in enumerate(rows)}
        print('PASS invalid final row refused after 1024 committed offsets and 1025 distinct offsets after replay')


if __name__=='__main__':
    tail()
    scope()
