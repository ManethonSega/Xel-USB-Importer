"""Non-mutating host observation to independently revalidated D+ slots."""
from dataclasses import asdict,replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deployment.dplus import xel_dplus_host as host
from xel_importer.devices import SourceDenied
from xel_importer.generation_controller import supervisor_session
from xel_importer.generation_journal import JournalStore
from test_dplus_hotplug import policy_row,source
from test_run225_dplus_generations import Backend


class HostEvents(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=Path(temp.name)
        self.store=JournalStore(root,expected_uid=root.stat().st_uid)
        self.store.initialize()
        self.events=[]
        self.manager=self.enterContext(supervisor_session(self.store,lambda b:Backend(self.events,b.slot)))
        self.config=policy_row(allowed_ports=['auto'])
        self.enterContext(patch.object(host,'policy',return_value=self.config))
        self.guard=self.enterContext(patch.object(host,'docker_guard'))
        self.protect=self.enterContext(patch.object(host,'set_read_only',side_effect=AssertionError('unexpected mutation')))
        self.observe=self.enterContext(patch.object(host,'observe'))
        a=source()
        b=replace(a,host_name='sdc',sysfs_path=a.sysfs_path.replace('1-2','1-3').replace('/sdb','/sdc'),
                  port='usb1/3',diskseq=99,dev=(8,32))
        self.disks={d.host_name:d for d in (a,b)}
        def observation(node,config,*,protect,require_protected):
            self.assertFalse(protect)
            self.assertTrue(require_protected)
            row=asdict(self.disks[Path(node).name])
            for key in ('removable','usb_mass_storage','in_use','pool_member','read_only'):row.pop(key)
            row['dev']=list(row['dev']);row['partitions']=[]
            return row
        self.observe.side_effect=observation

    def test_enable_before_any_observation_then_two_devices_and_exact_removal(self):
        with self.assertRaises(SourceDenied):host.supervised_add(self.manager,'/dev/sdb')
        self.observe.assert_not_called()
        self.manager.enable()
        a,policy=host.supervised_add(self.manager,'/dev/sdb')
        self.assertEqual(host.supervised_add(self.manager,'/dev/sdb')[0],a)
        b,_=host.supervised_add(self.manager,'/dev/sdc')
        self.assertEqual((a.slot,b.slot),(0,1))
        self.assertEqual(policy['diskseq'],a.request.diskseq)
        self.assertEqual(self.manager.refresh()['active'],(0,1))
        with self.assertRaises(SourceDenied):self.manager.withdraw(a.slot,b.request.generation)
        self.assertEqual(self.manager.status()['active'],(0,1))
        self.manager.withdraw(a.slot,a.request.generation)
        self.assertEqual(self.manager.refresh()['active'],(1,))
        self.assertNotIn(('stop',1),self.events)
        self.protect.assert_not_called()

    def test_docker_or_source_change_before_admission_preserves_empty_journal(self):
        self.manager.enable()
        self.guard.side_effect=RuntimeError('unexpected helper')
        with self.assertRaises(RuntimeError):host.supervised_add(self.manager,'/dev/sdb')
        self.guard.side_effect=None
        read=self.observe.side_effect
        first=read('/dev/sdb',self.config,protect=False,require_protected=True)
        self.observe.side_effect=[first,dict(first,diskseq=92)]
        with self.assertRaises(SourceDenied):host.supervised_add(self.manager,'/dev/sdb')
        self.assertFalse(self.store.load().entries)

    def test_disable_during_observation_prevents_slot_allocation(self):
        self.manager.enable()
        read=self.observe.side_effect
        def withdraw(*a,**kw):
            self.manager.disable()
            return read(*a,**kw)
        self.observe.side_effect=withdraw
        with self.assertRaises(SourceDenied):host.supervised_add(self.manager,'/dev/sdb')
        self.assertFalse(self.store.load().entries)

    def test_observer_rejects_wrong_disk_and_mounted_or_pool_member(self):
        self.manager.enable()
        with self.assertRaises((ValueError,RuntimeError,SourceDenied)):host.supervised_add(self.manager,'/dev/loop0')
        self.observe.side_effect=RuntimeError('Mounted, held, swap or ZFS pool member refused')
        with self.assertRaises(RuntimeError):host.supervised_add(self.manager,'/dev/sdb')
        self.assertFalse(self.store.load().entries)
