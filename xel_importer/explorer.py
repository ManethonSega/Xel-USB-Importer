"""Browse existing content through the managed guest's existing grants."""
import base64
from contextlib import contextmanager
import os
import stat

from . import native_reader, storage
from .devices import SourceDenied


def image_item(engine, key):
    if not isinstance(key, str) or not key:
        raise SourceDenied('Select a saved image.')
    image = engine.image(1, key)
    engine._check_saved(1, image)
    return dict(connection='image:'+key, source_image=key, model=image['label'],
                observation=image['hash'], provider='Image')


@contextmanager
def view(app, image_id):
    engine = app.state.archives
    image = engine.image(1, image_id)
    reservation = app.state.jobs.large_preview(image_id)
    with reservation, engine._saved_reader(1, image) as reader:
        if image_id in app.state.recovery.removing:raise SourceDenied("Image maintenance in progress.")
        yield reader


def selected_inventory(reader, paths):
    """Single-folder file selections need no recursive tree. Resolve again on the worker."""
    folder = paths[0][:-1] if paths else []
    if folder and all(p[:-1] == folder for p in paths):
        reader.inventory(folder)
        files = {(v.id, *entry.path) for v in reader.volumes
                 for entry in v.entries if entry.kind == 'file'}
        if all(tuple(p) in files for p in paths):
            return
    reader.inventory()
    pending = set(map(tuple, paths))
    for volume in reader.volumes:
        if volume.status != 'readable':
            continue
        pending.discard((volume.id,))
        for entry in volume.entries:
            if entry.kind in ('file','dir'):
                pending.discard((volume.id, *entry.path))
    if pending:
        raise SourceDenied('Selection changed. Reopen the folder and select again.')


def _entry(folder, name):
    if name.startswith('.xel-'):
        raise SourceDenied('Internal transfer file.')
    meta = os.stat(name, dir_fd=folder, follow_symlinks=False)
    if not (stat.S_ISDIR(meta.st_mode) or stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1):
        raise SourceDenied('Links and special files cannot be opened.')
    return meta


def destination(db, key, parts, page, query, preview, offset):
    parent = parts[:-1] if preview else parts
    with storage.directory(db, 1, key, parent) as (grant, folder):
        mount = storage.mount_id(folder)
        if preview:
            if not parts or type(offset) != int or offset < 0:
                raise SourceDenied('Select a file and valid offset.')
            name = parts[-1]
            meta = _entry(folder, name)
            if not stat.S_ISREG(meta.st_mode) or offset > meta.st_size:
                raise SourceDenied('File unavailable.')
            fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=folder)
            try:
                if not os.path.samestat(meta,os.fstat(fd)) or storage.mount_id(fd) != mount:
                    raise SourceDenied('File changed or outside destination.')
                content = os.pread(fd, min(65536,meta.st_size-offset), offset)
                with storage.directory(db, 1, key, parent) as (now, check):
                    if (grant != now or not os.path.samestat(meta,_entry(check,name))
                            or not os.path.samestat(os.fstat(check),os.fstat(folder))):
                        raise SourceDenied('Destination changed.')
                return dict(size=meta.st_size,content=base64.b64encode(content).decode())
            finally:
                os.close(fd)

        rows = []
        skip = 100 * page
        for name in sorted(os.listdir(folder), key=str.casefold):
            if query not in name.casefold():
                continue
            try:
                storage.component(name)
                name.encode('utf-8')
                meta = _entry(folder, name)
                child = os.open(name, os.O_PATH | os.O_NOFOLLOW, dir_fd=folder)
                try:
                    if not os.path.samestat(os.fstat(child),meta) or storage.mount_id(child) != mount:
                        continue
                finally:
                    os.close(child)
            except (SourceDenied,storage.StorageDenied,OSError,UnicodeError):
                continue
            if skip:
                skip -= 1
                continue
            rows.append(dict(path=[*parts,name],kind='dir' if stat.S_ISDIR(meta.st_mode) else 'file',
                             size=meta.st_size))
            if len(rows) > 100:
                break
        return dict(rows=rows[:100],more=len(rows)>100)
