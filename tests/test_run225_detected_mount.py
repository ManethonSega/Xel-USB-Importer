from dataclasses import replace
import os
import struct
import tempfile
import unittest
from unittest.mock import patch
from test_run225_scoped_probe import ext_header, fat_header
from xel_importer.c_source import BlockIdentity, Partition
from xel_importer.devices import SourceDenied
from xel_importer.mount_worker import detected_volumes
from xel_importer.native_reader import Slice

class MountedRouteTests(unittest.TestCase):
    def setUp(self):
        image=tempfile.TemporaryFile()
        self.addCleanup(image.close)
        self.fd=image.fileno()
        self.size=192*1024*1024
        os.ftruncate(self.fd,self.size)
        self.record=BlockIdentity('sdb','/sys/devices/disposable',(8,16),42,self.size,512,
                                  'usb1/1','fixture','fixture',(),True,True,'LAB_ONLY')
        proof=patch('xel_importer.mount_worker.verify_fd')
        proof.start()
        self.addCleanup(proof.stop)

    def test_kernel_partition_number_start_size_and_device_must_agree(self):
        from pathlib import Path
        from xel_importer.mount_worker import kernel_partitions
        with tempfile.TemporaryDirectory() as folder:
            child=Path(folder)/'sdb3'
            child.mkdir()
            for key,value in dict(partition='3',start='2048',size='1024',ro='1',dev='8:19').items():
                (child/key).write_text(value)
            record=replace(self.record,path=folder,partitions=(Partition(3,(8,19),1024*512,True),))
            actual=((3,Slice(2048*512,1024*512)),)
            kernel_partitions(record,actual)
            for key,value in dict(partition='2',start='4096',size='1025',ro='0',dev='8:20').items():
                path=child/key
                prior=path.read_text()
                path.write_text(value)
                with self.assertRaises(SourceDenied):kernel_partitions(record,actual)
                path.write_text(prior)

    def test_exact_whole_disk_locked_unknown_and_dirty(self):
        for data,status in ((ext_header(),'ext4'),(ext_header(state=2),'dirty'),
                            (fat_header(),'fat32'),(b'LUKS\xba\xbe','locked'),(bytes(2048),'unsupported')):
            os.pwrite(self.fd,bytes(data).ljust(2048,b'\0'),0)
            self.assertEqual(detected_volumes(self.fd,self.record,lambda:True),
                             ((Slice(0,self.size),status),))

    def test_two_partitions_and_conflicting_kernel_geometry(self):
        mbr=bytearray(512)
        mbr[510:]=b'\x55\xaa'
        for i,start in enumerate((2048,150000)):
            struct.pack_into('<B3xB3xII',mbr,446+16*i,0,0x83,start,131072)
        os.pwrite(self.fd,mbr,0)
        os.pwrite(self.fd,ext_header(),2048*512)
        os.pwrite(self.fd,fat_header(),150000*512)
        self.assertEqual(detected_volumes(self.fd,self.record,lambda:True),
                         ((Slice(2048*512,131072*512),'ext4'),(Slice(150000*512,131072*512),'fat32')))
        changed=replace(self.record,partitions=(Partition(1,(8,17),512,True),))
        with self.assertRaises(SourceDenied):detected_volumes(self.fd,changed,lambda:True)
        with self.assertRaises(SourceDenied):detected_volumes(self.fd,self.record,lambda:False)
        with self.assertRaises(SourceDenied):detected_volumes(self.fd,replace(self.record,read_only=False),lambda:True)
