"""Streaming manifest inventory of an already authorized read-only view.

No mount, source grant, browser route or destination allocation. A trusted
caller supplies the broker-pinned directory and live independent permissions.
Fixture use on an ordinary writable directory is explicit and test-only.
"""
from dataclasses import asdict
import os
import stat

from . import storage
from .devices import SourceDenied
from .importer import portable_name
from .manifest_store import MAX_PAGE, PlanEntry
from .mount_view import verify_mount_view
from .source_names import posix_name_evidence


def observed_stamp(st):
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_mode,st.st_nlink


def _selection(selected):
    if selected is None:return None
    if type(selected) not in (tuple,list) or not selected:
        raise SourceDenied('Explicit nonempty raw-path selection required')
    result=set()
    for path in selected:
        if (type(path) is not tuple or not 1<=len(path)<=512 or
                any(type(part) is not bytes or not 1<=len(part)<=255 or part in (b'.',b'..')
                    or b'/' in part or b'\0' in part for part in path)):
            raise SourceDenied('Invalid raw selection path')
        if path in result:raise SourceDenied('Duplicate selection')
        result.add(path)
    return result


def scan_manifest(store,root_fd,volume,selected,authorized,*,fixture=False,filesystem=None,mount_evidence=None):
    """Stream at most one bounded page in memory; do not silently truncate.

    Observe all siblings of selected directories, but do not traverse an
    unselected subtree. Retain exclusions and raw bytes in the manifest.
    The separate expected totals here are counted directly during enumeration;
    independent actual source/destination manifests remain a qualification gate.
    """
    def check():
        if authorized() is not True:raise SourceDenied('Mounted inventory permission revoked')

    check()
    if not stat.S_ISDIR(os.fstat(root_fd).st_mode):
        raise SourceDenied('Mounted inventory requires a directory descriptor')
    mount=storage.mount_id(root_fd)
    if not fixture:
        verify_mount_view(root_fd,mount_evidence)
    choices=_selection(selected);seen=set();count=total=0;page=[]
    prefixes={path[:n] for path in choices or () for n in range(1,len(path)+1)}
    store.begin()

    def append(entry):
        nonlocal count,total,page
        count+=1
        if entry.kind=='file':total+=entry.bytes
        page.append(entry)
        if len(page)==MAX_PAGE:
            check();store.append(page);page=[]

    def visit(parent,raw_parts,display_parts,included_ancestor=False):
        if len(raw_parts)>=512:raise SourceDenied('Source tree exceeds supported path depth; inventory not sealed')
        check()
        if storage.mount_id(parent)!=mount:raise SourceDenied('Nested source mount')
        with os.scandir(parent) as entries:
            for entry in entries:
                check()
                raw=os.fsencode(entry.name);path=(*raw_parts,raw)
                st=entry.stat(follow_symlinks=False)
                stamp=observed_stamp(st)
                name=posix_name_evidence(entry.name)
                eligible=choices is None or included_ancestor or path in prefixes
                include=False;child=None;kind='excluded';detail='Unselected source entry'
                display=(*display_parts,entry.name)
                try:
                    if eligible:
                        try:
                            if name.status=='review':raise storage.StorageDenied('Undecodable source component')
                            portable_name(entry.name,255)
                            if stat.S_ISDIR(st.st_mode):
                                child=os.open(raw,storage.DIR_FLAGS,dir_fd=parent)
                                current=os.fstat(child)
                                if storage.mount_id(child)!=mount or observed_stamp(current)!=stamp:
                                    raise SourceDenied('Source directory identity or mount changed')
                                kind='dir';include=True
                            elif stat.S_ISREG(st.st_mode) and st.st_nlink==1:
                                kind='file';include=True
                            else:detail='Link, special object or multiply linked file excluded'
                        except PermissionError:
                            detail='Source directory access denied; subtree not inventoried'
                        except storage.StorageDenied as exc:detail=str(exc)[:1024]
                        if include:detail=''
                    elif name.status=='review':
                        detail='Unselected undecodable source component; original bytes retained'
                    if choices is not None and path in choices:
                        if not include:raise SourceDenied('Explicit selected source entry is unavailable or not portable')
                        seen.add(path)
                    # Kernel timestamp view only; raw native wall time and
                    # filesystem-specific precision are not inferred.
                    time_evidence={'basis':'kernel-epoch-view','filesystem':filesystem,
                                   'native_timezone':'unknown','native_precision_ns':None,
                                   'observed_mtime_ns':st.st_mtime_ns,'observed_atime_ns':st.st_atime_ns,
                                   'native_wall_time':None,'zone_assumption':'none',
                                   'name_basis':'mounted-directory-bytes'}
                    append(PlanEntry(volume,path,(volume,*display) if include else None,kind,
                        st.st_size if kind=='file' else 0,st.st_mtime_ns,st.st_atime_ns,
                        asdict(name),time_evidence,detail,stamp))
                    if child is not None:visit(child,path,display,included_ancestor or choices is None or path in choices)
                finally:
                    if child is not None:os.close(child)
                check()

    visit(root_fd,(),())
    if page:check();store.append(page)
    if choices is not None and seen!=choices:raise SourceDenied('Selection contains a missing or unqualified source path')
    digest=store.seal(count,total)
    return {'count':count,'logical_bytes':total,'manifest_digest':digest}
