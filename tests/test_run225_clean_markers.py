"""Read-only evidence from independent actual formatter-generated fixtures."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from xel_importer.devices import SourceDenied
from xel_importer.mount_cleanliness import NtfsLabEvidence,clean_marker,ntfs_lab_clean_marker
from xel_importer.native_reader import Slice


class CleanMarkerTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.base=Path(folder.name)

    def image(self,name,mib,command):
        if not shutil.which(command[0]):self.skipTest('Independent formatter unavailable: '+command[0])
        image=self.base/name
        with image.open('xb') as fd:fd.truncate(mib*1024*1024)
        subprocess.run([*command,str(image)],check=True,capture_output=True,timeout=30)
        return image

    def marker(self,image,fs,authorized=lambda:True):
        with image.open('rb') as fd:
            digest=hashlib.file_digest(fd,'sha256').hexdigest()
            result=clean_marker(lambda off,n:os.pread(fd.fileno(),n,off),Slice(0,image.stat().st_size),fs,authorized)
            fd.seek(0);self.assertEqual(hashlib.file_digest(fd,'sha256').hexdigest(),digest)
        return result

    def test_actual_fat16_fat32_dirty_and_error_flags_on_either_copy(self):
        for fs,width in (('fat16',2),('fat32',4)):
            with self.subTest(fs=fs):
                image=self.image(fs,64,['mkfs.fat','-F',fs[-2:]])
                self.assertEqual(self.marker(image,fs),'clean')
                with image.open('rb') as fd:boot=fd.read(512)
                reserved=struct.unpack_from('<H',boot,14)[0];sectors=struct.unpack_from('<H' if width==2 else '<I',boot,22 if width==2 else 36)[0]
                self.assertEqual(boot[16],2)
                for copy in (0,1):
                    for bit in (15,14) if width==2 else (27,26):
                        dirty=self.base/f'{fs}-{copy}-{bit}';shutil.copyfile(image,dirty)
                        offset=(reserved+copy*sectors)*512+width
                        with dirty.open('r+b') as fd:
                            fd.seek(offset);original=int.from_bytes(fd.read(width),'little');fd.seek(offset)
                            fd.write((original&~(1<<bit)).to_bytes(width,'little'))
                        self.assertEqual(self.marker(dirty,fs),'dirty')

    def test_actual_exfat_checksum_backup_and_dirty_flag(self):
        image=self.image('exfat',32,['mkfs.exfat'])
        self.assertEqual(self.marker(image,'exfat'),'clean')
        for name,offset,value,expected in (
            ('dirty',106,b'\x02','dirty'),('media-error',106,b'\x04','dirty'),
            ('bad-checksum',11*512,b'\x33','unknown'),('bad-backup',12*512+100,b'\x33','unknown'),
            ('stale-backup-flags',12*512+106,b'\x02','clean')):
            copy=self.base/name;shutil.copyfile(image,copy)
            with copy.open('r+b') as fd:
                fd.seek(offset);old=fd.read(1);fd.seek(offset)
                fd.write(bytes((old[0]^0xff,)) if name.startswith('bad-') else value)
            self.assertEqual(self.marker(copy,'exfat'),expected,name)

    def test_actual_ntfs_header_never_proves_hibernation_absent(self):
        image=self.image('ntfs',32,['mkfs.ntfs','-F','-Q'])
        self.assertEqual(self.marker(image,'ntfs'),'unknown')

    def test_revocation_and_short_read_fail(self):
        scope=Slice(0,4096);calls=[]
        with self.assertRaises(SourceDenied):clean_marker(lambda o,n:calls.append((o,n)),scope,'ext4',lambda:False)
        self.assertFalse(calls)
        with self.assertRaises(SourceDenied):clean_marker(lambda o,n:b'\0'*(n-1),scope,'ext4',lambda:True)

    def test_ntfs_lab_evidence_bound_to_exact_generation_scope_and_bytes(self):
        from dataclasses import replace
        data=b'x'*4096;scope=Slice(512,4096);generation='a'*64
        proof=NtfsLabEvidence(generation,scope.start,scope.length,scope.sector,hashlib.sha256(data).hexdigest(),'clean')
        read=lambda off,n:data[off:off+n]
        self.assertEqual(ntfs_lab_clean_marker(read,scope,generation,proof,lambda:True),'clean')
        for wrong in (None,replace(proof,sha256='b'*64),replace(proof,start=0),replace(proof,generation='b'*64),replace(proof,marker='unknown')):
            self.assertEqual(ntfs_lab_clean_marker(read,scope,generation,wrong,lambda:True),'unknown')
        with self.assertRaises(SourceDenied):ntfs_lab_clean_marker(read,scope,generation,proof,lambda:False)
