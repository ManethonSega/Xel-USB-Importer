"""Disposable child of the independently observed limited mount broker lab."""
import json
import os
from pathlib import Path
import select
import resource
import time
import sys

from xel_importer.db import Database
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_import import run_mounted_import
from xel_importer.mount_view import MountView
from lab_run225_inventory_scale import memory_sample,PAYLOAD_WORKLOADS


def copy_control(reader,stage,listing,authorized,timeout):
    """Single-page, whole-tree DirectoryReader control for the 33-file test."""
    from xel_importer.devices import SourceDenied
    from xel_importer.importer import descend,CHUNK
    deadline=time.monotonic()+timeout
    def check():
        if authorized() is not True or time.monotonic()>=deadline:
            raise SourceDenied('Directory control stopped')
    check()
    items={}
    for entry in reader.inventory():
        check()
        if entry['kind'] not in ('file','dir') or len(items)>=256:
            raise SourceDenied('Unexpected diagnostic inventory')
        items[b'/'.join(map(os.fsencode,entry['path']))]=entry
    paths=listing.split(b'\0')
    if paths[-1]!=b'' or len(paths)!=len(items)+1 or set(paths[:-1])!=set(items):
        raise SourceDenied('Diagnostic batch differs from inventory')
    for raw in sorted(items,key=lambda path:(path.count(b'/'),path)):
        check()
        row=items[raw]
        path=row['path']
        with descend(stage,path[:-1]) as parent:
            if row['kind']=='dir':
                os.mkdir(path[-1],mode=0o700,dir_fd=parent)
                continue
            fd=os.open(path[-1],os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600,dir_fd=parent)
            try:
                offset=0
                while offset<row['bytes']:
                    check()
                    amount=min(CHUNK,row['bytes']-offset)
                    data=memoryview(reader.read(path,offset,amount))
                    if len(data)!=amount:raise SourceDenied('Short control read')
                    check()
                    while data:
                        written=os.write(fd,data)
                        if written<=0:raise SourceDenied('Short control write')
                        data=data[written:]
                    offset+=amount
                check()
                if reader.read(path,offset,1):raise SourceDenied('Unexpected trailing data')
            finally:os.close(fd)
    check()


def main():
    fd,lease,path,mode,generation,scope,filesystem,view,namespace,output,kind,workload,engine=sys.argv[1:]
    assert engine=='rsync' or (engine=='directory' and workload=='run18-33')
    fd,lease=int(fd),int(lease);base=Path(path)
    status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    assert os.geteuid()==65534 and status['NoNewPrivs'].strip()=='1'
    assert os.readlink('/proc/self/ns/mnt')==namespace
    assert all(int(status[k].strip(),16)==0 for k in ('CapEff','CapPrm','CapBnd','CapInh','CapAmb'))
    assert mode in ('whole','selected') and filesystem in ('ext4','fat16','fat32','exfat','ntfs')
    authorized=lambda:not select.select([lease],[],[],0)[0]
    db=Database(base/'state')
    with db.connect() as conn:
        conn.execute("INSERT INTO users VALUES(1,'lab-owner','x')")
        conn.execute("INSERT INTO jobs VALUES('disposable',1,NULL,NULL,'[]','import','queued',1,'pending')")
    store=ManifestStore(db,1,'disposable',1,generation,scope,authorized)
    output=Path(output)
    assert kind in ('local','cifs') and workload in ('fixture','run18-33',*PAYLOAD_WORKLOADS)
    assert workload=='fixture' or (mode=='whole' and filesystem=='ext4')
    if kind=='cifs':
        from xel_importer.storage import mount_id
        with open('/proc/self/mountinfo') as stream:
            lines=stream.readlines()
        rootfd=os.open(output,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            matching=[line for line in lines if int(line.split()[0])==mount_id(rootfd)]
            assert len(matching)==1 and matching[0].split(' - ')[1].split()[:2]==['cifs','//127.0.0.1/archive']
        finally:os.close(rootfd)
    stage=output/'stage';dest=output/'archive'
    for directory in (stage,dest):directory.mkdir(mode=0o700)
    stagefd=os.open(stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    destfd=os.open(dest,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    def reserve(size,count):
        # Independent private disposable capacity ceiling; no global or SMB
        # reservation claim. The lab owns the stage/archive exclusively.
        free=os.fstatvfs(destfd)
        ceiling,max_count=(40*1024*1024,100) if workload=='run18-33' else (1024*1024,64)
        if workload in PAYLOAD_WORKLOADS:
            files,dirs,total,_=PAYLOAD_WORKLOADS[workload]
            if (size,count)!=(total,files+dirs):return False
            ceiling,max_count=total,files+dirs
        return 0<size<=ceiling and 0<count<=max_count and free.f_bavail*free.f_frsize>=size+1024*1024
    try:
        selected=None if mode=='whole' else (((b'selected',b'keep.txt'),(b'selected',b'empty')) if filesystem=='ext4' else ((b'sample.txt',),))
        memory_before=memory_sample();start=time.monotonic_ns()
        pin=MountView(**json.loads(view))
        def transfer():
            return run_mounted_import(store,fd,stagefd,destfd,'volume-01',selected,authorized,reserve,
                                      filesystem=filesystem,mount_evidence=pin)
        if engine=='directory':
            import contextlib
            from unittest.mock import patch
            from xel_importer.source_tree import DirectoryReader
            def control(source,stage,listing,current,timeout,diagnostic):
                assert source==fd and diagnostic is None
                with contextlib.closing(DirectoryReader(fd,block_protected=True,driver_qualified=True,mount_evidence=pin)) as reader:
                    copy_control(reader,stage,listing,current,timeout)
            # Only the staging implementation differs. This private process
            # never sends an rsync receipt to the application or its queue.
            with patch('xel_importer.rsync_import._run_rsync',side_effect=control) as copier:
                result=transfer()
                assert copier.call_count==1
        else:result=transfer()
        elapsed=(time.monotonic_ns()-start)/1e9
        own=resource.getrusage(resource.RUSAGE_SELF)
        children=resource.getrusage(resource.RUSAGE_CHILDREN)
        # Process scope only, not aggregate concurrent memory, cache control,
        # ordinary method acquisition, or a scored comparison against TSK.
        print('RUN225_MOUNTED_TELEMETRY '+json.dumps({
            'filesystem':filesystem,'destination':kind,'selection':mode,
            'engine':'mounted-'+engine+'-fixture','elapsed_seconds':elapsed,
            'verified_logical_bytes':result['logical_bytes'],'inventory_entries':result['count'],
            'verified_mib_per_second':result['logical_bytes']/1048576/elapsed,
            'consumer_cpu_seconds':own.ru_utime+own.ru_stime,
            'reaped_children_cpu_seconds':children.ru_utime+children.ru_stime,
            'consumer_memory_before':memory_before,'consumer_memory_after':memory_sample(),
            'largest_reaped_child_ru_maxrss_kib_may_include_pre_exec_peak':children.ru_maxrss,
            'scope':'fixture process only, not scored performance'},sort_keys=True),flush=True)
        print(f'PASS: {kind} {mode} actual mounted manifest, {engine} staging and verified publication: {result}',flush=True)
    finally:os.close(stagefd);os.close(destfd);os.close(fd);os.close(lease)


if __name__=='__main__':main()
