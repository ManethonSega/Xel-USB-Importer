"""Disposable integration candidate for mounted manifest-to-archive import.

Only trusted callers with a broker-pinned source, private exclusive output
roots, live authorization and a real capacity reservation may invoke this.
No production grant, HTTP route, SMB ACL, restart orchestration or cleanup
of retained failed stages is provided by this module.
"""
import contextlib
import os
import stat

from .job_grant import before_write
from . import storage
from .devices import SourceDenied
from .importer import descend,file_fd,identity
from .manifest_store import MAX_PAGE
from .mounted_inventory import scan_manifest
from .rsync_import import _raw_path,source_entry,stage_page
from .verified_publish import publish_staged_file


def _check(authorized,*,force=False):
    if (before_write(authorized) if force else authorized()) is not True:raise SourceDenied('Mounted import authorization revoked')


def _private(fd):
    st=os.fstat(fd)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o077:
        raise SourceDenied('Exclusive private output directory required')
    return st.st_dev,st.st_ino,storage.mount_id(fd)


def _empty(fd):
    with os.scandir(fd) as entries:
        if next(entries,None) is not None:raise SourceDenied('New empty output directory required')


def _output_roots(stage,dest):
    a,b=_private(stage),_private(dest)
    if a==b or (a[0],a[2])!=(b[0],b[2]):
        raise SourceDenied('Separate stage and destination on the same mount required')
    return a,b


@contextlib.contextmanager
def _published_descend(store,root,volume,parts,authorized):
    """Walk only the exact previously acknowledged private destination chain."""
    _check(authorized)
    expected=store.published_parents(volume,parts)
    mount=storage.mount_id(root);fd=os.dup(root)
    try:
        for name,proof in zip(parts,expected):
            _check(authorized)
            child=os.open(storage.component(name),storage.DIR_FLAGS,dir_fd=fd)
            os.close(fd);fd=child
            if _private(fd)!=(proof[0],proof[1],mount):
                raise SourceDenied('Published destination ancestor was replaced')
        _check(authorized)
        yield fd
    finally:os.close(fd)


def _set_mtime(fd,row):
    st=os.fstat(fd)
    if type(row['mtime_ns']) is not int:raise SourceDenied('Missing observed mtime')
    os.utime(fd,ns=(st.st_atime_ns,row['mtime_ns']))
    if os.fstat(fd).st_mtime_ns!=row['mtime_ns']:
        raise SourceDenied('Destination did not preserve observed mtime')


def publish_page(store,source_root,stage_root,dest_root,volume,after,authorized,retained=frozenset()):
    """Publish the staged bounded page, without replacing an archive entry."""
    roots=_output_roots(stage_root,dest_root)
    page=store.page(after,MAX_PAGE)
    if page['state']!='sealed':raise SourceDenied('Exact sealed plan required')
    count=0
    for row in page['entries']:
        _check(authorized)
        if row['volume']!=volume:raise SourceDenied('Unexpected volume in publication page')
        if row['kind']=='excluded' and row['status']=='skipped':continue
        if row['ordinal'] in retained and row['status']=='published':continue
        if row['kind'] not in ('dir','file') or row['status']!='staged':
            raise SourceDenied('Exact staged entry required')
        _,names=_raw_path(row,volume)
        ordinal,attempt=row['ordinal'],row['attempt']
        @contextlib.contextmanager
        def parents():
            _check(authorized)
            if _output_roots(stage_root,dest_root)!=roots:
                raise SourceDenied('Output roots changed')
            with descend(stage_root,names[:-1]) as stage,_published_descend(store,dest_root,volume,names[:-1],authorized) as dest:
                _private(stage);_private(dest)
                yield stage,dest
        with source_entry(source_root,row,volume) as source:
            if row['kind']=='file':
                # rsync --times usually already preserved the exact value.
                # Repair only a precision mismatch on the opened, pinned stage.
                publish_staged_file(store,ordinal,attempt,source,names[-1],parents,authorized,
                                    preserve_time=_set_mtime)
            else:
                # Publish a directory entry without moving its staged children.
                # Persist intent before mkdir. An interrupted intent is NOT
                # automatically marked successful or removed on restart.
                with parents() as (stage,dest),descend(stage,(names[-1],)) as staged:
                    if _private(staged)[:2]!=(row['stage_dev'],row['stage_ino']):
                        raise SourceDenied('Staged directory identity changed')
                    _check(authorized);os.fsync(staged);os.fsync(stage)
                    store.advance(ordinal,'staged','verified',attempt)
                    store.advance(ordinal,'verified','publishing',attempt)
                    _check(authorized)
                    with source_entry(source_root,row,volume):pass
                    _check(authorized,force=True)
                    os.mkdir(names[-1],mode=0o700,dir_fd=dest)
                    with descend(dest,(names[-1],)) as published:
                        output=_private(published)[:2]
                        os.fsync(published);os.fsync(dest)
                        _check(authorized,force=True)
                        # Reopen the acknowledged parent chain and newly
                        # created directory before recording its identity.
                        with parents() as (_,fresh),descend(fresh,(names[-1],)) as observed:
                            if _private(observed)[:2]!=output:
                                raise SourceDenied('New destination directory was replaced')
                            store.advance(ordinal,'publishing','published',attempt,output=output)
        count+=1
    return {'next':page['next'],'published':count}


