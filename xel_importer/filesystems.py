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
    "fat16": FilesystemPolicy("vfat", ("ro", "nodev", "nosuid", "noexec")),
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


def probe_access_decision(independent, header, *, authorized, block_read_only,
                          cleanliness, drive_health, readable, driver_qualified):
    """Proposed T04 decision table, not a grant, driver choice or mount.

    Callers must acquire all evidence for the same current validated scope.
    Header recognition cannot prove that the filesystem is clean, readable,
    or supported by either runtime method. Unknown SMART remains explicitly
    unknown; do not make an unsupported SMART command a new access barrier.
    An actual alert blocks automatic file import and recommends imaging.
    """
    from .volume_probe import reconcile_header_evidence

    if authorized is not True or block_read_only is not True:
        return 'unsafe', 'Current authorization or block read-only proof missing'
    decision = reconcile_header_evidence(header, independent)
    if decision.status != 'identified':
        if decision.status not in ('locked', 'ambiguous', 'unsupported', 'error', 'inconclusive'):
            return 'inconclusive', 'Unexpected filesystem probe result'
        return decision.status, 'Independent scoped filesystem type is ' + decision.status
    if header.cleanliness == 'dirty' or cleanliness != 'clean':
        return 'dirty', 'Filesystem dirty, hibernated or cleanliness independently unproved; image first'
    if drive_health == 'alert':
        return 'image-first', 'Independent drive health alert; image first if separately authorized'
    if drive_health not in ('reported-pass', 'unknown'):
        return 'inconclusive', 'Unexpected drive health result'
    if readable is not True:
        return 'unreadable', 'Independent read eligibility unproved'
    status, reason = access_decision(decision.filesystem, block_read_only=True, clean=True,
                                     locked=False, driver_qualified=driver_qualified is True)
    if status == 'readable' and drive_health == 'unknown':
        reason += '; drive health unknown, no SMART assurance'
    return status, reason
