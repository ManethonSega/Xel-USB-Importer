"""Manifest-backed file publication core for trusted, already-authorized callers.

The caller supplies an exact read-only source FD and a re-opening context
manager for the reviewed private stage and authorized destination parents.
The stage must have no remaining writing process and both directories must
be protected by the destination access contract. This is not a grant,
reservation, path resolver, restart reconciler or SMB qualification.
"""
import fcntl
import hashlib
import json
import os
import stat

from .job_grant import before_write
from . import storage
from .importer import CHUNK, ImportDenied, file_fd, publication_stamp, rename_exclusive


def _directory(fd):
    st=os.fstat(fd)
    if not stat.S_ISDIR(st.st_mode):
        raise ImportDenied('Expected reviewed directory descriptor')
    return st.st_dev,st.st_ino,storage.mount_id(fd)


def _parents(stage,dest):
    st=os.fstat(stage)
    if st.st_uid!=os.geteuid() or st.st_mode&0o077:
        raise ImportDenied('Stage parent is not private to the publisher')
    a,b=_directory(stage),_directory(dest)
    if a==b or a[0]!=b[0] or a[2]!=b[2]:
        raise ImportDenied('Stage and destination must be distinct on the same mount')
    return a,b


def _hash_exact(fd,size,check):
    """Fixed extent plus EOF; reject short, overlong or changed inputs."""
    digest=hashlib.sha256()
    offset=0
    while offset<size:
        check()
        chunk=os.pread(fd,min(CHUNK,size-offset),offset)
        if not chunk:raise ImportDenied('Short file during independent verification')
        digest.update(chunk)
        offset+=len(chunk)
    check()
    if os.pread(fd,1,size):raise ImportDenied('Unexpected bytes beyond manifest extent')
    return digest.hexdigest()


