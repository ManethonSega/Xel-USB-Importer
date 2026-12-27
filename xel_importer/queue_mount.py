"""One independently authorized mounted volume in an ordinary reserved import.

Only the consumer process receives a mounted directory. The web queue keeps
the original reviewed lease, existing destination verification and final state
transition. No destination paths or mount options come from a worker request.
"""
import hashlib
import json
import os
import select
import sys
import time
from pathlib import Path

from .job_grant import JobGrant, before_write, writable, current_writer, watch_commits
from . import storage
from .db import Database
from .devices import SourceDenied
from .importer import ImportEngine, decode, encode, identity, estimate
from .jobs import progress, require_source_clear, stage
from .manifest_store import ManifestStore, canonical, checked_digest
from .mount_view import MountView, verify_mount_view
from .mounted_import import run_mounted_import
from .reviewed_import import current_operator_intent

VOLUME='volume-01'
FIELDS=('id','user_id','connection_id','root_id','destination_parts','destination_name',
        'stage_name','selection','medium_id','fingerprint','parent_device','parent_inode',
        'root_identity','reserved_bytes','estimated_bytes','output_device','output_inode',
        'stage_device','stage_inode')


def scope_digest(row,generation,stamp,route):
    data=[checked_digest(generation),stamp,route,[row[key] for key in FIELDS]]
    return hashlib.sha256(canonical(data).encode()).hexdigest()


def volume_mask(selection,count):
    if not 1<=count<=128:
        raise SourceDenied('Unqualified volume count')
    if selection is None:return (1<<count)-1
    if type(selection) is not list or not selection:raise SourceDenied('Missing partition selection')
    names={f'volume-{i+1:02}':1<<i for i in range(count)}
    mask=0
    for path in selection:
        if type(path) is not list or not path or type(path[0]) is not str or path[0] not in names:
            raise SourceDenied('Unknown selected partition')
        mask|=names[path[0]]
    return mask


def selected_routes(routes,mask):
    from .filesystems import POLICIES
    if type(mask) is not int or not 1<=len(routes)<=128 or not 0<mask<1<<len(routes):
        raise SourceDenied('Invalid partition mask')
    result=[]
    for i,(scope,family) in enumerate(routes):
        if not mask&(1<<i):continue
        if family not in POLICIES:raise SourceDenied('Unsupported or unsafe selected volume')
        result.append([i+1,family,scope.start,scope.length,scope.sector])
    return result


def volume_selection(selection,vid):
    if selection is None:return None
    return choose_paths([path for path in selection if path[0]==vid],vid)


def choose_paths(selection,vid=VOLUME):
    if selection is None or selection==[[vid]]:return None
    if type(selection) is not list or not selection:raise SourceDenied('Empty mounted selection')
    result=[]
    for path in selection:
        if type(path) is not list or len(path)<2 or path[0]!=vid:
            raise SourceDenied('Mounted selection spans unsupported volumes')
        try:result.append(tuple(storage.component(part).encode('utf-8') for part in path[1:]))
        except (UnicodeError,TypeError,storage.StorageDenied) as exc:
            raise SourceDenied('Unqualified mounted path') from exc
    return tuple(result)


def require_unlimited(conn):
    row=conn.execute('SELECT rate_mib FROM performance WHERE id=1').fetchone()
    if row is None or row[0] is not None:
        raise SourceDenied('Aggregate copy limit requires the paced reader')


def batch_space(rows,block):
    # Source files move from stage into place without duplicating payload.
    # Each batch has a new private root and its own ancestor directories.
    directories={()}
    chosen=[]
    for row in rows:
        if row['kind']=='excluded':continue
        parts=decode(row['dest_path'])[1:]
        depth=len(parts) if row['kind']=='dir' else len(parts)-1
        directories.update(parts[:n] for n in range(1,depth+1))
        chosen.append(dict(bytes=row['bytes'],status='pending'))
    return estimate(chosen,block)+block*len(directories)


def reconcile_entries(queue,manifest,vid=VOLUME):
    expected={}
    for entry in queue:
        path=decode(entry['path'])
        if path==(vid,) and entry['kind']=='dir' and entry['status']=='created':continue
        if (len(path)<2 or path[0]!=vid or entry['status']!='pending'
                or entry['kind'] not in ('file','dir') or path in expected):
            raise SourceDenied('Unqualified queued inventory')
        expected[path]=(entry['kind'],entry['bytes'])
    for item in manifest:
        if item['kind']=='excluded':
            if item['status']=='skipped' and item['detail'].startswith('Unselected '):continue
            raise SourceDenied('Mounted selection contains an unqualified entry')
        if (item['volume']!=vid or item['status']!='planned'
                or expected.pop(decode(item['dest_path']),None)!=(item['kind'],item['bytes'])):
            raise SourceDenied('Mounted tree differs from reviewed inventory')
    if expected:raise SourceDenied('Mounted tree is missing reviewed entries')


