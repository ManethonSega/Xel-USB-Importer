"""Immutable test source trees. Filesystem labels model policy, not disk drivers."""
from dataclasses import dataclass
import hashlib
import json

STAMP = 1_700_000_000_000_000_000

@dataclass(frozen=True)
class Entry:
    path: tuple[str, ...]
    kind: str
    data: bytes = b""
    mtime_ns: int = STAMP
    atime_ns: int = STAMP
    note: str = ""

    @property
    def size(self):
        return len(self.data) if self.kind == "file" else 0

@dataclass(frozen=True)
class Volume:
    id: str
    label: str
    filesystem: str
    entries: tuple[Entry, ...]
    clean: bool | None = True
    locked: bool = False
    block_read_only: bool = True

    @property
    def size(self):
        return sum(e.size for e in self.entries)

def built_in(medium):
    base = (
        Entry((".hidden.txt",), "file", b"hidden file\n"),
        Entry(("Documents",), "dir"),
        Entry(("Documents", "études.txt"), "file", "Archive médicale\n".encode()),
        Entry(("Documents", "مرحبا.txt"), "file", "مرحبا\n".encode()),
        Entry(("Documents", "Empty"), "dir"),
        Entry(("Documents", "Nested"), "dir"),
        Entry(("Documents", "Nested", "sample.bin"), "file", b"XEL\x00" * 327680),
        Entry(("source.txt",), "file", ("Fixture " + medium).encode()),
    )
    if medium == "fixture-a":
        return (Volume("volume-01", "Documents", "ntfs", base),
                Volume("volume-02", "Photos", "exfat", (
                    Entry(("Photos",), "dir"), Entry(("Photos", "photo.txt"), "file", b"synthetic photo"),
                    Entry(("Empty album",), "dir"))))
    return (Volume("volume-01", "USB data", "fat32", base),
            Volume("volume-02", "Linux data", "ext4", (Entry(("linux.txt",), "file", b"linux fixture"),)))

def fingerprint(volumes):
    h = hashlib.sha256()
    for v in volumes:
        h.update(json.dumps([v.id, v.label, v.filesystem, v.clean, v.locked, v.block_read_only], ensure_ascii=True).encode())
        for e in sorted(v.entries,key=lambda e:e.path):
            h.update(json.dumps([e.path,e.kind,e.size,e.mtime_ns,e.atime_ns,e.note],ensure_ascii=True).encode())
            h.update(hashlib.sha256(e.data).digest())
    return h.hexdigest()
