"""Small event-loss tests using the host adapters, without physical media.

Run from repository root with PYTHONPATH=.:tests:deployment/truenas
"""
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

import test_c_authority as guest
import usb_service as host
from xel_importer.native_reader import partition_layout


class Events(unittest.TestCase):
    def test_guest_monitor_replaced_and_connection_renewed(self):
        harness=guest.CAuthorityTests()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        a=harness.authority
        a.managed=True
        last=harness.issue()
        for n in range(10):
            monitor=a.monitor
            monitor.changed.side_effect=guest.SourceDenied('lost event')
            error=a.status()
            self.assertIn('monitor disconnected',error['detail'])
            self.assertFalse(error['sources'])
            new=Mock()
            new.changed.return_value=False
            with patch('xel_importer.c_authority.KernelMonitor',return_value=new):
                source=a.status()['sources'][0]
            self.assertTrue(source['read_only'])
            self.assertNotEqual(source['connection'],last)
            last=source['connection']
            monitor.close.assert_called_once()

    def test_standard_ports_poll_recovers_and_isolates_bad_drive(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            for name in ['sda','sdb']:(path/name).touch()
            pool=host.Inventory(path,Mock(side_effect=[OSError(),{'sda','sdb'}]))
            stop=Mock()
            stop.is_set.side_effect=[False,False,True]
            states=[]
            stop.wait.side_effect=lambda *a:states.append(pool.status())
            def inspect(node,unused):
                if node.name=='sda':raise OSError()
                return dict(connection='b',read_only=True)
            with patch.object(host,'BLOCK',path),patch.object(host,'inspect',inspect),patch.object(
                    host,'protected',lambda p:os.open(p,os.O_RDONLY)):
                pool.monitor(stop)
            self.assertFalse(states[0]['ok'])
            self.assertTrue(states[1]['ok'])
            self.assertEqual(states[1]['sources'],[dict(connection='b',read_only=True)])
            self.assertIn('sda',states[1]['errors'][0])
            pool.toggle(False)
            self.assertFalse(host.Inventory(path,Mock()).status()['enabled'])

    def test_extended_and_logical_4k(self):
        for size in (512,4096):
            b=bytearray(48*size)
            for sector,kind,start,count in [(0,15,2,46),(2,6,1,6),(15,7,2,12)]:
                struct.pack_into('<B3xII',b,sector*size+450,kind,start,count)
                b[sector*size+510:sector*size+512]=b'\x55\xaa'
            struct.pack_into('<B3xII',b,size*2+466,15,13,22)
            slices=partition_layout(lambda n,off:bytes(b[off:off+n]),len(b),size)
            self.assertEqual([(i.start,i.length) for i in slices],[(size*3,size*6),(size*17,size*12)])

if __name__=='__main__':unittest.main()
