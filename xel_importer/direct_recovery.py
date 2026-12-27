"""One confirmed, read-only deleted-entry scan per fresh source review.

Reuse the ordinary source queue and protected reader. No device name, raw
offset, executable, candidate filename or job ID comes from the client.
"""
import contextlib
import hashlib
import itertools
import json
import os
import time

from . import jobs, storage
from .devices import SourceDenied
from .importer import (ImportDenied, descend, encode, file_fd, hash_fd, identity,
                       portable_name, publication_stamp, rename_exclusive)
from .native_process import NativeReleaseUnconfirmed
from .reviewed_import import ReviewedImportAdapter, ReviewedImports


def route_for(engine, cid):
    routes = engine.adapter
    route = routes.choose(cid) if isinstance(routes, ReviewedImports) else routes
    if (type(route) is not ReviewedImportAdapter or not route.require_expiring_intent
            or not route.uses_registry_observation or not route.record.read_only
            or not route.record.eligible or route.connection.id != cid
            or not (route.c_deployment_review or route.dplus_deployment_review)
            or route.automatic_parent):
        raise SourceDenied('A current independent read-only drive review is required')
    return route


def recovery_folder(route):
    review=route.c_deployment_review or route.dplus_deployment_review
    return getattr(review,'recovery_folder',None)


def scope_key(route,grant):
    from .auto_resume import descriptor
    source=descriptor(route)
    if not source:raise SourceDenied('No independent scan source')
    material=[source,route.root,route.parts,route.parent,route.name,grant]
    return hashlib.sha256(json.dumps(material,sort_keys=True).encode()).hexdigest()


def restart_candidate(conn,route,grant):
    from .auto_resume import waiting
    uid,cid=route.operator,route.connection.id
    row=conn.execute("""SELECT j.id,j.connection_id,j.state,e.detail FROM jobs j
        JOIN connection_details d ON d.connection_id=j.connection_id
        LEFT JOIN events e ON e.job_id=j.id AND e.kind='scan-scope'
        WHERE j.user_id=? AND d.device_id=? ORDER BY j.rowid DESC LIMIT 1""",
        (uid,route.connection.device)).fetchone()
    if (not row or row['state']!='interrupted' or row['connection_id']==cid
            or row['detail']!=scope_key(route,grant) or not waiting(conn,row['id'])):return
    prior=conn.execute("""SELECT detail FROM events WHERE job_id=? AND kind='scan-proof' ORDER BY id DESC LIMIT 1""",
                       (row['id'],)).fetchone()
    if not prior:return
    proof=json.loads(prior[0])
    if not conn.execute("""SELECT 1 FROM source_events WHERE id=? AND user_id=? AND connection_id=?
            AND (kind='once' OR (kind='auto-continue' AND detail=?))""",
            (proof['decision'],uid,row['connection_id'],row['id'])).fetchone():return
    if conn.execute("""SELECT 1 FROM source_events e JOIN connection_details d ON d.connection_id=e.connection_id
            WHERE e.user_id=? AND d.device_id=? AND e.id>? AND
            e.kind IN ('once','revoke','block','unblock','auto-continue')""",
            (uid,route.connection.device,proof['decision'])).fetchone():return
    if conn.execute("SELECT 1 FROM connection_blocks WHERE user_id=? AND connection_id=?",(uid,cid)).fetchone():return
    jobs.require_source_clear(conn,route.connection.device)
    return row['id'],proof['digest']


def restart(engine,route):
    # The monitor holds the application review lock. No generic drive grant
    # is created. Only this scan may use the successor's one-use receipt.
    if route.preflight_used or route._intent_stamp or route.automatic_parent or not recovery_folder(route):return
    from types import SimpleNamespace
    cid,uid=route.connection.id,route.operator
    with engine.manager.lock,route.lock:
        engine.manager.require_idle_source(route.connection.device)
        with route.db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            grant=storage.grant_snapshot(conn,uid,route.root)
            prior=restart_candidate(conn,route,grant)
            if not prior:return
            route._require_unused_job(conn)
            conn.execute("""INSERT INTO source_events(connection_id,user_id,kind,detail,created)
                       VALUES(?,?,'auto-continue',?,?)""",(cid,uid,route.import_job,time.time()))
        try:
            return submit(engine,uid,SimpleNamespace(connection=cid,root=route.root,parts=route.parts,
                         name=recovery_folder(route),confirm_healthy=True),prior=prior)
        except BaseException:
            # Never repurpose the new intent as an unrelated import.
            route.preflight_used=True
            with route.db.connect() as conn:
                conn.execute("""INSERT INTO source_events(connection_id,user_id,kind,detail,created)
                           VALUES(?,?,'revoke',?,?)""",(cid,uid,'Scan restart refused',time.time()))
            raise


