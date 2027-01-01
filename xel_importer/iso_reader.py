"""Read contiguous ISO 9660 and Joliet files from the same authorized byte stream."""
from .native_reader import NativeEntry, SourceDenied, _pread

BLOCK = 2048


def present(fd, volume):
    return volume.length >= 17 * BLOCK and _pread(fd, 5, volume.start + 16 * BLOCK + 1) == b'CD001'


def both(data, offset, width=4):
    a = data[offset:offset+width]
    b = data[offset+width:offset+2*width]
    if len(a) != width or a != b[::-1]:
        raise SourceDenied('Inconsistent ISO directory record')
    return int.from_bytes(a, 'little')


def inventory(fd, volume, authorized, folder=None):
    limit = volume.length

    def read(offset, length):
        if not authorized() or offset < 0 or offset + length > limit:
            raise SourceDenied('Cannot read this ISO directory within the volume')
        block = _pread(fd, length, volume.start + offset)
        if len(block) != length:
            raise SourceDenied('Incomplete ISO directory')
        return block

    descriptor = None
    joliet = False
    pos = 16 * BLOCK
    while True:
        d = read(pos, BLOCK)
        pos += BLOCK
        if d[1:7] != b'CD001\x01':
            raise SourceDenied('Invalid ISO volume descriptor')
        if d[0] == 255:
            break
        if d[0] == 1 and not joliet:
            descriptor = d
        if d[0] == 2 and d[88:91] in (b'%/@', b'%/C', b'%/E'):
            descriptor, joliet = d, True
    if not descriptor or both(descriptor, 128, 2) != BLOCK:
        raise SourceDenied('No supported ISO directory')
    limit = min(limit, both(descriptor, 80) * BLOCK)

    def extent(rec):
        start = (both(rec, 2) + rec[1]) * BLOCK
        size = both(rec, 10)
        if start + size > limit or any(rec[26:28]) or rec[25] & 128:
            raise SourceDenied('Incomplete, interleaved or multi-extent ISO file')
        return start, size

    pending = [((), *extent(descriptor[156:190]))]
    seen, names, entries = set(), set(), []
    while pending:
        parent, start, size = pending.pop()
        if start in seen:
            raise SourceDenied('Repeated ISO directory')
        seen.add(start)
        for offset in range(0, size, BLOCK):
            data = read(start + offset, min(BLOCK, size-offset))
            pos = 0
            while pos < len(data) and data[pos]:
                rec = data[pos:pos+data[pos]]
                if len(rec) != data[pos] or len(rec) < 34 or 33+rec[32] > len(rec):
                    raise SourceDenied('Damaged ISO directory record')
                pos += len(rec)
                raw = rec[33:33+rec[32]]
                if raw in (b'\0', b'\1'):
                    continue
                try:
                    name = raw.decode('utf-16be' if joliet else 'ascii')
                except UnicodeError as exc:
                    raise SourceDenied('Unreadable ISO filename') from exc
                if name.endswith(';1'):
                    name = name[:-2].rstrip('.')
                path = parent + (name,)
                if name in ('', '.', '..') or any(c in name for c in '/\\\0') or path in names:
                    raise SourceDenied('Ambiguous ISO filename')
                names.add(path)
                address, length = extent(rec)
                is_dir = bool(rec[25] & 2)
                if is_dir and (folder is None or folder[:len(path)] == path):
                    pending.append((path, address, length))
                if folder is not None and parent != folder:
                    continue
                entries.append(NativeEntry(path, 'dir' if is_dir else 'file',
                                           0 if is_dir else length, None, None, address))
    if folder is not None and parent != folder:
        raise SourceDenied("ISO folder unavailable")
    return tuple(entries)
