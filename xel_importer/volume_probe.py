"""Classify scoped filesystem probe evidence; never open or mount a source.

Adapted from TrueNAS SCALE 22.12, PoolService.import_disk_autodetect_fs_type
at 15eae93aa50aa8e18944a791b41175121e150522.
"""
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2016 William Grzybowski <william@grzy.org>
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice,
#    this list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

from dataclasses import dataclass
import re
from typing import Literal


@dataclass(frozen=True)
class ProbeDecision:
    status: Literal["identified", "unsupported", "locked", "ambiguous", "inconclusive", "error"]
    filesystem: str | None = None


def classify_probe(
    returncode: int,
    type_token: str | None,
    version: str | None = None,
    *,
    reference_type: str | None = None,
) -> ProbeDecision:
    """Normalize low-level blkid results for a single validated volume scope.

    An optional independent type must be from the same scope and in Xel's
    vocabulary (e.g. ``fat32``, not ``vfat``). Identification means neither
    clean nor mountable. Exit 2 can also mean the volume could not be probed,
    so it cannot establish that the volume is blank.
    """
    if type(returncode) is not int:
        return ProbeDecision("error")
    if returncode == 8:
        return ProbeDecision("ambiguous")
    if returncode == 2 and type_token is None and version is None:
        return ProbeDecision("inconclusive")
    if returncode != 0:
        return ProbeDecision("error")
    if type_token is None:
        return ProbeDecision("inconclusive" if version is None else "error")
    if not isinstance(type_token, str) or not re.fullmatch(r"[A-Za-z0-9_+-]{1,64}", type_token):
        return ProbeDecision("error")

    if type_token in ("BitLocker", "crypto_LUKS"):
        return ProbeDecision("locked")
    if type_token == "vfat":
        # libblkid derives VERSION from FAT geometry rather than the label.
        if version not in ("FAT12", "FAT16", "FAT32"):
            return ProbeDecision("inconclusive")
        fs = version.lower()
    else:
        if type_token not in ("ext2", "ext3", "ext4", "ntfs", "exfat", "ufs"):
            return ProbeDecision("unsupported")
        fs = type_token

    if reference_type is not None and fs != reference_type:
        return ProbeDecision("ambiguous")
    # Like upstream, only known types get a positive classification; unlike
    # upstream, distinguish ext2/ext3 and never infer mount driver selection.
    if fs in ("fat16", "fat32", "ntfs", "exfat", "ext4"):
        return ProbeDecision("identified", fs)
    return ProbeDecision("unsupported", fs)

# Supplemental checks on the already-authorized partition header. A matching
# header is not a full filesystem probe, checksum validation or mount approval.
# References: Microsoft exFAT specification 3.1; Linux ext4 superblock layout;
# util-linux v2.39.3 libblkid superblocks/vfat.c and ntfs.c.
@dataclass(frozen=True)
class HeaderEvidence:
    family: str | None = None
    geometry: Literal["consistent", "invalid", "ambiguous", "unknown"] = "unknown"
    cleanliness: Literal["dirty", "unknown"] = "unknown"
    health: Literal["unknown"] = "unknown"


