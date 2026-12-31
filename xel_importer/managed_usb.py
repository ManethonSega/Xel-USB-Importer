"""Operator workflows for the managed TrueNAS guest. Never open a device path here."""
from contextlib import contextmanager
import hashlib
import json
import os
import threading
import time
import uuid
from pathlib import Path

from fastapi import Request
from . import c_authority, storage, native_reader, performance
from .c_client import ManagedObservation, QualificationReader
from .devices import SourceDenied
from .importer import rename_exclusive

CHUNK=1024**2


def inventory():
    try:
        state=c_authority.admin_status()
        if state['state']=='disposable-qualification':
            return state['sources']
    except (OSError,ValueError,KeyError):
        pass
    raise SourceDenied('USB service unavailable. Leave original drives disconnected.')


def device(key):
    for item in inventory():
        if item['connection']==key and item['eligible'] and item['read_only']:
            return item
    raise SourceDenied('Drive disconnected, in use or not write-protected. Refresh drives.')


def channel(item,active):
    record=ManagedObservation(item['bytes'],item['sector'],item['observation'])
    return QualificationReader(record,uuid.uuid4().hex,1,'managed-read',
                               lambda _:active(),expected_connection=item['connection'])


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


def verified_file(folder,name,size,read,row,check,pacer=None):
    """Stream, flush, read back and atomically publish without replacing a file."""
    storage.component(name)
    if not 0<=size<2**63:raise SourceDenied('Invalid file size')
    tmp='.xel-'+uuid.uuid4().hex+'.partial'
    fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_RDWR,0o600,dir_fd=folder)
    digest=hashlib.sha256()
    try:
        for offset in range(0,size,CHUNK):
            check()
            count=min(size-offset,CHUNK)
            data=read(offset,count)
            if len(data)!=count:raise SourceDenied('Incomplete read. Partial output retained.')
            if pacer:pacer.wait(count,check)
            digest.update(data)
            view=memoryview(data)
            while view:
                n=os.write(fd,view)
                if not n:raise OSError('Short write')
                view=view[n:]
            row['done']+=count
        os.fsync(fd)
        row['stage']='Verifying'
        actual=hashlib.sha256()
        for offset in range(0,size,CHUNK):
            check()
            actual.update(os.pread(fd,min(size-offset,CHUNK),offset))
        check()
        if (os.fstat(fd).st_size!=size or actual.digest()!=digest.digest() or
                not os.path.samestat(os.fstat(fd),os.stat(tmp,dir_fd=folder,follow_symlinks=False))):
            raise SourceDenied('Verification failed. Partial output retained.')
        rename_exclusive(folder,tmp,folder,name)
        row.update(digest=actual.hexdigest(),stage='Copying')
    finally:os.close(fd)


def entries(reader,recover):
    for volume in reader.volumes:
        if recover:
            values=reader.deleted.get(volume.id,())
        else:
            if volume.status!='readable':continue
            values=volume.entries
        for entry in values:
            yield volume.id,entry


def transfer(reader,recover,folder,row,check,pacer=None):
    if recover:
        reader.direct_channel=reader.fd
        reader.deleted_inventory()
    rejected=sum(1 for v in reader.volumes if v.status!='readable' and v.id not in reader.deleted)
    row.update(total=sum(e.size for _,e in entries(reader,recover)
                         if e.kind in ('file','deleted')),skipped=rejected)
    if not reader.volumes:raise SourceDenied('No supported volumes found. Try a complete image.')
    for volume in reader.volumes:
        if volume.status=='readable':
            with descend(folder,[volume.id]):pass
    for volume,e in entries(reader,recover):
        check()
        if not e.path:continue
        if e.kind in ('directory','dir'):
            with descend(folder,[volume,*e.path]):pass
            continue
        if e.kind!=('deleted' if recover else 'file'):
            row['skipped']+=1
            continue
        with descend(folder,[volume,*e.path[:-1]]) as dest:
            def read(offset,n):
                return reader.read(volume,e.path,offset,n,deleted=recover,attribute_id=e.attribute_id)
            name=e.path[-1]
            if recover:name=str(e.inode)+'-'+name
            verified_file(dest,name,e.size,read,row,check,pacer)
            row['files']+=1


