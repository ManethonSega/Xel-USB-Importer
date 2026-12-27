"""Fixed local manifest-batch rsync staging for trusted reviewed callers.

The caller supplies separately authorized mounted-source and private staging
directory FDs and controls network/process isolation and reservations. No
browser paths, arbitrary flags, remote endpoint or direct archive writes.
A successful stage is not verified publication.
"""
import contextlib
import fcntl
import json
import os
import selectors
import signal
import stat
import subprocess
import time

from .job_grant import before_write
from . import storage
from .devices import SourceDenied
from .engine_identity import checked_tool
from .importer import descend,file_fd,portable_name
from .manifest_store import MAX_PAGE
from .mounted_inventory import observed_stamp
from .mount_view import verify_mount_view
from .native_process import NativeReleaseUnconfirmed
from .native_reader import F_ADD_SEALS,F_GET_SEALS,SEALS


def _raw_path(row,volume):
    try:
        raw=tuple(bytes.fromhex(part) for part in json.loads(row['raw_path']))
        names=tuple(part.decode('utf-8','strict') for part in raw)
        dest=json.loads(row['dest_path'])
        if not raw or dest!=[volume,*names]:
            raise SourceDenied('Unqualified source/destination path mapping')
        for component in names:portable_name(component,255)
        return raw,names
    except (ValueError,TypeError,KeyError,storage.StorageDenied) as exc:
        raise SourceDenied('Invalid sealed manifest path') from exc


def batch_list(entries,volume):
    if type(entries) is not list or len(entries)>MAX_PAGE:
        raise SourceDenied('Oversized manifest page')
    chosen=[];expected={};paths=set();parts=[]
    for row in entries:
        if row.get('volume')!=volume:
            raise SourceDenied('Manifest page includes another volume')
        if row.get('kind')=='excluded':
            if row.get('status')!='skipped':raise SourceDenied('Unexpected exclusion state')
            continue
        if row.get('kind') not in ('file','dir') or row.get('status')!='planned' or row.get('source_stamp') is None:
            raise SourceDenied('Exact planned entry and observed source identity required')
        raw,_=_raw_path(row,volume)
        if raw in paths:raise SourceDenied('Duplicate batch source')
        paths.add(raw);chosen.append(row);parts.append(b'/'.join(raw)+b'\0')
        for depth in range(1,len(raw)+1):
            want=row['kind'] if depth==len(raw) else 'dir'
            if expected.setdefault(raw[:depth],want)!=want:
                raise SourceDenied('Conflicting file and directory batch paths')
    # One page bounded by manifest path and component limits.
    return chosen,b''.join(parts),expected


def _check(authorized):
    if authorized() is not True:raise SourceDenied('Staged copy authorization revoked')


@contextlib.contextmanager
def source_entry(root_fd,row,volume):
    """Open only the exact manifest-listed source entry and recheck identity."""
    _,names=_raw_path(row,volume)
    try:expected=tuple(json.loads(row['source_stamp']))
    except (TypeError,ValueError) as exc:raise SourceDenied('Invalid source identity evidence') from exc
    if row['kind']=='dir':
        with descend(root_fd,names) as fd:
            if observed_stamp(os.fstat(fd))!=expected:raise SourceDenied('Source directory changed since sealed plan')
            yield fd
    else:
        with descend(root_fd,names[:-1]) as parent:
            fd=file_fd(parent,names[-1])
            try:
                if observed_stamp(os.fstat(fd))!=expected or expected[2]!=row['bytes']:
                    raise SourceDenied('Source file changed since sealed plan')
                yield fd
            finally:os.close(fd)


def _group_alive(pid):
    try:os.killpg(pid,0);return True
    except ProcessLookupError:return False


def _run_rsync(root_fd,stage_fd,listing,authorized,timeout,diagnostic=None):
    tool=checked_tool('rsync')
    if tool!='/usr/bin/rsync':raise SourceDenied('Fixed reviewed rsync executable required')
    source_list=os.memfd_create('xel-rsync-batch',os.MFD_ALLOW_SEALING|os.MFD_CLOEXEC)
    process=None
    try:
        rest=memoryview(listing)
        while rest:
            n=os.write(source_list,rest)
            rest=rest[n:]
        os.lseek(source_list,0,os.SEEK_SET)
        fcntl.fcntl(source_list,F_ADD_SEALS,SEALS)
        if fcntl.fcntl(source_list,F_GET_SEALS)&SEALS!=SEALS:
            raise SourceDenied('Batch path list is not sealed')
        if before_write(authorized) is not True:raise SourceDenied('Staged copy authorization revoked')
        command=[tool,'--dirs','--no-recursive','--relative','--times','--no-links','--no-specials',
                 '--no-devices','--no-perms','--no-owner','--no-group','--from0',
                 '--files-from=-','--',
                 f'/proc/self/fd/{root_fd}/',f'/proc/self/fd/{stage_fd}/']
        process=subprocess.Popen(command,pass_fds=(root_fd,stage_fd),
            start_new_session=True,umask=0o077,stdin=source_list,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={'LC_ALL':'C','PATH':'/usr/bin:/bin'})
        deadline=time.monotonic()+timeout
        amount=0
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout,selectors.EVENT_READ)
            selector.register(process.stderr,selectors.EVENT_READ)
            while selector.get_map() or process.poll() is None:
                _check(authorized)
                if time.monotonic()>deadline:raise SourceDenied('Rsync stage deadline exceeded')
                for key,_ in selector.select(.05):
                    data=os.read(key.fd,65536)
                    if not data:selector.unregister(key.fileobj)
                    else:
                        amount+=len(data)
                        if diagnostic is not None and amount<=65536:diagnostic(data)
                    if amount>65536:raise SourceDenied('Rsync diagnostic output exceeded bound')
        if process.returncode!=0:raise SourceDenied(f'Rsync stage failed (exit {process.returncode})')
        if _group_alive(process.pid):raise NativeReleaseUnconfirmed('Rsync exited with a possibly surviving group')
        _check(authorized)
    finally:
        os.close(source_list)
        if process is not None:
            try:
                # The local sender and receiver share a process group. Even
                # on leader exit, do not report release with a surviving child.
                # Signal only while the original group leader is still
                # our unreaped child. Never signal a reused numeric PGID
                # after the leader has exited; quarantine uncertain release.
                if process.poll() is None:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired as exc:raise NativeReleaseUnconfirmed('Rsync child exit unconfirmed') from exc
                deadline=time.monotonic()+5
                while _group_alive(process.pid) and time.monotonic()<deadline:time.sleep(.02)
                if _group_alive(process.pid):raise NativeReleaseUnconfirmed('Rsync process-group release unconfirmed')
            finally:
                process.stdout.close();process.stderr.close()


