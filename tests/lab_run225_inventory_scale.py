"""Generated metadata-only ext4 workloads for the private mounted inventory.

Two distinct cases: 100001 filesystem entries and a raw-path text lower
bound over 32 MiB. This is not a native TSK listing or an HTTP page response.
"""
import json
import os
from pathlib import Path
import resource
import random
import select
import subprocess
import sys
import time

from xel_importer.db import Database
from xel_importer.manifest_store import ManifestStore,MAX_PAGE
from xel_importer.mounted_inventory import scan_manifest
from xel_importer.mount_view import MountView

WORKLOADS={'inventory-100001':(99900,101),'inventory-long-listing':(40000,44)}

# Distinct generated payload axes. The two method labels use the same mounted
# fixture engine, not ordinary method-specific acquisitions or scored trials.
MIB=1024**2
PAYLOAD_WORKLOADS={
    'payload-10000-small':(10000,100,10000*1024,64*MIB),
    'payload-mixed-1gib':(1038,3,1024*MIB,1280*MIB),
    'payload-dense-over4gib':(1,0,4097*MIB,4608*MIB),
}


def payload_specs(workload):
    if workload=='payload-10000-small':
        for n in range(10000):yield (f'bucket-{n//100:03}',f'file-{n:05}.bin'),1024
    elif workload=='payload-mixed-1gib':
        for n in range(2):yield ('large',f'large-{n}.bin'),256*MIB
        for n in range(4):yield ('medium',f'medium-64-{n}.bin'),64*MIB
        for n in range(8):yield ('medium',f'medium-31-{n}.bin'),31*MIB
        for n in range(1024):yield ('small',f'small-{n:04}.bin'),8*1024
    elif workload=='payload-dense-over4gib':yield ('dense.bin',),4097*MIB
    else:raise ValueError('Unknown generated payload workload')


def prepare_payload(base,workload):
    from qualify_run18_rsync import manifest as independent_manifest
    files,dirs,total,image_bytes=PAYLOAD_WORKLOADS[workload]
    tree=base/'payload-tree';tree.mkdir()
    rng=random.Random('xel-run225-'+workload)
    observed=count=0
    for parts,size in payload_specs(workload):
        path=tree.joinpath(*parts);path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:
            remaining=size
            while remaining:
                n=min(MIB,remaining);f.write(rng.randbytes(n));remaining-=n
            if size>4*1024**3:f.flush();os.fsync(f.fileno())
        st=path.stat()
        assert st.st_size==size,'Generated payload size differs'
        if size>4*1024**3:assert st.st_blocks*512>=size,'Source large payload must be genuinely dense'
        count+=1;observed+=size
    assert (count,observed)==(files,total)
    for path in tree.rglob('*'):os.utime(path,(1700000000,1700000000))
    manifest=independent_manifest(tree)
    assert len(manifest)==files+dirs and sum(row[1] for row in manifest.values() if row[0]=='file')==total
    image=base/'payload.img'
    with image.open('xb') as f:f.truncate(image_bytes)
    subprocess.run(['mkfs.ext4','-q','-F','-m','0','-b','4096','-N',str(files+1000),'-d',str(tree),str(image)],check=True,timeout=240)
    subprocess.run(['debugfs','-w','-R','rmdir lost+found',str(image)],check=True,timeout=30,capture_output=True)
    return image,manifest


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