def _finish_directories(store,source_root,dest_root,volume,authorized):
    # All descendants already exist. utime on a child does not change its
    # parent's directory mtime. Stream the rows again without an unbounded list.
    cursor=0
    while True:
        page=store.page(cursor,MAX_PAGE)
        for row in page['entries']:
            _check(authorized)
            if row['kind']=='excluded' and row['status']=='skipped':continue
            if row['status']!='published':raise SourceDenied('Publication incomplete')
            if row['kind']=='dir':
                _,names=_raw_path(row,volume)
                with source_entry(source_root,row,volume),_published_descend(store,dest_root,volume,names,authorized) as fd:
                    if _private(fd)[:2]!=(row['output_dev'],row['output_ino']):
                        raise SourceDenied('Published directory was replaced')
                    _check(authorized,force=True)
                    _set_mtime(fd,row);os.fsync(fd)
        if page['next'] is None:break
        cursor=page['next']
    os.fsync(dest_root)


def run_mounted_import(store,source_root,stage_root,dest_root,volume,selected,authorized,reserve,
                       *,fixture=False,filesystem=None,mount_evidence=None,page_gate=None,route=None,prior=None,multiple=False):
    """One new reviewed volume; retained stage and durable intent on failure.

    reserve is an independent caller-owned capacity/reservation gate. The
    caller retains it until cleanup and does not expose the private archive
    during verification. Fixture=True is only for local disposable unit tests.
    """
    _check(authorized);_output_roots(stage_root,dest_root)
    _empty(stage_root)
    if not prior:_empty(dest_root)
    elif not route:raise SourceDenied('No continuation scope')
    source=identity(source_root)
    if source in (identity(stage_root),identity(dest_root)):
        raise SourceDenied('Source and output must be distinct')
    plan=scan_manifest(store,source_root,volume,selected,authorized,fixture=fixture,filesystem=filesystem,mount_evidence=mount_evidence)
    _check(authorized)
    if reserve(plan['logical_bytes'],plan['count']) is not True:
        raise SourceDenied('Independent import capacity reservation required')
    retained=frozenset()
    if route:
        from .mounted_continuation import content_proof, prior_volume, restore
        from .importer import ImportEngine
        proof=content_proof(store,source_root,route)
        if multiple:
            from .mounted_continuation import require_proof
            require_proof(store,store.job,'volume-proof:'+volume,proof)
        kind='mounted-content:'+volume if multiple else 'mounted-content'
        if prior:
            owner=prior_volume(store,prior,kind)
            if owner:
                retained=restore(store,owner,source_root,dest_root,route,proof,
                                 kind=kind,prefix=(volume,) if multiple else ())
            else:
                # The previous worker never reached this partition.
                _empty(dest_root)
        with store.db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            store._plan(conn,'sealed')
            ImportEngine._event(conn,store.job,kind,proof)
            if not multiple and not prior:
                ImportEngine._event(conn,store.job,'resume-ready','Selected volume content recorded')
            if prior:ImportEngine._event(conn,store.job,'revalidated',str(len(retained)))
    cursor=count=0
    while True:
        _check(authorized)
        if page_gate is not None and page_gate(store.page(cursor,MAX_PAGE)['entries']) is not True:
            raise SourceDenied('Insufficient unreserved space for next batch')
        name=f'batch-{cursor}'
        _check(authorized,force=True)
        os.mkdir(name,mode=0o700,dir_fd=stage_root)
        with descend(stage_root,(name,)) as batch:
            staged=stage_page(store,source_root,batch,volume,cursor,authorized,fixture=fixture,mount_evidence=mount_evidence,retained=retained)
            published=publish_page(store,source_root,batch,dest_root,volume,cursor,authorized,retained)
            if staged['next']!=published['next'] or staged['staged']!=published['published']:
                raise SourceDenied('Staging and publication page disagree')
            count+=published['published']
        if staged['next'] is None:break
        cursor=staged['next']
    _finish_directories(store,source_root,dest_root,volume,authorized)
    _check(authorized)
    return dict(plan,published=count)
