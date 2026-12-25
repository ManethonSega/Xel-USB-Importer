"""Independent mounted FD checks for a trusted broker-supplied identity."""
from dataclasses import replace
import os
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from xel_importer.devices import SourceDenied
from xel_importer.mount_view import FLAGS,MountView,mount_view,verify_mount_view
from xel_importer import storage


class MountViewTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.fd=os.open(temp.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);self.addCleanup(os.close,self.fd)
        st=os.fstat(self.fd);self.expected=MountView(storage.mount_id(self.fd),st.st_dev,st.st_ino)

    def test_writable_directory_cannot_be_qualified_by_identity(self):
        with self.assertRaises(SourceDenied):verify_mount_view(self.fd,self.expected)

    def test_foreign_mount_requires_exact_trusted_identity(self):
        with patch('xel_importer.mount_view.os.fstatvfs',return_value=SimpleNamespace(f_flag=FLAGS)),patch('xel_importer.mount_view.storage.mount_records',return_value=iter(())):
            self.assertEqual(verify_mount_view(self.fd,self.expected),self.expected)
        for evidence in (None,replace(self.expected,mount=self.expected.mount+1),replace(self.expected,inode=self.expected.inode+1)):
            with patch('xel_importer.mount_view.os.fstatvfs',return_value=SimpleNamespace(f_flag=FLAGS)),patch('xel_importer.mount_view.storage.mount_records',return_value=iter(())),self.assertRaises(SourceDenied):
                verify_mount_view(self.fd,evidence)

    def test_each_missing_kernel_flag_fails(self):
        for flag in (os.ST_RDONLY,os.ST_NOSUID,os.ST_NODEV,os.ST_NOEXEC):
            with patch('xel_importer.mount_view.os.fstatvfs',return_value=SimpleNamespace(f_flag=FLAGS&~flag)),self.assertRaises(SourceDenied):mount_view(self.fd)
