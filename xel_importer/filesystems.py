"""Read-only filesystem policy; hardware qualification remains external.

The mount options are a contract for a future isolated worker. This module
never mounts, repairs, sets flags on, or opens a physical device.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class FilesystemPolicy:
    driver: str
    options: tuple[str, ...]

POLICIES = {
    "ntfs": FilesystemPolicy("ntfs3", ("ro", "nodev", "nosuid", "noexec")),
    "exfat": FilesystemPolicy("exfat", ("ro", "nodev", "nosuid", "noexec")),
    "fat32": FilesystemPolicy("vfat", ("ro", "nodev", "nosuid", "noexec")),
    "ext4": FilesystemPolicy("ext4", ("ro", "noload", "nodev", "nosuid", "noexec")),
}

def access_decision(fs, *, block_read_only, clean, locked, driver_qualified, fixture=False):
    """Unknown cleanliness or protection denies filesystem traversal."""
    if not block_read_only:
        return "unsafe", "Block-level read-only protection is unverified"
    if locked:
        return "locked", "Encrypted or locked volume"
    if fs not in POLICIES:
        return "unsupported", "Unsupported filesystem"
    if clean is not True:
        return "dirty", "Filesystem is dirty or cleanliness is unknown; image first"
    if not fixture and not driver_qualified:
        return "unqualified", "Filesystem driver has not passed physical qualification"
    return "readable", "Synthetic read-only fixture" if fixture else "Qualified read-only reader"