def _verify_stage(stage_fd,expected,authorized):
    mount=storage.mount_id(stage_fd);observed={}
    def walk(fd,prefix):
        with os.scandir(fd) as entries:
            for entry in entries:
                _check(authorized)
                path=(*prefix,os.fsencode(entry.name))
                st=entry.stat(follow_symlinks=False)
                kind='dir' if stat.S_ISDIR(st.st_mode) else 'file' if stat.S_ISREG(st.st_mode) and st.st_nlink==1 else None
                if kind is None or expected.get(path)!=kind or path in observed:
                    raise SourceDenied('Unexpected staged type or path')
                if kind=='dir':
                    child=os.open(path[-1],storage.DIR_FLAGS,dir_fd=fd)
                    try:
                        if storage.mount_id(child)!=mount or observed_stamp(os.fstat(child))!=observed_stamp(st):
                            raise SourceDenied('Staging directory identity changed')
                        if st.st_uid!=os.geteuid() or st.st_mode&0o077:
                            raise SourceDenied('Staging directory not private')
                        observed[path]=observed_stamp(st)
                        yield walk(child,path)
                    finally:os.close(child)
                else:
                    child=file_fd(fd,os.fsdecode(path[-1]))
                    try:
                        if observed_stamp(os.fstat(child))!=observed_stamp(st):
                            raise SourceDenied('Staging file identity changed')
                        observed[path]=observed_stamp(st)
                    finally:os.close(child)
    # A CIFS directory enumeration opened before rsync populated the
    # directory can retain its original search state. Obtain an independent
    # open file description of this exact pinned directory, not a dup of the
    # existing descriptor, and confirm the same mount and directory identity.
    fresh=os.open('.',storage.DIR_FLAGS,dir_fd=stage_fd)
    try:
        if (storage.mount_id(fresh)!=mount or
                observed_stamp(os.fstat(fresh))!=observed_stamp(os.fstat(stage_fd))):
            raise SourceDenied('Staging root identity changed')
        storage.walk_directories(walk(fresh,()))
    finally:os.close(fresh)
    if set(observed)!=set(expected):raise SourceDenied('Missing staged manifest entry')
    return observed


def stage_page(store,root_fd,stage_fd,volume,after,authorized,*,fixture=False,timeout=120,fixture_diagnostic=None,mount_evidence=None,retained=frozenset()):
    """Stage a single sealed bounded page into a new private empty directory."""
    if fixture_diagnostic is not None and not fixture:
        raise SourceDenied('Diagnostics are restricted to generated fixtures')
    if type(timeout) not in (int,float) or not 0<timeout<=86400:
        raise SourceDenied('Invalid trusted staging timeout')
    _check(authorized)
    source=os.fstat(root_fd);stage=os.fstat(stage_fd)
    root_mount=storage.mount_id(root_fd);stage_mount=storage.mount_id(stage_fd)
    if (not stat.S_ISDIR(source.st_mode) or not stat.S_ISDIR(stage.st_mode)
            or (source.st_dev,source.st_ino)==(stage.st_dev,stage.st_ino)
            or stage.st_uid!=os.geteuid() or stage.st_mode&0o077):
        raise SourceDenied('Separate private stage required')
    if not fixture:
        if root_mount==stage_mount:raise SourceDenied('Source and stage must be on distinct mounts')
        verify_mount_view(root_fd,mount_evidence)
    with os.scandir(stage_fd) as entries:
        if next(entries,None) is not None:raise SourceDenied('Stage must be new and empty')
    page=store.page(after,MAX_PAGE)
    if page['state']!='sealed':raise SourceDenied('Sealed manifest required')
    chosen,listing,expected=batch_list([row for row in page['entries'] if row['ordinal'] not in retained],volume)
    if not chosen:return {'next':page['next'],'staged':0}
    for row in chosen:
        _check(authorized)
        with source_entry(root_fd,row,volume):pass
    store.stage_batch(tuple((row['ordinal'],row['attempt'],None) for row in chosen),complete=False)
    _run_rsync(root_fd,stage_fd,listing,authorized,timeout,fixture_diagnostic)
    observed=_verify_stage(stage_fd,expected,authorized)
    receipts=[]
    for row in chosen:
        _check(authorized)
        with source_entry(root_fd,row,volume):pass
        path,_=_raw_path(row,volume);stamp=observed[path]
        if row['kind']=='file' and stamp[2]!=row['bytes']:
            raise SourceDenied('Staged size differs from manifest')
        receipts.append((row['ordinal'],row['attempt']+1,stamp[:2]))
    store.stage_batch(tuple(receipts),complete=True)
    return {'next':page['next'],'staged':len(chosen)}
