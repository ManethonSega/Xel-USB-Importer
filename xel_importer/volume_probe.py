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