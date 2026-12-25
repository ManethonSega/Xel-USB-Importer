"""Conservative native NTFS clean-marker and hibernation controls.

Actual independently formatted NTFS disposable files only; no mount or live
block nodes. The same production sealed-source seccomp protocol is exercised.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from xel_importer.devices import SourceDenied
from xel_importer.native_reader import Slice,ntfs_mount_marker,seal_image


@unittest.skipUnless(os.geteuid()!=0 and all(shutil.which(x) for x in ('mkfs.ntfs','ntfscp','xel-fs-reader')),
                     'Actual unprivileged native NTFS tools require hosted lab')
class NtfsStateTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.base=Path(folder.name)
        self.image=self.base/'clean.ntfs'
        with self.image.open('xb') as fd:fd.truncate(32*1024*1024)
        subprocess.run(['mkfs.ntfs','-F','-Q',str(self.image)],capture_output=True,check=True,timeout=30)

    def prove(self,path):
        data=path.read_bytes();digest=hashlib.sha256(data).hexdigest();fd=seal_image(data)
        try:return ntfs_mount_marker(fd,Slice(0,len(data)),lambda:True)
        finally:os.close(fd);self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),digest)

    def copy_hiber(self,name,header):
        path=self.base/('hiber-'+name);shutil.copyfile(self.image,path)
        data=self.base/'payload';data.write_bytes(header)
        subprocess.run(['ntfscp',str(path),str(data),'/HiBerFil.SyS'],capture_output=True,check=True,timeout=20)
        return path

    def test_absent_and_exact_zero_header(self):
        self.assertEqual(self.prove(self.image),'clean')
        self.assertEqual(self.prove(self.copy_hiber('zero',b'\0'*4096)),'clean')

    def test_hibernation_unknown_and_short_header_refused(self):
        for name,value in (('active',b'hibr'+b'\0'*4092),('unknown',b'\0'*4095+b'x'),('short',b'\0'*512)):
            with self.subTest(name=name),self.assertRaises(SourceDenied):self.prove(self.copy_hiber(name,value))