class Workspace:
    def __init__(self,db,app):
        self.db=db
        self.app=app
        self.lock=threading.Lock()
        self.active={}
        self.waiting={}
        self.history=[]
        self.halt=threading.Event()
        self.path=Path(db.state)/'usb-jobs.json'
        if self.path.is_file():
            self.history=json.loads(self.path.read_text())
            for row in self.history:
                if row['running']:row.update(stage='Interrupted. Check partial output.',running=False)

    def save(self):
        temp=self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(self.history))
        temp.replace(self.path)

    def stop(self):
        self.halt.set()
        with self.lock:threads=[t for t,event in self.active.values()]
        for t in threads:t.join(12)

    def start(self,item,action,parts):
        key=item['connection']
        event=threading.Event()
        job=uuid.uuid4().hex
        priority=performance.settings(self.db)['priority']
        row=dict(job=job,connection=key,action=action,model=item['model'],stage='Queued',priority=priority,
                 running=True,done=0,total=0,files=0,skipped=0,folder='',started=int(time.time()))
        with self.lock:
            if self.halt.is_set() or key in self.active:
                raise SourceDenied('This drive is busy.')
            if len(self.active)>=4:raise SourceDenied('All four USB ports are busy.')
            task=threading.Thread(target=self.run,args=(item,row,parts,event),daemon=True)
            self.active[key]=(task,event)
            self.waiting[job]=({'high':0,'normal':1,'background':2}[priority],time.monotonic())
            self.history=[row]+self.history[:199]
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
            def check():
                if not active():raise SourceDenied('Stopped. Existing files kept.')
            while True:
                check()
                with self.lock,jobs.lock:
                    slots=performance.settings(self.db)['slots']
                    busy=len(jobs.active)+len(jobs.usb_active)+int(jobs.preview_active)
                    if busy<slots and min(self.waiting,key=self.waiting.get)==row['job']:
                        self.waiting.pop(row['job'])
                        jobs.usb_active.add(row['job'])
                        break
                event.wait(.25)
            dest=time.strftime('Xel-%Y%m%d-%H%M%S-')+row['job'][:10]
            row.update(stage='Copying',folder='/'.join([*parts,dest]))
            with storage.directory(self.db,1,'archive',parts) as (grant,parent):
                os.mkdir(dest,0o700,dir_fd=parent)
                with storage.directory(self.db,1,'archive',[*parts,dest]) as (snapshot,folder):
                    if snapshot!=grant:raise SourceDenied('Destination changed')
                    last=beat=0
                    source=None
                    def authorized():
                        nonlocal last,beat
                        check()
                        now=time.monotonic()
                        if source is not None and now-beat>=15:
                            source.check()
                            beat=now
                        if now-last>=1:
                            with storage.directory(self.db,1,'archive',[*parts,dest]) as (current,fd):
                                if current!=grant or not os.path.samestat(os.fstat(fd),os.fstat(folder)):
                                    raise SourceDenied('Destination changed')
                            last=now
                    authorized()
                    if action=='image':
                        row['total']=item['bytes']
                        fs=os.fstatvfs(folder)
                        if fs.f_bavail*fs.f_frsize<item['bytes']:
                            raise SourceDenied('The selected folder has insufficient free space.')
                        source=channel(item,active)
                        try:
                            verified_file(folder,'disk.img',item['bytes'],source.read,row,authorized,pacer)
                        finally:
                            if not source.close():raise SourceDenied('Drive release could not be confirmed')
                        source=None
                        row.update(files=1,stage='Registering image')
                        engine=self.app.state.archives
                        j,image=engine.queue_register(1,'archive',[*parts,dest],'disk.img',dest,[],item['sector'])
                        engine.submit(j)
                        row['image']=image
                    else:
                        row['stage']='Reading folders'
                        source=channel(item,active)
                        with native_reader.ImageReader.authority(source,active) as reader:
                            reader.inventory()
                            row['stage']='Copying'
                            transfer(reader,action=='recover',folder,row,authorized,pacer)
                        source=None
                    authorized()
            row['stage']=('Incomplete. Some entries could not be read.' if row['skipped'] else
                          'Verified. Indexing in Image library.' if action=='image' else
                          'No recoverable entries found.' if action=='recover' and not row['files'] else 'Verified')
        except Exception as exc:
            detail='Stopped' if not active() else 'Incomplete'
            row['stage']=detail+'. '+(str(exc)[:180] if isinstance(exc,(SourceDenied,storage.StorageDenied))
                                    else 'Check the drive, destination and free space. Existing files kept.')
        finally:
            with self.lock:
                self.waiting.pop(row['job'],None)
                with jobs.lock:
                    jobs.usb_active.discard(row['job'])
                    jobs.wake.set()
                row['running']=False
                self.active.pop(key,None)
                self.save()


def routes(app,db,administrator):
    def owner(request):
        if administrator(request)!=1:raise SourceDenied('Use the installer account')
        return app.state.usb

    @app.get('/api/usb')
    def overview(request:Request):
        usb=owner(request)
        error=''
        try:items=inventory()
        except SourceDenied as exc:items=[];error=str(exc)
        try:
            with storage.directory(db,1,'archive',[]) as (_,folder):
                fs=os.fstatvfs(folder)
                free=fs.f_bavail*fs.f_frsize
        except (storage.StorageDenied,OSError):free=None
        with usb.lock:
            return dict(devices=items,error=error,free=free,jobs=[dict(r) for r in usb.history])

    @app.post('/api/usb')
    def operate(request:Request,payload:dict):
        usb=owner(request)
        key=payload.get('connection')
        action=payload.get('action')
        parts=payload.get('parts',[])
        if not isinstance(parts,list) or len(parts)>256:raise ValueError('Choose a folder')
        for p in parts:storage.component(p)
        if action=='stop':
            with usb.lock:
                if key in usb.active and any(r['job']==payload.get('job') and r['connection']==key
                                             and r['running'] for r in usb.history):
                    usb.active[key][1].set()
            return {}
        if action=='folders':
            return dict(names=storage.list_folders(db,1,'archive',parts))
        if action=='mkdir':
            storage.create_folder(db,1,'archive',parts,payload.get('name'))
            return {}
        item=device(key)
        if action in ('browse','deleted'):
            page=payload.get('page',0)
            if type(page)!=int or page<0:raise ValueError('Invalid page')
            with native_reader.ImageReader.authority(channel(item,lambda:True),lambda:True) as reader:
                reader.inventory()
                if action=='deleted':
                    reader.direct_channel=reader.fd
                    reader.deleted_inventory()
                rows=[]
                count=0
                for vol,e in entries(reader,action=='deleted'):
                    path=[vol,*e.path]
                    if action=='browse' and path[:-1]!=parts:continue
                    if count>=page*100:rows.append(dict(path=path,kind=e.kind,size=e.size))
                    count+=1
                    if len(rows)>100:break
                if action=='browse' and not parts:
                    rows=[dict(path=[v.id],kind='directory' if v.status=='readable' else 'unreadable',
                               size=v.size) for v in reader.volumes]
                return dict(rows=rows[:100],more=len(rows)>100)
        if action not in ('copy','image','recover'):raise ValueError('Unknown action')
        with storage.directory(db,1,'archive',parts):pass
        return dict(job=usb.start(item,action,parts))
