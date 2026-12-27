"""One shared software scale exercise. Real file I/O, generated inventory records."""
import hashlib
import os
from pathlib import Path
import tempfile
import time
from xel_importer.db import Database
from xel_importer.manifest_store import ManifestStore, PlanEntry, MAX_PAGE
from xel_importer.importer import hash_fd, rename_exclusive

def exercise(base):
    start=time.monotonic()
    size=4097*1024**2
    count=1_000_000
    db=Database(base/'state')
    with db.connect() as conn:
        conn.execute("INSERT INTO users VALUES(1,'lab','x')")
        conn.execute("INSERT INTO jobs VALUES('stress',1,NULL,NULL,'[]','import','running',1,'pending')")
    def store():
        return ManifestStore(db,1,'stress',1,'a'*64,'b'*64,lambda:True)
    plan=store()
    plan.begin()
    branch=('d',)*100
    def rows():
        for level in range(1,101):
            yield PlanEntry('volume-01',(b'd',)*level,('volume-01',*branch[:level]),'dir',0)
        yield PlanEntry('volume-01',(b'd',)*100+(b'large',),('volume-01',*branch,'large'),'file',size)
        for i in range(count-101):
            name=f'item{i:06d}'
            yield PlanEntry('volume-01',(name.encode(),),('volume-01',name),'file',0)
    import itertools
    stream=rows()
    while batch:=list(itertools.islice(stream,MAX_PAGE)):
        plan.append(batch)
    print('sealed',plan.seal(count,size),flush=True)
    db=Database(base/'state')
    plan=store()
    offset=total=0
    while True:
        page=plan.page(after=offset)
        assert page['state']=='sealed'
        for entry in page['entries']:
            offset+=1
            assert entry['ordinal']==offset
            total+=entry['bytes']
        if page['next'] is None:break
    assert (offset,total)==(count,size)
    print('paged after reopen',offset,total,flush=True)
    target=base.joinpath(*branch)
    target.mkdir(parents=True)
    fd=os.open(target,os.O_DIRECTORY)
    try:
        chunk=bytes(range(256))*4096
        expected=hashlib.sha256()
        with (target/'large.partial').open('xb') as f:
            for i in range(4097):
                f.write(chunk)
                expected.update(chunk)
            f.flush()
            os.fsync(f.fileno())
        rename_exclusive(fd,'large.partial',fd,'large')
        with (target/'large').open('rb') as f:
            assert hash_fd(f.fileno())==(size,expected.hexdigest())
        print('published and read back',size,'bytes at depth',len(branch),expected.hexdigest(),
              'seconds',round(time.monotonic()-start,1),flush=True)
    finally:os.close(fd)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir='.') as folder:
        exercise(Path(folder))
