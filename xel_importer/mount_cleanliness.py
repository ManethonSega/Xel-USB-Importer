"""Conservative read-only filesystem clean-marker evidence for a scoped FD.

A clean on-disk marker does not establish structural consistency or health.
FAT: Microsoft FAT specification 1.03, FAT[0] and FAT[1].
exFAT: Microsoft exFAT specification sections 3.1, 3.4 and 3.7.
https://learn.microsoft.com/en-us/windows/win32/fileio/exfat-specification
No NTFS positive result without independent metadata and hibernation evidence.
"""
from dataclasses import dataclass
import hashlib
import re
import struct

from .devices import SourceDenied
from .volume_probe import acquire_header_evidence


def clean_marker(read_at,scope,filesystem,authorized):
    """Use only independently bounded/revalidated read_at(offset,length)."""
    def read(offset,length):
        if (authorized() is not True or offset<0 or length<=0 or length>1024*1024
                or offset+length>scope.length):
            raise SourceDenied('Invalid or revoked cleanliness read')
        data=read_at(offset,length)
        if type(data) is not bytes or len(data)!=length or authorized() is not True:
            raise SourceDenied('Incomplete or revoked cleanliness read')
        return data

    header=acquire_header_evidence(read,start=0,length=scope.length,source_size=scope.length,
                                  sector=scope.sector,authorized=authorized)
    if header.geometry!='consistent' or not (header.family==filesystem or header.family=='ext' and filesystem=='ext4'):
        return 'unknown'
    if header.cleanliness=='dirty':return 'dirty'
    if filesystem=='ext4':return 'clean'
    if filesystem in ('fat16','fat32'):
        boot=read(0,scope.sector)
        reserved=struct.unpack_from('<H',boot,14)[0];fats=boot[16];media=boot[21]
        width=2 if filesystem=='fat16' else 4
        sectors=struct.unpack_from('<H' if width==2 else '<I',boot,22 if width==2 else 36)[0]
        if media not in (0xf0,*range(0xf8,0x100)) or not reserved or not sectors or fats not in (1,2):
            return 'unknown'
        # Do not silently interpret inactive FAT tables in non-mirrored mode.
        if width==4 and struct.unpack_from('<H',boot,40)[0]&0x80:return 'unknown'
        values=[]
        for number in range(fats):
            data=read((reserved+number*sectors)*scope.sector,2*width)
            if width==2:
                zero,one=struct.unpack('<HH',data);expected=0xff00|media;mask=0xc000;reserved_bits=0x3fff
            else:
                zero,one=(value&0x0fffffff for value in struct.unpack('<II',data))
                expected=0x0fffff00|media;mask=0x0c000000;reserved_bits=0x03ffffff
            if zero!=expected or one&reserved_bits!=reserved_bits:return 'unknown'
            if one&mask!=mask:return 'dirty'
            values.append((zero,one))
        return 'clean' if len(set(values))==1 else 'unknown'
    if filesystem=='exfat':
        sector=scope.sector
        # Main and backup boot regions are independently checksummed. The
        # VolumeFlags and PercentInUse locations are excluded from checksums.
        # Per spec, backup VolumeFlags and PercentInUse may be stale.
        if scope.length<24*sector:return 'unknown'
        regions=[read(offset,12*sector) for offset in (0,12*sector)]
        primary,backup=regions
        if primary[110]!=1:return 'unknown'  # no TexFAT/active-FAT inference
        flags=struct.unpack_from('<H',primary,106)[0]
        if flags&6:return 'dirty'
        if flags!=0:return 'unknown'
        for region in regions:
            for i in range(1,9):
                if region[(i+1)*sector-4:(i+1)*sector]!=b'\x00\x00\x55\xaa':return 'unknown'
            checksum=0
            for i,value in enumerate(region[:11*sector]):
                if i not in (106,107,112):
                    checksum=(((checksum>>1)|((checksum&1)<<31))+value)&0xffffffff
            if region[11*sector:]!=struct.pack('<I',checksum)*(sector//4):return 'unknown'
        # Compare immutable bytes, not the intentionally excluded mutable
        # fields. A checksum-valid but divergent boot region is uncertain.
        def stable(region):return region[:106]+region[108:112]+region[113:11*sector]
        return 'clean' if stable(primary)==stable(backup) else 'unknown'
    return 'unknown'


@dataclass(frozen=True)
class NtfsLabEvidence:
    """Trusted independent sealed-fixture marker, NOT a live-media grant."""
    generation: str
    start: int
    length: int
    sector: int
    sha256: str
    marker: str


def ntfs_lab_clean_marker(read,scope,generation,evidence,authorized):
    """Verify exact snapshot binding to the held scoped source.

    This is expressly limited to generated lab snapshots up to 128 MiB.
    The root observer supplies a marker from the separate non-root TSK
    worker. No browser evidence or arbitrary executable is accepted; this is
    not the future streaming/live authority and never grants it.
    """
    if (type(evidence) is not NtfsLabEvidence or evidence.generation!=generation
            or (evidence.start,evidence.length,evidence.sector)!=(scope.start,scope.length,scope.sector)
            or type(evidence.sha256) is not str or not re.fullmatch(r'[a-f0-9]{64}',evidence.sha256)
            or evidence.marker!='clean' or not 0<scope.length<=128*1024*1024):
        return 'unknown'
    digest=hashlib.sha256()
    for offset in range(0,scope.length,1024*1024):
        if authorized() is not True:raise SourceDenied('NTFS snapshot scope revoked')
        amount=min(1024*1024,scope.length-offset);data=read(offset,amount)
        if type(data) is not bytes or len(data)!=amount:raise SourceDenied('NTFS scope incomplete')
        digest.update(data)
    if authorized() is not True:raise SourceDenied('NTFS snapshot scope revoked')
    return 'clean' if digest.hexdigest()==evidence.sha256 else 'unknown'
