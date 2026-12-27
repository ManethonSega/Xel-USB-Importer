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
            qualify_queue(volume,meta,buckets,found)
            i=buckets-1
            assert reader.read(volume.id,(f'd{i:04}',f'record-{i:04}-0998.txt'),0,64)==f'known:{i}'.encode()
            assert len(rows[len(rows)-3:])==3
            f.seek(0)
            assert hashes==b''.join(hashlib.sha256(chunk).digest() for chunk in iter(lambda:f.read(CHUNK),b''))
            print('PASS: independent full path oracle, tail read, unchanged source, entries',len(rows),
                  'parent peak KiB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)


def qualify_queue(volume,meta,buckets,found):
    """Use a disposable approved registry entry to admit the actual native inventory.
    Exercise the pre-copy restart boundary without claiming a completed transfer.
    """
    import csv
    import io
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from xel_importer.db import Database
    from xel_importer.devices import SyntheticAdapter
    from xel_importer.importer import ImportEngine
    with tempfile.TemporaryDirectory() as work:
        db=Database(Path(work)/'state')
        dest=Path(work)/'archive'
        dest.mkdir()
        st=dest.stat()
        with db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'lab','fixture')")
            c.execute("INSERT INTO roots VALUES('root','Demo',?,'demo',NULL,?,?)",(str(dest),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("UPDATE import_settings SET min_free_bytes=0")
        devices=SyntheticAdapter(db)
        drive,peer=devices.discover()
        devices.approve(drive.id,1)
        engine=ImportEngine(db,devices)
        allowed=devices.inspect
        def inspect(cid,uid):
            source,_,_=allowed(cid,uid)
            assert cid==drive.id and uid==1
            return source,meta,(volume,)
        devices.inspect=inspect
        stop=threading.Event()
        def other_writer():
            samples=[]
            while not stop.wait(.15):
                start=time.monotonic()
                with db.connect() as c:
                    c.execute("INSERT INTO source_events(connection_id,user_id,kind,detail,created) VALUES(?,1,'lab-peer','test',?)",
                              (peer.id,time.time()))
                samples.append(time.monotonic()-start)
            return samples
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                peer_result=pool.submit(other_writer)
                try:job=engine.prepare(1,drive.id,'root',[],'million',None)
                finally:stop.set()
                delays=peer_result.result()
                assert delays
                print('Peer writes',len(delays),'maximum seconds',max(delays),flush=True)
            assert not list(dest.iterdir())
            db.recover()
            result=engine.report(1,job,export='csv')
            assert result['state']=='interrupted',result['state']
            totals=result['transfer_summary']
            assert totals==dict(verified_files=0,retained_files=0,remaining_files=buckets*999,
                                skipped_entries=0,errors=0),totals
            stream,_=result.pop('_export')
            planned=bytearray(buckets*1000)
            roots=0
            with io.TextIOWrapper(stream,encoding='utf-8',newline='') as f:
                for record in csv.reader(f):
                    if record[0]!='entry':continue
                    path=record[1].split('/')
                    assert record[4]=='pending' and path[0]==volume.id
                    if len(path)==1:
                        roots+=1
                        continue
                    _,folder,*tail=path
                    idx=int(folder[1:])*1000+(int(tail[0][-8:-4])+1 if tail else 0)
                    assert not planned[idx]
                    planned[idx]=1
            assert planned==found and roots==1
            print('PASS: native plan, queued restart and complete report',len(planned)+1,totals,flush=True)
        finally:engine.shutdown()


def deep_tree(root):
    tree=root/'deep'
    tree.mkdir()
    components=('d',)*600
    leaf=tree.joinpath(*components,'tail.txt')
    leaf.parent.mkdir(parents=True)
    leaf.write_bytes(b'correct')
    image=root/'deep.img'
    with image.open('xb') as f:f.truncate(32*1024**2)
    subprocess.run(['mkfs.ext4','-q','-F','-d',str(tree),str(image)],check=True)
    with image.open('rb') as f:
        hashes=b''.join(hashlib.sha256(chunk).digest() for chunk in iter(lambda:f.read(CHUNK),b''))
        with ImageReader.verified(f.fileno(),image.stat().st_size,hashes,lambda:True) as reader:
            volume,=reader.inventory()
            assert volume.status=='readable',volume.reason
            path=(*components,'tail.txt')
            assert reader.read(volume.id,path,0,7)==b'correct'
        f.seek(0)
        assert hashes==b''.join(hashlib.sha256(chunk).digest() for chunk in iter(lambda:f.read(CHUNK),b''))
    print('PASS: native 600-level exact leaf read with unchanged image',flush=True)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        deep_tree(Path(tmp))
        print('Generating disposable ext4 volume',flush=True)
        verify(make(Path(tmp),1000),1000)
