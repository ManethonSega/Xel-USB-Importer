"""Pinned private directory descriptor evidence across mount namespaces.

This is not a source grant. A trusted broker/independent supervisor issues the
identity over a peer-checked channel together with the actual directory FD;
callers must bind it to current generation, exact scope and live authorization.
The ordinary worker independently confirms kernel identity and mount flags.
"""
from dataclasses import dataclass
import os
import stat

from . import storage
from .devices import SourceDenied

FLAGS=os.ST_RDONLY|os.ST_NOSUID|os.ST_NODEV|os.ST_NOEXEC


@dataclass(frozen=True)
class MountView:
    mount: int
    device: int
    inode: int


def mount_view(fd):
    info=os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or os.fstatvfs(fd).f_flag&FLAGS!=FLAGS:
        raise SourceDenied('Verified private read-only mount flags required')
    return MountView(storage.mount_id(fd),info.st_dev,info.st_ino)


def verify_mount_view(fd,evidence=None):
    current=mount_view(fd)
    if evidence is not None and (type(evidence) is not MountView or current!=evidence):
        raise SourceDenied('Private mounted descriptor identity changed')
    rows=[row for row in storage.mount_records(current.mount) if row[0]==current.mount]
    if rows:
        if len(rows)!=1 or not {'ro','nodev','nosuid','noexec'}<=set(rows[0][4]):
            raise SourceDenied('Protected mountinfo identity or flags differ')
    elif evidence is None:
        # A foreign private mount has no local mountinfo row. Do not treat
        # absence itself as evidence; require the separately trusted identity.
        raise SourceDenied('Foreign private mount requires independent broker evidence')
    return current
