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

    def test_packaged_probe_requires_fixed_manifest_executable_before_scope(self):
        from xel_importer.mount_worker import scoped_mount,verified_probe_tool
        import stat
        tool='/usr/sbin/blkid'
        with patch.dict(os.environ,XEL_REQUIRE_TOOL_MANIFEST='1'), \
                patch('xel_importer.engine_identity.status') as status, \
                patch('xel_importer.mount_worker._require_broker_process'), \
                patch('xel_importer.mount_worker.validate_scope') as scope:
            for outcome in ('not recorded','missing','unavailable','mismatch'):
                status.return_value=outcome
                with self.assertRaises(SourceDenied),scoped_mount(None,None,None,None,None,probe_tool=tool):pass
            scope.assert_not_called()
            status.return_value='matches'
            with self.assertRaises(SourceDenied):verified_probe_tool('/tmp/blkid')
            with patch('os.access',return_value=False):
                with self.assertRaises(SourceDenied):verified_probe_tool(tool)
            with patch('os.access',return_value=True),patch('os.stat') as check:
                check.return_value.st_mode=stat.S_IFDIR
                with self.assertRaises(SourceDenied):verified_probe_tool(tool)
                check.return_value.st_mode=stat.S_IFREG
                self.assertEqual(verified_probe_tool(tool),tool)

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


class LabReleaseObserverTests(unittest.TestCase):
    def test_confirmed_mapping_name_is_never_rechecked_after_reuse(self):
        from lab_run225_mount_broker import Trial
        trial=Trial.__new__(Trial)
        trial.mapping={'name':'loop77'}
        with patch('lab_run225_mount_broker.Path.exists',return_value=False):
            trial.confirm_mapping_gone()
        self.assertIsNone(trial.mapping)
        with patch('lab_run225_mount_broker.Path.exists',
                   side_effect=AssertionError('Retired loop name queried after release')):
            trial.confirm_mapping_gone()

    def test_unconfirmed_mapping_is_not_retired(self):
        from lab_run225_mount_broker import Trial, NativeReleaseUnconfirmed
        trial=Trial.__new__(Trial)
        trial.mapping={'name':'loop77'}
        with patch('lab_run225_mount_broker.Path.exists',return_value=True), \
             patch('lab_run225_mount_broker.time.monotonic',side_effect=[0,6]):
            with self.assertRaises(NativeReleaseUnconfirmed):
                trial.confirm_mapping_gone()
        self.assertEqual(trial.mapping,{'name':'loop77'})


class ConcurrentLoopTests(unittest.TestCase):
    def setUp(self):
        import errno
        from xel_importer import mount_worker as worker
        self.worker=worker
        self.scope=Slice(4096,8192,512)
        self.ready=self.enterContext(patch.object(worker,'_free_loop_number',side_effect=range(16,32)))
        self.node=self.enterContext(patch.object(worker,'_open_loop_candidate',side_effect=lambda n,s:100+n))
        self.close=self.enterContext(patch.object(worker.os,'close'))
        self.status=self.enterContext(patch.object(worker,'_loop_status',side_effect=OSError(errno.ENXIO,'free')))
        self.configure=self.enterContext(patch.object(worker.fcntl,'ioctl',return_value=0))
        self.live=[]

    def claim(self,check=None):
        return self.worker._claim_loop(90,self.scope,check or (lambda:self.live.append(1)))

    def test_preoccupied_candidate_is_never_configured_or_detached(self):
        import errno
        self.status.side_effect=[object(),OSError(errno.ENXIO,'free')]
        number,node,fd=self.claim()
        self.assertEqual((number,str(node),fd),(17,'/dev/loop17',117))
        self.close.assert_called_once_with(116)
        self.configure.assert_called_once()
        descriptor,operation,raw=self.configure.call_args.args
        self.assertEqual((descriptor,operation),(117,self.worker.LOOP_CONFIGURE))
        config=self.worker.LoopConfig.from_buffer_copy(raw)
        self.assertEqual((config.fd,config.info.offset,config.info.sizelimit,config.block_size),
                         (90,4096,8192,512))
        self.assertEqual(config.info.flags,self.worker.LO_FLAGS_READ_ONLY|self.worker.LO_FLAGS_AUTOCLEAR)

    def test_kernel_race_after_free_check_uses_fresh_candidate_only(self):
        import errno
        self.configure.side_effect=[OSError(errno.EBUSY,'taken'),0]
        self.assertEqual(self.claim()[0],17)
        self.assertEqual([(c.args[0],c.args[1]) for c in self.configure.call_args_list],
                         [(116,self.worker.LOOP_CONFIGURE),(117,self.worker.LOOP_CONFIGURE)])
        self.assertEqual(len(self.live),4)
        self.close.assert_called_once_with(116)

    def test_withdrawal_between_attempts_stops_before_new_lookup(self):
        import errno
        self.configure.side_effect=OSError(errno.EBUSY,'taken')
        def check():
            if self.configure.called:raise SourceDenied('withdrawn')
        with self.assertRaisesRegex(SourceDenied,'withdrawn'):self.claim(check)
        self.ready.assert_called_once()
        self.close.assert_called_once_with(116)

    def test_unrelated_error_is_fatal(self):
        import errno
        self.configure.side_effect=OSError(errno.EIO,'device')
        with self.assertRaises(OSError):self.claim()
        self.ready.assert_called_once()
        self.close.assert_called_once_with(116)

    def test_repeat_contention_has_a_bound(self):
        self.status.side_effect=None
        with self.assertRaises(SourceDenied):self.claim()
        self.configure.assert_not_called()
        self.assertEqual(self.close.call_count,8)
        self.assertEqual(self.ready.call_count,8)
