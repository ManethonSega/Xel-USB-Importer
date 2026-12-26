"""Simulated delayed OCI startup and uncertain disposable worker cleanup."""
import json
import socket
import unittest
from unittest.mock import Mock,patch

import lab_run225_package as lab
from xel_importer.devices import SourceDenied
from xel_importer.native_process import NativeReleaseUnconfirmed


class OfflineWorkerTests(unittest.TestCase):
    def test_removal_during_container_start_never_delivers_descriptors(self):
        state={'active':True}
        peer=Mock()
        def current():return state['active']
        self.assertTrue(current())
        state['active']=False
        with self.assertRaises(SourceDenied):
            lab.handoff(peer,b'config',3,4,current)
        peer.sendmsg.assert_not_called()

    def test_exact_delivery_and_reject_short_packet(self):
        peer=Mock()
        peer.sendmsg.return_value=6
        lab.handoff(peer,b'config',3,4,lambda:True)
        msg,anc=peer.sendmsg.call_args.args
        self.assertEqual(msg,[b'config'])
        self.assertEqual(anc[0][:2],(socket.SOL_SOCKET,socket.SCM_RIGHTS))
        self.assertEqual(list(anc[0][2]),[3,4])
        peer.sendmsg.return_value=3
        with self.assertRaises(NativeReleaseUnconfirmed):
            lab.handoff(peer,b'config',3,4,lambda:True)

    def test_unavailable_logs_cannot_skip_cleanup(self):
        with patch.object(lab,'docker',side_effect=[OSError('logs unavailable'),'ok']) as cli:
            lab.abandon('a'*64)
            self.assertEqual(cli.call_args.args,('rm','--force','a'*64))

    def test_uncertain_exit_cannot_confirm_cleanup(self):
        with patch.object(lab.subprocess,'Popen') as cmd, patch.object(lab,'docker') as cli:
            cmd.return_value.communicate.return_value=('0',None)
            cmd.return_value.returncode=0
            cli.side_effect=[OSError('inspect unavailable'),OSError('no logs'),'ok']
            proc=lab.ContainerProcess('a'*64)
            with self.assertRaises(NativeReleaseUnconfirmed):proc.wait(3)
            self.assertEqual(cli.call_args.args,('rm','--force','a'*64))
            self.assertEqual(proc.wait(3),21)

    def test_matching_handled_denial_is_reaped_exactly_once(self):
        with patch.object(lab.subprocess,'Popen') as cmd,patch.object(lab,'docker') as cli:
            cmd.return_value.communicate.return_value=('20',None)
            cmd.return_value.returncode=0
            cli.side_effect=[json.dumps([{'State':dict(Status='exited',Running=False,Pid=0,OOMKilled=False,Error='',ExitCode=20)}]),'ok']
            proc=lab.ContainerProcess('a'*64)
            self.assertEqual(proc.wait(3),20)
            self.assertEqual(proc.wait(3),20)
            self.assertEqual(cli.call_count,2)

    def test_guest_observation_requires_owned_disposable_loop(self):
        record=dict(name='loop92',path='/sys/devices/virtual/block/loop92',dev=[7,92],diskseq=6,
                    read_only=True,eligible=True,partitions=[],reason='TARGET_QUALIFICATION_REQUIRED')
        with patch.object(lab,'observed_loop',return_value=True):
            self.assertEqual(lab.guest_observation(record,'synthetic.img'),record)
            for mutation in [dict(name='sda'),dict(dev=[8,0]),dict(path='/dev/sda'),
                             dict(dev=[7,2]),dict(read_only=False),dict(partitions=[1])]:
                with self.assertRaises(ValueError):lab.guest_observation({**record,**mutation},'synthetic.img')
        with patch.object(lab,'observed_loop',return_value=False):
            with self.assertRaises(ValueError):lab.guest_observation(record,'synthetic.img')