def publish_staged_file(store,ordinal,attempt,source_fd,stage_name,parents,authorized,*,preserve_time=None):
    """Verify, record intent, publish without replacement and record exact output.

    Any exception after intent leaves the durable publishing state for a
    separate reconciler. Never delete or overwrite a conflicting artifact.
    The caller must serialize this job and guarantee exclusive stage writers.
    """
    def check(*, force=False):
        if (before_write(authorized) if force else authorized()) is not True:
            raise ImportDenied('Publication authorization changed')

    check()
    page=store.page(ordinal-1,1)
    if (page['state']!='sealed' or len(page['entries'])!=1 or
            page['entries'][0]['ordinal']!=ordinal):
        raise ImportDenied('Exact sealed manifest entry required')
    row=page['entries'][0]
    if (row['kind'],row['status'],row['attempt'])!=('file','staged',attempt):
        raise ImportDenied('Exact staged attempt required')
    dest_name=json.loads(row['dest_path'])[-1]
    storage.component(stage_name);storage.component(dest_name)
    size=row['bytes'];expected=(row['stage_dev'],row['stage_ino'])
    if fcntl.fcntl(source_fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:
        raise ImportDenied('Source descriptor must be read only')
    source_stamp=publication_stamp(source_fd)
    if source_stamp[2]!=size or source_stamp[:2]==expected:
        raise ImportDenied('Source size or distinct identity mismatch')
    if row.get('source_stamp') is not None and tuple(json.loads(row['source_stamp']))!=source_stamp:
        raise ImportDenied('Source identity differs from sealed manifest')

    with parents() as (stage,dest):
        pinned=_parents(stage,dest)
        fd=file_fd(stage,stage_name)
        try:
            staged_stamp=publication_stamp(fd)
            if (staged_stamp[:2],staged_stamp[2])!=(expected,size):
                raise ImportDenied('Staged identity or size differs from manifest')
            if preserve_time is not None and type(row.get('mtime_ns')) is not int:
                raise ImportDenied('Missing observed mtime')
            if row.get('mtime_ns') is not None and staged_stamp[3]!=row['mtime_ns']:
                if preserve_time is None:raise ImportDenied('Staged timestamp differs from manifest')
                check(force=True)
                preserve_time(fd,row)
                staged_stamp=publication_stamp(fd)
                if (staged_stamp[:3],staged_stamp[3])!=((*expected,size),row['mtime_ns']):
                    raise ImportDenied('Staged file changed during timestamp preservation')
            source_hash=_hash_exact(source_fd,size,check)
            staged_hash=_hash_exact(fd,size,check)
            if (source_hash!=staged_hash or publication_stamp(source_fd)!=source_stamp or
                    publication_stamp(fd)!=staged_stamp):
                raise ImportDenied('Independent source and stage verification failed')
            check()
            os.fsync(fd);os.fsync(stage)
            store.advance(ordinal,'staged','verified',attempt,hashes=(source_hash,staged_hash))
            with parents() as (fresh_stage,fresh_dest):
                check()
                if _parents(fresh_stage,fresh_dest)!=pinned:
                    raise ImportDenied('Stage or destination changed before publication')
                current=file_fd(fresh_stage,stage_name)
                try:
                    if publication_stamp(current)!=staged_stamp or publication_stamp(source_fd)!=source_stamp:
                        raise ImportDenied('Source or stage changed before publication')
                    store.advance(ordinal,'verified','publishing',attempt)
                    check(force=True)
                    if publication_stamp(current)!=staged_stamp or publication_stamp(source_fd)!=source_stamp:
                        raise ImportDenied('Source or stage changed at publication')
                    rename_exclusive(fresh_stage,stage_name,fresh_dest,dest_name)
                    os.fsync(fresh_stage);os.fsync(fresh_dest)
                    final=file_fd(fresh_dest,dest_name)
                    try:
                        final_stamp=publication_stamp(final)
                        # Rename can change ctime, but not inode, size, mode,
                        # mtime or link count. Verify contents again.
                        if (final_stamp[:4]!=staged_stamp[:4] or final_stamp[5:]!=staged_stamp[5:] or
                                _hash_exact(final,size,check)!=source_hash or
                                publication_stamp(final)!=final_stamp or publication_stamp(source_fd)!=source_stamp):
                            raise ImportDenied('Published file differs from verified stage')
                        with parents() as (last_stage,last_dest):
                            check(force=True)
                            if _parents(last_stage,last_dest)!=pinned:
                                raise ImportDenied('Destination changed after publication')
                            last=file_fd(last_dest,dest_name)
                            try:
                                if publication_stamp(last)!=final_stamp:
                                    raise ImportDenied('Published object was replaced')
                                store.advance(ordinal,'publishing','published',attempt,output=final_stamp[:2])
                            finally:os.close(last)
                    finally:os.close(final)
                finally:os.close(current)
        finally:os.close(fd)
    return source_hash


def reconcile_published_file(store,ordinal,attempt,source_fd,stage_name,parents,authorized):
    """Confirm an exact already-published file after a fresh reviewed resume.

    No rename, unlink or restart is attempted. If a staged entry still exists,
    the output is missing, or identity/hash evidence differs, retain the
    publishing state and all artifacts for explicit reconciliation.
    """
    def check():
        if authorized() is not True:raise ImportDenied('Fresh recovery authorization required')
    def require_absent(fd,name):
        try:os.stat(name,dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:return
        raise ImportDenied('Unexpected retained stage; publication is uncertain')

    check()
    page=store.page(ordinal-1,1)
    if (page['state']!='sealed' or len(page['entries'])!=1 or
            page['entries'][0]['ordinal']!=ordinal):
        raise ImportDenied('Exact sealed recovery entry required')
    row=page['entries'][0]
    if (row['kind'],row['status'],row['attempt'])!=('file','publishing',attempt):
        raise ImportDenied('Exact interrupted publishing attempt required')
    dest_name=json.loads(row['dest_path'])[-1]
    storage.component(stage_name);storage.component(dest_name)
    expected=(row['stage_dev'],row['stage_ino'])
    size=row['bytes'];digest=row['source_sha256']
    if digest!=row['staged_sha256'] or type(digest) is not str:
        raise ImportDenied('Independent retained verification evidence absent')
    if fcntl.fcntl(source_fd,fcntl.F_GETFL)&os.O_ACCMODE!=os.O_RDONLY:
        raise ImportDenied('Source descriptor must be read only')
    source_stamp=publication_stamp(source_fd)
    if source_stamp[2]!=size or source_stamp[:2]==expected:
        raise ImportDenied('Source size or distinct identity mismatch')
    if row.get('source_stamp') is not None and tuple(json.loads(row['source_stamp']))!=source_stamp:
        raise ImportDenied('Source identity differs from sealed manifest')
    with parents() as (stage,dest):
        pinned=_parents(stage,dest)
        require_absent(stage,stage_name)
        output=file_fd(dest,dest_name)
        try:
            stamp=publication_stamp(output)
            if (stamp[:2],stamp[2])!=(expected,size):
                raise ImportDenied('Retained output identity or size mismatch')
            if (_hash_exact(source_fd,size,check)!=digest or _hash_exact(output,size,check)!=digest or
                    publication_stamp(source_fd)!=source_stamp or publication_stamp(output)!=stamp):
                raise ImportDenied('Fresh source/output verification failed')
            check()
            os.fsync(output);os.fsync(stage);os.fsync(dest)
            with parents() as (fresh_stage,fresh_dest):
                check()
                if _parents(fresh_stage,fresh_dest)!=pinned:
                    raise ImportDenied('Recovery parents changed')
                require_absent(fresh_stage,stage_name)
                fresh=file_fd(fresh_dest,dest_name)
                try:
                    if publication_stamp(fresh)!=stamp or publication_stamp(source_fd)!=source_stamp:
                        raise ImportDenied('Recovery identity changed')
                    store.advance(ordinal,'publishing','published',attempt,output=stamp[:2])
                finally:os.close(fresh)
        finally:os.close(output)
    return digest
