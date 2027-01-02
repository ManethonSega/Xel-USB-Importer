"""Operator workflows for the managed TrueNAS guest. Never open a device path here."""
from contextlib import contextmanager, ExitStack
from concurrent.futures import ThreadPoolExecutor
from collections import deque
import hashlib
import hmac
import json
import os
import threading
import time
import uuid
import stat
import sqlite3
from . import verified_image, explorer, inventory_pages
from .importer import publication_stamp,decode,ImportDenied
from pathlib import Path

from fastapi import Request
from . import c_authority, storage, native_reader, performance
from .c_client import ManagedObservation, QualificationReader, ReaderUnavailable, AuthorityReleaseUnconfirmed
from .devices import SourceDenied, MediaReadError
from .importer import rename_exclusive

CHUNK=1024**2


def locations():
    return {'archive':os.environ.get('XEL_LOCATION','Xel imports'),
            **{x['id']:x['location'] for x in json.loads(os.environ.get('XEL_EXTRA','[]'))}}


def align_storage(db,mode):
    """Rebind only an installer-mapped copy of the same archive after a method change."""
    source=os.environ.get('XEL_SHARE_SOURCE' if mode=='C' else 'XEL_DATASET')
    with db.connect() as conn:
        for x in json.loads(os.environ.get('XEL_EXTRA','[]')):
            key=x['id']
            kind='cifs' if mode=='C' else 'zfs'
            mount='/mnt/'+key
            if not conn.execute("SELECT id FROM roots WHERE id=?", (key,)).fetchone():
                conn.execute("INSERT INTO roots VALUES(?,?,?,?,?,NULL,NULL)",(key,x['location'],mount,kind,x['source']))
                conn.execute("INSERT INTO root_grants VALUES(1,?)",(key,))
            previous=storage.grant_snapshot(conn,1,key)
            if previous['path']!=mount or previous['source'].split('/')[-1]!=key:
                raise ValueError('Additional destination changed.')
            if previous['kind']!=kind:
                conn.execute("UPDATE roots SET kind=?,source=? WHERE id=?",(kind,x['source'],key))
                current=storage.grant_snapshot(conn,1,key)
                conn.execute("UPDATE images SET root_identity=? WHERE root_id=? AND user_id=1 AND root_identity=?",
                             (json.dumps(current,sort_keys=True),key,json.dumps(previous,sort_keys=True)))
        conn.commit()
        old=conn.execute('SELECT mode FROM deployment WHERE id=1').fetchone()[0]
        if old is None or old==mode:return
        if {old,mode}!={'C','D+'}:raise ValueError('Different installation type')
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute("SELECT id FROM roots WHERE id='archive'").fetchone():
            root=storage.grant_snapshot(conn,1,'archive')
            previous=root['source']
            if not (source and previous and source.split('/')[-1]==previous.split('/')[-1]
                    and root['path']=='/mnt/xel-archive' and root['kind'] in ('zfs','cifs')):
                raise ValueError('Import location changed. Original state retained.')
            conn.execute("UPDATE roots SET kind=?,source=? WHERE id='archive'",('cifs' if mode=='C' else 'zfs',source))
            current=storage.grant_snapshot(conn,1,'archive')
            conn.execute("UPDATE images SET root_identity=? WHERE root_id='archive' AND user_id=1 AND root_identity=?",
                         (json.dumps(current,sort_keys=True),json.dumps(root,sort_keys=True)))
        conn.execute("UPDATE deployment SET mode=? WHERE id=1",(mode,))
        conn.execute('DELETE FROM sessions')


def reconnect_images(engine):
    # The OS device number of a remounted share can change. Keep the saved
    # hash and manifest. Each accessed chunk is still independently checked.
    db=engine.db
    with db.connect() as conn:
        rows=conn.execute("SELECT * FROM images WHERE user_id=1 AND job_id IS NULL AND status IN ('registered','index interrupted')").fetchall()
    for i in rows:
        try:
            with storage.directory(db,1,i['root_id'],decode(i['parts'])) as (grant,folder):
                if not storage.same_archive_root(grant,i['root_identity']):continue
                fd=engine._regular(folder,i['filename'])
                try:st=os.fstat(fd)
                finally:os.close(fd)
                if (st.st_dev,st.st_ino)==(i['device'],i['inode']) or st.st_size!=i['size']:continue
                if i['hash'] and not engine._chunks(i,load=False):
                    with open_image_file(engine,folder,i) as f:
                        if hashlib.file_digest(f,'sha256').hexdigest()!=i['hash']:continue
                if not i['hash'] and i['status']!='index interrupted':continue
                with db.connect() as conn:
                    conn.execute('BEGIN IMMEDIATE')
                    storage.require_grant_snapshot(conn,1,i['root_id'],json.dumps(grant,sort_keys=True))
                    conn.execute('UPDATE images SET device=?,inode=? WHERE id=? AND device=? AND inode=? AND status=?',
                                 (st.st_dev,st.st_ino,i['id'],i['device'],i['inode'],i['status']))
        except (OSError,ValueError,SourceDenied,storage.StorageDenied,ImportDenied):continue


def open_image_file(engine,folder,i):
    return os.fdopen(engine._regular(folder,i['filename']),'rb')


def endpoint(item):
    path=c_authority.SOCKET
    if os.getenv('XEL_COMBINED') and item.get('provider')=='C':
        return path.with_name('card.sock')
    return path


def combined_status():
    sources=[]
    notices=[]
    seen=set()
    providers={}
    enabled=True
    for provider,name in (('D+','Standard USB'),('C','Card')):
        try:
            status=c_authority.admin_status(path=endpoint(dict(provider=provider)))
            if provider=='D+':enabled=status.get('enabled',True)
            if status.get('state') not in ('disposable-qualification','docker-hotplug'):
                raise SourceDenied('USB reader restarting')
            providers[provider]='busy' if status.get('busy') else 'ready'
            if not status.get('enabled',True):
                providers[provider]='off'
                notices.append(name+' is off in Settings.')
                continue
            notices.extend(name+' · '+e for e in status.get('errors',[]))
            for item in status['sources']:
                if item['connection'] in seen:continue
                seen.add(item['connection'])
                sources.append(dict(item,provider=provider))
        except (OSError,ValueError,KeyError,SourceDenied):
            providers[provider]='offline'
            notices.append(name+' unavailable. Reconnecting automatically. Use setup option 1 to repair.')
    return dict(sources=sources,providers=providers,enabled=enabled,errors=notices)


def inventory():
    if os.getenv('XEL_COMBINED'):return combined_status()['sources']
    try:state=c_authority.admin_status()
    except (OSError,ValueError,KeyError) as exc:
        raise SourceDenied('USB service disconnected ('+type(exc).__name__+')') from exc
    if state['state'] in ('disposable-qualification','docker-hotplug'):
        return state['sources']
    raise SourceDenied(state.get('detail') or 'USB discovery is restarting')


def device(key):
    for item in inventory():
        if item['connection']==key and item['eligible'] and item['read_only']:
            return item
    raise SourceDenied('Drive disconnected, in use or not write-protected. Refresh drives.')


def channel(item,active):
    record=ManagedObservation(item['bytes'],item['sector'],item['observation'])
    return QualificationReader(record,uuid.uuid4().hex,1,'managed-read',
                               lambda _:active(),expected_connection=item['connection'],
                               **({'path':endpoint(item)} if os.getenv('XEL_COMBINED') else {}))


@contextmanager
def directory_fd(root):
    fd=storage.absolute_directory(root)
    try:yield fd
    finally:os.close(fd)


@contextmanager
def descend(folder,parts):
    fd=os.dup(folder)
    try:
        for name in parts:
            storage.component(name)
            try:os.mkdir(name,mode=0o700,dir_fd=fd)
            except FileExistsError:pass
            child=os.open(name,storage.DIR_FLAGS,dir_fd=fd)
            os.close(fd)
            fd=child
            if storage.mount_id(fd)!=storage.mount_id(folder):
                raise storage.StorageDenied('Nested destination mount refused')
        yield fd
    finally:os.close(fd)


def meter(row,stage,count,total):
    now=time.monotonic()
    if row.get('phase')!=stage:
        row.update(phase=stage,phase_start=now,sample_at=now,sample_bytes=0,speed=0)
    dt=now-row['sample_at']
    if dt>=.4 or count==total:
        row.update(speed=(count-row['sample_bytes'])/dt if dt>0 else 0,
                   sample_at=now,sample_bytes=count)
    elapsed=now-row['phase_start']
    row.update(stage=stage,phase_done=count,phase_total=total,elapsed=elapsed,
               average=count/elapsed if elapsed>0 else 0,updated=time.time())