def submit(engine, uid, payload, *, prior=None,start_options=None):
    if payload.confirm_healthy is not True:
        raise ImportDenied('Confirm a healthy disposable source or use a saved image')
    cid = payload.connection
    route = route_for(engine, cid)
    folder=recovery_folder(route)
    if not folder or folder!=payload.name:
        raise SourceDenied('No independent scan destination for this drive')
    route.bind_preview_scope(cid, uid, payload.root, payload.parts, route.name)
    start_options=start_options or {}
    route.check_start_time(start_options.get("not_before"))
    manager = engine.manager
    job = route.import_job
    with manager.lock, route.lock:
        manager.require_idle_source(route.connection.device)
        if route.preflight_used or route.lease is not None:
            raise ImportDenied('Start a direct scan before browsing under a fresh review')
        route.validate_request(cid, uid, payload.root, payload.parts, route.name)
        with storage.directory(route.db,uid,route.root,route.parts) as (grant,parent):
            portable_name(folder,os.fpathconf(parent,'PC_NAME_MAX'))
            with route.db.connect() as conn:
                conn.execute('BEGIN IMMEDIATE')
                jobs.require_source_clear(conn,route.connection.device)
                route._require_unused_job(conn)
                if (grant!=route.grant or identity(parent)!=route.parent
                        or storage.mount_id(parent)!=route.mount
                        or storage.grant_snapshot(conn,uid,route.root)!=grant
                        or route._intent(conn)!=route._intent_stamp):
                    raise SourceDenied('Source or destination permission changed')
                engine._path_conflict(conn,grant,route.parts,folder,route.parent)
                if engine._existing(parent,folder) is not None:
                    raise ImportDenied('Recovery needs a new, empty destination')
                conn.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?)',
                    (job,uid,cid,route.root,encode((*route.parts,folder)),'direct','queued',
                     time.time(),'Waiting to scan deleted files'))
                if prior:
                    from .auto_resume import waiting
                    if not waiting(conn,prior[0]):raise SourceDenied('Restart withdrawn')
                    engine._event(conn,job,'continued-from',prior[0])
                    engine._event(conn,job,'scan-expected',prior[1])
                    # The prior identity remains authoritative if a lookalike
                    # disconnects or fails revalidation before this scan starts.
                    engine._event(conn,job,'scan-proof',json.dumps(dict(digest=prior[1],decision=route._intent_stamp[1])))
                    engine._event(conn,job,'automatic-continuation','Restarting in a separate recovery folder')
                engine._event(conn,job,'scan-scope',scope_key(route,grant))
                manager._register(conn,job,**start_options)
            route.preflight_used=True
    manager.wake.set()
    return job


@contextlib.contextmanager
def protected_reader(route):
    from .native_reader import AuthorityStream, ImageReader
    route._preflight_event('reviewed-preflight-start')
    reader=None
    try:
        try:
            from .active_transfer import pulse
            grant=route._read_grant(lambda grant,fd:True)
            def authorized():
                if not grant():return False
                pulse(route.c_deployment_review or route.dplus_deployment_review)
                return True
            reader=route._open(route.preflight_job,authorized,scan=True)
        except NativeReleaseUnconfirmed:
            raise
        except SourceDenied:
            route._preflight_event('reviewed-preflight-released')
            raise
        try:
            if type(reader) is not ImageReader or type(reader.fd) is not AuthorityStream:
                raise SourceDenied('Direct scan requires an independent read channel')
            # Only this bounded, confirmed job can use deleted-entry parsing.
            reader.direct_channel=reader.fd
            yield reader
        finally:
            reader.direct_channel=None
            reader.close()
    except NativeReleaseUnconfirmed:
        jobs.quarantine_source(route.db,route.connection.id,'Direct scan release unconfirmed')
        raise
    finally:
        # A missing receipt on a crash remains a durable source lock.
        if reader is not None and reader.fd is None and not reader.native_release_unconfirmed:
            route._preflight_event('reviewed-preflight-released')


