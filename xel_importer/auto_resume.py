"""Re-admit only a released, interrupted mounted import under a new review."""
import hashlib
import json
import logging
import sqlite3
import threading
import time

from . import storage
from .db import mounted_pending
from .devices import SourceDenied
from .importer import ImportDenied, encode
from .jobs import require_source_clear
from .manifest_store import canonical


def descriptor(adapter):
    """Match the reader and medium hints before permitting a new inventory."""
    r=adapter.record
    dplus=adapter.dplus_deployment_review
    method='C' if adapter.c_deployment_review else 'D+' if dplus and not dplus.image_review else None
    if not method or not r.eligible or not r.read_only:return None
    return hashlib.sha256(canonical([method,r.port,r.model,r.serial_hint,r.size,r.sector,
                                     adapter.connection.device]).encode()).hexdigest()


def inventory_digest(adapter,selection):
    # Keep the original parser timestamps separate from the projected mount
    # timestamps. Ignore temporary Linux device numbers and access times.
    h=hashlib.sha256(canonical(selection).encode())
    for v in adapter.volumes:
        scope=v.slice
        h.update(canonical([v.id,v.filesystem,v.label,v.status,v.size,
                            [scope.start,scope.length,scope.sector] if scope else None]).encode())
        for e in v.entries:
            h.update(canonical([e.path,e.kind,e.size,e.mtime_ns,e.inode]).encode())
    return h.hexdigest()


def mark_scope(conn,engine,adapter,job,selection,prior,digest=None):
    key=descriptor(adapter)
    if not key:
        if prior:raise ImportDenied('Continuation requires an import-only review')
        return
    if digest is None:digest=inventory_digest(adapter,selection)
    parent=getattr(adapter,'automatic_parent',None)
    if parent and (not prior or prior['id']!=parent or pending(conn,adapter,claimed=True)!=
                   (parent,selection,digest)):
        raise ImportDenied('Interrupted import scope changed before registration')
    if prior:
        old=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='resume-scope'",
                         (prior['id'],)).fetchall()
        if old:
            info=json.loads(old[0][0])
            if len(old)!=1 or (info['source'],info['inventory'])!=(key,digest):
                raise ImportDenied('Interrupted source or inventory changed')
        elif len(prior['folders'])!=1 or not conn.execute(
                "SELECT 1 FROM events WHERE job_id=? AND kind='mounted-content'",(prior['id'],)).fetchone():
            raise ImportDenied('Legacy job lacks continuation evidence')
    engine._event(conn,job,'resume-scope',canonical(dict(source=key,inventory=digest,
        decision=adapter._intent_stamp[1])))
    if parent:
        engine._event(conn,job,'automatic-continuation','Rechecking the original selection')
        engine._event(conn,job,'resume-ready','Original volume proofs retained')


def bind_partitions(adapter,row,routes,stream):
    """Check all selected partition headers before any successor may publish."""
    h=hashlib.sha256(canonical(routes).encode())
    for _,_,start,length,_ in routes:
        h.update(stream.read(start,min(4096,length)))
    proof=h.hexdigest()
    from .importer import ImportEngine
    with adapter.db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        parent=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='continued-from'",
                            (row['id'],)).fetchone()
        if parent:
            previous=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='partition-proof'",
                                  (parent[0],)).fetchall()
            if ((previous and (len(previous)!=1 or previous[0][0]!=proof))
                    or (not previous and adapter.automatic_parent)):
                raise SourceDenied('Selected partitions changed')
        ImportEngine._event(conn,row['id'],'partition-proof',proof)
        if adapter.c_deployment_review:
            ImportEngine._event(conn,row['id'],'guest-epoch',adapter.c_deployment_review.epoch)


def pending(conn,adapter,*,claimed=False):
    key=descriptor(adapter)
    if not key:return None
    uid,cid=adapter.operator,adapter.connection.id
    rows=conn.execute("""SELECT j.id,j.connection_id,j.state,j.created,i.selection,i.root_identity,
            i.output_inode,e.detail FROM jobs j JOIN imports i ON i.job_id=j.id
            LEFT JOIN events e ON e.job_id=j.id AND e.kind='resume-scope'
            WHERE j.user_id=? AND j.root_id=? AND i.destination_parts=? AND i.destination_name=?
            AND i.parent_device=? AND i.parent_inode=? AND j.id<>? ORDER BY j.rowid DESC LIMIT 1""",
            (uid,adapter.root,encode(adapter.parts),adapter.name,*adapter.parent,adapter.import_job)).fetchone()
    if (not rows or rows['state']!='interrupted' or not rows['output_inode'] or not rows['detail']
            or rows['connection_id']==cid):return None
    job=rows['id']
    info=json.loads(rows['detail'])
    if info['source']!=key or mounted_pending(conn,job):return None
    if not conn.execute("""SELECT 1 FROM source_events WHERE id=? AND user_id=? AND connection_id=?
            AND (kind='once' OR (kind='auto-continue' AND detail=?))""",
            (info['decision'],uid,rows['connection_id'],job)).fetchone():return None
    if not conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='mounted-released'",(job,)).fetchone():return None
    if not conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='resume-ready'",(job,)).fetchone():return None
    if conn.execute("""SELECT 1 FROM events WHERE job_id=? AND kind IN
            ('control','mounted-rsync','resume-disabled') UNION ALL
            SELECT 1 FROM reservations WHERE job_id=?""",(job,job)).fetchone():return None
    if not claimed and conn.execute("SELECT 1 FROM jobs WHERE id=?",(adapter.import_job,)).fetchone():return None
    if conn.execute("""SELECT 1 FROM source_events e JOIN connection_details d
            ON d.connection_id=e.connection_id WHERE e.user_id=? AND d.device_id=?
            AND e.id>? AND e.kind IN ('revoke','block','unblock')""",
            (uid,adapter.connection.device,info['decision'])).fetchone():return None
    if conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(uid,cid)).fetchone():return None
    if not claimed and conn.execute("""SELECT 1 FROM source_events WHERE user_id=? AND connection_id=?
            AND kind IN ('once','revoke','block','unblock','auto-continue')""",(uid,cid)).fetchone():return None
    if storage.grant_snapshot(conn,uid,adapter.root)!=json.loads(rows['root_identity']):return None
    require_source_clear(conn,adapter.connection.device)
    return job,json.loads(rows['selection']),info['inventory']