def capture_read(source,row,check,sector):
    """Split only confirmed media errors. Never turn a lost connection into zeros."""
    bad=row['unreadable']=[]
    row.update(read_errors=0,missing_bytes=0)
    def read(offset,n):
        check()
        try:return source.read(offset,n)
        except MediaReadError:
            if n%sector or offset%sector:raise
        if n>sector:
            left=(n//sector//2)*sector
            return read(offset,left)+read(offset+left,n-left)
        for _ in range(row.get('retries',1)):
            check()
            try:return source.read(offset,n)
            except MediaReadError:pass
        source.check()
        if bad and sum(bad[-1])==offset:bad[-1][1]+=n
        else:bad.append([offset,n])
        row['read_errors']+=1
        row['missing_bytes']+=n
        return bytes(n)
    return read


def unearth_capture(source,row,check,sector):
    """Feed the pinned imager independently verified spans of this drive only.

    Only confirmed media errors reach the retry engine. Verify the output
    against every exact byte supplied, including zero filler for failed sectors.
    """
    from . import native_recovery
    bad=row['unreadable']=[]
    row.update(read_errors=0,missing_bytes=0)
    start=-1
    data=b""
    def active():
        check()
        return True
    def segment(offset,length):
        nonlocal start,data
        check()
        if offset<0 or length<=0 or offset+length>row['total']:
            raise SourceDenied('Invalid image read range')
        if not (start>=0 and start<=offset and offset+length<=start+len(data)):
            size=min(64*1024**2,row['total']-offset)
            if size%sector or offset%sector:raise SourceDenied('Misaligned image segment. Partial retained.')
            proof=bytearray(size)
            seen=bytearray(size//sector)
            def broker(pos,n):
                check()
                if n%sector or pos%sector:
                    raise SourceDenied('Unaligned broker request')
                try:block=source.read(offset+pos,n)
                except MediaReadError:
                    source.check()
                    if n==sector:seen[pos//sector]=2
                    return None
                if len(block)!=n:raise SourceDenied('Short imaging read')
                proof[pos:pos+n]=block
                seen[pos//sector:(pos+n)//sector]=bytes([1])*(n//sector)
                return block
            data=b""
            result=native_recovery.supervised(broker,size,'ue_image',active,sector=sector,retries=row.get("retries",1))
            if 0 in seen or result!=proof:
                raise SourceDenied('Unearth segment verification failed. Partial retained.')
            source.check()
            for index,code in enumerate(seen):
                if code!=2:continue
                pos=offset+index*sector
                if bad and sum(bad[-1])==pos:bad[-1][1]+=sector
                else:bad.append([pos,sector])
                row['read_errors']+=1
                row['missing_bytes']+=sector
            start,data=offset,result
            row.update(ue_revision=1,ue_segment_end=offset+size)
        return data[offset-start:offset-start+length]
    return segment


def coverage_map(row):
    end=0
    for pos,length in row.get('unreadable',[]):
        if pos>end:yield end,pos-end,'+'
        yield pos,length,'-'
        end=pos+length
    if end<row['total']:yield end,row['total']-end,'+'


def image_partial(job):
    return '.xel-'+job+'-'+hashlib.sha256(b'disk.img').hexdigest()+'.partial'


def resumable_image(row):
    return bool(row.get('action')=='image' and not row.get('image') and row.get('target')
                and row.get('fingerprint') and not row.get('revoked'))


def checkpoint(state,folder,row):
    """Observe the original job's file only, before attempting USB access."""
    try:st=os.stat(image_partial(row['job']),dir_fd=folder,follow_symlinks=False)
    except FileNotFoundError:return None
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
        raise SourceDenied('Partial image changed. Existing files kept.')
    total=row.get('total') or row.get('file_size') or 0
    if total and st.st_size>total:raise SourceDenied('Partial image is larger than this drive.')
    done=st.st_size
    if row.get('engine')=='ddrescue':
        from .managed_rescue import ranges
        path=Path(state)/('rescue-'+row['job']+'.map')
        if st.st_size and not path.is_file():
            raise SourceDenied('Missing GNU ddrescue map. Keep the partial and restore the original job map.')
        done=sum(n for pos,n,flag in ranges(path,total,False) if flag=='+' and pos+n<=st.st_size)
    row.update(partial_found=True,done=done,total=total)
    return st


def restore_progress(db,row):
    if not resumable_image(row):return
    try:
        parts=row['folder'].split('/') if row['folder'] else []
        with storage.directory(db,1,row.get('root','archive'),parts) as (grant,folder):
            if grant==row['target'][1]:checkpoint(db.state,folder,row)
    except (OSError,ValueError,sqlite3.Error,SourceDenied,storage.StorageDenied):
        return  # Offline storage can return after startup.


def image_space(folder,previous=None):
    """Only the same interrupted job can reuse its own partial data."""
    suffix='-'+hashlib.sha256(b'disk.img').hexdigest()+'.partial'
    with os.scandir(folder) as names:
        for entry in names:
            name=entry.name
            if name in ('disk.img','disk.map') and previous:continue
            if name in ('disk.img','disk.map') or (name.startswith('.xel-') and name.endswith(suffix)
                    and name!='.xel-'+str(previous)+suffix):
                raise SourceDenied(name+' already exists. Select a different folder or create a new one such as Image-'+uuid.uuid4().hex[:8]+'.')


def save_map(folder,row):
    # Plain GNU ddrescue map format. A minus marks every zero-filled sector.
    header='# Xel USB Importer. Missing data is zero-filled.\n0x0 + 1\n'
    content=header+''.join(f'0x{o:X} 0x{n:X} {s}\n' for o,n,s in coverage_map(row))
    flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW
    name="disk.map"
    tmp='.xel-'+uuid.uuid4().hex+'.map'
    try:os.stat(name,dir_fd=folder,follow_symlinks=False)
    except FileNotFoundError:pass
    else:
        if not row.get("resuming"):raise FileExistsError(name)
        with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=folder),'rb') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode) or f.read(len(content)+1)!=content.encode():
                raise SourceDenied('Different range map found. Kept the existing files.')
        return
    with os.fdopen(os.open(tmp,flags,0o600,dir_fd=folder),'wb') as f:
        f.write(content.encode())
        f.flush()
        os.fsync(f.fileno())
    rename_exclusive(folder,tmp,folder,name)


def _pipeline_width(size,pacer):
    """Useful compute lanes for this file, under both requested and live limits.

    The USB channel is ordered. The write and hash stages can overlap and the
    independently verified manifest chunks can use additional cores. No file
    data is placed on an unbounded producer queue.
    """
    if size<=CHUNK:
        return 1
    kernel=performance.limits()
    if performance.memory_pressure(kernel):
        return 1
    lanes=kernel.get('affinity') or os.cpu_count() or 1
    if kernel.get('cpu'):
        lanes=min(lanes,kernel['cpu'])
    memory=kernel.get('memory_bytes')
    if isinstance(pacer,performance.CopyPacer):
        settings=performance.settings(pacer.db)
        lanes=min(lanes,settings['cpu'])
        requested=settings['ram_gib']*performance.GIB
        memory=min(memory,requested) if memory else requested
    if memory:
        remaining=memory-(kernel.get('memory_used') or 0)+kernel.get('reclaimable_cache',0)
        # Budget for destination data, worker scratch and another active stage.
        lanes=min(lanes,remaining//(3*verified_image.CHUNK))
    blocks=(size+verified_image.CHUNK-1)//verified_image.CHUNK
    return max(1,min(int(lanes),blocks+1))


def _readback(fd,size,check,row,verify,clocked,pacer,stream_pool=None):
    """Hash a single ordered read stream and its independent integrity chunks.

    Only the caller reads the descriptor, checks the grant or talks to the
    rescue engine. Jobs in the pools own immutable bytes. Consume results in
    file order and join every worker before checking publication identity.
    """
    image=row.get('action')=='image'
    actual=hashlib.sha256()
    chunks=bytearray()
    if image:meter(row,'Verifying image',0,size)
    # One ordered digest can overlap the next read. Only images need
    # separate proof workers. A single block stays on the calling thread.
    lanes=_pipeline_width(size,pacer) if size>verified_image.CHUNK else 1
    if not image:lanes=min(2,lanes)
    pending=deque()

    def collect():
        end,stream,block=pending.popleft()
        stream.result()
        if block is not None:
            chunks.extend(block.result())
        if image:meter(row,'Verifying image',end,size)

    def chunk_hash(data):
        return hashlib.sha256(data).digest()

    with ExitStack() as workers:
        if lanes>1:
            serial=stream_pool or workers.enter_context(ThreadPoolExecutor(1,thread_name_prefix='xel-stream'))
            if image:
                blocks=workers.enter_context(ThreadPoolExecutor(lanes-1,thread_name_prefix='xel-chunk'))
        depth=lanes if image else min(lanes,2)
        feedback=performance.Overlap()
        sample=time.monotonic()
        sampled_at=0
        for pos in range(0,size,verified_image.CHUNK):
            now=time.monotonic()
            if lanes>1 and now-sample>=1:
                if pos>sampled_at:
                    feedback.record(pos-sampled_at,now-sample)
                # Retire pending work in order before changing to local hashing.
                depth=min(lanes,_pipeline_width(size,pacer)) if feedback.parallel and not row.get('read_errors') else 1
                sample=now
                sampled_at=pos
            while pending and (len(pending)>=depth or row.get('read_errors') or
                               all(f is None or f.done() for f in pending[0][1:])):
                collect()
            check()
            n=min(verified_image.CHUNK,size-pos)
            data=clocked('verification_read',os.pread,fd,n,pos)
            if len(data)!=n:raise SourceDenied('Short read during verification')
            if verify:
                for j in range(0,n,CHUNK):
                    if not verify(pos+j,data[j:j+CHUNK]):
                        raise SourceDenied('GNU ddrescue output differs from the drive. Partial image retained.')
            if depth>1:
                stream=serial.submit(actual.update,data)
                block=blocks.submit(chunk_hash,data) if image else None
                pending.append((pos+n,stream,block))
            else:
                actual.update(data)
                if image:
                    chunks.extend(chunk_hash(data))
                    meter(row,'Verifying image',pos+n,size)
        while pending:
            collect()
    return actual,chunks


def verified_file(folder,name,size,read,row,check,pacer=None,mtime=None,rescue=None,before_publish=None):
    """Compare any previous prefix, append, then build proofs during read-back."""
    storage.component(name)
    if not 0<=size<2**63:raise SourceDenied('Invalid file size')
    image=row.get('action')=='image'
    tmp='.xel-'+row.get('job',uuid.uuid4().hex)+'-'+hashlib.sha256(os.fsencode(name)).hexdigest()+'.partial'
    digest=hashlib.sha256()
    flags=os.O_NOFOLLOW|os.O_NONBLOCK
    fd=None;existing=False
    if row.get('resuming'):
        try:
            fd=os.open(name,os.O_RDONLY|flags,dir_fd=folder)
            if image and os.fstat(fd).st_ino!=row.get('published_inode'):
                os.close(fd)
                raise SourceDenied('An unrelated disk.img already exists. Existing files kept.')
            existing=True
        except FileNotFoundError:
            try:fd=os.open(tmp,os.O_RDWR|flags,dir_fd=folder)
            except FileNotFoundError:pass
    if fd is None:
        try:os.stat(name,dir_fd=folder,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise FileExistsError(name)
    if fd is None and image and row.get('resuming') and (row.get('partial_found') or row.get('done')):
        raise SourceDenied('The saved partial is missing. Check the original folder. No new image was started.')
    if fd is None:fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_RDWR|flags,0o600,dir_fd=folder)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size>size or (existing and st.st_size!=size):
            raise SourceDenied('An existing file has changed. Existing output retained.')
        verify=None
        if rescue and not existing:
            verify=rescue(fd)
        reused=0 if verify else st.st_size
        offset=size if verify else 0
        if reused:
            if image:
                row.update(done=reused,file_done=reused)
                meter(row,'Checking saved image bytes',0,reused)
            else:row['stage']='Checking previous copy'
        while offset<reused:
            check()
            n=min(CHUNK,reused-offset)
            data=read(offset,n)
            if len(data)!=n or os.pread(fd,n,offset)!=data:
                raise SourceDenied('The drive and the previous copy differ. No file was replaced.')
            digest.update(data);offset+=n
            if image:meter(row,'Checking saved image bytes',offset,reused)
        row['file_done']=reused
        if image and not verify:row['done']=reused
        else:row['done']+=reused
        row['reused']=row.get('reused',0)+reused
        os.lseek(fd,offset,os.SEEK_SET)
        stage='Creating disk image' if image else 'Recovering files' if row.get('action')=='recover' else 'Copying'
        if image and not verify:meter(row,stage,0,size-reused)
        elif not row.get('phase'):meter(row,stage,0,row.get('total',size))
        timings=row.setdefault('timings',{})
        def clocked(stage,call,*args):
            start=time.monotonic()
            try:return call(*args)
            finally:timings[stage]=timings.get(stage,0)+time.monotonic()-start
        def write_block(data):
            view=memoryview(data)
            while view:
                n=clocked('write',os.write,fd,view)
                if n<=0:raise OSError('Short write')
                view=view[n:]
            return len(data)
        def account(n):
            row['done']+=n
            row['file_done']+=n
            meter(row,stage,row['done']-row['reused'],row.get('total',size)-row['reused'])
        # One ordered writer and one ordered SHA stream. A failed write
        # poisons the rest of the queue, preserving a contiguous prefix.
        # Limit read-ahead to one proof block, drain it at a media error.
        # With three lanes reuse the ordered verification worker for the
        # input digest. With two, hash on the writer unless output stalls.
        # A change of owner always drains earlier work in file order.
        lanes=_pipeline_width(size-offset,pacer)
        if not image:lanes=min(3,lanes)
        with ExitStack() as streams, ExitStack() as workers:
            writer=hasher=None
            if size-offset>CHUNK:
                writer=workers.enter_context(ThreadPoolExecutor(1,thread_name_prefix='xel-write'))
                if image and lanes>1:
                    hasher=workers.enter_context(ThreadPoolExecutor(1,thread_name_prefix='xel-hash'))
                elif not image and lanes>=3:
                    hasher=streams.enter_context(ThreadPoolExecutor(1,thread_name_prefix='xel-stream'))
            pending=deque()
            failed=reported=False
            depth=min(lanes,verified_image.CHUNK//CHUNK)
            sample=time.monotonic()
            baseline=timings.copy()
            sampled_at=offset
            prior_rate=0
            reader_hash=False
            write_base=timings.get('write',0)
            read_base=timings.get('read',0)

            def join():
                nonlocal reported
                write,hashed=pending.popleft()
                try:
                    count=clocked('writer_wait',write.result)
                    if hashed is not None:
                        clocked('hash_wait',hashed.result)
                except BaseException:
                    reported=True
                    raise
                account(count)

            def write_ordered(data,hash_here):
                nonlocal failed
                if failed:raise SourceDenied('A previous write failed. Partial output retained.')
                try:
                    if hash_here:clocked('hash',digest.update,data)
                    return write_block(data)
                except BaseException:
                    failed=True
                    raise

            try:
                while offset<size:
                    if lanes>1 and time.monotonic()-sample>=1:
                        requested=min(lanes,verified_image.CHUNK//CHUNK,_pipeline_width(size-offset,pacer))
                        elapsed=time.monotonic()-sample
                        rate=(offset-sampled_at)/elapsed
                        reading=timings.get('read',0)-baseline.get('read',0)
                        waiting=timings.get('writer_wait',0)-baseline.get('writer_wait',0)
                        # Slow media need little read-ahead. If the destination
                        # is stalling as throughput drops, back off. Otherwise
                        # grow one buffer at a time as the pressure clears.
                        if row.get('read_errors'):requested=1
                        elif waiting>reading and rate<prior_rate:
                            requested=min(requested,max(1,depth-1))
                        elif reading>elapsed/2:
                            requested=min(requested,2)
                        else:
                            requested=min(requested,depth+1)
                        prior_rate=rate
                        sampled_at=offset
                        baseline=timings.copy()
                        if depth!=requested:
                            # Never move the ordered digest between threads
                            # while the previous owner still has work.
                            while pending:join()
                            depth=requested
                        sample=time.monotonic()
                    while pending and (row.get('read_errors') or all(f is None or f.done() for f in pending[0])):
                        join()
                    check()
                    count=min(size-offset,CHUNK)
                    data=clocked('read',read,offset,count)
                    if len(data)!=count:raise SourceDenied('Incomplete read. Partial output retained.')
                    while pending and (len(pending)>=depth or row.get('read_errors')):
                        join()
                    if pacer:pacer.wait(count,check)
                    check()
                    if writer:
                        parallel=depth>1 and not row.get('read_errors')
                        separate=parallel and hasher is not None and (image or depth>=3)
                        hashed=hasher.submit(clocked,'hash',digest.update,data) if separate else None
                        if separate or not parallel:
                            reader_hash=False
                        elif not image:
                            # Compare only this file. Require actual backlog before
                            # adding work to the reader. A drained queue means
                            # the writer can take the digest back at no wait.
                            if not pending:
                                reader_hash=False
                            elif not reader_hash and timings.get('write',0)-write_base > timings.get('read',0)-read_base:
                                while pending:join()
                                reader_hash=True
                        on_reader=parallel and not image and reader_hash
                        pending.append((writer.submit(write_ordered,data,hashed is None and not on_reader),hashed))
                        if on_reader:
                            clocked('hash',digest.update,data)
                    else:
                        account(write_ordered(data,True))
                    offset+=count
            finally:
                # A reader failure can leave completed writes to account for.
                # A writer failure must surface the original I/O error.
                while pending and not reported:
                    join()
            workers.close()
            # All writes and input hashes have joined. Reuse the serial
            # executor, never the digest, for independent on-disk readback.
            if not existing:clocked('flush',os.fsync,fd)
            verify_start=time.monotonic()
            if not image:row['stage']='Verifying file'
            before=publication_stamp(fd)
            actual,chunks=_readback(fd,size,check,row,verify,clocked,pacer,
                                    None if image else hasher)
        check()
        timings['verify']=timings.get('verify',0)+time.monotonic()-verify_start
        if (publication_stamp(fd)!=before or before[2]!=size or (not verify and actual.digest()!=digest.digest()) or
                not os.path.samestat(os.fstat(fd),os.stat(name if existing else tmp,dir_fd=folder,follow_symlinks=False))):
            raise SourceDenied('Verification failed. Partial output retained.')
        if existing and image and row.get('digest') and row['digest']!=actual.hexdigest():
            raise SourceDenied('Published image changed. Existing files kept.')
        row['file_done']=size
        if not existing:
            if mtime is not None:
                try:os.utime(fd,ns=(os.fstat(fd).st_atime_ns,mtime))
                except (OverflowError,ValueError,OSError):
                    row.setdefault('metadata_warnings',[]).append(name+' (modification time was not preserved)')
            if before_publish:
                before_publish(os.fstat(fd).st_ino,actual.hexdigest())
                check()
            try:rename_exclusive(folder,tmp,folder,name)
            except FileExistsError:
                if not image and not row.get('resuming') and os.path.samestat(
                        os.fstat(fd),os.stat(tmp,dir_fd=folder,follow_symlinks=False)):
                    os.unlink(tmp,dir_fd=folder)
                raise
        row.update(digest=actual.hexdigest())
        if image:
            row['published_inode']=os.fstat(fd).st_ino
            # SMB can commit a new change time on rename and final writer close.
            # Read back the published file identity, not the cached writer stamp.
            expected=publication_stamp(fd)[:3]
            writer,fd=fd,None
            os.close(writer)
            fd=os.open(name,os.O_RDONLY|flags,dir_fd=folder)
            published=publication_stamp(fd)
            if published[:3]!=expected:raise SourceDenied("Saved image was replaced during publication.")
            return actual.hexdigest(),bytes(chunks),published
    finally:
        if fd is not None:os.close(fd)


def entries(reader,recover):
    for volume in reader.volumes:
        if recover:
            values=reader.deleted.get(volume.id,())
        else:
            if volume.status!='readable':continue
            values=volume.entries
        for entry in values:
            yield volume.id,entry


def transfer(reader,recover,folder,row,check,pacer=None,report=None):
    selected=row.get('selection') or []
    def chosen():
        for volume,e in entries(reader,recover):
            path=[volume,*e.path]
            if not selected or any(path[:len(p)]==p for p in selected):yield volume,e
    if recover:
        reader.direct_channel=reader.fd
        reader.deleted_inventory()
    rejected=sum(1 for v in reader.volumes if v.status!='readable' and v.id not in reader.deleted and (not selected or any(p[0]==v.id for p in selected)))
    total=count=0
    for _,e in chosen():
        if e.kind in ('file','deleted'):
            total+=e.size
            count+=1
    row.update(total=total,file_count=count,file_number=0,skipped=rejected)
    flat=row.get('layout',{}).get('direct') and selected
    def output_parts(volume,path):
        full=[volume,*path]
        if flat:
            match=min((p for p in selected if full[:len(p)]==p),key=len)
            return full[len(match)-1:]
        return full
    if not reader.volumes:raise SourceDenied('No supported volumes found. Try a complete image.')
    for volume in reader.volumes:
        if not flat and volume.status=="readable" and (not selected or any(p[0]==volume.id for p in selected)):
            with descend(folder,[volume.id]):pass
    with ExitStack() as handles:
        cached=None
        for volume,e in chosen():
            check()
            if not e.path:continue
            if e.kind in ('directory','dir'):
                with descend(folder,output_parts(volume,e.path)):pass
                continue
            if e.kind!=('deleted' if recover else 'file'):
                row['skipped']+=1
                continue
            relative=output_parts(volume,e.path)
            if cached!=relative[:-1]:
                handles.close()
                cached=relative[:-1]
                dest=handles.enter_context(descend(folder,cached))
            if not reachable(folder,cached,dest):raise SourceDenied('Destination directory changed')
            if e.path:
                def read(offset,n):
                    return reader.read(volume,e.path,offset,n,deleted=recover,attribute_id=e.attribute_id)
                name=e.path[-1]
                if recover:name=str(e.inode)+'-'+name
                row.update(current_file=e.path[-1],file_number=row['file_number']+1,
                           file_size=e.size,file_done=0,source_path='/'.join([volume,*e.path]),
                           output_path='/'.join([*relative[:-1],name]),stage='Recovering files' if recover else 'Copying')
                try:
                    verified_file(dest,name,e.size,read,row,check,pacer,e.mtime_ns)
                    row['files']+=1
                    row['verified_bytes']=row.get('verified_bytes',0)+e.size
                    record={'path':[*relative[:-1],name],'source':[volume,*e.path],'bytes':e.size,'sha256':row['digest']}
                    if report:report(record)
                except FileExistsError:
                    row['skipped']+=1
                    row.setdefault('errors',[]).append('/'.join([volume,*e.path])+': name conflict')

def reachable(root,parts,fd):
    if not parts:return os.path.samestat(os.fstat(root),os.fstat(fd))
    # Resolve relative to the selected root, without following symlinks.
    current=os.dup(root)
    try:
        for name in parts:
            child=os.open(name,storage.DIR_FLAGS,dir_fd=current)
            os.close(current)
            current=child
        return os.path.samestat(os.fstat(current),os.fstat(fd)) and storage.mount_id(fd)==storage.mount_id(root)
    finally:os.close(current)


class DriveBusy(SourceDenied):
    pass


class Workspace:
    def __init__(self,db,app):
        self.db=db
        self.app=app
        self.lock=threading.Lock()
        self.active={}
        self.waiting={}
        self.held={}
        self.reserved={}
        self.handoffs=set()
        self.history=[]
        self.hidden_file=Path(db.state)/'transfer-history.json'
        self.hidden=json.loads(self.hidden_file.read_text()) if self.hidden_file.exists() else {}
        self.registry=Path(db.state)/'usb-devices.json'
        self.locations=Path(db.state)/'usb-locations.json'
        self.controls=json.loads(self.registry.read_text()) if self.registry.exists() else {}
        self.released=set()
        self.views={}
        self.halt=threading.Event()
        self.path=Path(db.state)/'usb-jobs.json'
        if self.path.is_file():
            self.history=json.loads(self.path.read_text())
            for row in self.history:
                restore_progress(db,row)
                if (row.get('retry') and resumable_image(row)
                        and 'Authority acquisition release unconfirmed' in row.get('stage','')):
                    row['reader_retry']=True
                if row['running'] and row.get('source_image'):
                    row.update(stage='Interrupted. Resume copying from the saved image.',running=False,
                               retry=not row.get('cancelled'))
                elif row['running']:
                    row.update(stage='Interrupted. Waiting for original drive.',running=False,
                               resume=bool(row.get('medium') and not row.get('paused') and not row.get('cancelled') and not row.get('image')))
        self.monitor=threading.Thread(target=self.reconcile,daemon=True)
        self.monitor.start()

    def history_snapshot(self):
        # The transfer list is a view. Reports and restart state never move.
        eligible={'usb:'+r['job'] for r in self.history if not any(r.get(k)
                  for k in ('running','paused','resume','retry'))}
        with self.db.connect() as conn:
            eligible.update('archive:'+r[0] for r in conn.execute(
                "SELECT id FROM jobs WHERE user_id=1 AND state IN ('completed','cancelled','failed')"))
        return dict(eligible=sorted(eligible-self.hidden.keys()),hidden=sorted(eligible & self.hidden.keys()))

    def edit_history(self,ids,undo):
        with self.lock:
            if not isinstance(ids,list) or not all(isinstance(k,str) for k in ids):
                raise ValueError('Select transfer entries')
            before=self.hidden.copy()
            token=uuid.uuid4().hex
            if undo:
                changed=[key for key in ids if self.hidden.get(key)==undo]
                for key in changed:self.hidden.pop(key)
            else:
                changed=sorted(set(ids).intersection(self.history_snapshot()['eligible']))
                self.hidden.update(dict.fromkeys(changed,token))
            temp=self.hidden_file.with_suffix('.tmp')
            try:
                with temp.open('w') as stream:
                    json.dump(self.hidden,stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                temp.replace(self.hidden_file)
            except BaseException:
                self.hidden=before
                raise
            return dict(ids=changed,token=token)

    def persist(self):
        tmp=self.registry.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.controls))
        tmp.replace(self.registry)

    def describe(self,items):
        changed=False
        result=[]
        live=set()
        with self.lock:
            for d in items:
                k=d.get('medium') or d['observation']
                connection=d['connection']
                live.add(connection)
                rec=self.controls.setdefault(k,{})
                if rec.get('connection')!=connection:
                    rec.update(model=d['model'],size=d['bytes'],port=d['port'],
                               connection=connection,seen=int(time.time()))
                    changed=True
                result.append(dict(d,label=rec.get('label',''),blocked=rec.get('blocked',False),
                                   released=connection in self.released))
            if changed:self.persist()
            self.released.intersection_update(live)
        return result

    def change(self,key,action,label):
        items=self.describe(inventory())
        d=next((x for x in items if x['connection']==key),None)
        if not d:raise SourceDenied('Drive disconnected. Refresh drives.')
        with self.lock:
            rec=self.controls[d.get('medium') or d['observation']]
            if action=='label':
                if not isinstance(label,str):raise ValueError('Enter a drive label.')
                rec['label']=label.strip()
            elif action=='release':
                if any(r['connection']==key and r.get('release')=='pending' for r in self.history):
                    raise SourceDenied('Drive release is still unconfirmed. Refresh or reconnect the USB service.')
                if key in self.held or key in self.views:raise SourceDenied('Finish active operations first.')
                self.released.add(key)
            elif action=='reopen':
                self.released.discard(key)
            elif action=='unblock':rec['blocked']=False
            elif action in ('revoke','block'):
                self.released.add(key)
                if action=='block':rec['blocked']=True
                for job,(t,event,k) in self.active.items():
                    if k==key:event.set()
                if key in self.views:self.views[key].set()
                for r in self.history:
                    if r['connection']==key and (r['running'] or r.get('resume') or r.get('paused')):
                        r.update(cancelled=True,revoked=True,resume=False,paused=False,retry=False,stage='Revoked')
                self.save()
            self.persist()

    def available(self,item):
        if item['connection'] in self.released or self.controls.get(item.get('medium') or item['observation'],{}).get('blocked'):
            raise SourceDenied('This drive was blocked or released. Use the controls under Connected drives.')

    @contextmanager
    def view(self,item,allowed=lambda:True):
        key=item['connection']
        event=threading.Event()
        with self.lock:
            self.available(item)
            if key in self.views or key in self.held:raise DriveBusy('Waiting for the current operation on this drive.')
            self.views[key]=event
        try:
            def active():return not (event.is_set() or self.halt.is_set()) and allowed()
            with native_reader.ImageReader.authority(channel(item,active),active) as reader:
                yield reader
        finally:
            with self.lock:self.views.pop(key,None)

    def reconcile(self):
        # Recover old interrupted catalog jobs once. Opening the library never
        # queues repeated rehashes or requires the original drive.
        engine=self.app.state.archives
        reconcile_deletions(engine)
        reconnect_images(engine)
        with self.db.connect() as conn:
            old=conn.execute("SELECT id FROM images WHERE user_id=1 AND status='index interrupted'").fetchall()
        for record in old:
            try:retry_index(engine,record[0])
            except (OSError,ValueError,SourceDenied,storage.StorageDenied,ImportDenied):pass
        while not self.halt.wait(3):
            with self.lock:
                pending=[r for r in self.history if (r.get('resume') or r.get('retry')) and not r['running'] and
                         not r.get('paused') and not r.get('cancelled') and r.get('medium')]
                warnings=[r for r in self.history if r.get('release')=='pending' and r.get('reader_job') and not r['running']]
            for r in warnings:
                from .c_client import release_receipt
                key,reader=r['connection'],r['reader_job']
                if release_receipt(endpoint(r),0,reader,key):
                    with self.lock:
                        if r.get('reader_job')==reader and not r['running']:
                            r['release']='confirmed'
                            if r.get('cancelled'):r['stage']='Stopped, drive released'
                            else:r['stage']=r['stage'].removesuffix('. Checking drive release')
                            self.save()
            if not pending:continue
            try:items=inventory()
            except SourceDenied:continue
            for row in pending:
                match=[d for d in items if d.get('medium') and d['medium']==row.get('medium')
                       and d['read_only'] and d['eligible']]
                if len(match)==1:
                    if not row.get('resume'):
                        if row['connection']==match[0]['connection'] and not row.get('reader_retry'):continue
                        with self.lock:
                            if row.get('cancelled') or row.get('paused') or row['running']:continue
                            row['resume']=True
                    try:self.start(match[0],row['action'],row['parts'],previous=row,auto=True)
                    except SourceDenied:pass

    def save(self):
        temp=self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(self.history))
        temp.replace(self.path)

    def stop(self):
        self.halt.set()
        self.monitor.join(timeout=4)
        with self.lock:threads=[t for t,event,k in self.active.values()]
        for t in threads:t.join(12)

    def handoff(self,row):
        engine=self.app.state.archives
        if row.get('recovery_job'):return row['recovery_job']
        dest=row.get('layout',{}).get('folder') if row.get('layout') else row['folder'].split('/')[-1]
        name=(dest or 'Image-'+row['job'][:10])+'-recovered'
        follow=engine.prepare_recovery(1,row['image'],row.get('root','archive'),row['parts'],name,'metadata')
        row['recovery_job']=follow
        engine.submit(follow)
        return follow

    def submitted(self,receipt):
        if receipt:
            for row in self.history:
                if row.get('request_id')==receipt[0]:
                    if row.get('request_digest')!=receipt[1]:raise ValueError('Request ID already used.')
                    return row['job']

    def start(self,item,action,parts,selection=None,when=0,previous=None,auto=False,chain=False,retries=1,engine='xel',root='archive',layout=None,receipt=None):
        key=item['connection']
        event=threading.Event()
        priority=performance.settings(self.db)['priority']
        with self.lock:
            prior=self.submitted(receipt)
            if prior:return prior
            self.available(item)
            if self.halt.is_set():raise SourceDenied('The service is restarting.')
            if item.get('source_image') in getattr(self,'removing',set()):
                raise SourceDenied('This image is being removed.')
            if previous is None:
                job=uuid.uuid4().hex
                row=dict(job=job,action=action,model=item['model'],priority=priority,provider=item.get('provider',self.app.state.usb_method),port=item.get('port'),
                         link_mbps=item.get('link_mbps'),driver=item.get('driver'),
                         medium=item.get('medium'),selection=selection or [],parts=parts,
                         folder='',started=int(time.time()),scheduled=when,chain=chain,retries=retries,engine=engine,root=root)
                if receipt:row.update(request_id=receipt[0],request_digest=receipt[1])
                if layout:
                    row.update(layout=layout,folder='/'.join([*parts,layout['folder']]).rstrip('/'))
                    if action=='image' and any(r.get('action')=='image' and r.get('root','archive')==root
                        and r.get('folder')==row['folder'] and any(r.get(k) for k in ('running','resume','paused','retry'))
                        for r in self.history):
                        raise SourceDenied('Another image job uses this folder. Choose a new folder or resume the original job.')
                if item.get('source_image'):
                    row.update(source_image=item['source_image'],image_hash=item['observation'])
                row['destination']=locations().get(root,root)
                self.history.insert(0,row)
            else:
                row=previous
                stopped_image=row.get('cancelled') and resumable_image(row) and row.get('partial_found')
                if row['running'] or (row.get('cancelled') and not stopped_image) or (auto and (not row.get('resume') or row.get('cancelled') or row.get('paused'))):
                    raise SourceDenied('The job cannot resume')
                job=row['job']
                if action=='image' and row.get('file_size') and row['file_size']!=item['bytes']:
                    raise SourceDenied('Drive size differs. Select the original drive.')
                row.update(resuming=True,paused=False,cancelled=False,provider=item.get('provider',row.get('provider')),port=item.get('port'))
            row.update(stage='Queued',running=True,done=row.get('done',0) if previous and action=='image' else 0,
                       total=item['bytes'] if action=='image' else 0,files=0,skipped=0,reused=0,reader_retry=False,
                       resume=False,retry=False,connection=key,errors=[],phase=None,verified_bytes=0,metadata_warnings=[])
            task=threading.Thread(target=self.run,args=(item,row,parts,event),daemon=True)
            self.active[job]=(task,event,key)
            self.waiting[job]=({'high':0,'normal':1,'background':2}[priority],time.monotonic())
            self.save()
            task.start()
        return job

    def run(self,item,row,parts,event):
        key=item['connection']
        action=row['action']
        jobs=self.app.state.jobs
        pacer=self.app.state.imports.pacer
        def active():return not (self.halt.is_set() or event.is_set())
        try:
            with self.db.worker_connections():
                self.execute(item,row,parts,event,key,action,jobs,pacer,active)
        except Exception as exc:
            with self.lock:
                row.update(stage="Worker failed. "+type(exc).__name__,running=False,retry=True)
                self.active.pop(row['job'],None)
                self.waiting.pop(row['job'],None)
                self.save()

    def execute(self,item,row,parts,event,key,action,jobs,pacer,active):
        try:
            while row.get('scheduled',0)>time.time() and active():
                row['stage']='Scheduled'
                with self.lock:self.waiting.pop(row['job'],None)
                event.wait(.5)
            with self.lock:
                row['stage']='Queued'
                self.waiting.setdefault(row['job'],({'high':0,'normal':1,'background':2}[row['priority']],time.monotonic()))
            def check():
                if not active():raise SourceDenied('Stopped. Existing files kept.')
            while True:
                check()
                with self.lock,jobs.lock:
                    slots=performance.settings(self.db)['slots']
                    busy=len(jobs.active)+len(jobs.usb_active)+jobs.preview_count
                    eligible=[j for j in self.waiting if self.active[j][2] not in self.held and self.active[j][2] not in self.views]
                    if busy<slots and eligible and min(eligible,key=self.waiting.get)==row['job']:
                        self.held[key]=row['job']
                        self.waiting.pop(row['job'])
                        row.pop('waiting_for',None)
                        jobs.usb_active.add(row['job'])
                        row['began']=time.time()
                        break
                    row['waiting_for']='Waiting for this drive' if key in self.held or key in self.views else 'Waiting for a transfer slot'
                event.wait(.25)
            saved=row.get('source_image')
            current=explorer.image_item(self.app.state.archives,saved) if saved else device(key)
            if saved and current['observation']!=row['image_hash']:
                raise SourceDenied('Saved image changed. Choose the files again.')
            if current['observation']!=item['observation']:raise SourceDenied('Drive changed. Original output retained.')
            self.available(current)
            layout=row.get('layout')
            dest=layout['folder'] if layout else row['folder'].split('/')[-1] or time.strftime('Xel-%Y%m%d-%H%M%S-')+row['job'][:10]
            output=[*parts,dest] if dest else parts
            row.update(stage='Copying',folder='/'.join(output))
            with storage.directory(self.db,1,row.get('root','archive'),parts) as (grant,parent):
                if layout and row.get('resuming') and layout['grant']!=grant:
                    old=layout['grant']
                    if ({old.get('kind'),grant.get('kind')}=={'cifs','zfs'} and
                            old['source'].split('/')[-1]==grant['source'].split('/')[-1] and
                            dict(old,kind=grant['kind'],source=grant['source'])==grant):
                        layout.update(grant=grant,parent=os.fstat(parent).st_ino)
                        if row.get('target'):row['target'][1]=grant
                # Only rebind a renumbered directory with the original grant,
                # exact job partial and subsequent source and content checks.
                remap=(row.get('resuming') and resumable_image(row)
                       and grant==row['target'][1] and grant['kind'] in ('cifs','zfs'))
                if layout and (grant!=layout['grant'] or
                        (layout['parent']!=os.fstat(parent).st_ino and not remap)):
                    raise SourceDenied('Selected destination changed. No files written.')
                if dest and not row.get('target'):
                    os.mkdir(dest,0o700,dir_fd=parent)
                with storage.directory(self.db,1,row.get('root','archive'),output) as (snapshot,folder):
                    if snapshot!=grant:raise SourceDenied('Destination changed')
                    handle=os.fstat(folder)
                    ident=[handle.st_ino,grant]
                    prior=None
                    if action=='image':
                        image_space(folder,row['job'] if row.get('resuming') and row.get('target') else None)
                        if row.get('resuming') and row.get('target'):
                            prior=checkpoint(self.db.state,folder,row)
                            if prior is None and (row.get('partial_found') or row.get('done')) and not row.get('published_inode'):
                                raise SourceDenied('Saved partial unavailable. Check the original folder. No files replaced.')
                    if row.get('target') and row['target']!=ident and not (remap and prior is not None):
                        raise SourceDenied('Destination changed')
                    row['target']=ident
                    source=None
                    if not saved:
                        if row.get('resuming'):row['stage']='Reconnecting to the original drive'
                        source=channel(item,active)
                        row['reader_job']=getattr(source,'job',None)
                        row['release']='reading'
                        try:
                            fingerprint=hashlib.sha256()
                            positions={0,item['bytes']//2//item['sector']*item['sector'],item['bytes']-item['sector']}
                            if not row.get('fingerprint') or row.get('fingerprint_version')==2:
                                row['fingerprint_version']=2
                                positions.update((item['bytes']//item['sector']*j//8)*item['sector'] for j in (1,3,5,7))
                            for pos in sorted(positions):
                                try:block=source.read(pos,item['sector'])
                                except MediaReadError:
                                    if action!='image':raise
                                    source.check()
                                    block=b'error'
                                fingerprint.update(block)
                            token=fingerprint.hexdigest()
                            if row.get('fingerprint',token)!=token:
                                raise SourceDenied('Different drive. Previous output preserved.')
                            row['fingerprint']=token
                            with self.lock:self.save()
                        except Exception:
                            raise
                    last=beat=0
                    def authorized():
                        nonlocal last,beat
                        check()
                        now=time.monotonic()
                        if source is not None and now-beat>=15:
                            source.check()
                            beat=now
                        if now-last>=1:
                            with storage.directory(self.db,1,row.get('root','archive'),output) as (current,fd):
                                if current!=grant or not os.path.samestat(os.fstat(fd),os.fstat(folder)):
                                    raise SourceDenied('Destination changed')
                            last=now
                    authorized()
                    if action=='image':
                        row.update(total=item['bytes'],current_file='disk.img',source_path=item['model'],
                                   output_path='disk.img',file_number=1,file_count=1,file_size=item['bytes'])
                        fs=os.fstatvfs(folder)
                        reuse=0
                        if row.get('resuming'):
                            tmp=image_partial(row['job'])
                            for candidate in ('disk.img',tmp):
                                try:reuse=os.stat(candidate,dir_fd=folder,follow_symlinks=False).st_size;break
                                except FileNotFoundError:pass
                        with self.lock:
                            remaining=sum(max(0,r['total']-r['done']) for r in self.reserved.values()
                                          if r.get('root','archive')==row.get('root','archive'))
                            available=max(0,fs.f_bavail*fs.f_frsize-remaining)
                            if available<item['bytes']-reuse:
                                raise SourceDenied(f'This image needs {item["bytes"]-reuse:,} more bytes. {available:,} bytes are available after other images.')
                            self.reserved[row['job']]=row
                        try:
                            capture=unearth_capture if row.get('engine')=='unearth' else capture_read
                            read=capture(source,row,authorized,item['sector'])
                            if row.get('engine')=='unearth':
                                from . import recovery_data
                                segment=read
                                def read(pos,n):
                                    with recovery_data.storage(self.db,authorized):return segment(pos,n)
                            rescue=None
                            if row.get('engine')=='ddrescue':
                                from .managed_rescue import acquire
                                def rescue(fd):
                                    return acquire(self.db.state,source,item['sector'],fd,row,authorized,pacer,meter)
                            def prepare_publish(inode,digest):
                                # A restart just after rename must recognize our verified output.
                                with self.lock:
                                    row.update(published_inode=inode,digest=digest)
                                    self.save()
                            proof=verified_file(folder,'disk.img',item['bytes'],read,row,authorized,pacer,
                                                rescue=rescue,before_publish=prepare_publish)
                            with self.lock:self.save()
                            save_map(folder,row)
                        finally:
                            close_reader(row,source)
                            source=None
                        row.update(files=1,stage='Registering image')
                        engine=self.app.state.archives
                        j,image=engine.queue_register(1,row.get('root','archive'),output,'disk.img',dest or (item['model'] or 'Drive')[:40]+' '+row['job'][:10],[],item['sector'],verified=proof,capture=row)
                        row['image']=image
                        row['coverage']=dict(readable=item['bytes']-row['missing_bytes'],unreadable=row['missing_bytes'],sector=item['sector'])
                        if row.get('chain'):
                            row['stage']='Preparing recovery from the saved image'
                            self.handoff(row)
                    else:
                        row['stage']='Reading folders'
                        if saved:
                            engine=self.app.state.archives
                            context=engine._saved_reader(1,engine.image(1,saved),active)
                        else:
                            context=native_reader.ImageReader.authority(source,active)
                        with context as reader:
                            if saved:explorer.selected_inventory(reader,row['selection'])
                            else:reader.inventory()
                            row['stage']='Copying'
                            with (Path(self.db.state)/('transfer-'+row['job']+'.jsonl')).open('a') as log:
                                def report(record):
                                    log.write(json.dumps(record)+'\n')
                                transfer(reader,action=='recover',folder,row,authorized,pacer,report)
                        if not saved:row['release']='confirmed'
                        source=None
                    authorized()
            row.update(retry=False,finished=time.time())
            row['stage']=('Partial image. Unreadable sectors are filled with zeros. See disk.map.' if row.get('missing_bytes') else
                          'Incomplete. Some entries could not be read.' if row['skipped'] else
                          'Verified. Ready to browse.' if action=='image' else
                          'No recoverable entries found.' if action=='recover' and not row['files'] else 'Verified')
        except Exception as exc:
            if active():row.setdefault('errors',[]).append(str(exc) if isinstance(exc,(SourceDenied,storage.StorageDenied,ImportDenied)) else type(exc).__name__)
            detail='Stopped' if not active() else 'Incomplete'
            row['stage']=detail+'. '+(str(exc)[:180] if isinstance(exc,(SourceDenied,storage.StorageDenied,ImportDenied))
                                    else 'Check the drive, destination and free space. Existing files kept.')
            if row.get('image'):row['stage']='Image saved. Recovery could not start. Open the image to review.'
            if row.get('paused'):row['stage']='Paused'
            elif row.get('source_image') and not row.get('cancelled'):row['retry']=True
            elif row.get('medium') and not row.get('cancelled') and not row.get('image'):
                try:missing=not any(d['connection']==key for d in inventory())
                except SourceDenied:missing=True
                if isinstance(exc,ReaderUnavailable) and not row.get('paused'):
                    row.update(reader_retry=True,retry=True,stage='Waiting for the USB reader. Retrying automatically.')
                    if isinstance(exc,AuthorityReleaseUnconfirmed) and row.get('errors'):
                        row['errors'][-1]='The reader did not confirm the open request. Saved data kept.'
                elif self.halt.is_set() or missing:
                    row.update(resume=True,stage='Waiting for the original drive')
                else:row['retry']=True
        finally:
            if 'source' in locals() and source is not None:
                close_reader(row,source)
            restore_progress(self.db,row)
            if row.get('cancelled') and not row.get('image'):
                row['stage']={'confirmed':'Stopped, drive released','pending':'Stopped, checking drive release'}.get(row.get('release'),'Stopped')
            if row.get('release')=='pending' and not row.get('cancelled'):
                row['stage']+='. Checking drive release'
            with self.lock:
                self.waiting.pop(row['job'],None)
                with jobs.lock:
                    jobs.usb_active.discard(row['job'])
                    jobs.wake.set()
                row['running']=False
                self.active.pop(row['job'],None)
                self.reserved.pop(row['job'],None)
                if self.held.get(key)==row['job']:self.held.pop(key)
                self.save()


def close_reader(row,source):
    try:released=source.close() is True
    except Exception:released=False
    row['release']='confirmed' if released else 'pending'


def retry_index(engine,image):
    i=engine.image(1,image)
    if i['status']!='index interrupted':raise SourceDenied('Indexing is already active or complete')
    j,_=engine.queue_register(1,i['root_id'],decode(i['parts']),i['filename'],i['label'],json.loads(i['tags']),i['sector'])
    engine.submit(j)


def reconcile_deletions(engine):
    # Recover an interrupted rename. Never delete a replacement, even on retry.
    for journal in engine.db.state.glob("delete-image-*.json"):
        try:
            intent=json.loads(journal.read_text())
            i=engine.image(1,intent['id'])
            if i['status']!='deleted':
                if [i['root_id'],i['parts'],i['filename'],i['hash']]!=intent['target']:continue
                with engine._saved_folder(1,i) as folder:
                    temp=storage.component(intent['temp'])
                    try:st=os.stat(temp,dir_fd=folder,follow_symlinks=False)
                    except FileNotFoundError:
                        try:os.stat(i['filename'],dir_fd=folder,follow_symlinks=False)
                        except FileNotFoundError:
                            with engine.db.connect() as conn:
                                conn.execute("UPDATE images SET status='deleted',device=NULL,inode=NULL WHERE id=? AND status=?",
                                             (i['id'],intent['status']))
                    else:
                        if not stat.S_ISREG(st.st_mode) or st.st_ino!=intent['inode']:continue
                        rename_exclusive(folder,temp,folder,i['filename'])
            journal.unlink()
        except (OSError,ValueError,KeyError,storage.StorageDenied,ImportDenied):continue


def deletion_proof(engine,image):
    with engine._saved_folder(1,image) as parent:
        with os.fdopen(engine._regular(parent,image['filename'],(image['device'],image['inode'])),'rb') as f:
            before=publication_stamp(f.fileno())
            if (before[2]!=image['size'] or not image['hash'] or
                hashlib.file_digest(f,'sha256').hexdigest()!=image['hash'] or publication_stamp(f.fileno())!=before):
                raise ImportDenied('Image content changed. Refresh or verify the saved image first.')
            return before


def image_action(engine,image_id,action):
    """Retain history and recovery records. Only the exact registered name may be removed."""
    db=engine.db
    image=engine.image(1,image_id)
    status=image['status']
    if action=='delete' and status=='deleted':return
    if action=='restore' and status.startswith('unlisted:'):
        target=status.split(':',1)[1]
    elif action=='remove' and status in ('registered','complete','partial','index interrupted'):
        target='unlisted:'+status
    elif action=='delete' and status in ('registered','complete','partial'):
        target='deleted'
    else:raise ImportDenied('Refresh the library and select a finished image.')
    if action=='delete':
        proof=deletion_proof(engine,image)
        journal=db.state/('delete-image-'+uuid.uuid4().hex+'.json')
    with db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute("""SELECT 1 FROM jobs j JOIN archive_tasks a ON j.id=a.job_id
                 WHERE a.image_id=? AND j.state IN ('running','queued','paused')""",(image_id,)).fetchone():
            raise ImportDenied('This image is in use. Finish the job before removing it.')
        storage.require_grant_snapshot(conn,1,image['root_id'],image['root_identity'])
        if conn.execute('UPDATE images SET status=? WHERE user_id=1 AND id=? AND status=?',
                        (target,image_id,status)).rowcount!=1:
            raise ImportDenied('Image changed. Refresh the library.')
        if action!='delete':return
        conn.execute('UPDATE images SET device=NULL,inode=NULL WHERE id=?',(image_id,))
        name=storage.component(image['filename'])
        if not name.lower().endswith(('.img','.raw','.dd')):
            raise ImportDenied('Image filename changed.')
        try:
            with engine._saved_folder(1,image) as parent:
                fd=engine._regular(parent,name,(image['device'],image['inode']))
                try:
                    stamp=publication_stamp(fd)
                    if stamp!=proof:raise ImportDenied('Image changed during verification.')
                    # Never unlink a replacement at the selected pathname.
                    temp='.xel-remove-'+uuid.uuid4().hex
                    with journal.open('x') as out:
                        json.dump(dict(id=image_id,status=status,temp=temp,inode=stamp[1],
                                  target=[image['root_id'],image['parts'],name,image['hash']]),out)
                        out.flush()
                        os.fsync(out.fileno())
                    rename_exclusive(parent,name,parent,temp)
                    try:
                        st=os.stat(temp,dir_fd=parent,follow_symlinks=False)
                        if (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=stamp[:4] or st.st_nlink!=1:
                            raise ImportDenied('Image changed. Original content preserved.')
                        os.unlink(temp,dir_fd=parent)
                    except Exception:
                        rename_exclusive(parent,temp,parent,name)
                        raise
                finally:os.close(fd)
        except OSError as exc:
            raise ImportDenied('Unable to delete image. Check the file and storage access.') from exc
    journal.unlink(missing_ok=True)


def routes(app,db,administrator,mode="C"):
    app.state.usb_method=mode
    @app.post('/api/library/{image_id}/{action}')
    def manage_listing(request:Request,image_id:str,action:str):
        usb=owner(request)
        with usb.lock:
            if any(r.get('source_image')==image_id and (r['running'] or r.get('paused')) for r in usb.history):
                raise SourceDenied('Finish copying from this image first.')
            ws=app.state.recovery
            with ws.lock,app.state.jobs.lock:
                if image_id in app.state.jobs.preview_images or any(j.source==image_id for j in ws.active.values()):
                    raise SourceDenied('Finish using this image before removing it.')
                if image_id in ws.removing:raise SourceDenied('Image maintenance in progress.')
                ws.removing.add(image_id)
                usb.removing=ws.removing
        try:image_action(app.state.archives,image_id,action)
        finally:
            with ws.lock:ws.removing.discard(image_id)
        return {'ok':True}

    @app.get('/api/unlisted')
    def unlisted(request:Request):
        owner(request)
        with db.connect() as conn:
            return [dict(row) for row in conn.execute(
                "SELECT id,label,size FROM images WHERE user_id=1 AND status LIKE 'unlisted:%' ORDER BY created DESC")]

    def owner(request):
        if administrator(request)!=1:raise SourceDenied('Use the installer account')
        return app.state.usb

    # Inventory travels over the existing local controller poll. Only the
    # controller can publish it. The browser requests a name, never a path.
    inventory_state=dict(pools=[],time=0,message='')
    waiting={}
    sync_lock=threading.Lock()

    @app.post('/api/storage-sync')
    async def inventory_update(request:Request):
        body=await request.body()
        try:key=Path('/tls/server.key').read_bytes()
        except OSError:raise SourceDenied('Storage controller unavailable.')
        mac=hmac.digest(key,body,'sha256').hex()
        if not hmac.compare_digest(mac,request.headers.get('x-xel-inventory','')):
            raise SourceDenied('Unknown storage controller')
        payload=json.loads(body)
        with sync_lock:
            inventory_state.update(payload)
            if "resources" in payload:app.state.vm_state=payload["resources"]
            if waiting and waiting['id']==payload.get('finished'):waiting.clear()
            return dict(waiting)

    @app.get('/api/storage-pools')
    def pool_list(request:Request):
        owner(request)
        with sync_lock:
            return dict(inventory_state,pending=waiting.get('pool'))

    @app.post('/api/storage-pools')
    def connect(request:Request,payload:dict):
        owner(request)
        pool=payload.get('pool')
        with sync_lock:
            if not any(rec['name']==pool and rec['status']=='ONLINE' for rec in inventory_state['pools']):
                raise SourceDenied('Pool unavailable. Scan again.')
            if waiting and waiting['pool']!=pool:raise SourceDenied('A pool is already connecting.')
            waiting.update(pool=pool,id=uuid.uuid4().hex)
            inventory_state.update(message='Waiting for the local controller.')
            return dict(waiting)

    @app.get('/api/storage-access')
    def access(request:Request):
        owner(request)
        result=[]
        for key,label in locations().items():
            try:
                with storage.directory(db,1,key,[]) as (_,folder):
                    if os.access('.',os.W_OK|os.R_OK|os.X_OK,dir_fd=folder):result.append(label)
            except (storage.StorageDenied,OSError):pass
        return dict(writable=result)

    @app.get('/api/usb/report/{job}')
    def manifest(request:Request,job:str):
        from fastapi.responses import FileResponse
        from fastapi import HTTPException
        usb=owner(request)
        if (len(job)!=32 or not all(c in '0123456789abcdef' for c in job)
                or not any(r['job']==job for r in usb.history)):
            raise HTTPException(404,'Unknown transfer')
        path=Path(db.state)/('transfer-'+job+'.jsonl')
        if not path.is_file() or path.is_symlink():raise HTTPException(404,'No files have been verified yet.')
        return FileResponse(path,filename='Xel-'+job+'.jsonl',media_type='application/x-ndjson')

    @app.get('/api/usb')
    def overview(request:Request):
        usb=owner(request)
        error=''
        connected=True
        status={'providers':{}}
        enabled=True
        try:
            if mode=="D+":
                status=combined_status() if os.getenv('XEL_COMBINED') else c_authority.admin_status()
                if status.get('providers'):connected=any(v!='offline' for v in status['providers'].values())
                enabled=status.get("enabled",True)
                items=status["sources"]
                error=". ".join(status.get("errors",[])) if enabled or os.getenv('XEL_COMBINED') else "USB access is off. Turn it on in Settings."
            else:items=inventory()
        except (SourceDenied,OSError,KeyError,ValueError) as exc:
            items=[]
            connected=False
            why=str(exc) if isinstance(exc,SourceDenied) else {
                FileNotFoundError:"USB socket missing",ConnectionRefusedError:"USB helper stopped",
                TimeoutError:"USB helper did not answer",PermissionError:"USB socket permission denied"
            }.get(type(exc),type(exc).__name__)
            error=why+". Reconnecting automatically. Saved images remain available."
        destinations=[]
        quotas=json.loads(os.environ.get('XEL_QUOTAS','{}'))
        for key,label in locations().items():
            try:
                with storage.directory(db,1,key,[]) as (_,folder):
                    fs=os.fstatvfs(folder)
                    available=fs.f_bavail*fs.f_frsize
                    capacity=fs.f_blocks*fs.f_frsize
                    access='Read and write' if os.access('.',os.W_OK|os.R_OK|os.X_OK,dir_fd=folder) else 'Permission denied'
                    if access!='Read and write':available=None
            except (storage.StorageDenied,OSError) as exc:
                available=capacity=None
                access='Unavailable. Check the dataset and its permissions.'
            destinations.append(dict(id=key,label=label,free=available,capacity=capacity,access=access,quota=quotas.get(key)))
        free=destinations[0]['free']
        combined=os.getenv('XEL_COMBINED')
        if not combined:items=[dict(item,provider=mode) for item in items]
        items=usb.describe(items)
        with usb.lock:
            return dict(combined=bool(combined),reader_vm=json.loads(combined) if combined else None,
                        smb=os.getenv('XEL_SMB_STATUS','') if mode=='C' else '',
                        providers=status['providers'] if combined else {},transfer_history=usb.history_snapshot(),connected=connected,destinations=destinations,history=list(usb.controls.values()),method=mode,enabled=enabled,devices=items,error=error,free=free,jobs=[dict(r) for r in usb.history])

    @app.post('/api/usb')
    def operate(request:Request,payload:dict):
        usb=owner(request)
        key=payload.get('connection')
        action=payload.get('action')
        receipt=None
        if action=='lookup':
            with usb.lock:
                for r in usb.history:
                    if payload.get('requestId') and r.get('request_id')==payload['requestId']:return dict(job=r['job'])
            return {}
        if action in ('image','copy','recover') and 'requestId' in payload:
            token=payload['requestId']
            if not isinstance(token,str) or len(token)!=32 or not token.isalnum():raise ValueError('Invalid request ID.')
            receipt=token,hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            with usb.lock:
                prior=usb.submitted(receipt)
                if prior:return dict(job=prior)
        if action=='retry-handoff':
            with usb.lock:
                row=next((r for r in usb.history if r['job']==payload.get('job')),None)
                if not row or row.get('running') or not row.get('chain') or not row.get('image'):
                    raise SourceDenied('Choose a saved image with a recovery handoff.')
                if row.get('recovery_job'):return dict(job=row['recovery_job'])
                if row['job'] in usb.handoffs:raise SourceDenied('Recovery is already starting.')
                usb.handoffs.add(row['job'])
            try:
                follow=usb.handoff(row)
                row['stage']='Image saved. Recovery submitted.'
                return dict(job=follow)
            finally:
                with usb.lock:
                    usb.handoffs.discard(row['job'])
                    usb.save()
        if action=='transfer-history':return usb.edit_history(payload.get('ids'),payload.get('undo'))
        if action=='repair' and os.getenv('XEL_COMBINED'):
            # Reconnect only the requested endpoint. Never interrupt the other reader.
            result=overview(request)
            provider=payload.get('provider')
            if not provider and 'offline' in result['providers'].values():raise SourceDenied(result['error'])
            if result['providers'].get(provider)=='offline':
                raise SourceDenied('Still reconnecting to '+provider+'. Choose setup option 1 if it stays offline.')
            return result
        if action=='repair':
            with usb.lock:
                if usb.active or usb.held or usb.views:raise SourceDenied('USB is in use. Existing jobs will continue.')
            for _ in range(12):
                result=overview(request)
                if result["connected"]:return result
                time.sleep(1)
            raise SourceDenied(result["error"]+" Run setup and choose 1, Check and repair.")
        root=payload.get('root','archive')
        if not isinstance(root,str) or root not in locations():raise ValueError('Select a configured import location.')
        bookmarks=usb.locations if root=='archive' else usb.locations.with_name(root+'.json')
        parts=payload.get('parts',[])
        if not isinstance(parts,list):raise ValueError('Choose a folder')
        for p in parts:storage.component(p)
        if action in ('label','block','unblock','release','revoke','reopen'):
            usb.change(key,action,payload.get('label'))
            return {}
        if action=='helper' and mode=='D+' and type(payload.get("enabled")) is bool:
            try:return c_authority.admin_status(enabled=payload['enabled'])
            except (OSError,ValueError,SourceDenied):
                raise SourceDenied('USB setting unchanged. Finish active reads and check the helper.')
        if action=='retry-index':
            retry_index(app.state.archives,payload.get('image'))
            return {}
        if action in ('stop','pause','resume','first'):
            with usb.lock:
                row=next((r for r in usb.history if r['job']==payload.get('job') and r['connection']==key),None)
                if not row:raise SourceDenied('Unknown transfer')
                if action=='first':
                    if row['job'] in usb.waiting:usb.waiting[row['job']]=(-1,time.monotonic())
                    return {}
                if action!='resume':
                    if not row['running'] and (action=='pause' or not any(row.get(k) for k in ('resume','paused','retry'))):
                        return {}
                    if row.get('image'):return {}
                    row.update(paused=action=='pause',cancelled=action=='stop',resume=False)
                    if row['running']:
                        row['stage']='Stopping' if action=='stop' else 'Pausing'
                        usb.active[row['job']][1].set()
                    elif row['cancelled']:row.update(stage='Stopped',retry=False)
                    usb.save()
                    return {}
                if not (row.get('paused') or row.get('retry') or row.get('resume') or
                        (row.get('cancelled') and resumable_image(row) and row.get('partial_found'))):
                    raise SourceDenied('No interrupted transfer')
            if row['action']=='image' and row.get('medium'):
                candidates=[d for d in inventory() if d['eligible'] and d['read_only'] and
                            d.get('medium')==row['medium']]
                exact=[d for d in candidates if d['connection']==key]
                if not exact and len(candidates)!=1:
                    raise SourceDenied('Reconnect the original drive to the same USB port and resume this image.')
                item=(exact or candidates)[0]
            elif row.get('source_image'):item=explorer.image_item(app.state.archives,row['source_image'])
            else:item=device(key)
            return dict(job=usb.start(item,row['action'],row['parts'],previous=row))
        if action in ('save-location','forget-location','locations'):
            with usb.lock:
                saved=json.loads(bookmarks.read_text()) if bookmarks.exists() else []
                if action=='save-location':
                    with storage.directory(db,1,root,parts):pass
                    if parts not in saved:saved.append(parts)
                if action=='forget-location' and parts in saved:saved.remove(parts)
                if action!='locations':
                    tmp=bookmarks.with_suffix('.tmp')
                    tmp.write_text(json.dumps(saved))
                    tmp.replace(bookmarks)
            return dict(saved=saved)
        if action=='folders':
            with storage.directory(db,1,root,parts) as (grant,folder):
                prefix=locations()[root]
                fs=os.fstatvfs(folder)
                return dict(names=storage.list_folders(db,1,root,parts),prefix=prefix,free=fs.f_bavail*fs.f_frsize)
        if action=='mkdir':
            storage.create_folder(db,1,root,parts,payload.get('name'))
            return {}
        image_id=payload.get('image')
        destination=payload.get('destination')
        if image_id is not None:
            if action not in ('browse','preview','copy') or destination is not None:
                raise SourceDenied('Select a single source.')
            if not isinstance(image_id,str) or not image_id:raise SourceDenied('Choose a saved image.')
            if action=='copy':item=explorer.image_item(app.state.archives,image_id)
        elif destination is not None:
            if action not in ('browse','preview') or not isinstance(destination,str) or destination not in locations():
                raise SourceDenied('Choose a configured destination.')
        else:item=device(key)
        if action in ('browse','deleted','preview'):
            query=str(payload.get('query','')).strip().casefold()
            page=payload.get('page',0)
            if type(page)!=int or page<0:raise ValueError('Invalid page')
            if destination is not None:
                return explorer.destination(db,destination,parts,page,query,action=='preview',payload.get('offset',0))
            # Reuse connections, never snapshots. Each authorization still
            # checks the current database, named path and image identity.
            with (db.worker_connections(),
                  inventory_pages.browse_budget(lambda: performance.overlap_available(db)),
                  (explorer.view(app,image_id) if image_id else usb.view(item)) as reader):
                if action=='deleted' or query:reader.inventory()
                else:
                    path=parts[:-1] if action=='preview' else parts
                    reader.inventory(path)
                    if path and (not reader.volumes or reader.volumes[0].status!='readable'):
                        raise SourceDenied(reader.volumes[0].reason if reader.volumes else 'Volume unavailable.')
                if action=='preview':
                    if len(parts)<2:raise ValueError('Choose a file.')
                    offset=payload.get('offset',0)
                    if type(offset)!=int or offset<0:raise ValueError('Choose a valid offset.')
                    selected=next((e for v,e in entries(reader,False) if [v,*e.path]==parts and e.kind=='file'),None)
                    if not selected or offset>selected.size:raise SourceDenied('File unavailable.')
                    n=min(65536,selected.size-offset)
                    content=reader.read(parts[0],tuple(parts[1:]),offset,n) if n else b''
                    import base64
                    return dict(size=selected.size,content=base64.b64encode(content).decode())
                if action=='deleted':
                    reader.direct_channel=reader.fd
                    reader.deleted_inventory()
                rows=[]
                count=0
                opened=None
                if action=='browse' and not parts and not query and payload.get('openFirst') is True:
                    readable=[v.id for v in reader.volumes if v.status=='readable']
                    if len(readable)==1:opened=parts=readable
                for vol,e in entries(reader,action=='deleted'):
                    path=[vol,*e.path]
                    if query:
                        if path[:len(parts)]!=parts or query not in '/'.join(path).casefold():continue
                    elif action=='browse' and path[:-1]!=parts:continue
                    if count>=page*100:rows.append(dict(path=path,kind=e.kind,size=e.size))
                    count+=1
                    if len(rows)>100:break
                if action=='browse' and not parts and not query:
                    rows=[dict(path=[v.id],kind='directory' if v.status=='readable' else 'unreadable',
                               size=v.size) for v in reader.volumes]
                if action=='browse' and not parts and not query:
                    for vol,r in zip(reader.volumes,rows):
                        r['reason']=vol.reason if vol.status!='readable' else ''
                        r['filesystem']=vol.filesystem
                    p=page*100
                    return dict(rows=rows[p:p+100],more=len(rows)>p+100)
                result=dict(rows=rows[:100],more=len(rows)>100)
                if opened:result['opened']=opened
                return result
        if action not in ('copy','image','recover'):raise ValueError('Unknown action')
        with storage.directory(db,1,root,parts):pass
        selection=payload.get('selection',[])
        if not isinstance(selection,list):raise ValueError('Select files or folders')
        for path in selection:
            if not isinstance(path,list) or not path or not all(isinstance(n,str) for n in path):raise ValueError('Invalid selection')
        if image_id and (not selection or 'folder' not in payload):
            raise SourceDenied('Choose files and a destination.')
        when=payload.get('when',0)
        if type(when)!=int:raise ValueError('Invalid scheduled time')
        retries=payload.get('retries',1)
        if type(retries)!=int or retries<0:raise ValueError('Enter a nonnegative retry count.')
        engine=payload.get('engine','xel')
        if engine not in ('xel','ddrescue','unearth'):raise ValueError('Choose an imaging engine.')
        layout=None
        if 'folder' in payload:
            name=payload['folder']
            if not isinstance(name,str):raise ValueError('Invalid folder name.')
            name=name.strip()
            if name:storage.component(name)
            with storage.directory(db,1,root,parts) as (grant,parent):
                if name:
                    try:os.stat(name,dir_fd=parent,follow_symlinks=False)
                    except FileNotFoundError:pass
                    else:raise ValueError('Folder already exists. Choose it or use a new name.')
                elif action=='image':image_space(parent)
                layout=dict(folder=name,direct=payload.get('direct') is True,
                            parent=os.fstat(parent).st_ino,grant=grant)
        return dict(job=usb.start(item,action,parts,selection,when,retries=retries,engine=engine,root=root,
                                  layout=layout,receipt=receipt,chain=action=='image' and payload.get('chain') is True))


def diagnostic_snapshot(report,usb,mode):
    """Report only aggregate metrics and known enums, never labels, paths or keys."""
    try:
        if os.getenv('XEL_COMBINED'):
            status=combined_status()
            providers=status['providers']
            report['mode']='Combined'
        else:
            status=c_authority.admin_status()
            normal=status.get('state') in ('disposable-qualification','docker-hotplug')
            providers={mode:('offline' if not normal else 'off' if not status.get('enabled',True)
                             else 'busy' if status.get('busy') else 'ready')}
    except (OSError,ValueError,SourceDenied):
        status,providers={},{mode:'offline'}
    with usb.lock:
        rows=[r.copy() for r in usb.history]
    protected=sum(1 for r in status.get('sources',[]) if r.get('eligible') and r.get('read_only'))
    counts=report['job_counts']
    metrics=[]
    for r in rows:
        stage=('queued' if r.get('stage') in ('Queued','Scheduled') else 'running') if r['running'] else (
            'cancelled' if r.get('cancelled') else 'interrupted' if r.get('resume') or r.get('paused') else
            'failed' if r.get('errors') or r.get('retry') else 'completed')
        counts[stage]+=1
        if stage=='running':providers[r.get('provider') or mode]='busy' if providers.get(r.get('provider') or mode)!='offline' else 'offline'
        if r['running'] or (not metrics and not any(entry['running'] for entry in rows)):
            safe={k:r[k] for k in ('action','provider','engine','average','done','total','timings','release') if k in r}
            safe.update(state=stage,current_bytes_s=r.get('speed') if stage=='running' and time.time()-r.get('updated',0)<4 else None)
            metrics.append(safe)
    links=[dict(mbps=float(d['link_mbps']) if str(d.get('link_mbps')).replace('.','',1).isdigit() else None,
                driver=d.get('driver') if d.get('driver') in ('usb-storage','uas') else None) for d in status.get('sources',[])]
    detail=', '.join(f'{key} {state}' for key,state in providers.items())
    live=any(v in ('ready','busy') for v in providers.values())
    report.update(providers=providers,usb_links=links,transfers=metrics,
                  shared_speed_mib_s=performance.settings(usb.db)['rate_mib'],
                  native_live_engines_enabled=live,reviewed_native_import=detail,reviewed_native_imaging=detail,
                  source_access=dict(physical_approved_ports=None,physical_protection=f'{protected} protected drives',
                                     inventory=dict(authority=dict(state=detail))),
                  activation=dict(state=detail,note='Managed USB',requested=live,effective=live,checks=[]),
                  target_qualification=dict(decision='Managed',methods=providers,note='Live reader status',checks=[]))
    report['issues']=[i for i in report['issues'] if i['code'] not in ('HARDWARE_ADAPTER_BLOCKED','HELPER_UNAVAILABLE')]
    report['setup_steps']=report['setup_steps'][:-1]
    report['setup_steps'][0].update(detail=detail,status='Ready' if live else 'Review')
    report['setup_steps'][1].update(title='Web UI',detail='Direct managed access over HTTPS.')