def export(reader,volume,entry,out,filename,check):
    """Use a generated filename. Keep the untrusted source name in the report."""
    partial=filename+'.partial'
    check()
    fd=os.open(partial,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=out)
    try:
        digest=hashlib.sha256()
        n=0
        while n<entry.size:
            length=min(1048576,entry.size-n)
            block=reader.read(volume,entry.path,n,length,deleted=True,attribute_id=entry.attribute_id)
            if len(block)!=length:raise SourceDenied('Short read from deleted entry')
            check(length)
            if os.write(fd,block)!=length:raise ImportDenied('Incomplete recovery output')
            digest.update(block)
            n+=length
        os.fsync(fd)
        stamp=publication_stamp(fd)
        os.lseek(fd,0,os.SEEK_SET)
        if hash_fd(fd,check)!=(n,digest.hexdigest()):
            raise ImportDenied('Recovery output did not match the read bytes')
        check()
        if publication_stamp(fd)!=stamp or not os.path.samestat(
                os.fstat(fd),os.stat(partial,dir_fd=out,follow_symlinks=False)):
            raise ImportDenied('Recovery staging file changed')
        rename_exclusive(out,partial,out,filename)
        os.fsync(out)
        published=file_fd(out,filename)
        try:
            if (not os.path.samestat(os.fstat(fd),os.fstat(published))
                    or hash_fd(published,check)!=(n,digest.hexdigest())):
                raise ImportDenied('Published recovery output changed')
        finally:os.close(published)
        check()
        return digest.hexdigest(),publication_stamp(fd)
    finally:os.close(fd)