def entries(store):
    cursor=0
    while True:
        page=store.page(cursor)
        if page['state']!='sealed':raise SourceDenied('Unsealed mounted plan')
        yield from page['entries']
        if page['next'] is None:return
        cursor=page['next']


def project_verified(engine,row,store,authorized,final=True):
    """Project verified pages. Only the complete final check issues the job receipt."""
    job=row['id']
    with engine.db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        verified=conn.execute("SELECT COALESCE(SUM(bytes),0) FROM import_entries WHERE job_id=? AND kind='file' AND status='verified'",(job,)).fetchone()[0]
        projected=0
        for item in entries(store):
            if item['kind']=='excluded' and item['status']=='skipped':continue
            if item['status']!='published':raise SourceDenied('Incomplete mounted publication')
            path=encode(decode(item['dest_path']))
            status='created'
            digest=None
            if item['kind']=='file':
                status='verified'
                digest=checked_digest(item['source_sha256'])
                if digest!=item['staged_sha256']:raise SourceDenied('Mounted verification hashes differ')
                verified+=item['bytes']
                conn.execute('INSERT INTO manifests VALUES(?,?,?,?,1)',(job,path,item['bytes'],digest))
            updated=conn.execute("""UPDATE import_entries SET status=?,device=?,inode=?,expected_hash=?,
                mtime_ns=?,atime_ns=?,detail=? WHERE job_id=? AND path=? AND kind=? AND bytes=? AND status='pending'""",
                (status,item['output_dev'],item['output_ino'],digest,item['mtime_ns'],item['atime_ns'],
                 canonical(dict(mtime_readback_ns=item['mtime_ns'],mtime_result='exact',
                                destination_precision_ns=None,source_time=json.loads(item['time_evidence']),
                                name=json.loads(item['name_evidence']),source_path_hex=json.loads(item['raw_path']))),
                 job,path,item['kind'],item['bytes']))
            if updated.rowcount!=1:raise SourceDenied('Queued inventory changed during copy')
            projected+=1
            if projected%256==0:
                if verified>row['estimated_bytes'] or not before_write(authorized):
                    raise SourceDenied('Projection no longer authorized')
                conn.execute("UPDATE imports SET bytes_verified=? WHERE job_id=?",(verified,job))
                conn.commit()
                conn.execute("BEGIN IMMEDIATE")
                store._plan(conn,'sealed')
        if verified>row['estimated_bytes'] or (final and verified!=row['estimated_bytes']) or not before_write(authorized):
            raise SourceDenied('Verified total or job authority changed')
        if final and conn.execute("SELECT 1 FROM import_entries WHERE job_id=? AND status='pending'",(job,)).fetchone():
            raise SourceDenied('Incomplete verified inventory')
        conn.execute('UPDATE imports SET bytes_verified=? WHERE job_id=?',(verified,job))
        progress(conn,job,verified,'releasing mounted source')
        if final:engine._event(conn,job,'mounted-rsync','Verified mounted rsync publication')


def active_reservation(conn,job,uid,cid):
    return conn.execute("""SELECT j.state,r.bytes,r.root_id,d.device_id FROM jobs j
        JOIN job_controls ctl ON ctl.job_id=j.id AND ctl.request IS NULL
        JOIN reservations r ON r.job_id=j.id JOIN connections c ON c.id=j.connection_id
        JOIN connection_details d ON d.connection_id=c.id WHERE j.id=? AND j.user_id=?
        AND j.connection_id=? AND c.attached=1 AND j.operation='import'""",(job,uid,cid)).fetchone()


