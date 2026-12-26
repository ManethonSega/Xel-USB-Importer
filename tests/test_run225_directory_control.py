"""Generated controls for the read-only directory staging diagnostic."""
import os
from pathlib import Path
import tempfile
import unittest

from xel_importer.devices import SourceDenied
from xel_importer.source_tree import DirectoryReader
from lab_run225_mounted_import import copy_control


class DirectoryControl(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.stage=self.root/'output'
        self.src=self.root/'input'
        self.stage.mkdir(mode=0o700)
        self.src.mkdir(mode=0o700)
        (self.src/'d').mkdir()
        (self.src/'d'/'é').write_bytes(b'x'*(1024*1024+1))
        src=os.open(self.src,os.O_RDONLY|os.O_DIRECTORY)
        try:self.reader=DirectoryReader(src,fixture=True)
        finally:os.close(src)
        self.addCleanup(self.reader.close)
        self.target=os.open(self.stage,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,self.target)
        self.listing='d\0d/é\0'.encode()

    def test_exact_files_and_no_replacement(self):
        copy_control(self.reader,self.target,self.listing,lambda:True,3)
        self.assertEqual((self.stage/'d'/'é').read_bytes(),(self.src/'d'/'é').read_bytes())
        with self.assertRaises((FileExistsError,SourceDenied)):
            copy_control(self.reader,self.target,self.listing,lambda:True,3)

    def test_lost_lease_and_bad_lists(self):
        for listing in (b'd\0../other\0',b'd\0d\0',b'd',self.listing[:-1],b'd\0'):
            with self.assertRaises(SourceDenied):
                copy_control(self.reader,self.target,listing,lambda:True,3)
        with self.assertRaises(SourceDenied):
            copy_control(self.reader,self.target,self.listing,lambda:False,3)
        self.assertEqual(list(self.stage.iterdir()),[])
