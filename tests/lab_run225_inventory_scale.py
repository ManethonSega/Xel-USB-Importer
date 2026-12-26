"""Generated metadata-only ext4 workloads for the private mounted inventory.

Two distinct cases: 100001 filesystem entries and a raw-path text lower
bound over 32 MiB. This is not a native TSK listing or an HTTP page response.
"""
import json
import os
from pathlib import Path
import resource
import select
import subprocess
import sys
import time

from xel_importer.db import Database
from xel_importer.manifest_store import ManifestStore,MAX_PAGE
from xel_importer.mounted_inventory import scan_manifest
from xel_importer.mount_view import MountView

WORKLOADS={'inventory-100001':(99900,101),'inventory-long-listing':(40000,44)}


def relative_parent(workload):
    if workload=='inventory-100001':return ('files',)
    return tuple(f'folder-{n:02}-'+('x'*190) for n in range(4))


def file_path(workload,n):
    per_bucket=999 if workload=='inventory-100001' else 1000
    return (*relative_parent(workload),f'bucket-{n//per_bucket:03}',filename(workload,n))


def directories(workload):
    files,total=WORKLOADS[workload]
    parents=relative_parent(workload)
    result={parents[:i] for i in range(1,len(parents)+1)}
    per_bucket=999 if workload=='inventory-100001' else 1000
    result.update((*parents,f'bucket-{n//per_bucket:03}') for n in range(0,files,per_bucket))
    assert len(result)==total
    return result


def filename(workload,n):
    if workload=='inventory-100001':return f'file-{n:06}.txt'
    return f'file-{n:06}-'+('f'*215)+'.txt'


def prepare(area,workload):
    files,depth=WORKLOADS[workload]
    tree=area/'scale-tree';tree.mkdir()
    for parts in sorted(directories(workload),key=lambda parts:(len(parts),parts)):
        tree.joinpath(*parts).mkdir()
    for n in range(files):
        with tree.joinpath(*file_path(workload,n)).open('xb'):pass
    image=area/'scale.img'
    with image.open('xb') as f:f.truncate(256*1024*1024)
    subprocess.run(['mkfs.ext4','-q','-F','-N',str(files+1000),'-d',str(tree),str(image)],check=True,timeout=120)
    subprocess.run(['debugfs','-w','-R','rmdir lost+found',str(image)],check=True,timeout=30,capture_output=True)
    return image


def memory_sample():
    """Track the current executive-image memory high water, not inherited rusage."""
    fields=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    def kib(key):
        value,unit=fields[key].split()
        assert unit=='kB' and value.isdecimal()
        return int(value)
    return {'vmhwm_kib':kib('VmHWM'),'vmrss_kib':kib('VmRSS'),
            'ru_maxrss_kib_may_include_parent_pre_exec_peak':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def main():
    raw_source,raw_lease,base,generation,scope,raw_view,namespace,workload=sys.argv[1:]
    source,lease=int(raw_source),int(raw_lease);base=Path(base)
    status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    assert os.geteuid()==65534 and status['NoNewPrivs'].strip()=='1'
    assert all(int(status[k].strip(),16)==0 for k in ('CapEff','CapPrm','CapBnd','CapInh','CapAmb'))
    assert os.readlink('/proc/self/ns/mnt')==namespace
    files,depth=WORKLOADS[workload]
    authorized=lambda:not select.select([lease],[],[],0)[0]
    db=Database(base/'state')
    with db.connect() as conn:
        conn.execute("INSERT INTO users VALUES(1,'lab-owner','x')")
        conn.execute("INSERT INTO jobs VALUES('scale-inventory',1,NULL,NULL,'[]','import','queued',1,'pending')")
    store=ManifestStore(db,1,'scale-inventory',1,generation,scope,authorized)
    try:
        memory_before=memory_sample();begin=time.monotonic()
        result=scan_manifest(store,source,'volume-01',None,authorized,filesystem='ext4',
                             mount_evidence=MountView(**json.loads(raw_view)))
        scan=time.monotonic()-begin;memory_after_scan=memory_sample()
        assert result['logical_bytes']==0 and result['count']==files+depth
        begin=time.monotonic();cursor=0;count=pages=maximum=0
        while True:
            page=store.page(cursor,MAX_PAGE)
            assert page['state']=='sealed' and page['count']==files+depth
            assert page['entries'] and len(page['entries'])<=MAX_PAGE
            for row in page['entries']:
                count+=1
                assert row['ordinal']==count
            pages+=1;maximum=max(maximum,len(page['entries']))
            if page['next'] is None:break
            assert cursor<page['next']==count;cursor=page['next']
        assert count==files+depth and maximum<=MAX_PAGE
        print('RUN225_INVENTORY_SCALE '+json.dumps(dict(workload=workload,count=count,scan_seconds=scan,
            page_seconds=time.monotonic()-begin,pages=pages,max_page=maximum,
            memory_before_scan=memory_before,memory_after_scan=memory_after_scan,memory_after_paging=memory_sample(),
            scope='private mounted metadata-only source; no TSK or HTTP response'),sort_keys=True),flush=True)
    finally:os.close(source);os.close(lease)


if __name__=='__main__':main()