def scan(engine,route,reader):
    folder=recovery_folder(route)
    db=route.db
    job=route.import_job
    # Record the disk signature before either potentially long enumeration.
    # An interrupted initial enumeration can only restart from this evidence.
    head=hashlib.sha256()
    size=reader.fd.size
    for offset in sorted({0,max(0,size-4096),*((size*i//8)//4096*4096 for i in range(1,8))}):
        block=reader.fd.read(offset,min(4096,size-offset))
        if len(block)!=min(4096,size-offset):raise SourceDenied('Incomplete drive identity check')
        head.update(encode([offset,len(block)]).encode())
        head.update(block)
    signature=head.hexdigest()
    with db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        expected=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='scan-expected'",(job,)).fetchone()
        if expected and expected[0].split('/')[0]!=signature:
            raise SourceDenied('Source signature changed. Waiting for the original drive.')
        if not expected:
            engine._event(conn,job,'scan-proof',json.dumps(dict(digest=signature,decision=route._intent_stamp[1])))
    volumes=reader.inventory()
    if not volumes or any(v.status!='readable' or v.filesystem not in
            ('fat16','fat32','ntfs','exfat') for v in volumes):
        raise ImportDenied('Direct scanning needs readable FAT16, FAT32, exFAT or NTFS volumes. Use an image.')
    entries=reader.deleted_inventory()
    count=sum(map(len,entries.values()))
    # Check partition headers, independent source ranges, and the complete
    # metadata inventory before publishing anything under a successor.
    proof=hashlib.sha256()
    for offset in sorted({v.slice.start for v in volumes}):
        block=reader.fd.read(offset,min(4096,size-offset))
        if len(block)!=min(4096,size-offset):raise SourceDenied('Incomplete drive identity check')
        proof.update(encode([offset,len(block)]).encode())
        proof.update(block)
    for volume in volumes:
        proof.update(encode([volume.id,volume.filesystem,volume.slice.start,volume.slice.length]).encode())
        for entry in itertools.chain(volume.entries,entries.get(volume.id,())):
            proof.update(encode([entry.path,entry.kind,entry.size,entry.inode,entry.mtime_ns,
                                 entry.sequence,entry.attribute_id]).encode())
    fingerprint=signature+'/'+proof.hexdigest()
    with storage.directory(db,route.operator,route.root,route.parts) as (grant,parent):
        if (grant!=route.grant or identity(parent)!=route.parent or storage.mount_id(parent)!=route.mount
                or not route._local()):
            raise SourceDenied('Destination changed')
        with db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            expected=conn.execute("SELECT detail FROM events WHERE job_id=? AND kind='scan-expected'",(job,)).fetchone()
            if expected and expected[0] not in (signature,fingerprint):
                raise SourceDenied('Drive data changed. Existing recovery results preserved.')
            engine._event(conn,job,'scan-proof',json.dumps(dict(digest=fingerprint,decision=route._intent_stamp[1])))
            engine._event(conn,job,'candidates',str(count))
            block=max(os.fstatvfs(parent).f_frsize,4096)
            total=sum(((e.size+block-1)//block+1)*block for group in entries.values() for e in group)
            if total>=2**63 or total>engine._capacity(conn,parent)['usable_bytes']:
                raise ImportDenied('Insufficient free space for recovery candidates')
            conn.execute('INSERT INTO reservations VALUES(?,?,?)',(job,route.root,total))
        jobs.checkpoint(db,job)
        os.mkdir(folder,0o700,dir_fd=parent)
        with descend(parent,(folder,)) as out:
            proofs={}
            def check(needed=0):
                if needed:
                    with db.connect() as conn:
                        if engine._capacity(conn,out,job)['usable_bytes']<needed:
                            raise ImportDenied('Space reserved for other jobs. Partial output retained.')
                jobs.checkpoint(db,job)
                reader.fd.check()
                if not route._local():
                    raise SourceDenied('Drive or folder permission changed')
                with descend(parent,(folder,)) as current:
                    if identity(current)!=identity(out):raise ImportDenied('Recovery folder changed')
            number=done=0
            for volume,group in entries.items():
                for entry in group:
                    number+=1
                    name=f'candidate-{number:08d}.bin'
                    with db.connect() as conn:
                        engine._event(conn,job,'candidate',json.dumps([name,volume,*entry.path]))
                        if entry.stream_name or entry.path_uncertain:
                            engine._event(conn,job,'metadata',json.dumps(dict(file=name,stream=entry.stream_name,
                                                                      uncertain=entry.path_uncertain)))
                    digest,proofs[name]=export(reader,volume,entry,out,name,check)
                    done+=entry.size
                    with db.connect() as conn:
                        conn.execute('INSERT INTO manifests VALUES(?,?,?,?,1)',(job,encode([name]),entry.size,digest))
                        jobs.progress(conn,job,done,'saving possible deleted files')
            check()
            for name,stamp in proofs.items():
                check()
                saved=file_fd(out,name)
                try:
                    if publication_stamp(saved)!=stamp:raise ImportDenied('A saved recovery candidate changed')
                finally:os.close(saved)
            check()
            if len(proofs)!=count or set(os.listdir(out))!=set(proofs):
                raise ImportDenied('Recovery folder contents changed')
            return count


def run(engine,job):
    db=engine.db
    route=None
    state='interrupted'
    detail='Scan interrupted. Preserve earlier results.'
    try:
        with db.connect() as conn:
            row=conn.execute("SELECT * FROM jobs WHERE id=? AND operation='direct' AND state='queued'",(job,)).fetchone()
            if not row:return
            conn.execute("UPDATE jobs SET state='running',detail='Scanning deleted entries' WHERE id=?",(job,))
        route=route_for(engine,row['connection_id'])
        if job!=route.import_job or not route.preflight_used:raise SourceDenied('Review changed')
        path=json.loads(row['relative_path'])
        if path[-1]!=recovery_folder(route):raise SourceDenied('Recovery folder changed')
        route.validate_request(row['connection_id'],row['user_id'],row['root_id'],path[:-1],route.name)
        jobs.checkpoint(db,job)
        from .active_transfer import transfer_scope
        review=route.c_deployment_review or route.dplus_deployment_review
        intent=(route.operator,route.connection.id,route._intent_stamp)
        with transfer_scope(review,intent,scan=True),protected_reader(route) as reader:
            count=scan(engine,route,reader)
        jobs.checkpoint(db,job)
        state='completed'
        detail=f'{count} possible deleted files saved. Check their contents before relying on them.'
    except OSError as exc:
        detail=f'Recovery I/O failure ({exc.errno}). Check drive and destination space. Partial output retained.'
    except (SourceDenied,ImportDenied,storage.StorageDenied) as exc:
        detail=str(exc)[:500]
    with db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT request FROM job_controls WHERE job_id=?',(job,)).fetchone()[0]:
            state,detail='interrupted','Operator stopped scan. Output retained.'
        if (route is not None and state=='interrupted' and not conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='control'",(job,)).fetchone()
                and conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='scan-proof'",(job,)).fetchone()
                and not jobs.source_release_unconfirmed(conn,route.connection.device)):
            engine._event(conn,job,'resume-ready','Waiting for fresh independent scan review')
            detail+=' A matching drive can restart in a separate folder.'
        engine.manager._queued_stop(conn,job,state,detail)
