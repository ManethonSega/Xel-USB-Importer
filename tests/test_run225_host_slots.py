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

    def test_startup_discovers_two_current_protected_disks_only_when_enabled(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            store=JournalStore(root,expected_uid=root.stat().st_uid)
            store.initialize()
            discover=Mock(side_effect=host.supervised_rediscover)
            def unexpected(binding):
                self.fail('Starting a worker without fresh independent review')
            with supervisor_session(store,unexpected,rediscover=discover) as manager:
                discover.assert_not_called()
                manager.enable()
            with patch.object(host,'protected_candidates',return_value=('sdb','sdc')):
                with supervisor_session(store,unexpected,rediscover=discover) as manager:
                    discover.assert_called_once_with(manager)
                    self.assertEqual(self.observe.call_count,4)
                    self.assertEqual(self.guard.call_count,4)
                    self.assertEqual([b.request.host_name for b in store.load().entries],['sdb','sdc'])
                    self.assertEqual(manager.status(),dict(enabled=True,active=(),blocked=()))
                    self.protect.assert_not_called()
                    manager.disable()
            with supervisor_session(store,unexpected,rediscover=discover):
                self.assertEqual(discover.call_count,1)

    def test_protected_candidates_require_usb_removable_and_existing_read_only(self):
        with patch.object(Path,'iterdir',return_value=[Path('/sys/class/block/'+name)
                for name in ['sdb1','sdc','sda','loop7','sdd','sdb','sde']]), \
                patch.object(Path,'resolve',lambda p,**kw: Path('/sys/devices')/p.name), \
                patch.object(host,'controller_and_port',side_effect=lambda p:
                    host.fail('not USB') if p.name=='sde' else ('c','p','u')), \
                patch.object(host,'number',side_effect=lambda p,*a:int((p.parent.name,p.name) not in
                    (('sda','removable'),('sdd','ro')))):
            self.assertEqual(host.protected_candidates(),('sdb','sdc'))

    def test_restart_skips_excluded_source_without_opening_a_worker(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            store=JournalStore(root,expected_uid=root.stat().st_uid)
            store.initialize()
            with host.supervised_session(store,lambda b:self.fail('Unexpected worker')) as manager:
                manager.enable()
            original=self.observe.side_effect
            def reject_first(node,*a,**kw):
                if node=='/dev/sdb':host.fail('Pool member refused')
                return original(node,*a,**kw)
            self.observe.side_effect=reject_first
            with patch.object(host,'protected_candidates',return_value=('sdb','sdc')), \
                    host.supervised_session(store,lambda b:self.fail('Unexpected worker')) as manager:
                self.assertEqual([b.request.host_name for b in store.load().entries],['sdc'])
                self.assertEqual(manager.status(),dict(enabled=True,active=(),blocked=()))
                self.protect.assert_not_called()

    def test_restart_skips_changed_middle_source_and_keeps_both_neighbors(self):
        a=self.disks['sdb']
        self.disks['sdd']=replace(a,host_name='sdd',port='usb1/4',diskseq=100,dev=(8,48),
            sysfs_path=a.sysfs_path.replace('1-2','1-4').replace('/sdb','/sdd'))
        reader=self.observe.side_effect
        seen=[]
        def changed(node,*args,**kw):
            row=reader(node,*args,**kw)
            if node=='/dev/sdc':
                seen.append(node)
                row['diskseq']+=len(seen)
            return row
        self.observe.side_effect=changed
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            store=JournalStore(root,expected_uid=root.stat().st_uid)
            store.initialize()
            with host.supervised_session(store,lambda b:self.fail('Unexpected worker')) as manager:
                manager.enable()
            with patch.object(host,'protected_candidates',return_value=('sdb','sdc','sdd')), \
                    host.supervised_session(store,lambda b:self.fail('Unexpected worker')) as manager:
                self.assertEqual(len(seen),2)
                self.assertEqual([b.request.host_name for b in store.load().entries],['sdb','sdd'])
                self.assertEqual(manager.status(),dict(enabled=True,active=(),blocked=()))
                self.protect.assert_not_called()

    def test_restart_slot_exhaustion_preserves_accepted_device(self):
        self.manager.enable()
        with patch.object(host,'protected_candidates',return_value=('sdb','sdc')), \
                patch('xel_importer.generation_journal.SLOTS',1):
            accepted=host.supervised_rediscover(self.manager)
            self.assertEqual([b.request.host_name for b,_ in accepted],['sdb'])
            self.assertEqual(self.store.load().entries,(accepted[0][0],))

    def test_restart_global_failure_is_not_an_individual_observation_denial(self):
        self.manager.enable()
        for error in (SourceDenied('changed ownership'),OSError('full ledger'),
                      FileNotFoundError('missing journal'),RuntimeError('unexpected global failure')):
            with patch.object(host,'protected_candidates',return_value=('sdb','sdc')), \
                    patch.object(self.store,'attach',side_effect=error),self.assertRaises(type(error)):
                host.supervised_rediscover(self.manager)

    def test_restart_skips_retired_disk_without_reusing_its_grant(self):
        self.manager.enable()
        old,_=host.supervised_add(self.manager,'/dev/sdb')
        self.manager.refresh()
        self.manager.withdraw(old.slot,old.request.generation)
        self.manager.refresh()
        with patch.object(host,'protected_candidates',return_value=('sdb','sdc')):
            accepted=host.supervised_rediscover(self.manager)
            self.assertEqual([b.request.host_name for b,_ in accepted],['sdc'])
            self.assertNotEqual(accepted[0][0].request.generation,old.request.generation)

    def test_restart_host_policy_change_is_global(self):
        self.manager.enable()
        changed=dict(self.config,destinations={'lab':[9]})
        with patch.object(host,'protected_candidates',return_value=('sdb','sdc')), \
                patch.object(host,'policy',side_effect=[self.config,changed]),self.assertRaises(SourceDenied):
            host.supervised_rediscover(self.manager)
        self.assertFalse(self.store.load().entries)

    def test_loss_of_mount_swap_or_pool_evidence_aborts_all_discovery(self):
        self.manager.enable()
        self.observe.side_effect=lambda *a,**kw:host.exclusion_inventory()
        for key in ('used_devices','zpool_members'):
            for error in (RuntimeError('invalid'),FileNotFoundError('missing'),ValueError('bad metadata')):
                with patch.object(host,'protected_candidates',return_value=('sdb','sdc')), \
                        patch.object(host,'used_devices',return_value=set()), \
                        patch.object(host,'zpool_members',return_value=set()), \
                        patch.object(host,key,side_effect=error),self.assertRaises(host.InventoryUnavailable):
                    host.supervised_rediscover(self.manager)
                self.assertFalse(self.store.load().entries)

    def test_failure_to_query_zpool_cannot_mean_no_members(self):
        from types import SimpleNamespace
        for code,out,err,valid in ((1,'','no pools available',True),(0,'no pools available','',True),
                                   (1,'','permission denied',False),(0,'','',False),
                                   (0,'unexpected','',False),(1,'/dev/sdb1','failed',False)):
            with patch.object(host.shutil,'which',return_value='/usr/sbin/zpool'), \
                    patch.object(host.subprocess,'run',return_value=SimpleNamespace(returncode=code,stdout=out,stderr=err)):
                if valid:self.assertEqual(host.zpool_members(),set())
                else:
                    with self.assertRaises(RuntimeError):host.zpool_members()

    def test_old_scan_cannot_cross_disable_and_reenable(self):
        self.manager.enable()
        old=self.manager.toggle
        self.manager.disable()
        self.manager.enable()
        with self.assertRaises(SourceDenied):
            host.supervised_add(self.manager,'/dev/sdb',expected_toggle=old)
        self.observe.assert_not_called()
        self.assertFalse(self.store.load().entries)

    def test_global_inventory_loss_withdraws_both_slots_without_a_second_probe(self):
        from unittest.mock import Mock
        self.manager.enable()
        a,_=host.supervised_add(self.manager,'/dev/sdb')
        b,_=host.supervised_add(self.manager,'/dev/sdc')
        workers=[Mock(),Mock()]
        with patch.object(host,'still_protected',side_effect=host.InventoryUnavailable('pool inventory unavailable')) as probe:
            host.check_active_slots([(a,workers[0]),(b,workers[1])],self.config)
        self.assertEqual(probe.call_count,1)
        for worker in workers:worker.revoke.assert_called_once_with()

    def test_departure_requires_all_device_paths_absent_and_exact_exit(self):
        from xel_importer.dplus_peer import departed
        self.manager.enable()
        a,_=host.supervised_add(self.manager,'/dev/sdb')
        with patch.object(Path,'is_dir',return_value=True),patch('xel_importer.dplus_peer.absent',return_value=True):
            self.assertTrue(departed(a,stopped=True,confirmed=True))
            self.assertFalse(departed(a,stopped=False,confirmed=True))
            self.assertFalse(departed(a,stopped=True,confirmed=False))
        with patch.object(Path,'is_dir',return_value=True),patch('xel_importer.dplus_peer.absent',side_effect=lambda p:'class/block' not in str(p)):
            self.assertFalse(departed(a,stopped=True,confirmed=True))

    def test_exit_receipt_failure_keeps_owner_for_exact_retry(self):
        from unittest.mock import Mock
        self.manager.enable()
        a,_=host.supervised_add(self.manager,'/dev/sdb')
        self.assertEqual(self.manager.refresh()['active'],(0,))
        worker=self.manager.workers.backends[a.slot]
        worker.confirm_release=Mock(side_effect=[OSError('full'),None])
        self.manager.withdraw(a.slot,a.request.generation)
        self.assertEqual(self.manager.refresh()['blocked'],(0,))
        self.assertEqual(self.manager.ownership.held,{a.slot:a.request.generation})
        self.assertFalse(self.manager.refresh()['blocked'])
        self.assertFalse(self.manager.ownership.held)

    def test_mounted_service_rechecks_policy_and_protected_identity(self):
        self.manager.enable()
        a,_=host.supervised_add(self.manager,'/dev/sdb')
        self.assertTrue(host.still_protected(a,self.config))
        with patch.object(host,'policy',return_value=dict(self.config,allowed_ports=['usb1/4'])):
            self.assertFalse(host.still_protected(a,self.config))
        self.disks['sdb']=replace(self.disks['sdb'],diskseq=876)
        self.assertFalse(host.still_protected(a,self.config))
        self.protect.assert_not_called()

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

    def test_delayed_and_duplicate_removals_never_stop_other_disk_or_replacement(self):
        self.manager.enable()
        a,_=host.supervised_add(self.manager,'/dev/sdb')
        b,_=host.supervised_add(self.manager,'/dev/sdc')
        self.manager.refresh()
        with patch.object(host,'number',return_value=a.request.diskseq):
            self.assertFalse(host.supervised_remove(self.manager,'/dev/sdb'))
        self.assertFalse(host.supervised_remove(self.manager,'/dev/sdd'))
        with patch.object(host,'number',side_effect=PermissionError()):
            with self.assertRaises(PermissionError):host.supervised_remove(self.manager,'/dev/sdb')
        self.assertEqual(self.manager.status()['active'],(0,1))
        with patch.object(host,'number',side_effect=FileNotFoundError()):
            self.assertTrue(host.supervised_remove(self.manager,'/dev/sdb'))
            self.assertFalse(host.supervised_remove(self.manager,'/dev/sdb'))
        self.assertEqual(self.store.load().entries[0].request.action,'remove')
        self.assertEqual(self.manager.status(),dict(enabled=True,active=(b.slot,),blocked=(a.slot,)))
        self.assertEqual(self.manager.refresh()['active'],(b.slot,))
        self.assertNotIn(('stop',b.slot),self.events)
        self.disks['sdb']=replace(self.disks['sdb'],diskseq=121)
        new,_=host.supervised_add(self.manager,'/dev/sdb')
        self.assertNotEqual(a.request.generation,new.request.generation)
        self.assertEqual(self.manager.refresh()['active'],(0,1))
        with patch.object(host,'number',return_value=121):
            self.assertFalse(host.supervised_remove(self.manager,'/dev/sdb'))
        with patch.object(host,'number',return_value=122):
            self.assertTrue(host.supervised_remove(self.manager,'/dev/sdb'))
        self.manager.workers.backends[new.slot].fail_stop=True
        self.assertEqual(self.manager.refresh()['blocked'],(new.slot,))
        self.assertEqual(self.store.load().entries[0].request.action,'remove')
        self.manager.workers.backends[new.slot].fail_stop=False
        self.assertEqual(self.manager.refresh()['active'],(b.slot,))
        self.assertEqual(self.store.load().entries,(b,))
        self.protect.assert_not_called()

    def test_prelaunch_withdrawal_failure_cannot_create_a_worker_on_refresh(self):
        self.manager.enable()
        a,_=host.supervised_add(self.manager,'/dev/sdb')
        b,_=host.supervised_add(self.manager,'/dev/sdc')
        with patch.object(self.store,'remove',side_effect=OSError('full ledger')):
            with self.assertRaises(OSError):self.manager.withdraw(a.slot,a.request.generation)
        self.assertEqual(self.manager.refresh(),dict(enabled=True,active=(b.slot,),blocked=(a.slot,)))
        with self.assertRaises(SourceDenied):host.supervised_add(self.manager,'/dev/sdb')
        self.assertNotIn(('create',a.slot),self.events)
        self.manager.withdraw(a.slot,a.request.generation)
        self.assertEqual(self.manager.refresh()['blocked'],(a.slot,))
        self.manager.reconcile_removed(a.slot,a.request.generation,lambda x:x.request.action=='remove')
        self.assertEqual(self.manager.refresh(),dict(enabled=True,active=(b.slot,),blocked=()))

    def test_failed_withdrawal_write_inhibits_only_exact_generation(self):
        self.manager.enable()
        a,_=host.supervised_add(self.manager,'/dev/sdb')
        b,_=host.supervised_add(self.manager,'/dev/sdc')
        self.manager.refresh()
        with patch.object(self.store,'remove',side_effect=OSError('full ledger')):
            with self.assertRaises(OSError):self.manager.withdraw(a.slot,a.request.generation)
        self.assertIn(('revoke',a.slot),self.events)
        self.assertNotIn(('revoke',b.slot),self.events)
        self.assertEqual(self.manager.refresh(),dict(enabled=True,active=(b.slot,),blocked=(a.slot,)))
        self.manager.withdraw(a.slot,a.request.generation)
        self.assertEqual(self.manager.refresh(),dict(enabled=True,active=(b.slot,),blocked=()))
        self.assertEqual(self.store.load().entries,(b,))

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
