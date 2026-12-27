"""Generate one disposable million-entry ext4 image and inspect it through the real broker."""
import hashlib
import os
from pathlib import Path
import resource
import subprocess
import tempfile
import time
from xel_importer.inventory_pages import Pages
from xel_importer.native_reader import ImageReader
from xel_importer.verified_image import CHUNK


def make(root,buckets):
    tree=root/'tree'
    tree.mkdir()
    for i in range(buckets):
        sub=tree/f'd{i:04}'
        sub.mkdir()
        for j in range(999):
            name=sub/f'record-{i:04}-{j:04}.txt'
            with name.open('xb') as f:
                if j==998:f.write(f'known:{i}'.encode())
    image=root/'large.img'
    with image.open('xb') as f:f.truncate(max(128,buckets)*1024**2)
    subprocess.run(['mkfs.ext4','-q','-F','-b','4096','-N',str(buckets*1050),'-d',str(tree),str(image)],check=True)
    subprocess.run(['debugfs','-w','-R','rmdir lost+found',str(image)],check=True)
    return image


def verify(image,buckets):
    t=time.monotonic()
    with image.open('rb') as f:
        hashes=b''.join(hashlib.sha256(chunk).digest() for chunk in iter(lambda:f.read(CHUNK),b''))
        with ImageReader.verified(f.fileno(),image.stat().st_size,hashes,lambda:True) as reader:
            from unittest.mock import patch
            from xel_importer.native_reader import BrokerBudget
            from xel_importer.importer import ImportEngine
            calls=[]
            reserve=BrokerBudget.reserve
            def measured(budget,length):
                reserve(budget,length)
                calls.append(length)
            with patch.object(BrokerBudget,'reserve',measured):
                volume,=reader.inventory()
            print('Listing broker requests',len(calls),'bytes',sum(calls),flush=True)
            assert volume.status=='readable',volume.reason
            rows=volume.entries
            assert isinstance(rows,Pages) and len(rows)==buckets*1000,len(rows)
            print('Native inventory accepted',len(rows),'seconds',time.monotonic()-t,flush=True)
            found=bytearray(buckets*1000)
            for e in rows:
                i=int(e.path[0][1:])
                assert 0<=i<buckets and e.path[0]==f'd{i:04}'
                if len(e.path)==1:
                    n=i*1000
                    assert e.kind=='dir'
                else:
                    j=int(e.path[1][-8:-4])
                    assert 0<=j<999 and e.path==(f'd{i:04}',f'record-{i:04}-{j:04}.txt')
                    assert e.kind=='file' and e.size==(len(f'known:{i}') if j==998 else 0)
                    n=i*1000+j+1
                assert not found[n]
                found[n]=1
            assert all(found)
            meta=[dict(id=volume.id,status=volume.status)]
            _,_,plan,issues=ImportEngine._plan_entries(None,1,'known',None,255,
                inventory=(None,meta,(volume,)))
            assert len(plan)==1+len(rows) and all(issue['severity']!='error' for issue in issues)
            planned=bytearray(buckets*1000)
            for e in plan:
                assert e['status']=='pending' and e['path'][0]==volume.id
                if len(e['path'])==1:continue
                _,folder,*tail=e['path']
                idx=int(folder[1:])*1000+(int(tail[0][-8:-4])+1 if tail else 0)
                assert not planned[idx]
                planned[idx]=1
            assert planned==found
            print('PASS: complete application copy plan',len(plan),'including volume root',flush=True)
            i=buckets-1
            assert reader.read(volume.id,(f'd{i:04}',f'record-{i:04}-0998.txt'),0,64)==f'known:{i}'.encode()
            assert len(rows[len(rows)-3:])==3
            f.seek(0)
            assert hashes==b''.join(hashlib.sha256(chunk).digest() for chunk in iter(lambda:f.read(CHUNK),b''))
            print('PASS: independent full path oracle, tail read, unchanged source, entries',len(rows),
                  'parent peak KiB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        print('Generating disposable ext4 volume',flush=True)
        verify(make(Path(tmp),1000),1000)