def consume(db,source,pipe,config,view):
    engine=ImportEngine(db,None)
    try:
        job=config['job']
        row=engine._record(job)
        uid,cid=row['user_id'],row['connection_id']
        if (uid,row['root_id'],decode(row['destination_parts']),row['destination_name'],
            row['parent_device'],row['parent_inode'])!=(config['operator'],config['root'],tuple(config['parts']),
            config['name'],*config['parent']):
            raise SourceDenied('Worker destination differs from independent review')
        grant=json.loads(row['root_identity'])
        if (grant['kind'],grant['path'],grant['source'])!=('cifs',config['root_path'],config['share']):
            raise SourceDenied('Unexpected worker destination mount')
        with db.connect() as conn:
            previous=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='mounted-claim'",(job,)).fetchall()
            admitted=None
            multiple=len(config['routes'])>1
            proving=config.get('proof_only',False)
            if config['index']!=config['routes'][0][0] or (multiple and not proving):
                if len(previous)!=1:raise SourceDenied('Prior volume admission missing')
                admitted=tuple(json.loads(previous[0][0])['intent'])
            elif previous:raise SourceDenied('Transfer already admitted')
            stamp=current_operator_intent(conn,uid,cid,job=job,admitted=admitted)
        if not stamp or scope_digest(row,config['generation'],stamp,config['routes'])!=config['digest']:
            raise SourceDenied('Independent job scope changed')
        routes=config['routes']
        idx=config['index']
        vid=f'volume-{idx:02}'
        selected=volume_selection(json.loads(row['selection']),vid)
        final=idx==routes[-1][0]
        with db.connect() as conn:
            reservation=active_reservation(conn,job,uid,cid)
            if not reservation:raise SourceDenied('Missing active reservation')
            if not previous:
                engine._event(conn,job,'mounted-claim',canonical(dict(intent=stamp,digest=config['digest'])))
            held=reservation['bytes']
            prior=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='continued-from'",(job,)).fetchone()

        with watch_commits(db) as unchanged, engine._dirs(row) as (output,staging),engine._tracked_dir(row,output,(vid,)) as volume:
            block=os.fstatvfs(staging).f_frsize
            parent=(row['parent_device'],row['parent_inode'])
            mount=storage.mount_id(output)
            parts=decode(row['destination_parts'])
            next_heartbeat=0
            def permitted():
                with db.connect() as conn:
                    conn.execute('BEGIN')
                    require_unlimited(conn)
                    current=active_reservation(conn,job,uid,cid)
                    if (not current or tuple(current[:3])!=('running',held,row['root_id'])
                            or current_operator_intent(conn,uid,cid,job=job,admitted=stamp)!=stamp
                            or conn.execute('SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?',(uid,cid)).fetchone()):
                        return False
                    require_source_clear(conn,current['device_id'])
                    if storage.grant_snapshot(conn,uid,row['root_id'])!=grant:return False
                return True

            def live():
                nonlocal next_heartbeat
                if select.select([pipe],[],[],0)[0] or not writable(staging,volume,output):return False
                if not unchanged(held,permitted):return False
                if time.monotonic()>=next_heartbeat:
                    if os.write(pipe,b'.')!=1:return False
                    next_heartbeat=time.monotonic()+5
                return not select.select([pipe],[],[],0)[0]

            def walk():
                if not current_writer(grant['path'],parts,parent,mount):return False
                verify_mount_view(source,view)
                with db.connect() as conn:
                    space=engine._capacity(conn,staging,job)
                    if space['free_bytes']<space['minimum_free_bytes']+space['reserved_bytes']:return False
                with engine._dirs(row) as (out,work),engine._tracked_dir(row,out,(vid,)) as folder:
                    if identity(folder)!=identity(volume) or identity(work)!=identity(staging):return False
                return not select.select([pipe],[],[],0)[0]

            authorized=JobGrant(live,walk)
            store=ManifestStore(db,uid,job,idx,config['generation'],config['digest'],authorized)
            route=next(r for r in routes if r[0]==idx)
            if proving:
                from .mounted_continuation import bind_volume, mark_ready
                stage(db,job,'checking all selected volumes')
                bind_volume(store,source,route,vid,selected,config['filesystem'],view,prior[0] if prior else None)
                if final:
                    with db.connect() as conn:mark_ready(conn,job)
                return
            if multiple:
                with db.connect() as conn:
                    proofs=[r[0] for r in conn.execute(
                        "SELECT kind FROM events WHERE job_id=? AND kind LIKE 'volume-proof:%' ORDER BY id",(job,))]
                if proofs!=[f'volume-proof:volume-{r[0]:02}' for r in routes]:
                    raise SourceDenied('Incomplete volume check')

            from .mounted_continuation import inherited_sizes
            with db.connect() as conn:
                credit=inherited_sizes(conn,prior[0]) if prior else {}
            def page_space(rows):
                return batch_space(rows,block)-sum(credit.get(decode(r['dest_path']),0)
                    for r in rows if r['kind']=='file')
            def page_gate(rows):
                needed=page_space(rows)
                with db.connect() as conn:
                    return before_write(authorized) and engine._capacity(conn,staging,job)['usable_bytes']>=needed
            def reserve(size,count):
                nonlocal held
                # Both tables have unique destination paths. Match each manifest
                # row by the queue key and check cardinality without two full maps.
                other_need=total=matched=expected=prior_credit=0
                with db.connect() as conn:
                    for e in conn.execute('SELECT path,kind,status,bytes FROM import_entries WHERE job_id=?',(job,)):
                        path=decode(e['path'])
                        if path[0]!=vid:
                            if e['status']=='pending':
                                other_need+=estimate((e,),block)+block-credit.get(path,0)
                            continue
                        prior_credit+=credit.get(path,0)
                        if path==(vid,) and e['kind']=='dir' and e['status']=='created':continue
                        if len(path)<2 or e['status']!='pending' or e['kind'] not in ('file','dir'):
                            raise SourceDenied('Unqualified queued inventory')
                        expected+=1
                        if e['kind']=='file':total+=e['bytes']
                    for item in entries(store):
                        if item['kind']=='excluded':
                            if item['status']=='skipped' and item['detail'].startswith('Unselected '):continue
                            raise SourceDenied('Mounted selection contains an unqualified entry')
                        if (item['volume']!=vid or item['status']!='planned' or decode(item['dest_path'])[0]!=vid
                                or not conn.execute("""SELECT 1 FROM import_entries WHERE job_id=? AND path=?
                                    AND status='pending' AND kind=? AND bytes=?""",
                                    (job,encode(decode(item['dest_path'])),item['kind'],item['bytes'])).fetchone()):
                            raise SourceDenied('Mounted tree differs from reviewed inventory')
                        matched+=1
                    if matched!=expected:raise SourceDenied('Mounted tree is missing reviewed entries')
                needed=cursor=0
                while True:
                    page=store.page(cursor)
                    needed+=page_space(page['entries'])
                    if page['next'] is None:break
                    cursor=page['next']
                needed+=other_need
                remaining=size-prior_credit
                if (size!=total or held<remaining
                        or remaining<0 or needed<0 or not before_write(authorized)):return False
                with db.connect() as conn:
                    conn.execute('BEGIN IMMEDIATE')
                    require_unlimited(conn)
                    if needed>engine._capacity(conn,staging,job)['usable_bytes']:return False
                    changed=conn.execute('UPDATE reservations SET bytes=? WHERE job_id=? AND root_id=? AND bytes=?',
                                         (needed,job,row['root_id'],held))
                    if changed.rowcount!=1:return False
                    held=needed
                stage(db,job,'copying and verifying mounted files')
                return True
            stage(db,job,'scanning mounted source')
            def copy(work):
                run_mounted_import(store,source,work,volume,vid,selected,authorized,reserve,
                                   filesystem=config['filesystem'],mount_evidence=view,page_gate=page_gate,
                                   route=route,multiple=multiple,
                                   prior=prior[0] if prior else None)
            if len(routes)>1:
                from .importer import descend
                if not before_write(authorized):raise SourceDenied('Staging authorization withdrawn')
                os.mkdir(vid,mode=0o700,dir_fd=staging)
                with descend(staging,(vid,)) as work:copy(work)
            else:copy(staging)
            project_verified(engine,row,store,authorized,final)
    finally:engine.shutdown()


def consumer_result(run):
    from .importer import ImportDenied
    from .native_process import NativeReleaseUnconfirmed
    try:
        run()
    except NativeReleaseUnconfirmed:
        return 21
    except (ImportDenied,storage.StorageDenied,SourceDenied) as exc:
        # Keep names, paths and source data out of service diagnostics.
        if __name__=='__main__':
            import traceback
            location=traceback.extract_tb(exc.__traceback__)[-1]
            print('Stopped mounted transfer',type(exc).__name__,location.name,location.lineno,file=sys.stderr)
        return 20
    return 0


if __name__=='__main__':
    status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    if os.geteuid()==0 or status['NoNewPrivs'].strip()!='1' or any(
            int(status[k],16) for k in ('CapEff','CapPrm','CapBnd','CapInh','CapAmb')):
        raise SourceDenied('Capability-free worker required')
    source,pipe=map(int,sys.argv[1:3])
    config=json.loads(sys.argv[3])
    db=Database(Path(config['state']))
    with db.worker_connections():
        sys.exit(consumer_result(lambda:consume(db,source,pipe,config,MountView(**config['view']))))
