"""One managed recovery workspace. All source ranges and targets are resolved server-side."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict
import base64
import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid

from fastapi import Request
from . import managed_usb as usb, native_reader as nr, native_recovery, performance
from . import recovery_scan as scan, storage, unearth_recovery, verified_image
from .devices import SourceDenied
from .importer import ImportDenied

SCHEMA = """
CREATE TABLE IF NOT EXISTS recovery_runs_r5(
 id TEXT PRIMARY KEY, source TEXT NOT NULL, binding TEXT NOT NULL, mode TEXT NOT NULL,
 created REAL NOT NULL, name TEXT, selection TEXT DEFAULT '[]', query TEXT DEFAULT '',
 status TEXT NOT NULL, checkpoint TEXT);
CREATE INDEX IF NOT EXISTS recovery_source_r5 ON recovery_runs_r5(source,created);
CREATE TABLE IF NOT EXISTS recovery_items_r5(
 seq INTEGER PRIMARY KEY, run TEXT NOT NULL, key TEXT NOT NULL, path TEXT NOT NULL,
 entry TEXT NOT NULL, payload BLOB, UNIQUE(run,key));
CREATE INDEX IF NOT EXISTS recovery_order_r5 ON recovery_items_r5(run,seq);
"""
PAGE = 150


def summary(error):
    if isinstance(error,(ImportDenied, SourceDenied, storage.StorageDenied, ValueError)):
        return str(error)
    if isinstance(error,OSError):
        return error.strerror or 'Storage unavailable'
    return 'Operation interrupted. Check the source, destination and available space.'


def public(row):
    e=json.loads(row['entry'])
    return dict(id=row['key'],path=e['path'],name=e['path'][-1],size=e['bytes'],
                methods=e['methods'],note=e['note'])


class Workspace:
    def __init__(self, app):
        self.app=app
        self.db=app.state.db
        self.engine=app.state.archives
        self.jobs=app.state.jobs
        self.lock=threading.RLock()
        self.active={}
        self.removing=set()
        self.closing=False
        with self.db.connect() as c:
            c.executescript(SCHEMA)

    def shutdown(self):
        with self.lock:
            self.closing=True
            tasks=list(self.active.values())
        for task in tasks:task.cancel.set()
        for task in tasks:task.join()

    def source(self, p):
        image=p.get('image')
        if isinstance(image,str) and image:
            record=self.engine.image(1,image)
            self.engine._check_saved(1,record)
            with self.engine._file(1,record) as fd:
                stamp=list(usb.publication_stamp(fd)[:5])
            return image,dict(self.engine._saved_binding(record),stamp=stamp)
        drive=usb.device(p.get('connection'))
        self.app.state.usb.available(drive)
        return 'usb:'+drive['connection'],{k:drive[k] for k in ('connection','bytes','sector','observation')}

    def resolve(self, run):
        if not isinstance(run,str):raise ValueError('Choose a search.')
        with self.db.connect() as c:
            row=c.execute('SELECT * FROM recovery_runs_r5 WHERE id=?',(run,)).fetchone()
        if not row:raise ValueError('Unknown search.')
        binding=json.loads(row['binding'])
        _,actual=self.source(binding if 'connection' in binding else {'image':row['source']})
        if binding!=actual:raise ImportDenied('Source changed. Select the original image or drive.')
        return row

    def request(self,p):
        action=p.get('action')
        if action in ('scan','saved','recent'):
            source,binding=self.source(p)
            with self.db.connect() as c:
                if action=='recent':
                    return {'sessions':[dict(r) for r in c.execute(
                        """SELECT id AS session,created,mode FROM recovery_runs_r5
                           WHERE source=? AND binding=? AND name IS NULL ORDER BY created DESC""",
                        (source,json.dumps(binding,sort_keys=True)))]}
                if action=='saved':
                    return {'sessions':[dict(r) for r in c.execute(
                        """SELECT id AS session,name,created,mode FROM recovery_runs_r5
                           WHERE source=? AND binding=? AND name IS NOT NULL ORDER BY created DESC""",
                        (source,json.dumps(binding,sort_keys=True)))]}
                mode=p.get('mode')
                if mode not in ('fast','advanced','signature','photorec','free','unearth','partition'):
                    raise ValueError('Select a recovery method.')
                run=uuid.uuid4().hex
                c.execute('INSERT INTO recovery_runs_r5(id,source,binding,mode,created,status) VALUES(?,?,?,?,?,?)',
                          (run,source,json.dumps(binding,sort_keys=True),mode,time.time(),'{}'))
            p=dict(p,session=run)
        run=p.get('session')
        if action=='stop':
            with self.lock:
                if run in self.active:self.active[run].cancel.set()
            return {}
        row=self.resolve(run)
        with self.lock:
            task=self.active.get(run)
            if action=='results':
                page=p.get('page',0)
                query=p.get('query','')
                if type(page)!=int or not 0<=page<=2**53 or not isinstance(query,str):
                    raise ValueError('Invalid result filter.')
                where='run=? AND instr(path,?)>0'
                args=(run,query.casefold())
                with self.db.connect() as c:
                    total=c.execute('SELECT count(*) FROM recovery_items_r5 WHERE '+where,args).fetchone()[0]
                    entries=[public(r) for r in c.execute(
                        'SELECT key,entry FROM recovery_items_r5 WHERE '+where+' ORDER BY seq LIMIT ? OFFSET ?',
                        (*args,PAGE,page*PAGE))]
                    current=c.execute('SELECT status FROM recovery_runs_r5 WHERE id=?',(run,)).fetchone()[0]
                status=dict(task.status) if task else json.loads(current)
                writing=task.writing if task else None
                if writing:
                    base,transfer=writing
                    status['done']=base+transfer.get('file_done',0)
                if not task and status.get('working'):status.update(stage='Interrupted',working=False)
                return dict(status,busy=bool(task),progressTotal=status.get("total",0),entries=entries,total=total,page=page,
                            more=(page+1)*PAGE<total,query=row['query'],selected=json.loads(row['selection']),
                            mode=row['mode'],name=row['name'])
            if task:raise ImportDenied('This search is still running.')
            if action=='select':
                q=p.get('query','')
                if not isinstance(q,str):raise ValueError('Invalid filter.')
                with self.db.connect() as c:
                    if p.get('folder'):
                        prefix=p['folder']
                        if not isinstance(prefix,list):raise ValueError('Choose a directory.')
                        return {'ids':[r[0] for r in c.execute(
                            'SELECT key,entry FROM recovery_items_r5 WHERE run=? ORDER BY seq',(run,))
                            if json.loads(r[1])['path'][:len(prefix)]==prefix]}
                    return {'ids':[r[0] for r in c.execute(
                        'SELECT key FROM recovery_items_r5 WHERE run=? AND instr(path,?)>0 ORDER BY seq',
                        (run,q.casefold()))]}
            if action=='save':
                name=p.get('name','')
                if not isinstance(name,str) or not name.strip() or not isinstance(p.get('query',''),str):
                    raise ValueError('Enter a search name.')
                if row['source'].startswith('usb:'):raise ValueError('Use a saved image for permanent results.')
                keys=selection(p,allow_empty=True)
                with self.db.connect() as c:
                    for key in keys:lookup(c,run,key)
                    if row['name'] and row['name']!=name.strip():
                        snapshot=uuid.uuid4().hex
                        c.execute("""INSERT INTO recovery_runs_r5(id,source,binding,mode,created,status,checkpoint)
                                     SELECT ?,source,binding,mode,?,status,checkpoint FROM recovery_runs_r5 WHERE id=?""",
                                  (snapshot,time.time(),run))
                        c.execute("""INSERT INTO recovery_items_r5(run,key,path,entry,payload)
                                     SELECT ?,key,path,entry,payload FROM recovery_items_r5 WHERE run=? ORDER BY seq""",
                                  (snapshot,run))
                        run=snapshot
                    c.execute('UPDATE recovery_runs_r5 SET name=?,selection=?,query=? WHERE id=?',
                              (name.strip(),json.dumps(keys),p.get('query',''),run))
                return {'saved':True,'session':run}
            if action not in ('scan','recover','preview','resume'):raise ValueError('Unknown recovery command.')
            job=Task(self,row,p)
            if action=='recover':job.prepare()
            if action=='resume' and json.loads(row['status']).get('complete'):
                raise ValueError('Search complete. Choose Scan again for a new search.')
            if any(j.source==job.source for j in self.active.values()) or self.closing:
                raise ImportDenied('A recovery task is already using this source.')
            if job.source in self.removing:raise ImportDenied('Image maintenance in progress.')
            if action!='preview':
                self.active[run]=job
                job.start()
                return {'session':run}
        return job.preview(p.get('entry'))


def selection(p,allow_empty=False):
    keys=p.get('selected',[])
    if not isinstance(keys,list) or not all(isinstance(k,str) for k in keys) or (not keys and not allow_empty):
        raise ValueError('Select the files to recover.')
    return list(dict.fromkeys(keys))


def lookup(c,run,key,payload=False):
    if not isinstance(key,str):raise ValueError('Unknown result.')
    fields='entry,payload' if payload else 'entry'
    row=c.execute('SELECT '+fields+' FROM recovery_items_r5 WHERE run=? AND key=?',(run,key)).fetchone()
    if not row:raise ValueError('This selection belongs to a different search.')
    return row


class Task(threading.Thread):
    def __init__(self,workspace,row,p):
        super().__init__(daemon=True)
        self.ws=workspace
        self.db=workspace.db
        self.engine=workspace.engine
        self.source=row['source']
        self.key=row['id']
        self.mode=row['mode']
        self.binding=json.loads(row['binding'])
        self.saved='connection' not in self.binding
        self.size=self.binding['size' if self.saved else 'bytes']
        self.cancel=threading.Event()
        self.writing=None
        self.options=p
        self.checkpoint=json.loads(row['checkpoint'] or '{}')
        self.status=dict(stage='Preparing search',methods={},files=0,working=True,complete=False,skipped=[])
        if p['action']=='recover':
            self.status.update(json.loads(row['status']))
            self.status.update(stage='Preparing recovery',working=True,files=0,skipped=[],error='')
        self.record=self.engine.image(1,self.source) if self.saved else None

    def check(self):
        if self.cancel.is_set() or self.ws.closing:raise ImportDenied('Stopped. Earlier results are available.')
        return True

    def waiting(self,message):
        self.status['stage']=message
        return not self.cancel.is_set()

    @contextmanager
    def reader(self,preview=False):
        self.check()
        if self.saved:
            with self.ws.jobs.large_preview(self.source,scanning=not preview,on_wait=None if preview else self.waiting):
                if self.source in self.ws.removing:raise ImportDenied("Image maintenance in progress.")
                with self.engine._saved_reader(1,self.record,self.check) as reader:
                    yield reader
        else:
            item=usb.device(self.binding['connection'])
            if any(item.get(k)!=v for k,v in self.binding.items()):raise SourceDenied('Drive changed')
            with self.ws.jobs.large_preview(self.source,scanning=not preview,on_wait=None if preview else self.waiting), self.ws.app.state.usb.view(item,lambda:not self.cancel.is_set()) as reader:
                reader.direct_channel=reader.fd
                yield reader

    def run(self):
        try:
            self.persist()
            with self.db.worker_connections(),self.reader() as reader:
                if self.options['action']=='recover':self.recover(reader)
                else:self.search(reader)
                self.check()
        except Exception as exc:
            self.status.update(stage='Stopped' if self.cancel.is_set() else 'Interrupted',error=summary(exc))
        finally:
            self.status['working']=False
            try:self.persist()
            finally:
                with self.ws.lock:self.ws.active.pop(self.key,None)

    def persist(self):
        with self.db.connect() as c:
            c.execute('UPDATE recovery_runs_r5 SET status=? WHERE id=?',(json.dumps(self.status),self.key))

    def store(self,method,entries,payloads=None,checkpoint=None):
        self.check()
        with self.db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            for e in entries:
                self.check()
                data=payloads.get(e['id']) if payloads else None
                if data is not None:
                    data=base64.b64decode(data,validate=True)
                    if hashlib.sha256(data).hexdigest()!=e['sha256']:raise ImportDenied('Candidate checksum changed.')
                key=e.get('sha256') or e['id']
                prior=c.execute('SELECT entry FROM recovery_items_r5 WHERE run=? AND key=?',(self.key,key)).fetchone()
                if prior:
                    old=json.loads(prior[0])
                    if method not in old['methods']:
                        old['methods'].append(method)
                    alternate=dict(e,method=method)
                    if (e['id']!=old['id'] or method!=old['methods'][0]) and alternate not in old.get('alternates',[]):
                        old.setdefault('alternates',[]).append(alternate)
                    c.execute('UPDATE recovery_items_r5 SET entry=?,payload=COALESCE(payload,?) WHERE run=? AND key=?',
                              (json.dumps(old),data,self.key,key))
                else:
                    e=dict(e,methods=[method])
                    c.execute('INSERT INTO recovery_items_r5(run,key,path,entry,payload) VALUES(?,?,?,?,?)',
                              (self.key,key,'/'.join(e['path']).casefold(),json.dumps(e),data))
            if checkpoint is not None:
                c.execute('UPDATE recovery_runs_r5 SET checkpoint=? WHERE id=?',(json.dumps(checkpoint),self.key))

    def records(self,reader):
        # Identify volumes without enumerating every allocated descendant.
        # The deleted-record parser traverses its own metadata. Unearth and
        # free-space validation still obtain their full independent lists.
        reader.inventory(folder=())
        for volume in reader.volumes:
            if volume.status=='readable' and volume.filesystem in ('fat16','fat32','ntfs','exfat'):
                note='Search deleted filesystem records'
            elif volume.status=='readable' and volume.filesystem=='ext4':
                note='Use Advanced for ext4 on a saved image'
            else:note=volume.reason if volume.status!='readable' else 'Deleted records unavailable for this format'
            self.status['methods'][volume.id+' · '+volume.filesystem]=note
        records=reader.deleted_inventory()
        batch=[]
        for vid,entries in records.items():
            volume=reader.deleted_volumes[vid]
            for item in entries:
                self.check()
                path=[vid,*item.path]
                if item.stream_name:path[-1]+='.__xel_stream__.'+item.stream_name
                path=[('_'+p[1:] if p.startswith('?') else p) for p in path]
                # Store server-read inode, sequence and partition for direct
                # reopening. No subsequent tree scan and no client offsets.
                meta=dict(volume=vid,slice=asdict(volume.slice),filesystem=volume.filesystem,
                          native=asdict(item))
                ident=hashlib.sha256(json.dumps(meta,sort_keys=True).encode()).hexdigest()
                batch.append(dict(id='record-'+ident,path=path,bytes=item.size,**meta,
                    note='Deleted directory record. File contents may have been overwritten.'))
                if len(batch)>=PAGE:
                    self.store('Deleted record',batch)
                    batch=[]
        self.store('Deleted record',batch)
        return bool(records)

    def advanced(self,reader,photo,signatures):
        """One sequential window feeds both matchers, with overlap for boundary hits."""
        state=self.checkpoint.get('signature',{'offset':0,'pending':{},'entries':[]})
        prefs=performance.settings(self.db)
        parallel=prefs['cpu']>1 and not performance.memory_pressure(performance.limits())
        windows=scan._windows(self.size) if photo else (
            (max(0,offset-scan.OVERLAP),min(offset+scan.STEP,self.size))
            for offset in range(state['offset'],self.size,scan.STEP))
        def photo_search(block):
            while self.check():
                try:
                    return scan.native_scan_state(native_recovery.execute(
                        'photorec',block,'whole',self.check), 'whole',0,len(block))
                except SourceDenied as exc:
                    if str(exc)!='Another confined native stage is active':raise
                    self.waiting('Waiting for the previous native search to finish.')
                    self.cancel.wait(.4)
        with ThreadPoolExecutor(max_workers=1,thread_name_prefix='xel-photorec') as pool:
            for start,end in windows:
                self.check()
                needs_photo=photo and self.checkpoint.get('photo',0)<end and 'PhotoRec' not in self.status['methods']
                if not needs_photo and (not signatures or state['offset']>=end):continue
                self.status.update(stage='Reading image data' if self.saved else 'Reading USB data',
                                   done=start,total=self.size)
                block=scan._window(reader,start,end)
                future=pool.submit(photo_search,block) if needs_photo and parallel and signatures else None
                if signatures:
                    def shared(pos,n):
                        if pos<start or pos+n>end:raise ImportDenied('Invalid scan checkpoint.')
                        return block[pos-start:pos-start+n]
                    while state['offset']<end:
                        self.check()
                        scan.advance(reader,state,self.size,read_range=shared,window_end=end)
                        entries,state['entries']=state['entries'],[]
                        for e in entries:
                            pos=e['offset']-start
                            if pos>=0 and pos+e['bytes']<=len(block):
                                e['sha256']=hashlib.sha256(memoryview(block)[pos:pos+e['bytes']]).hexdigest()
                        self.checkpoint['signature']=state
                        self.store('File signature',entries,checkpoint=self.checkpoint)
                        self.status['done']=state['offset']
                if needs_photo:
                    try:
                        result=future.result() if future else photo_search(block)
                        self.checkpoint['photo']=end
                        self.store('PhotoRec',result['entries'],result['native_payloads'],self.checkpoint)
                    except (SourceDenied,ImportDenied) as exc:
                        self.check()
                        if isinstance(exc,(verified_image.IntegrityDenied,nr.NativeReleaseUnconfirmed)):raise
                        self.status['methods']['PhotoRec']='Incomplete. '+summary(exc)
                        if not signatures:raise
                self.status['done']=end
                del block

    def search(self,reader):
        methods=self.status['methods']
        mode=self.mode
        advanced=mode=='advanced'
        native=native_recovery.available() and self.binding['sector']==512
        self.status.update(stage='Checking directory records',done=0,total=self.size)
        def attempt(label,fn):
            previous=self.checkpoint.get('completed',{})
            if label in previous:
                methods[label]=previous[label]
                return
            self.status['stage']=label
            try:
                result=fn()
                methods[label]='Finished' if result is None else result
                # Metadata inventory reconstructs the reader's volume objects.
                # Independent extraction stages do not need to be rerun.
                if label.startswith('Unearth ') or label=='FAT16 free space':
                    self.checkpoint.setdefault('completed',{})[label]=methods[label]
                    self.store(label,[],checkpoint=self.checkpoint)
            except (SourceDenied,ImportDenied) as exc:
                self.check()
                if isinstance(exc,(verified_image.IntegrityDenied,nr.NativeReleaseUnconfirmed)):raise
                methods[label]=summary(exc)
                if not advanced:raise
        if mode in ('advanced','fast','partition','free','unearth'):
            if mode!='partition':
                attempt('Deleted records',lambda: 'Finished' if self.records(reader) else
                        'No supported deleted records on this volume.')
            volumes=getattr(reader,'volumes',())
            readable=[v for v in volumes if v.status=='readable']
            if mode=='partition' or (advanced and not readable):
                def locate():
                    if not self.saved:raise ImportDenied('Create a saved image to check lost partitions.')
                    layout=scan.discover_layout(self.engine,self.ws.jobs,1,self.record,reserved=True)
                    if not getattr(reader,'recovered_slice',None):
                        reader.use_recovered_slice(layout['start_sector'],layout['sectors'])
                    self.records(reader)
                    return 'FAT16 partition found and searched.'
                attempt('Lost FAT16 partition',locate)
                readable=[v for v in reader.volumes if v.status=='readable']
            elif advanced:methods['Lost FAT16 partition']='Skipped. A readable volume exists.'
            if mode=='unearth' or advanced:
                ext=[v for v in readable if v.filesystem=='ext4']
                if ext and self.saved and unearth_recovery.available():
                    for v in ext:
                        def named():
                            value=scan.unearth_scan_state(unearth_recovery.combined(reader,volume_id=v.id),0,self.size)
                            self.store('Unearth',value['entries'],value['native_payloads'])
                        attempt('Unearth '+v.id,named)
                else:methods['Unearth']='Requires a readable ext4 saved image and the installed Unearth engine.'
            if mode=='free' or advanced:
                if native and any(v.filesystem=='fat16' for v in readable):
                    def free():
                        geometry=scan._free_domain(reader,self.size)
                        for candidate in scan.photo_windows(reader,self.size,geometry):
                            value=scan.native_scan_state([candidate],'free',0,self.size)
                            self.store('PhotoRec free space',value['entries'],value['native_payloads'])
                    attempt('FAT16 free space',free)
                else:methods['FAT16 free space']='Skipped. Requires supported FAT16 and PhotoRec.'
        photo=(advanced or mode=='photorec') and native
        signatures=advanced or mode=='signature'
        if photo or signatures:
            self.advanced(reader,photo,signatures)
            if signatures:methods['File signature']='Finished'
            if photo:methods.setdefault('PhotoRec','Finished')
        if (advanced or mode=='photorec') and not native:
            methods['PhotoRec']='Unavailable. Requires installed native recovery and 512-byte sectors.'
        self.check()
        if not reader.authorized():raise SourceDenied('Source access changed.')
        if methods.get('PhotoRec','').startswith('Incomplete'):
            self.status.update(complete=False,stage='PhotoRec interrupted. Resume to retry unfinished windows.')
        else:
            self.status.update(complete=True,stage='Search finished. Review methods and results.')

    def read(self,reader,e,data,offset,n):
        self.check()
        if data is not None and 'offset' not in e:return data[offset:offset+n]
        if 'offset' in e:return scan.read(reader,e['offset']+offset,n)
        vid=e['volume']
        entry=nr.NativeEntry(**dict(e['native'],path=tuple(e['native']['path'])))
        part=nr.Slice(**e['slice'])
        reader.deleted_volumes[vid]=nr.NativeVolume(vid,vid,e['filesystem'],(),part,part.length)
        reader.deleted[vid]=(entry,)
        return reader.read(vid,entry.path,offset,n,deleted=True,attribute_id=entry.attribute_id)

    def candidate(self,key):
        with self.db.connect() as c:
            row=lookup(c,self.key,key,True)
        e=json.loads(row['entry'])
        data=row['payload']
        if data is not None and (len(data)!=e['bytes'] or hashlib.sha256(data).hexdigest()!=e['sha256']):
            raise ImportDenied('Saved candidate no longer matches the original result.')
        return e,data

    def preview(self,key):
        e,data=self.candidate(key)
        with self.reader(preview=True) as reader:
            buf=self.read(reader,e,data,0,min(e['bytes'],scan.PREVIEW))
        return {'data':base64.b64encode(buf).decode(),'note':e['note'],
                'locations':[v['method']+' · '+'/'.join(v['path']) for v in e.get('alternates',[])]}

    def prepare(self):
        p=self.options
        self.keys=selection(p)
        with self.db.connect() as c:
            self.total=sum(json.loads(lookup(c,self.key,k)['entry'])['bytes'] for k in self.keys)
        root=p.get('root')
        parts=p.get('parts')
        folder=p.get('folder','')
        if not isinstance(root,str) or root not in usb.locations() or not isinstance(parts,list):
            raise ValueError('Choose an approved destination.')
        if folder:storage.component(folder)
        with storage.directory(self.db,1,root,parts) as (grant,fd):
            self.target=grant,os.fstat(fd)
            if self.total>os.fstatvfs(fd).f_bavail*os.fstatvfs(fd).f_frsize:
                raise ValueError('Insufficient free space at this destination.')

    def recover(self,reader):
        p=self.options
        root=p['root']
        parts=p['parts']
        self.status.update(stage='Recovering selected files',done=0,total=self.total)
        with storage.directory(self.db,1,root,parts) as (grant,parent):
            if grant!=self.target[0] or not os.path.samestat(self.target[1],os.fstat(parent)):
                raise ImportDenied('Destination changed.')
            if p.get('folder'):
                try:os.mkdir(p['folder'],0o700,dir_fd=parent)
                except FileExistsError:pass
                parts=parts+[p['folder']]
            detached_verified=False
            with storage.directory(self.db,1,root,parts) as (grant,folder):
                for key in self.keys:
                    self.check()
                    entry,data=self.candidate(key)
                    if data is not None and "offset" not in entry and not detached_verified and isinstance(reader.fd,verified_image.VerifiedImage):
                        self.status['stage']='Checking saved image integrity for detached results'
                        reader.fd.verify_digest(self.record['hash'])
                        detached_verified=True
                    path=entry['path']
                    name=path[-1]
                    self.status.update(stage='Recovering '+name,current='/'.join(path))
                    with usb.descend(folder,path[:-1]) as dest:
                        def check():
                            self.check()
                            if not reader.authorized():raise SourceDenied('Source access changed.')
                            with storage.directory(self.db,1,root,parts) as (current,base):
                                if current!=grant or not usb.reachable(base,path[:-1],dest):
                                    raise ImportDenied('Destination changed during recovery.')
                        def read(offset,n):return self.read(reader,entry,data,offset,n)
                        job=hashlib.sha256((self.key+':'+key).encode()).hexdigest()[:32]
                        row=dict(action='recover',job=job,done=0,total=entry['bytes'],file_done=0)
                        tmp='.xel-'+job+'-'+hashlib.sha256(os.fsencode(name)).hexdigest()+'.partial'
                        try:os.stat(tmp,dir_fd=dest,follow_symlinks=False)
                        except FileNotFoundError:pass
                        else:
                            try:os.stat(name,dir_fd=dest,follow_symlinks=False)
                            except FileNotFoundError:row['resuming']=True
                        check()
                        try:
                            self.writing=(self.status["done"],row)
                            usb.verified_file(dest,name,entry['bytes'],read,row,check,self.ws.app.state.imports.pacer)
                            self.status['files']+=1
                        except FileExistsError:self.status['skipped'].append('/'.join(path))
                        self.writing=None
                        self.status['done']+=entry['bytes']
        self.status['stage']='Recovery complete' if not self.status['skipped'] else 'Finished with name conflicts'


def routes(app,administrator):
    @app.post('/api/recovery')
    def recovery(request:Request,payload:dict):
        if administrator(request)!=1:raise SourceDenied('Use the installer account.')
        return app.state.recovery.request(payload)
