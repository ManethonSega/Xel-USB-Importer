"""One independently authorized successor to a released, partial mounted job."""
import contextlib
import hashlib
import json
import os

from . import storage
from .db import mounted_pending
from .devices import SourceDenied
from .importer import ImportDenied, decode, descend, encode, file_fd, identity, publication_stamp
from .job_grant import before_write
from .manifest_store import MAX_PAGE, canonical, checked_digest
from .rsync_import import source_entry
from .verified_publish import _hash_exact


def candidate(conn,uid,grant,parts,name,selection,parent,entries,*,staged=False):
    """Match only the same reviewed destination. No lookup by USB serial."""
    rows=conn.execute("""SELECT i.*,j.id FROM imports i JOIN jobs j ON i.job_id=j.id
        WHERE j.user_id=? AND j.state='interrupted' AND i.root_identity=?
        AND i.destination_parts=? AND i.destination_name=? AND i.selection=?
        AND i.parent_device=? AND i.parent_inode=? ORDER BY j.rowid""",
        (uid,json.dumps(grant,sort_keys=True),encode(parts),name,json.dumps(selection),*parent)).fetchall()
    old=None
    lineage=[]
    for row in rows:
        job=row['id']
        if (not row['output_inode'] or mounted_pending(conn,job)
                or conn.execute('SELECT 1 FROM reservations WHERE job_id=?',(job,)).fetchone()
                or conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='mounted-rsync'",(job,)).fetchone()):
            return None
        links=[r[0] for r in conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='continued-from'",(job,))]
        if links!=([old['id']] if old else []):return None
        if old and (row['output_device'],row['output_inode'])!=(old['output_device'],old['output_inode']):return None
        kinds=[r[0] for r in conn.execute("""SELECT kind FROM events WHERE job_id=?
            AND kind IN ('mounted-open','mounted-released') ORDER BY id""",(job,))]
        if kinds!=['mounted-open','mounted-released'] and (not old or kinds):return None
        lineage.append(job)
        old=dict(row)
    if not old:return None
    old['lineage']=frozenset(lineage)
    old['credit']=sum(published_sizes(conn,lineage).values())
    if conn.execute("SELECT COUNT(*) FROM import_entries WHERE job_id=?",(job,)).fetchone()[0]!=len(entries):
        return None
    roots=[]
    # Fresh plans contain unique paths. Match the original kind and size.
    # Projection can replace timestamps. The inventory digest checks those.
    if staged:
        if conn.execute("""SELECT 1 FROM admission.queue a WHERE NOT EXISTS(
            SELECT 1 FROM import_entries e WHERE e.job_id=? AND e.path=a.path AND e.kind=a.kind AND e.bytes=a.bytes)
            LIMIT 1""",(job,)).fetchone():return None
        roots=[decode(r[0]) for r in conn.execute(
            "SELECT path FROM admission.queue WHERE json_array_length(path)=1 LIMIT 129")]
    for e in (() if staged else entries):
        path=tuple(e['path'])
        if not conn.execute("SELECT 1 FROM import_entries WHERE job_id=? AND path=? AND kind=? AND bytes=?",
                            (job,encode(path),e['kind'],e['bytes'])).fetchone():return None
        if len(path)==1:roots.append(path)
    if not 1<=len(roots)<=128:return None
    old['folders']=[]
    for root in roots:
        folder=conn.execute("""SELECT device,inode FROM import_entries WHERE job_id=? AND path=?
            AND kind='dir' AND status IN ('created','pending')""",(job,encode(root))).fetchone()
        if not folder or not folder[1]:return None
        old['folders'].append((encode(root),*folder))
    return old


def published_sizes(conn,lineage):
    """Reservation credit only. Actual reuse still requires a verified restore."""
    sizes={}
    for job in lineage:
        for path,size in conn.execute("""SELECT dest_path,bytes FROM import_plan_entries
                WHERE job_id=? AND kind='file' AND status='published' AND source_sha256=staged_sha256
                AND output_ino=stage_ino AND output_dev=stage_dev""",(job,)):
            sizes[decode(path)]=size
    return sizes


def inherited_sizes(conn,prior):
    jobs=set()
    while prior:
        if prior in jobs:raise SourceDenied('Cyclic continuation history')
        jobs.add(prior)
        link=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='continued-from'",(prior,)).fetchone()
        prior=link[0] if link else None
    return published_sizes(conn,jobs)


def inherit(conn,job,old):
    conn.execute('UPDATE imports SET output_device=?,output_inode=? WHERE job_id=?',
                 (old['output_device'],old['output_inode'],job))
    for path,device,inode in old['folders']:
        result=conn.execute("""UPDATE import_entries SET device=?,inode=?
            WHERE job_id=? AND path=? AND kind='dir' AND status='pending'""",(device,inode,job,path))
        if result.rowcount!=1:raise ImportDenied('Interrupted volume changed')


def prior_volume(store,prior,kind):
    """Follow a single released chain back to the last proof of this volume."""
    seen=set()
    with store.db.connect() as conn:
        while prior:
            if prior in seen or mounted_pending(conn,prior) or not conn.execute(
                    "SELECT 1 FROM jobs WHERE id=? AND user_id=? AND state='interrupted'",
                    (prior,store.user)).fetchone():
                raise SourceDenied('Unconfirmed predecessor')
            seen.add(prior)
            if conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind=?",(prior,kind)).fetchone():
                return prior
            links=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='continued-from'",(prior,)).fetchall()
            if len(links)>1:raise SourceDenied('Ambiguous volume history')
            prior=links[0][0] if links else None
    return None


def _include(digest,source,item,check):
    if item['kind']=='excluded':return
    with source_entry(source,item,item['volume']) as fd:
        checksum=_hash_exact(fd,item['bytes'],check) if item['kind']=='file' else None
    values=[item[k] for k in ('raw_path','dest_path','kind','bytes','mtime_ns')]
    digest.update(canonical([*values,checksum]).encode())


def content_proof(store,source,route):
    """Hash the selected tree, independent of temporary Linux device numbers."""
    from .queue_mount import entries
    digest=hashlib.sha256(canonical(route).encode())
    for item in entries(store):_include(digest,source,item,store._authorize)
    return digest.hexdigest()


class VolumeProof:
    """Streaming scan sink. No manifest or destination changes during this pass."""
    def __init__(self,source,route,check):
        self.digest=hashlib.sha256(canonical(route).encode())
        self.source=source
        self.check=check

    def begin(self):
        self.check()

    def append(self,page):
        for entry in page:
            self.check()
            _include(self.digest,self.source,entry.row(),self.check)

    def seal(self,count,total):
        self.check()
        return self.digest.hexdigest()


def bind_volume(store,source,route,volume,selected,filesystem,view,prior,*,fixture=False):
    """Cover even the last selected partition before the first publication."""
    from .mounted_inventory import scan_manifest
    from .importer import ImportEngine
    sink=VolumeProof(source,route,store._authorize)
    proof=scan_manifest(sink,source,volume,selected,store.authorized,filesystem=filesystem,
                        mount_evidence=view,fixture=fixture)['manifest_digest']
    kind='volume-proof:'+volume
    if prior:
        owner=prior_volume(store,prior,kind)
        if owner:require_proof(store,owner,kind,proof)
        else:
            with store.db.connect() as conn:
                if conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind LIKE 'mounted-content:%'",
                                (prior,)).fetchone():
                    raise SourceDenied('Missing prior volume scope')
    with store.db.connect() as conn:
        store._authorize()
        ImportEngine._event(conn,store.job,kind,proof)


def mark_ready(conn,job):
    """A deliberate restart earns its own eligibility after full verification."""
    from .importer import ImportEngine
    if not conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='resume-ready'",(job,)).fetchone():
        ImportEngine._event(conn,job,'resume-ready','All selected volume contents recorded')


def require_proof(store,job,kind,proof):
    with store.db.connect() as conn:
        rows=conn.execute('SELECT detail FROM events WHERE job_id=? AND kind=?',(job,kind)).fetchall()
        if len(rows)!=1 or rows[0][0]!=proof:raise SourceDenied('Selected volume content changed')


@contextlib.contextmanager
def old_batch(store,prior,ordinal,path,prefix):
    from .importer import ImportEngine
    from .mounted_import import _private
    engine=ImportEngine(store.db,None)
    try:
        job=engine._owned(store.user,prior)
        with engine._dirs(job) as (_,stage):
            batch=f'batch-{(ordinal-1)//MAX_PAGE*MAX_PAGE}'
            with descend(stage,(*prefix,batch,*path[:-1])) as folder:
                _private(folder)
                try:os.stat(path[-1],dir_fd=folder,follow_symlinks=False)
                except FileNotFoundError:pass
                else:raise SourceDenied('Uncertain retained stage still present')
                yield folder
    finally:engine.shutdown()


def restore(store,prior,source,dest,route,proof,*,kind='mounted-content',prefix=()):
    """Revalidate all retained bytes before marking any as already published."""
    from .queue_mount import entries
    from .mounted_import import _private
    receipts=[]
    retained={}
    uncertain={}
    with store.db.connect() as conn:
        old=conn.execute("""SELECT e.detail FROM events e JOIN jobs j ON j.id=e.job_id
            WHERE e.job_id=? AND e.kind=? AND j.user_id=? AND j.state='interrupted'""",
            (prior,kind,store.user)).fetchall()
        if len(old)!=1 or old[0][0]!=proof or mounted_pending(conn,prior):
            raise SourceDenied('Source content changed or prior release unconfirmed')
        for item in entries(store):
            if item['kind']=='excluded':continue
            row=conn.execute("""SELECT e.* FROM import_plan_entries e JOIN import_plans p
                ON e.job_id=p.job_id AND e.revision=p.revision WHERE e.job_id=? AND e.revision=?
                AND p.state='sealed' AND e.dest_path=?""",(prior,store.rev,item['dest_path'])).fetchone()
            if not row or any(row[k]!=item[k] for k in ('kind','bytes','raw_path','volume','mtime_ns')):
                raise SourceDenied('Different prior mounted plan')
            if row['status'] not in ('publishing','published'):continue
            path=decode(item['dest_path'])[1:]
            output=(row['output_dev'],row['output_ino'])
            if row['status']=='publishing':
                with descend(dest,path[:-1]) as folder:
                    try:os.stat(path[-1],dir_fd=folder,follow_symlinks=False)
                    except FileNotFoundError:continue
                if row['kind']!='file':raise SourceDenied('Unknown directory after interrupted publication')
                output=(row['stage_dev'],row['stage_ino'])
            retained[path]=output
            checksum=None
            if row['kind']=='dir':
                with descend(dest,path) as folder:
                    if _private(folder)[:2]!=output:raise SourceDenied('Retained directory changed')
            else:
                checksum=checked_digest(row['source_sha256'])
                with source_entry(source,item,item['volume']) as original,descend(dest,path[:-1]) as parent:
                    fd=file_fd(parent,path[-1])
                    try:
                        stamp=publication_stamp(fd)
                        source_stamp=publication_stamp(original)
                        if (identity(fd)!=output or output!=(row['stage_dev'],row['stage_ino'])
                                or os.fstat(fd).st_mtime_ns!=item['mtime_ns'] or checksum!=row['staged_sha256']
                                or _hash_exact(fd,row['bytes'],store._authorize)!=checksum
                                or _hash_exact(original,row['bytes'],store._authorize)!=checksum
                                or stamp!=publication_stamp(fd) or source_stamp!=publication_stamp(original)):
                            raise SourceDenied('Retained bytes, timestamp or identity changed')
                        retained[path]=stamp
                        if row['status']=='publishing':
                            with old_batch(store,prior,row['ordinal'],path,prefix) as staged:
                                os.fsync(fd)
                                os.fsync(staged)
                                os.fsync(parent)
                                uncertain[path]=(row['ordinal'],identity(staged),identity(parent))
                    finally:os.close(fd)
            receipts.append((row['stage_dev'],row['stage_ino'],*output,checksum,checksum,item['ordinal']))
    def walk(fd,relative):
        store._authorize()
        for name in os.listdir(fd):
            path=relative+(name,)
            if path not in retained:raise SourceDenied('Unrecognized retained output')
            expected=retained.pop(path)
            if len(expected)==2:
                with descend(fd,(name,)) as child:
                    if _private(child)[:2]!=expected:raise SourceDenied('Retained directory replaced')
                    yield walk(child,path)
            else:
                if path in uncertain:
                    ordinal,batch,parent=uncertain[path]
                    with old_batch(store,prior,ordinal,path,prefix) as staged:
                        if identity(staged)!=batch or identity(fd)!=parent:raise SourceDenied('Recovery parents changed')
                fresh=file_fd(fd,name)
                try:
                    if publication_stamp(fresh)!=expected:raise SourceDenied('Retained output replaced')
                finally:os.close(fresh)
    storage.walk_directories(walk(dest,()))
    if retained:raise SourceDenied('Missing retained output')
    with store.db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        store._plan(conn,'sealed')
        if not before_write(store.authorized):raise SourceDenied('Continuation authorization withdrawn')
        for receipt in receipts:
            changed=conn.execute("""UPDATE import_plan_entries SET status='published',attempt=1,
                stage_dev=?,stage_ino=?,output_dev=?,output_ino=?,source_sha256=?,staged_sha256=?
                WHERE ordinal=? AND job_id=? AND revision=? AND status='planned' AND attempt=0""",
                (*receipt,store.job,store.rev))
            if changed.rowcount!=1:raise SourceDenied('Stale continuation')
        store._authorize()
    return frozenset(r[-1] for r in receipts)


def recover_released(db,*,waiting_only=False,method='D+'):
    """Retry only our exact startup hold. Older or unrelated holds stay intact."""
    import time
    from .dplus_hotplug import manager_request
    from .generation_journal import release_key
    from .importer import ImportEngine
    from .db import release_reservations
    from .jobs import source_release_unconfirmed
    query="""SELECT j.id,j.user_id,e.detail,cd.device_id,j.state,q.reason,q.created,
        (SELECT detail FROM events WHERE job_id=j.id AND kind='guest-epoch')
        FROM jobs j JOIN events e ON j.id=e.job_id
        JOIN connection_details cd ON cd.connection_id=j.connection_id
        LEFT JOIN source_quarantine q ON q.device_id=cd.device_id
        WHERE ((j.state='running' AND q.reason IS NULL AND ?=0) OR
               (j.state='interrupted' AND q.reason LIKE ?))
        AND j.operation='import' AND e.kind='mounted-claim'
        AND NOT EXISTS (SELECT 1 FROM jobs other JOIN connection_details o ON other.connection_id=o.connection_id
            WHERE other.id<>j.id AND o.device_id=cd.device_id AND (other.state IN ('running','queued')
             OR EXISTS (SELECT 1 FROM events op WHERE op.job_id=other.id AND op.kind='mounted-open'
                 AND NOT EXISTS (SELECT 1 FROM events cl WHERE cl.job_id=other.id
                    AND cl.kind='mounted-released' AND cl.id>op.id))))
        AND (SELECT COUNT(*) FROM events WHERE job_id=j.id AND kind='mounted-claim')=1
        AND EXISTS (SELECT 1 FROM events WHERE job_id=j.id AND kind='mounted-open' AND id<e.id)"""
    params=(int(waiting_only),method+' awaiting release %')
    with db.connect() as conn:
        pending=[tuple(row) for row in conn.execute(query,params) if mounted_pending(conn,row[0])]
    for snapshot in pending:
        job,uid,detail,device,state,reason,created,epoch=snapshot
        if (method=='C')!=(epoch is not None):continue
        try:key=release_key(job,uid,json.loads(detail)['digest'])
        except (ValueError,TypeError,KeyError,SourceDenied,RecursionError):continue
        hold=method+' awaiting release '+key
        if reason is not None and reason!=hold:continue
        try:
            if method=='C':
                from .c_client import guest_released
                released=guest_released(key,epoch)
            else:
                reply=manager_request(dict(op='slots-released',key=key))
                released=reply.get('protocol')=='generation-v2' and reply.get('released') is True
        except (ValueError,TypeError,KeyError,OSError,SourceDenied,RecursionError):
            released=False
        if not released and reason:continue
        with db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            check=conn.execute(query+' AND j.id=?',(*params,job)).fetchone()
            if not check or tuple(check)!=snapshot or not mounted_pending(conn,job):continue
            if reason:
                event=conn.execute("""SELECT 1 FROM events WHERE job_id=? AND kind='mounted-release-pending'
                            AND detail=? AND created=?""",(job,key,created)).fetchone()
                if not event:continue
                conn.execute('DELETE FROM source_quarantine WHERE device_id=? AND reason=? AND created=?',
                             (device,hold,created))
            if source_release_unconfirmed(conn,device):
                conn.rollback()
                continue
            if released:
                ImportEngine._event(conn,job,'mounted-released',method+' supervisor confirmed exact worker and source release')
                release_reservations(conn,job)
                message='Service restarted. Waiting for a matching source to verify retained files.'
            else:
                now=time.time()
                conn.execute('INSERT INTO source_quarantine VALUES(?,?,?)',(device,hold,now))
                conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,'mounted-release-pending',?,?)",
                             (job,key,now))
                message=f'Service restarted. Waiting for the {method} supervisor to confirm source release.'
            if state=='running':ImportEngine._event(conn,job,'interrupted',message)
            conn.execute("UPDATE jobs SET state='interrupted',detail=? WHERE id=?",(message,job))