def acquire_header_evidence(read_at, *, start, length, source_size, sector, authorized):
    """One exact read (at most 2048 bytes) of a validated partition window.

    ``read_at`` is an existing pinned/verified read handle, not a path or a
    new source authority. It is the caller's responsibility to validate the
    partition map and the handle identity. Authorization/read failure is an
    exception, never a successful or inconclusive probe. Limits count logical
    bytes requested, not underlying integrity-check storage I/O.
    """
    from .devices import SourceDenied
    import struct

    if (any(type(n) is not int for n in (start, length, source_size, sector))
            or sector not in (512, 4096) or start < 0 or length < sector
            or start % sector or length % sector or source_size % sector
            or start + length > source_size):
        raise SourceDenied("Invalid scoped probe geometry")
    if not authorized():
        raise SourceDenied("Scoped probe authorization revoked")
    amount = min(length, 2048)
    header = read_at(start, amount)
    if not isinstance(header, bytes) or len(header) != amount:
        raise SourceDenied("Incomplete scoped probe read")
    if not authorized():
        raise SourceDenied("Scoped probe authorization revoked")

    def le(offset, fmt):
        return struct.unpack_from('<' + fmt, header, offset)[0]

    oem = header[3:11]
    clues = []
    if oem == b'-FVE-FS-' or header[:6] == b'LUKS\xba\xbe':
        clues.append('locked')
    if oem == b'NTFS    ':
        clues.append('ntfs')
    if oem == b'EXFAT   ':
        clues.append('exfat')
    if header[54:62] in (b'FAT12   ', b'FAT16   ') or header[82:90] == b'FAT32   ':
        clues.append('fat')
    if len(header) >= 2048 and header[1080:1082] == b'\x53\xef':
        clues.append('ext')
    if len(clues) > 1:
        return HeaderEvidence(geometry='ambiguous')
    if not clues:
        return HeaderEvidence()
    family = clues[0]
    if family == 'locked':
        return HeaderEvidence(family)
    valid = False
    dirty = False
    boot = header[510:512] == b'\x55\xaa'
    if family == 'ext':
        log = le(1048, 'I')
        incompat = le(1120, 'I')
        blocks = le(1028, 'I')
        if incompat & 0x80:
            blocks |= le(1024 + 0x150, 'I') << 32
        if log <= 6:
            block = 1024 << log
            valid = (le(1044, 'I') == (1 if block == 1024 else 0)
                     and block >= sector and 0 < blocks <= length // block)
        dirty = le(1082, 'H') != 1 or bool(incompat & 4)
    elif family == 'exfat':
        shift, cluster_shift, fats = header[108], header[109], header[110]
        if 9 <= shift <= 12 and cluster_shift <= 25 - shift and fats in (1, 2):
            bps = 1 << shift
            volume, fat_offset, fat_length, heap, count, root = struct.unpack_from('<QIIIII', header, 72)
            valid = (boot and not any(header[11:64]) and bps == sector
                     and 24 <= fat_offset and fat_length > 0
                     and fat_offset + fat_length * fats <= heap
                     and 0 < count <= 0xfffffff5 and 2 <= root < count + 2
                     and fat_length * bps >= (count + 2) * 4
                     and heap + (count << cluster_shift) <= volume <= length // bps)
        dirty = bool(le(106, 'H') & 6)
    elif family == 'ntfs':
        bps, spc = le(11, 'H'), header[13]
        total, mft, mirror = struct.unpack_from('<QQQ', header, 40)
        # Conservative conventional cluster encoding; unfamiliar geometry is
        # not treated as an approved variant. NTFS dirty/hibernation checks
        # require independent metadata traversal, so remain unknown here.
        valid = (boot and bps == sector and spc in (1, 2, 4, 8, 16, 32, 64, 128)
                 and 0 < total <= length // bps and 0 < mft < total // spc
                 and 0 < mirror < total // spc)
    elif family == 'fat':
        bps, spc, reserved, fats, roots = struct.unpack_from('<HBHBH', header, 11)
        total16, fat16 = le(19, 'H'), le(22, 'H')
        total32, fat32 = le(32, 'I'), le(36, 'I')
        total, fat = total16 or total32, fat16 or fat32
        if (boot and bps == sector and spc in (1, 2, 4, 8, 16, 32, 64, 128)
                and reserved and fats in (1, 2) and fat and total <= length // bps
                and not (total16 and total32)):
            overhead = reserved + fats * fat + (roots * 32 + bps - 1) // bps
            if total > overhead:
                count = (total - overhead) // spc
                width = 12 if count < 4085 else 16 if count < 65525 else 32
                family = f'fat{width}'
                label = header[82:90] if width == 32 else header[54:62]
                valid = (label == f'FAT{width}   '.encode('ascii')
                         and fat * bps * 8 >= (count + 2) * width
                         and (not fat16 and not roots and 2 <= le(44, 'I') < count + 2
                              if width == 32 else bool(fat16 and roots)))
        # The FAT flags are in the allocation table. No "clean" conclusion
        # can be drawn from the single header read.
    return HeaderEvidence(family, 'consistent' if valid else 'invalid', 'dirty' if dirty else 'unknown')


def reconcile_header_evidence(header: HeaderEvidence, independent: ProbeDecision) -> ProbeDecision:
    """Cross-check independent, same-scope low-level type evidence.

    Still only an identification result. Do not select a driver, promote a
    dirty volume, or infer cleanliness/health from this result.
    """
    if header.geometry == 'ambiguous':
        return ProbeDecision('ambiguous')
    if header.family == 'locked':
        return independent if independent.status == 'locked' else ProbeDecision('ambiguous')
    if independent.status != 'identified' and independent.status != 'unsupported':
        return independent
    if independent.filesystem is None or header.geometry != 'consistent':
        return independent if independent.status == 'unsupported' else ProbeDecision('inconclusive')
    match = (header.family == independent.filesystem or
             header.family == 'ext' and independent.filesystem in ('ext2', 'ext3', 'ext4'))
    return independent if match else ProbeDecision('ambiguous')
