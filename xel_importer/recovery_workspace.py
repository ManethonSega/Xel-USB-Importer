"""One managed recovery workspace. All source ranges and targets are resolved server-side."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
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
from . import recovery_data, managed_usb as usb, native_reader as nr, native_recovery, performance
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


CATEGORIES = {
    "Pictures": "png jpg jpeg gif heif heic webp bmp tif tiff dng svg raw cr2 nef avif",
    "Video": "mp4 mov avi mkv m4v webm wmv mpeg mpg 3gp flv mts",
    "Audio": "mp3 aac wav ogg flac m4a opus wma aiff",
    "Documents": "pdf doc docx xls xlsx ppt pptx odt ods odp rtf txt md csv xml epub",
    "Archives": "zip rar 7z tar gz bz2 xz tgz cab zst",
    "Other files": "",
}
TYPES={ext:name for name,group in CATEGORIES.items() for ext in group.split()}


def category(path):
    return TYPES.get(path.rsplit(".",1)[-1].casefold(),"Other files")


def result_filter(c,run,p):
    q=p.get("query","")
    kind=p.get("category","")
    if not isinstance(q,str) or not isinstance(kind,str) or (kind and kind not in CATEGORIES):
        raise ValueError("Invalid filter.")
    c.create_function("filetype",1,category)
    where="run=? AND instr(path,?)>0"
    args=[run,q.casefold()]
    if kind:
        where+=" AND filetype(path)=?"
        args.append(kind)
    for field,sign in (("minimum",">="),("maximum","<=")):
        n=p.get(field)
        if n is not None:
            if type(n)!=int or not 0<=n<2**63:raise ValueError("Invalid file size.")
            where+=f" AND json_extract(entry,'$.bytes'){sign}?"
            args.append(n)
    for field,sign in (('after','>='),('before','<')):
        stamp=p.get(field)
        if stamp is not None:
            if type(stamp)!=int or not -9223372036854<=stamp<=9223372036854:raise ValueError('Invalid date.')
            where+=f" AND coalesce(json_extract(entry,'$.mtime_ns'),json_extract(entry,'$.native.mtime_ns')){sign}?"
            args.append(stamp*1000000)
    return where,args


def submission_digest(p):
    fields=dict(p)
    if fields['action']=='scan':fields.pop('session',None)
    return hashlib.sha256(json.dumps(fields,sort_keys=True).encode()).hexdigest()


def progress(status,task=None):
    value={k:v for k,v in status.items() if not k.startswith("_")}
    if task:
        writing=task.writing
        if writing:
            base,transfer=writing
            value["done"]=base+transfer.get("file_done",0)
            if value["done"]>=value.get("total",1):value["stage"]="Verifying recovered files"
    elif value.get("working"):
        value.update(stage="Interrupted",working=False,complete=False,
                     error="The worker restarted. Check the original source and destination, then retry unfinished work.")
    if value.get("kind")=="export":
        value.setdefault("scanComplete",bool(status.get("complete")))
        if value.get("working") or value.get("error"):value["complete"]=False
        elif value.get("finished"):value["complete"]=True
    return value


def receipt(status):
    return {k:status[k] for k in ("job","kind","complete","started","finished","stage","files","error","done","total","destination","working","label") if k in status}


def evidence(e):
    names=e.get("reference_paths",[])
    text=e["note"]
    if names:
        text+=" "+("Multiple matching names" if len(names)>1 else "Content matches")+" · "+", ".join(names)
        text+=". Size and SHA-256 agree. Original location and deletion remain unconfirmed."
    return text


def public(row):
    e=json.loads(row['entry'])
    return dict(id=row['key'],path=e['path'],name=e['path'][-1],size=e['bytes'],modified=e.get('mtime_ns') or e.get('native',{}).get('mtime_ns'),
                methods=e['methods'],note=evidence(e),category=category(e['path'][-1]),
                generated=not any(m in ('Deleted record','Unearth') for m in e['methods']))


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
        self.submissions=threading.Lock()
        self.counts={}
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

    def monitor(self):
        jobs=[]
        with self.lock,self.db.connect() as c:
            for row in c.execute('SELECT id,source,mode,status FROM recovery_runs_r5'):
                task=self.active.get(row['id'])
                status=dict(task.status) if task else json.loads(row['status'])
                for info in [*map(receipt,status.get('_past',[])),receipt(progress(status,task))]:
                    if info.get('job'):
                        jobs.append(dict(info,session=row['id'],source=row['source'],mode=row['mode']))
        return {'jobs':sorted(jobs,key=lambda j:j['started'],reverse=True)}

    def request(self,p):
        if p.get('action')=='monitor':return self.monitor()
        if p.get('action')=='lookup':
            if not isinstance(p.get('requestId'),str):raise ValueError('Missing request ID.')
            with self.db.connect() as c:
                for row in c.execute('SELECT id,status FROM recovery_runs_r5'):
                    hit=json.loads(row['status']).get('_requests',{}).get(p.get('requestId'))
                    if hit:return dict(session=row['id'],job=hit[1])
            return {}
        if p.get('action') not in ('scan','recover','resume','save'):return self.dispatch(p)
        key=p.get('requestId')
        if key is not None and (not isinstance(key,str) or len(key)!=32 or not key.isalnum()):
            raise ValueError('Invalid request ID.')
        with self.submissions:
            if key:
                digest=submission_digest(p)
                with self.db.connect() as c:
                    for row in c.execute('SELECT id,status FROM recovery_runs_r5'):
                        saved=json.loads(row['status']).get('_requests',{}).get(key)
                        if saved:
                            if saved[0]!=digest:raise ValueError('Request ID already used.')
                            return dict(session=row['id'],job=saved[1])
            return self.dispatch(p)

    def dispatch(self,p):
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
                if mode not in ('fast','advanced','signature','photorec','free','unearth','partition','records','ue_scan','ue_lost','ue_free'):
                    raise ValueError('Select a recovery method.')
                with self.lock:
                    if any(j.source==source for j in self.active.values()) or self.closing:
                        raise ImportDenied('A recovery task is already using this source.')
                if mode in ('ue_scan','ue_free','photorec','free'):
                    native_recovery.scan_options(p.get('types',''),p.get('nested',False))
                if mode=='unearth':
                    unearth_recovery.options(p.get('references',[]),p.get('inspection',False))
                run=uuid.uuid4().hex
                parent=p.get('extend')
                checkpoint=None
                selected=[]
                if parent is not None:
                    if mode!='advanced' or not isinstance(parent,str):raise ValueError("Choose a completed Fast search.")
                    prior=c.execute("SELECT * FROM recovery_runs_r5 WHERE id=? AND mode='fast' AND source=? AND binding=?",
                                    (parent,source,json.dumps(binding,sort_keys=True))).fetchone()
                    state=json.loads(prior['status']) if prior else {}
                    if state.get("working") or not state.get("scanComplete",state.get("complete")):
                        raise ValueError("Choose a completed Fast search on this unchanged source.")
                    selected=selection(p,allow_empty=True)
                    for key in selected:lookup(c,parent,key)
                    checkpoint=json.dumps(dict(fast=parent,completed=json.loads(prior['checkpoint'] or '{}').get('completed',{})))
                c.execute("BEGIN IMMEDIATE")
                c.execute('INSERT INTO recovery_runs_r5(id,source,binding,mode,created,status,checkpoint,selection) VALUES(?,?,?,?,?,?,?,?)',
                          (run,source,json.dumps(binding,sort_keys=True),mode,time.time(),'{}',checkpoint,json.dumps(selected)))
                if parent is not None:
                    c.execute("""INSERT INTO recovery_items_r5(run,key,path,entry,payload)
                                 SELECT ?,key,path,entry,payload FROM recovery_items_r5 WHERE run=? ORDER BY seq""",(run,parent))
                c.commit()
            p=dict(p,session=run)
        run=p.get('session')
        if action=='stop':
            with self.lock:
                task=self.active.get(run)
                if task and p.get('job',task.status['job'])==task.status['job']:task.cancel.set()
            return {}
        row=self.resolve(run)
        with self.lock:
            task=self.active.get(run)
            # Source validation above can overlap the previous worker's final commit.
            with self.db.connect() as c:
                row=c.execute('SELECT * FROM recovery_runs_r5 WHERE id=?',(run,)).fetchone()
            if action=='results':
                page=p.get('page',0)
                query=p.get('query','')
                if type(page)!=int or not 0<=page<=2**53 or not isinstance(query,str):
                    raise ValueError('Invalid result filter.')
                order={'date':"coalesce(json_extract(entry,'$.mtime_ns'),json_extract(entry,'$.native.mtime_ns')) DESC,seq",'name':'path,seq','size':"json_extract(entry,'$.bytes') DESC,seq",'found':'seq'}.get(p.get('sort','found'))
                if not order:raise ValueError('Invalid ordering.')
                with self.db.connect() as c:
                    c.execute("BEGIN")
                    where,args=result_filter(c,run,p)
                    stamp=c.execute('SELECT max(seq) FROM recovery_items_r5 WHERE run=?',(run,)).fetchone()[0]
                    if run not in self.counts or self.counts[run][0]!=stamp:
                        counts=dict.fromkeys(CATEGORIES,0)
                        counts.update(dict(c.execute('SELECT filetype(path),count(*) FROM recovery_items_r5 WHERE run=? GROUP BY 1',(run,))))
                        self.counts[run]=stamp,counts
                    counts=self.counts[run][1]
                    total=c.execute('SELECT count(*) FROM recovery_items_r5 WHERE '+where,args).fetchone()[0]
                    entries=[public(r) for r in c.execute(
                        'SELECT key,entry FROM recovery_items_r5 WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',
                        (*args,PAGE,page*PAGE))]
                    current=json.loads(c.execute('SELECT status FROM recovery_runs_r5 WHERE id=?',(run,)).fetchone()[0])
                status=progress(dict(task.status) if task else current,task)
                selected=p.get('job')
                report=current
                if selected and selected!=status.get('job'):
                    report=next((v for v in current.get('_past',[]) if v.get('job')==selected),None)
                    if not report:raise ValueError('This job report is unavailable.')
                    status=progress(report)
                    task=None
                status.setdefault('scanComplete',bool(status.get('complete')))
                status.update(searches=current.get('_searches',{}))
                status.update(export=report.get('_export') if selected or not row['name'] or status.get('error') or task else None,counts=counts,category=current.get('_filter',{}).get('category',''),filters=current.get('_filter',{}))
                return dict(status,busy=bool(task),progressTotal=status.get("total",0),entries=entries,total=total,page=page,
                            more=(page+1)*PAGE<total,query=row['query'],selected=json.loads(row['selection']),
                            scanOptions={k:v for k,v in json.loads(row['checkpoint'] or '{}').items()
                                         if k in ('types','nested','references','inspection')},
                            mode=row['mode'],name=row['name'])
            if action=='selection-info':
                keys=selection(p,allow_empty=True)
                with self.db.connect() as c:
                    items=[json.loads(lookup(c,run,k)['entry']) for k in keys]
                    return dict(size=sum(i['bytes'] for i in items),paths=[i['path'] for i in items])
            if action=='select':
                prefix=p.get('folder',[])
                if not isinstance(prefix,list):raise ValueError('Choose a directory.')
                with self.db.connect() as c:
                    where,args=result_filter(c,run,p)
                    return {'ids':[r[0] for r in c.execute(
                        'SELECT key,entry FROM recovery_items_r5 WHERE '+where+' ORDER BY seq',args)
                        if not prefix or json.loads(r[1])['path'][:len(prefix)]==prefix]}
            if task:raise ImportDenied('This search is still running.')
            if action=='compare':
                with self.db.connect() as c:
                    c.execute("BEGIN IMMEDIATE")
                    return dict(changed=unearth_recovery.match_manifest(c,run,p.get('lines')))
            if action in ('save-filter','delete-filter'):
                name=p.get('name')
                if not isinstance(name,str) or not name.strip():raise ValueError('Enter a filter name.')
                name=name.strip()
                status=json.loads(row['status'])
                searches=status.setdefault('_searches',{})
                with self.db.connect() as c:
                    if action=='save-filter':
                        result_filter(c,run,p)
                        if name in searches:raise ValueError('Use a new name or delete the earlier filter.')
                        if p.get('sort','found') not in ('found','size','name','date') or p.get('view','folders') not in ('folders','list','thumbs'):
                            raise ValueError('Invalid search options.')
                        searches[name]={k:p[k] for k in ('query','category','minimum','maximum','after','before','sort','view') if k in p}
                    else:
                        searches.pop(name,None)
                    c.execute('UPDATE recovery_runs_r5 SET status=? WHERE id=?',(json.dumps(status),run))
                return dict(searches=searches)
            if action=='save':
                name=p.get('name','')
                if not isinstance(name,str) or not name.strip() or not isinstance(p.get('query',''),str):
                    raise ValueError('Enter a search name.')
                if row['source'].startswith('usb:'):raise ValueError('Use a saved image for permanent results.')
                keys=selection(p,allow_empty=True)
                with self.db.connect() as c:
                    for key in keys:lookup(c,run,key)
                    result_filter(c,run,p)
                    status=json.loads(row['status'])
                    status['_filter']={k:p[k] for k in ('category','minimum','maximum','sort','view','after','before') if k in p}
                    if row['name'] and row['name']!=name.strip():
                        snapshot=uuid.uuid4().hex
                        c.execute("""INSERT INTO recovery_runs_r5(id,source,binding,mode,created,status,checkpoint)
                                     SELECT ?,source,binding,mode,?,status,checkpoint FROM recovery_runs_r5 WHERE id=?""",
                                  (snapshot,time.time(),run))
                        c.execute("""INSERT INTO recovery_items_r5(run,key,path,entry,payload)
                                     SELECT ?,key,path,entry,payload FROM recovery_items_r5 WHERE run=? ORDER BY seq""",
                                  (snapshot,run))
                        run=snapshot
                        # A new result list has its own identity and no export history.
                        if status.get('kind')=='export':
                            scan_report=next((v for v in reversed(status.get('_past',[])) if v.get('kind')=='scan'),None)
                            status=dict(scan_report or dict(kind='scan',methods=status.get('methods',{}),
                                complete=status.get('scanComplete',status.get('complete',False)),stage='Saved search'),
                                _filter=status['_filter'],_searches=status.get('_searches',{}))
                        for field in ('_past','_requests','job','_export'):status.pop(field,None)
                    c.execute('UPDATE recovery_runs_r5 SET status=? WHERE id=?',(json.dumps(status),run))
                    c.execute('UPDATE recovery_runs_r5 SET name=?,selection=?,query=? WHERE id=?',
                              (name.strip(),json.dumps(keys),p.get('query',''),run))
                return {'saved':True,'session':run}
            if action not in ('scan','recover','preview','resume','sector'):raise ValueError('Unknown recovery command.')
            job=Task(self,row,p)
            if action=='recover':job.prepare()
            previous=json.loads(row['status'])
            if action=='resume' and previous.get('scanComplete',previous.get('complete')):
                raise ValueError('Search complete. Choose Scan again for a new search.')
            if any(j.source==job.source for j in self.active.values()) or self.closing:
                raise ImportDenied('A recovery task is already using this source.')
            if job.source in self.removing:raise ImportDenied('Image maintenance in progress.')
            if action not in ('preview','sector'):
                job.persist()
                self.active[run]=job
                job.start()
                return dict(session=run,job=job.status['job'])
        if action=='sector':
            pos=p.get('offset')
            if type(pos)!=int or not 0<=pos<job.size:raise ValueError('Choose a byte inside this source.')
            width=job.binding['sector']
            start=pos-pos%width
            with job.reader(preview=True) as reader:
                data=scan.read(reader,start,min(width,job.size-start))
            return dict(start=start,sector=width,total=job.size,hex=data.hex(' ').upper())
        return job.preview(p.get('entry'),p.get('offset',0))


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
        self.named_keys={}
        self.options=p
        self.checkpoint=json.loads(row['checkpoint'] or '{}')
        self.status=dict(stage='Preparing search',methods={},files=0,working=True,complete=False,skipped=[])
        if p['action']=='recover':
            self.status.update(json.loads(row['status']))
            self.status.update(stage='Preparing recovery',working=True,files=0,skipped=[],error='',current='')
        prior=json.loads(row['status'])
        self.status['_searches']=prior.get('_searches',{})
        if p['action']=='recover':
            self.status.update(complete=False,scanComplete=prior.get('scanComplete',prior.get('complete',False)))
        if self.mode in ('ue_scan','ue_free','photorec','free') and p['action']=='scan':
            self.checkpoint.update(types=p.get('types',''),nested=p.get('nested',False))
        if self.mode=='unearth' and p['action']=='scan':
            self.checkpoint['references']=p.get('references',[])
            self.checkpoint['inspection']=p.get('inspection',False)
        history=list(prior.get('_past',[]))
        if prior.get('job'):
            record=progress(prior)
            if '_export' in prior:record['_export']=prior['_export']
            history.append(record)
        job=uuid.uuid4().hex
        requests=dict(prior.get('_requests',{}))
        if p.get('requestId'):
            requests[p['requestId']]=[submission_digest(p),job]
        self.status.update(job=job,started=time.time(),finished=None,kind='export' if p['action']=='recover' else 'scan',
                           done=0,total=0,_requests=requests,_past=history,_filter=prior.get('_filter',{}))
        self.record=self.engine.image(1,self.source) if self.saved else None

        self.status['label']=(self.record.get('label') or self.source) if self.saved else prior.get('label',self.binding['connection'])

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
            while self.check():
                with ExitStack() as stack:
                    stack.enter_context(self.ws.jobs.large_preview(self.source,scanning=not preview,on_wait=None if preview else self.waiting))
                    item=usb.device(self.binding['connection'])
                    self.status['label']=item.get('label') or item.get('model') or self.binding['connection']
                    if any(item.get(k)!=v for k,v in self.binding.items()):raise SourceDenied('Drive changed')
                    try:
                        reader=stack.enter_context(self.ws.app.state.usb.view(item,lambda:not self.cancel.is_set()))
                    except usb.DriveBusy:
                        reason='Waiting for the current operation on this drive.'
                        if preview:raise ImportDenied(reason)
                        self.waiting(reason)
                    else:
                        reader.direct_channel=reader.fd
                        yield reader
                        return
                # Give the slot back before waiting for this specific source.
                self.cancel.wait(.4)

    def run(self):
        try:
            self.persist()
            with recovery_data.storage(self.db,self.check),self.db.worker_connections(),self.reader() as reader:
                if self.options['action']=='recover':self.recover(reader)
                else:self.search(reader)
                self.check()
        except Exception as exc:
            self.status.update(stage='Stopped' if self.cancel.is_set() else 'Interrupted',error=summary(exc),complete=False)
        finally:
            self.status.update(working=False,finished=time.time())
            try:self.persist()
            finally:
                with self.ws.lock:self.ws.active.pop(self.key,None)

    def persist(self):
        with self.db.connect() as c:
            # Commit offsets only with the corresponding entries in store().
            c.execute('UPDATE recovery_runs_r5 SET status=? WHERE id=?',(json.dumps(self.status),self.key))
            if self.mode in ('unearth','ue_scan','ue_free','photorec','free') and self.options['action']=='scan':
                c.execute('UPDATE recovery_runs_r5 SET checkpoint=? WHERE id=? AND checkpoint IS NULL',
                          (json.dumps(self.checkpoint),self.key))

    def store(self,method,entries,payloads=None,checkpoint=None):
        self.check()
        with self.db.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            for e in entries:
                self.check()
                if self.binding.get("engine")=="Xel partial USB capture":
                    e=dict(e,note=e["note"]+" Partial image. Missing sectors were filled with zeros. File integrity is uncertain.")
                data=payloads.get(e['id']) if payloads else None
                if isinstance(data,dict):
                    if data!={"chunks":e['sha256']}:raise ImportDenied('Invalid chunk reference.')
                    e=dict(e,chunked=True)
                    data=None
                if data is not None:
                    data=base64.b64decode(data,validate=True)
                    if hashlib.sha256(data).hexdigest()!=e['sha256']:raise ImportDenied('Candidate checksum changed.')
                # Metadata-only records may all contain zeroes. A matching digest
                # is no evidence that these independently named files are identical.
                key=e['id']
                if method=='Unearth' and e.get('filesystem'):
                    key=e.get('record_key',key)
                elif method in ('PhotoRec','PhotoRec free space','File signature','Free-space file signature','Unearth signatures','Unearth free space'):
                    digest=e.get('sha256')
                    if digest:key=self.named_keys.get(digest,digest)
                prior=c.execute('SELECT entry FROM recovery_items_r5 WHERE run=? AND key=?',(self.key,key)).fetchone()
                if prior:
                    old=json.loads(prior[0])
                    if e.get('chunked') and 'sha256' not in old:
                        old.update(chunked=True,sha256=e['sha256'])
                    if data is not None and 'sha256' not in old:
                        old['sha256']=e['sha256']
                    if method not in old['methods']:
                        old['methods'].append(method)
                    alternate=dict(e,method=method)
                    if (e['id']!=old['id'] or method!=old['methods'][0]) and alternate not in old.get('alternates',[]):
                        old.setdefault('alternates',[]).append(alternate)
                    if method in ('Deleted record','Unearth') and old['methods'][0] not in ('Deleted record','Unearth'):
                        original={k:v for k,v in old.items() if k not in ('alternates','methods')}
                        alternates=[v for v in old.get('alternates',[]) if v!=alternate]
                        old=dict(e,methods=[method,*[m for m in old['methods'] if m!=method]],
                                 alternates=[dict(original,method=old['methods'][0]),*alternates])
                        self.ws.counts.pop(self.key,None)
                    c.execute('UPDATE recovery_items_r5 SET path=?,entry=?,payload=COALESCE(payload,?) WHERE run=? AND key=?',
                              ('/'.join(old['path']).casefold(),json.dumps(old),data,self.key,key))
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
            if volume.status=='readable' and volume.filesystem in ('fat12','fat16','fat32','ntfs','exfat'):
                note='Search deleted filesystem records'
            elif volume.status=='readable' and volume.filesystem in ('ext2','ext3','ext4','hfs+','hfsx'):
                note='Use Unearth for deleted records on this volume.'
            else:note=volume.reason if volume.status!='readable' else 'Deleted records unavailable for this format'
            self.status['methods'][volume.id+' · '+volume.filesystem]=note
        return self.volume_records(reader,reader.volumes)

    def volume_records(self,reader,volumes):
        original=reader.volumes
        found=False
        try:
            for v in volumes:
                reader.volumes=(v,)
                label=v.id+' · '+v.filesystem
                try:
                    records=reader.deleted_inventory()
                    self.keep_records(reader,records)
                    if records:
                        found=True
                        self.status['methods'][label]='Finished checking deleted records.'
                except (SourceDenied,ImportDenied) as exc:
                    self.check()
                    if isinstance(exc,(verified_image.IntegrityDenied,nr.NativeReleaseUnconfirmed)):raise
                    self.status['methods'][label]='Incomplete. '+summary(exc)
        finally:reader.volumes=original
        return found

    def keep_records(self,reader,records):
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
                    note=('Original path uncertain. ' if getattr(item,'path_uncertain',False) else '')+
                    ('The first character is unknown. ' if item.path[-1].startswith(('?','_')) and volume.filesystem.startswith('fat') else '')+
                    'Deleted directory record. File contents may have been overwritten.'+
                    (' Fragmented files may contain blocks from other files. Check the contents before use.'
                     if volume.filesystem.startswith('fat') or
                     (volume.status=='unreadable' and item.kind=='deleted' and not getattr(item,'sequence',None)) else '')))
                if len(batch)>=PAGE:
                    self.store('Deleted record',batch)
                    batch=[]
        self.store('Deleted record',batch)

    def named_volume(self,reader,v,discovered=False):
        fs=v.filesystem
        opts={}
        if fs=='ext4':
            opts=dict(references=self.checkpoint.get('references',[]),
                      inspection=self.checkpoint.get('inspection',False))
        rows=unearth_recovery.combined(reader,volume_id=v.id,filesystem=fs,discovered=v if discovered else None,**opts)
        if fs=='ext4':
            value=scan.unearth_scan_state(rows,0,self.size,**opts)
            self.store('Unearth',value['entries'],value['native_payloads'])
        else:
            # Compare only names in this report. Never hash the entire drive
            # simply to recognize an equivalent TSK result.
            records={}
            # A rediscovered partition uses both record readers even in manual mode.
            if (self.mode=='advanced' or discovered) and rows:
                names={tuple((vid,*parts)) for vid,parts,_,_ in rows}
                with self.db.connect() as c:
                    for key,raw in c.execute("SELECT key,entry FROM recovery_items_r5 WHERE run=? AND key LIKE 'record-%'",(self.key,)):
                        item=json.loads(raw)
                        if tuple(item['path']) in names:
                            records.setdefault(tuple(item['path']),[]).append((key,item))
            for vid,parts,data,method in rows:
                self.check()
                path=[vid,*parts]
                digest=hashlib.sha256(data).hexdigest()
                uid='une-'+hashlib.sha256(json.dumps([path,digest]).encode()).hexdigest()
                note='Unearth found a deleted record. The original contents may have changed.'
                if fs.startswith('fat'):
                    note+=' Fragmented files may contain blocks from other files. Check the contents before use.'
                if fs.startswith('fat') and parts[-1].startswith('_'):
                    note+=' The first character may be missing.'
                entry=dict(id=uid,path=path,bytes=len(data),filesystem=fs,sha256=digest,
                           source_revision=unearth_recovery.REVISION,candidate_method=method,note=note)
                for key,item in records.get(tuple(path),()):
                    if item['bytes']!=len(data):continue
                    if all(self.read(reader,item,None,i,min(scan.BLOCK,len(data)-i))==data[i:i+scan.BLOCK]
                           for i in range(0,len(data),scan.BLOCK)):
                        entry['record_key']=key
                        break
                self.store('Unearth',[entry],{uid:recovery_data.encode(data,digest)})
                self.named_keys.setdefault(digest,entry.get('record_key',uid))
        count=getattr(rows,'report_only',0)
        if count and not rows:
            return f'Checked {fs}. {count} records without exportable data. Try Advanced recovery for file signatures.'
        if not rows:
            return f'Checked {fs}. No matching deleted records. Original names or contents may be missing.'
        return f'Finished. {len(rows)} with data, {count} without exported data.'

    def gap_candidates(self,reader,block,base):
        """Detect partition boot records during the sequential pass. Retain the
        system partition map. Validate only unclaimed, fully bounded regions."""
        import re
        for match in re.finditer(b'FAT16   ',block):
            i=match.start()-54
            pos=base+i
            if i<0 or pos%512 or i+512>len(block) or pos<512:continue
            header=block[i:i+512]
            if header[510:]!=b'\x55\xaa' or header[11:13]!=b'\x00\x02':continue
            count=int.from_bytes(header[19:21],'little') or int.from_bytes(header[32:36],'little')
            end=pos+512*count
            if not count or end>self.size:continue
            if any(pos<v.slice.start+v.slice.length and end>v.slice.start for v in reader.volumes):continue
            candidates=self.checkpoint.setdefault('gaps',{})
            candidates[str(pos)]=count

    def gap_records(self,reader):
        hits=sorted((int(k),count) for k,count in self.checkpoint.get('gaps',{}).items())
        searched=0
        for index,(pos,count) in enumerate(hits):
            self.check()
            label='Missing FAT16 at sector '+str(pos//512)
            length=count*512
            end=pos+length
            if (index and pos<max(a+n*512 for a,n in hits[:index])) or (index+1<len(hits) and end>hits[index+1][0]):
                self.status['methods'][label]='Ambiguous overlapping candidates. No partition opened.'
                continue
            if length+33*512>native_recovery.MAX_INPUT:
                self.status['methods'][label]='Candidate exceeds the TestDisk validation window.'
                continue
            # Recheck the validated geometry even when candidates came from a checkpoint.
            if pos<512 or end>self.size or any(pos<v.slice.start+v.slice.length and end>v.slice.start for v in reader.volumes):
                raise ImportDenied('Recorded partition overlaps a candidate.')
            part=nr.Slice(pos,length,512)
            if nr.flagged_volume(reader.fd,part):
                self.status['methods'][label]='Skipped a flagged volume.'
                continue
            try:
                detached=bytes(32*512)+scan._window(reader,pos,end)+bytes(512)
                log=native_recovery.execute('testdisk',detached,'layout',reader.authorized)
                if native_recovery.fat16_layout(log,len(detached)//512)!=(32,count):
                    raise SourceDenied('TestDisk disagrees with the volume size.')
                fs,entries=reader._directory(part,())
                if fs!='fat16':raise SourceDenied('Independent FAT16 check failed.')
                vid='lost-fat16-'+str(pos//512)
                v=nr.NativeVolume(vid,vid,fs,entries,part,length)
                self.volume_records(reader,[v])
                searched+=1
                self.status['methods'][label]='Checked on the read-only image. Partition table unchanged.'
            except (SourceDenied,ImportDenied) as exc:
                self.check()
                if isinstance(exc,(verified_image.IntegrityDenied,nr.NativeReleaseUnconfirmed)):raise
                self.status['methods'][label]='Incomplete. '+summary(exc)
        return 'Checked gaps between recorded partitions. '+str(searched)+' independently readable FAT16 candidates.'

    def photo_subset(self,rows):
        # Keep command grammar independent of user input. Match the emitted
        # type, including variants which PhotoRec groups into one family.
        if self.mode not in ("photorec","free") or not self.checkpoint.get("types"):return rows
        types={t.lower().lstrip(".") for t in self.checkpoint["types"].split(",")}
        return [(suffix,b) for suffix,b in rows if suffix.lower().lstrip(".") in types]

    def advanced(self,reader,photo,signatures):
        """One sequential window feeds both matchers, with overlap for boundary hits."""
        state=self.checkpoint.get('signature',{'offset':0,'pending':{},'entries':[]})
        # Keep a rolling file signature across detached PhotoRec windows.
        # Large contiguous matches use their source ranges, never a partial
        # native payload or an invented PhotoRec provenance.
        bridge=photo and not signatures and self.size>native_recovery.MAX_INPUT
        windows=scan._windows(self.size) if photo else (
            (max(0,offset-scan.OVERLAP),min(offset+scan.STEP,self.size))
            for offset in range(state['offset'],self.size,scan.STEP))
        def save_batch(batch):
            # Flush only validated payloads. The window cursor stays at the
            # prior boundary until the final transaction. Retry deduplicates
            # by content, including overlap and interrupted windows.
            value=scan.native_scan_state(self.photo_subset(batch),'whole',0,self.size)
            self.store('PhotoRec',value['entries'],value['native_payloads'])
        if photo and self.size>native_recovery.MAX_INPUT and native_recovery.continuous_available():
            try:
                if self.checkpoint.get('continuous')!=self.size:
                    def supply(pos,n):
                        self.check()
                        self.status.update(stage="Preparing continuous PhotoRec source",done=pos,total=self.size)
                        data=scan.read(reader,pos,n)
                        if pos+n==self.size:self.status.update(stage="PhotoRec whole source",done=0,total=0)
                        return data
                    rest=native_recovery.continuous(supply,self.size,reader.authorized,save_batch)
                    if rest:save_batch(rest)
                    self.checkpoint.update(continuous=self.size,photo=self.size)
                    self.store('PhotoRec',[],checkpoint=self.checkpoint)
                self.status['methods']['PhotoRec']='Finished. Continuous whole-source scan.'
                if not signatures:return
                return self.advanced(reader,False,True)
            except native_recovery.StagingSpace:
                self.status['methods']['Continuous PhotoRec']='Incomplete. Private space is insufficient. Windowed results can miss split files.'
            except (nr.NativeReleaseUnconfirmed,verified_image.IntegrityDenied):raise
            except SourceDenied as exc:
                self.check()
                if not signatures:raise
                self.status['methods']['PhotoRec']='Incomplete. '+summary(exc)
                return self.advanced(reader,False,True)
        def photo_search(block):
            with recovery_data.storage(self.db,self.check):
                return photo_worker(block)
        def photo_worker(block):
            while self.check():
                try:
                    return scan.native_scan_state(self.photo_subset(native_recovery.execute(
                        'photorec',block,'whole',self.check,on_batch=save_batch)), 'whole',0,len(block))
                except SourceDenied as exc:
                    if str(exc)!='Another confined native stage is active':raise
                    self.waiting('Waiting for the previous native search to finish.')
                    self.cancel.wait(.4)
        feedback=performance.Overlap()
        with ThreadPoolExecutor(max_workers=1,thread_name_prefix='xel-photorec') as pool:
            for start,end in windows:
                self.check()
                needs_photo=photo and self.checkpoint.get('photo',0)<end and 'PhotoRec' not in self.status['methods']
                if not needs_photo and (not (signatures or bridge) or state['offset']>=end):continue
                self.status.update(stage='Reading image data' if self.saved else 'Reading USB data',
                                   done=max(start,self.status.get("done",0)),total=self.size)
                started=time.monotonic()
                block=scan._window(reader,start,end)
                if getattr(self,'mixed',False):
                    self.gap_candidates(reader,block,start)
                # The CPU allowance and memory pressure can change while a large
                # image is open. Both methods still run when overlap is unsuitable.
                future=None
                allowed=(needs_photo and signatures and state['offset']<end
                         and performance.overlap_available(self.db))
                if allowed and feedback.parallel:
                    future=pool.submit(photo_search,block)
                if signatures or bridge:
                    def shared(pos,n):
                        if pos<start or pos+n>end:raise ImportDenied('Invalid scan checkpoint.')
                        return block[pos-start:pos-start+n]
                    while state['offset']<end:
                        self.check()
                        scan.advance(reader,state,self.size,read_range=shared,window_end=end)
                        entries,state['entries']=state['entries'],[]
                        if bridge:
                            entries=[e for e in entries if e['offset']<start and
                                     self.photo_subset([(os.path.splitext(e['path'][-1])[1],None)])]
                        for e in entries:
                            pos=e['offset']-start
                            stop=pos+e['bytes']
                            if e['offset']<0 or e['bytes']<=0 or stop<=0 or start+stop>self.size or pos>=len(block):
                                raise ImportDenied('Invalid signature range in scan checkpoint.')
                            # A header may precede the retained window. Hash
                            # that prefix through the same authorized reader,
                            # then reuse the in-memory tail without copying.
                            digest=hashlib.sha256()
                            while pos<0:
                                self.check()
                                length=min(-pos,scan.BLOCK)
                                digest.update(scan.read(reader,start+pos,length))
                                pos+=length
                            digest.update(memoryview(block)[pos:stop])
                            # A RIFF header declares its length up front. A valid
                            # file can continue beyond this detector window.
                            tail=len(block)
                            while tail<stop:
                                self.check()
                                length=min(stop-tail,scan.BLOCK)
                                digest.update(scan.read(reader,start+tail,length))
                                tail+=length
                            e['sha256']=digest.hexdigest()
                        self.checkpoint['signature']=state
                        self.store('File signature',entries,checkpoint=self.checkpoint)
                        if entries and bridge:
                            self.status['methods']['File signature']='Included contiguous matches spanning PhotoRec windows.'
                        self.status['done']=max(self.status['done'],state['offset'])
                if needs_photo:
                    try:
                        result=future.result() if future else photo_search(block)
                        checkpoint=dict(self.checkpoint,photo=end)
                        self.store('PhotoRec',result['entries'],result['native_payloads'],checkpoint)
                        self.checkpoint=checkpoint
                    except (SourceDenied,ImportDenied) as exc:
                        self.check()
                        if isinstance(exc,(verified_image.IntegrityDenied,nr.NativeReleaseUnconfirmed)):raise
                        self.status['methods']['PhotoRec']='Incomplete. '+summary(exc)
                        if not signatures:raise
                if allowed:feedback.record(len(block),time.monotonic()-started)
                self.status['done']=end
                del block

    def carve_ue(self,reader,volume=None):
        base=volume.slice.start if volume else 0
        size=volume.slice.length if volume else self.size
        scope="ue_free" if volume else "ue_scan"
        label="Unearth free space" if volume else "Unearth signatures"
        def read(pos,n):
            self.check()
            if pos<0 or pos+n>size:raise SourceDenied("Signature range outside source")
            return scan.read(reader,base+pos,n)
        def store(rows):
            batch=[]
            for pos,n,ext,digest in rows:
                absolute=base+pos
                hit=scan.match(ext,absolute,absolute+n)
                # Two carvers can disagree about the end of one candidate.
                # Preserve both on export. Equal bytes still merge by digest.
                hit['path']=[f"found-{absolute:012x}-{n}.{ext}"]
                hit.update(sha256=digest,source_revision=unearth_recovery.REVISION,
                           scope=scope,volume=volume.id if volume else None)
                batch.append(hit)
            self.store(label,batch)
        self.status.update(done=0,total=0)
        native_recovery.supervised(read,size,scope,reader.authorized,on_batch=store,
            types=self.checkpoint.get("types",""),nested=self.checkpoint.get("nested",False))

    def lost_ue(self,reader):
        sector=reader.sector
        result=native_recovery.supervised(lambda pos,n:scan.read(reader,pos,n),self.size,
                                          "ue_lost",reader.authorized)
        if type(result) is not list:raise SourceDenied("Invalid lost-volume report")
        existing=[(v.slice.start,v.slice.start+v.slice.length) for v in reader.volumes
                  if v.slice.length!=self.size or v.status=="readable"]
        possible={}
        for rec in result:
            if type(rec) is not dict:raise SourceDenied("Invalid lost-volume record")
            start,n,label=(rec.get(key) for key in ("offset","size","filesystem"))
            if (type(start) is not int or type(n) is not int or start<0 or n<=0 or
                start%sector or n%sector or start+n>self.size or label not in native_recovery.UNEARTH_LABELS.values()):
                continue
            if any(start<b and start+n>a for a,b in existing):continue
            possible[start,start+n]=label
        found=0
        for (start,end),label in possible.items():
            self.check()
            if any((start,end)!=(a,b) and start<b and end>a for a,b in possible):continue
            part=nr.Slice(start,end-start,sector)
            try:
                if nr.flagged_volume(reader.fd,part):continue
                fs,entries=nr.parse_listing(nr._run(reader.fd,part,["list"],reader.authorized,nr.MAX_LIST),
                                            source=(reader.fd,part),authorized=reader._index_grant())
                if native_recovery.UNEARTH_LABELS.get(fs)!=label:continue
                vid="lost-"+fs+"-"+str(start//sector)
                volume=nr.NativeVolume(vid,vid,fs,entries,part,end-start)
                self.volume_records(reader,[volume])
                self.named_volume(reader,volume,discovered=True)
                found+=1
                self.status["methods"][vid]="Checked at byte "+str(start)+". Partition table unchanged."
            except (nr.NativeReleaseUnconfirmed,verified_image.IntegrityDenied):raise
            except (SourceDenied,ImportDenied) as exc:
                self.check()
                self.status["methods"]["Volume at "+str(start)]="Incomplete. "+summary(exc)
        if any((k.startswith("Volume at ") or k.startswith("lost-")) and str(v).startswith("Incomplete")
               for k,v in self.status["methods"].items()):
            raise ImportDenied("One or more missing volumes could not be searched. Resume to retry.")
        return "Finished. "+str(found)+" independently verified missing volumes."

    def search(self,reader):
        methods=self.status['methods']
        mode=self.mode
        advanced=mode=='advanced'
        if advanced and self.checkpoint.get('completed'):
            # Preserve the same merge keys across a restart. Multiple original
            # paths remain independent even if the bytes happen to match.
            with self.db.connect() as c:
                for key,raw in c.execute("SELECT key,entry FROM recovery_items_r5 WHERE run=? AND (key LIKE 'record-%' OR key LIKE 'une-%') ORDER BY seq",(self.key,)):
                    item=json.loads(raw)
                    if 'Unearth' in item['methods'] and item.get('sha256'):
                        self.named_keys.setdefault(item['sha256'],key)
        whole_native=native_recovery.available() and self.binding["sector"] in (512,4096)
        native=whole_native and self.binding["sector"]==512
        self.status.update(stage='Checking directory records',done=0,total=0)
        def attempt(label,fn):
            previous=self.checkpoint.get('completed',{})
            if label in previous:
                methods[label]=previous[label]
                return
            self.status['stage']=label
            methods[label]='Running'
            try:
                result=fn()
                methods[label]='Finished' if result is None else result
                # Metadata inventory reconstructs the reader's volume objects.
                # Independent extraction stages do not need to be rerun.
                if label.startswith(('Unearth ','FAT16 free space')):
                    self.checkpoint.setdefault('completed',{})[label]=methods[label]
                    self.store(label,[],checkpoint=self.checkpoint)
            except (SourceDenied,ImportDenied) as exc:
                self.check()
                if isinstance(exc,(verified_image.IntegrityDenied,nr.NativeReleaseUnconfirmed)):raise
                message=summary(exc)
                if label=='Lost FAT16 partition' and (message.startswith(('No recognizable lost','Recognizable whole-volume','Existing readable filesystem','Create a saved image','Lost partition discovery requires'))):
                    methods[label]='Skipped. '+message
                elif label.startswith('FAT16 free space') and message.startswith(('Free-only','No independently readable')):
                    methods[label]='Skipped. '+message
                else:
                    methods[label]='Incomplete. '+message
                if not advanced and not (mode=='fast' and label.startswith('Unearth ')):raise
        if mode in ('advanced','fast','partition','free','unearth','records','ue_free','ue_lost'):
            if mode in ('unearth','ue_free','ue_lost'):
                try:reader.inventory(folder=())
                except (nr.NativeReleaseUnconfirmed,verified_image.IntegrityDenied):raise
                except SourceDenied:
                    if mode!='ue_lost':raise
                    reader.volumes=()
            elif advanced and self.checkpoint.get('fast'):
                reader.inventory(folder=())
                methods['Deleted records']='Finished. Reused the completed Fast search on this source.'
            elif mode!='partition':
                attempt('Deleted records',lambda: 'Finished' if self.records(reader) else
                        'The Sleuth Kit returned no records. Check each volume and engine below.')
            if mode=='partition':
                try:reader.inventory(folder=())
                except (nr.NativeReleaseUnconfirmed,verified_image.IntegrityDenied):raise
                except SourceDenied:pass
            volumes=getattr(reader,'volumes',())
            readable=[v for v in volumes if v.status=='readable']
            self.mixed=bool((mode=='partition' or advanced) and self.saved and native and readable and
                            not getattr(reader,'recovered_slice',None) and all(v.slice.length<self.size for v in volumes))
            if self.mixed and mode=='partition':
                for base in range(0,self.size,scan.BLOCK):
                    self.check()
                    self.status.update(stage='Checking gaps in the image',done=base,total=self.size)
                    self.gap_candidates(reader,scan._window(reader,base,min(base+scan.BLOCK,self.size)),base)
                attempt('Lost FAT16 partition',lambda:self.gap_records(reader))
            elif self.mixed:methods['Lost FAT16 partition']='Checking gaps during the signature search.'
            elif mode=='partition' or (advanced and not readable):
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
            if mode=='ue_free':
                eligible=[v for v in readable if v.filesystem in native_recovery.UNEARTH_LABELS]
                if not eligible:raise ImportDenied("No readable volume for an allocation map. Whole-source scan was not run.")
                for v in eligible:attempt('Unearth free space '+v.id,lambda v=v:self.carve_ue(reader,v))
            if mode=='unearth' or advanced or (mode=='fast' and unearth_recovery.available()):
                eligible=[v for v in readable if v.filesystem in native_recovery.UNEARTH_LABELS and (mode!="fast" or v.filesystem in ("ext2","ext3","ext4","hfs+","hfsx"))]
                if not eligible:
                    if mode!='fast':
                        methods['Unearth']='No readable FAT, exFAT, NTFS, ext2/3/4 or HFS+ volume.'
                elif not unearth_recovery.available():methods['Unearth']='The installed Unearth engine is unavailable.'
                else:
                    for v in eligible:
                        attempt('Unearth '+v.id,lambda v=v:self.named_volume(reader,v))
                if mode=='unearth' and 'Unearth' in methods:
                    raise ImportDenied(methods['Unearth'])
            if mode=='free' or advanced:
                if native and any(v.filesystem=='fat16' for v in readable):
                    for volume in readable:
                        if volume.filesystem!='fat16':continue
                        def free():
                            def save_free(batch):
                                if batch:
                                    value=scan.native_scan_state(self.photo_subset(batch),'free',0,self.size)
                                    self.store('PhotoRec free space',value['entries'],value['native_payloads'])
                            header=scan.read(reader,0,512)
                            if (len(volumes)==1 and not getattr(reader,'recovered_slice',None) and volume.slice.start
                                    and header[450] in (0x06,0x0e) and not any(header[462:510])):
                                geometry=scan._free_domain(reader,self.size,header=header)
                                candidates=scan.photo_windows(reader,self.size,geometry,on_batch=save_free)
                            else:
                                candidates=scan.volume_free_windows(reader,self.size,volume,on_batch=save_free)
                            for candidate in self.photo_subset(candidates):
                                value=scan.native_scan_state([candidate],'free',0,self.size)
                                self.store('PhotoRec free space',value['entries'],value['native_payloads'])
                            # Restrict long matches to an independently verified
                            # continuous free extent, including both endpoints.
                            if mode=='free' and self.size>native_recovery.MAX_INPUT:
                                _,spans=scan._fat16_map(reader,volume.slice.start//512,volume.slice.length//512)
                                for left,right in spans:
                                    if right-left<=native_recovery.MAX_OUTPUT:continue
                                    state=dict(offset=left,pending={},entries=[])
                                    while state['offset']<right:
                                        self.check()
                                        scan.advance(reader,state,right)
                                        entries,state['entries']=state['entries'],[]
                                        hits=[e for e in entries if e['offset']>=left and e['offset']+e['bytes']<=right and self.photo_subset([(os.path.splitext(e['path'][-1])[1],None)])
                                              and e['bytes']>native_recovery.MAX_OUTPUT
                                             ]
                                        if hits:self.store('Free-space file signature',hits)
                        attempt('FAT16 free space' if len(volumes)==1 else 'FAT16 free space '+volume.id,free)
                else:methods['FAT16 free space']='Skipped. Requires supported FAT16 and PhotoRec.'
        automatic=advanced and native_recovery.available() and unearth_recovery.available()
        if automatic:
            # Records are indexed first so a carved duplicate can retain its
            # named entry. Free ranges are scoped to a single verified slice.
            planned=[v for v in readable if v.filesystem in native_recovery.UNEARTH_LABELS]
            if not planned:methods['Unearth free space']='Skipped. No readable allocation map.'
            for v in planned:methods['Unearth free space '+v.id]='Scheduled'
            methods['Unearth signatures']='Scheduled'
            for v in planned:
                attempt('Unearth free space '+v.id,lambda v=v:self.carve_ue(reader,v))
        elif advanced:
            methods['Unearth signatures']='Unavailable. Requires the supervised Unearth engine.'
        if mode=='ue_lost' or (automatic and not any(v.slice.length==self.size and v.status=='readable' for v in getattr(reader,'volumes',()))):
            attempt('Unearth lost volumes',lambda:self.lost_ue(reader))
        if mode=='ue_scan' or automatic:
            attempt('Unearth signatures',lambda:self.carve_ue(reader))
        photo=(advanced or mode=='photorec') and whole_native
        signatures=advanced or mode=='signature'
        if photo or signatures:
            self.advanced(reader,photo,signatures)
            if getattr(self,'mixed',False):
                attempt('Lost FAT16 partition',lambda:self.gap_records(reader))
            if signatures:methods['File signature']='Finished'
            if photo:methods.setdefault('PhotoRec','Finished')
        if (advanced or mode=='photorec') and not whole_native:
            methods['PhotoRec']='Unavailable. Requires installed native recovery and supported sector geometry.'
        self.check()
        if not reader.authorized():raise SourceDenied('Source access changed.')
        if any(str(v).startswith('Incomplete') for v in methods.values()):
            self.status.update(complete=False,stage='Search incomplete. Review methods and resume unfinished work.')
        else:
            self.status.update(done=self.size,total=self.size,complete=True,stage='Search finished. Review methods and results.')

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
        if e.get('chunked') and data is None:
            data=recovery_data.Blocks(self.db,e)
        return e,data

    def preview(self,key,offset=0):
        e,data=self.candidate(key)
        size=e['bytes']
        if type(offset) is not int or offset<0 or (offset and offset>=size):
            raise ValueError('Preview position is outside this file.')
        length=min(size-offset,scan.PREVIEW)
        with self.reader(preview=True) as reader:
            buf=self.read(reader,e,data,offset,length)
        if len(buf)!=length:
            raise ImportDenied('Incomplete preview read. Try again.')
        return {'data':base64.b64encode(buf).decode(),'note':evidence(e),'size':size,'offset':offset,
                'locations':[v['method']+' · '+'/'.join(v['path']) for v in e.get('alternates',[])]}

    def prepare(self):
        p=self.options
        self.keys=selection(p)
        self.status['_export']=dict(selected=self.keys,processed=0,root=p.get('root'),parts=p.get('parts'),folder=p.get('folder',''))
        with self.db.connect() as c:
            self.total=sum(json.loads(lookup(c,self.key,k)['entry'])['bytes'] for k in self.keys)
        root=p.get('root')
        parts=p.get('parts')
        folder=p.get('folder','')
        if not isinstance(root,str) or root not in usb.locations() or not isinstance(parts,list):
            raise ValueError('Choose an approved destination.')
        if folder:storage.component(folder)
        with storage.directory(self.db,1,root,parts) as (grant,fd):
            self.status.update(destination='/'.join([usb.locations()[root],*parts,folder]).rstrip('/'),total=self.total)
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
                    if isinstance(data,recovery_data.Blocks):data.verify(self.check)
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
                            def confirm(inode,digest):
                                if entry.get("sha256") and entry["sha256"]!=digest:
                                    raise SourceDenied("Recovered bytes changed since the scan. Output retained as partial.")
                            usb.verified_file(dest,name,entry['bytes'],read,row,check,self.ws.app.state.imports.pacer,
                                              before_publish=confirm)
                            self.status['files']+=1
                        except FileExistsError:self.status['skipped'].append('/'.join(path))
                        self.writing=None
                        self.status['done']+=entry['bytes']
                        self.status['_export']['processed']+=1
                        self.persist()
        self.status['complete']=True
        self.status['stage']='Recovery complete' if not self.status['skipped'] else 'Finished with name conflicts'


def routes(app,administrator):
    @app.post('/api/recovery')
    def recovery(request:Request,payload:dict):
        if administrator(request)!=1:raise SourceDenied('Use the installer account.')
        with app.state.db.worker_connections():
            return app.state.recovery.request(payload)
