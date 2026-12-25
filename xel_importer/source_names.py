"""T08 name evidence and the adapted FAT locale option selection.

Upstream: TrueNAS SCALE 22.12 import_disk_linux.py at
15eae93aa50aa8e18944a791b41175121e150522, mount() and
import_disk_msdosfs_locales(). Retain the UTF-8 output option; replace kernel
module enumeration and arbitrary iocharset input with a fixed OEM allowlist.
No device access, mount, automatic codec guess or destination mapping.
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
import os
from typing import Literal


# Candidate explicit code pages only; each still needs actual driver and
# metadata qualification. Python codecs do not establish kernel availability.
FAT_CODEPAGES = (437, 850, 852, 857, 858, 862, 864, 866)


@dataclass(frozen=True)
class NameEvidence:
    raw_hex: str
    display: str
    status: Literal['utf8', 'explicit-codec', 'review']
    codec: str | None = None


def fat_locale_options(codepage):
    """Fixed opt-in candidate options; not an approved runtime mount profile."""
    if type(codepage) is not int or codepage not in FAT_CODEPAGES:
        raise ValueError('Explicit supported FAT OEM code page required')
    # Directly retain upstream's special UTF-8 flag rather than treating
    # the OEM short-name code page as the Unicode output encoding.
    return 'utf8', f'codepage={codepage}'


def _review(raw):
    return NameEvidence(raw.hex(), f'[raw bytes: {raw.hex()}]', 'review')


def posix_name_evidence(name):
    """Preserve actual kernel-returned bytes; no replacement or normalization."""
    if type(name) is not str:
        raise ValueError('Expected native directory component')
    raw = os.fsencode(name)
    try:
        decoded = raw.decode('utf-8', 'strict')
    except UnicodeError:
        return _review(raw)
    if decoded != name:
        return _review(raw)
    return NameEvidence(raw.hex(), name, 'utf8', 'utf-8')


def preview_legacy_name(raw, *, codepage=None):
    """Preview exact supplied component bytes with a user-selected OEM codec.

    This is not a FAT short-entry parser: padding, deleted directory entries,
    long-name validation and obtaining the original bytes remain separate.
    A reversible preview does not authorize a destination name.
    """
    if type(raw) is not bytes or not 1 <= len(raw) <= 255:
        raise ValueError('Invalid native component bytes')
    if codepage is None:
        return _review(raw)
    fat_locale_options(codepage)
    codec = f'cp{codepage}'
    try:
        decoded = raw.decode(codec, 'strict')
        if decoded.encode(codec, 'strict') != raw:
            return _review(raw)
    except UnicodeError:
        return _review(raw)
    if not decoded or decoded in ('.', '..') or any(c in decoded for c in ('/', '\\', '\x00')):
        return _review(raw)
    return NameEvidence(raw.hex(), decoded, 'explicit-codec', codec)