def resume(engine,adapter):
    """Called under the app review lock. No generic source grant is created."""
    if adapter.preflight_used or adapter._intent_stamp is not None or adapter.automatic_parent:return
    uid,cid=adapter.operator,adapter.connection.id
    from . import performance
    manager=engine.manager
    with manager.lock:
        manager.require_idle_source(adapter.connection.device)
        if len(manager.active)>=performance.settings(engine.db)['slots']:return
        with engine.db.connect() as conn:
            if conn.execute("SELECT 1 FROM jobs WHERE state='queued' LIMIT 1").fetchone():return
    with engine.db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        scope=pending(conn,adapter)
        if not scope:return
        parent,selection,digest=scope
        conn.execute("""INSERT INTO source_events(connection_id,user_id,kind,detail,created)
                        VALUES(?,?,'auto-continue',?,?)""",(cid,uid,adapter.import_job,time.time()))
    adapter.automatic_parent=parent
    adapter.automatic_owner=threading.current_thread()
    try:return _register(engine,adapter,uid,cid,parent,selection,digest)
    finally:adapter.automatic_owner=None


def _register(engine,adapter,uid,cid,parent,selection,digest):
    target=(cid,uid,adapter.root,adapter.parts,adapter.name)
    args=(uid,cid,*target[2:],selection)
    adapter.bind_preview_scope(*target)
    preview=engine.preview(*args)
    if (not preview['can_start'] or preview.get('continuation')!=parent
            or inventory_digest(adapter,selection)!=digest):
        raise ImportDenied('Original job or volume inventory no longer matches')
    job=adapter.reviewed_job_for(*target,selection)
    return engine.prepare(*args,reviewed_job=job,reviewed_plan=adapter.require_plan(preview['plan_id']))


def waiting(conn,job):
    return conn.execute("""SELECT 1 FROM events WHERE job_id=? AND kind='resume-ready'
        AND NOT EXISTS (SELECT 1 FROM events x WHERE x.job_id=? AND
           x.kind IN ('control','resume-disabled','mounted-rsync'))
        AND NOT EXISTS (SELECT 1 FROM events x WHERE x.kind='continued-from' AND x.detail=?)""",
        (job,job,job)).fetchone() is not None


def monitor(stop,db,lock,refresh,state):
    """Discover fresh supervisor reviews without depending on an open browser."""
    from .reviewed_import import ReviewedImports
    while not stop.wait(1):
        try:
            with db.connect() as conn:
                if not conn.execute("""SELECT 1 FROM jobs j JOIN events e ON e.job_id=j.id
                        WHERE j.state='interrupted' AND (e.kind='resume-ready' OR e.kind='mounted-release-pending')
                        AND NOT EXISTS (SELECT 1 FROM events x WHERE x.job_id=j.id AND
                            x.kind IN ('control','resume-disabled','mounted-rsync'))
                        AND NOT EXISTS (SELECT 1 FROM events x WHERE x.kind='continued-from'
                            AND x.detail=j.id) LIMIT 1""").fetchone():continue
            with lock:
                if stop.is_set():return
                refresh()
                current=state.reviewed_import
                if current is None:continue
                routes=current.routes.values() if isinstance(current,ReviewedImports) else (current,)
                for adapter in routes:
                    if stop.is_set():return
                    try:
                        from .direct_recovery import restart
                        if not restart(state.imports,adapter):resume(state.imports,adapter)
                    except (SourceDenied,ImportDenied,storage.StorageDenied,OSError,ValueError,KeyError,TypeError):
                        if getattr(adapter,'automatic_parent',None):
                            with db.connect() as conn:
                                state.imports._event(conn,adapter.automatic_parent,'continuation-held',
                                    'Automatic continuation stopped. Check source, folder and access.')

        except (sqlite3.Error,OSError,SourceDenied,ImportDenied,storage.StorageDenied,ValueError):
            logging.getLogger(__name__).warning('Automatic import review unavailable')
