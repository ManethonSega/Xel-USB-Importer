"""Contract tests for the disposable, inherited-descriptor mount broker."""
import os
import struct
import tempfile
import unittest
from unittest.mock import patch

from xel_importer.c_source import BlockIdentity
from xel_importer.c_authority import record_token
from xel_importer.devices import SourceDenied
from xel_importer.dplus_hotplug import current_boot_id
from xel_importer.native_reader import Slice
from xel_importer.mount_worker import MountRequest, validate_scope, parse_low_level_probe, automounter_safe


class BrokerContractTests(unittest.TestCase):
    def setUp(self):
        self.file=tempfile.TemporaryFile()
        self.addCleanup(self.file.close)
        content=bytearray(16*512)
        content[510:512]=b'\x55\xaa'
        struct.pack_into('<B3xB3xII',content,446,0,0x83,4,8)
        self.file.write(content);self.file.flush()
        self.record=BlockIdentity('sdb','/sys/devices/disposable',(8,16),42,len(content),512,
                                  'usb1/1','fixture','fixture',(),True,True,'LAB_ONLY')
        self.request=MountRequest('C',record_token(self.record),current_boot_id(),Slice(4*512,8*512),'ext4')
        self.allowed=True

    def test_exact_independently_parsed_scope(self):
        with patch('xel_importer.mount_worker.verify_fd') as proof:
            self.assertEqual(validate_scope(self.file.fileno(),self.record,self.request,lambda:self.allowed),
                             self.request.scope)
            self.assertGreater(proof.call_count,1)

    def test_forged_subextent_and_whole_disk_fail(self):
        from dataclasses import replace
        for scope in (Slice(4*512,4*512),Slice(0,self.record.size),Slice(5*512,8*512)):
            with self.subTest(scope=scope),patch('xel_importer.mount_worker.verify_fd'):
                with self.assertRaises(SourceDenied):
                    validate_scope(self.file.fileno(),self.record,replace(self.request,scope=scope),lambda:True)

    def test_stale_generation_and_revocation_fail_before_read(self):
        from dataclasses import replace
        with patch('xel_importer.mount_worker.verify_fd'),patch('xel_importer.mount_worker.os.pread') as read:
            for request,authorized in ((replace(self.request,generation='b'*64),lambda:True),
                                      (replace(self.request,boot_id='00000000-0000-0000-0000-000000000000'),lambda:True),
                                      (self.request,lambda:False)):
                with self.assertRaises(SourceDenied):
                    validate_scope(self.file.fileno(),self.record,request,authorized)
            read.assert_not_called()

    def test_probe_parser_refuses_duplicates_and_conflicting_results(self):
        good=parse_low_level_probe(0,b'TYPE=ext4\n')
        self.assertEqual((good.status,good.filesystem),('identified','ext4'))
        actual=parse_low_level_probe(0,b'DEVNAME=/proc/self/fd/7\nTYPE=ext4\n',expected_dev='/proc/self/fd/7')
        self.assertEqual(actual.filesystem,'ext4')
        self.assertEqual(parse_low_level_probe(0,b'DEVNAME=/proc/self/fd/8\nTYPE=ext4\n',expected_dev='/proc/self/fd/7').status,'error')
        for output in (b'TYPE=ext4\nTYPE=ntfs\n',b'TYPE=ext4\nDEVNAME=/dev/sda\n',b'TYPE=\xff\n',b'TYPE=ext4\x00\n'):
            self.assertEqual(parse_low_level_probe(0,output).status,'error')
        self.assertEqual(parse_low_level_probe(8,b'').status,'ambiguous')

    def test_automounter_state_is_fail_closed(self):
        self.assertTrue(automounter_safe('LoadState=masked\nActiveState=inactive\n'))
        self.assertTrue(automounter_safe('LoadState=not-found\nActiveState=inactive\n'))
        for output in ('LoadState=loaded\nActiveState=inactive\n','LoadState=masked\nActiveState=active\n',
                       'LoadState=masked\nActiveState=inactive\nActiveState=active\n','garbage',''):
            self.assertFalse(automounter_safe(output))
