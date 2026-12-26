"""Actual private root-journal reconciliation over controlled slot backends."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from xel_importer.dplus_generations import GenerationBinding
from xel_importer.dplus_hotplug import HostHotplugPolicy,admit
from xel_importer.generation_journal import JournalStore
from xel_importer.generation_controller import GenerationController
from xel_importer.devices import SourceDenied
from test_dplus_hotplug import source,policy_row
from test_run225_dplus_generations import Backend


class GenerationControllerTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);root=Path(folder.name)
        self.journal=JournalStore(root,expected_uid=root.stat().st_uid)
        self.journal.initialize()
        a=source();b=replace(a,host_name='sdc',sysfs_path=a.sysfs_path.replace('1-2','1-3').replace('/sdb','/sdc'),dev=(8,32),diskseq=92,port='usb1/3')
        config=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto']))
        self.a=GenerationBinding(0,admit(config,a)[0]);self.b=GenerationBinding(1,admit(config,b)[0])
        self.journal.reserve(self.a);self.journal.reserve(self.b)
        self.events=[];self.backends={}
        def factory(binding):
            backend=Backend(self.events,binding.slot);self.backends[binding.slot]=backend;return backend
        self.factory=factory;self.manager=GenerationController(self.journal,factory)

    def test_default_off_and_exact_ack_selective_release(self):
        self.assertEqual(self.manager.refresh()['active'],());self.assertEqual(self.events,[])
        self.assertEqual(self.manager.enable()['active'],(0,1))
        self.journal.remove(0,self.a.request.generation)
        self.assertEqual(self.manager.refresh()['active'],(1,))
        self.assertEqual(self.journal.load().entries,(self.b,))
        self.assertNotIn(('stop',1),self.events)

    def test_uncertain_a_keeps_record_and_b_active(self):
        self.manager.enable();self.backends[0].fail_stop=True
        self.journal.remove(0,self.a.request.generation)
        status=self.manager.refresh();self.assertEqual(status['active'],(1,));self.assertEqual(status['blocked'],(0,))
        self.assertEqual(len(self.journal.load().entries),2)
        self.assertNotIn(('stop',1),self.events)
        self.backends[0].fail_stop=False
        self.assertEqual(self.manager.refresh()['blocked'],())
        self.assertEqual(self.journal.load().entries,(self.b,))

    def test_no_receipt_inferred_after_manager_restart(self):
        self.journal.remove(0,self.a.request.generation)
        restarted=GenerationController(self.journal,self.factory)
        status=restarted.enable();self.assertEqual(status['active'],(1,));self.assertEqual(status['blocked'],(0,))
        self.assertEqual(len(self.journal.load().entries),2)

    def test_disable_then_enable_revalidates_current_generation(self):
        self.manager.enable();old=dict(self.backends)
        self.assertEqual(self.manager.disable()['active'],())
        self.assertEqual(self.manager.enable()['active'],(0,1))
        self.assertIsNot(old[0],self.backends[0]);self.assertIsNot(old[1],self.backends[1])
        self.assertEqual(self.journal.load().entries,(self.a,self.b))

    def test_missing_active_record_revokes_both_and_fails_closed(self):
        self.manager.enable()
        self.journal.remove(0,self.a.request.generation)
        # Simulate externally inconsistent journal; manager did not acknowledge.
        self.journal.acknowledge(0,self.a.request.generation,self.a.request.boot_id)
        with self.assertRaises(SourceDenied):self.manager.refresh()
        self.assertIn(('revoke',0),self.events);self.assertIn(('revoke',1),self.events)
        self.assertEqual(self.manager.status()['active'],())

    def test_revocation_failure_quarantines_only_a(self):
        self.manager.enable()
        original=self.backends[0].revoke
        def fail():raise RuntimeError('unconfirmed revoke')
        self.backends[0].revoke=fail
        self.journal.remove(0,self.a.request.generation)
        status=self.manager.refresh();self.assertEqual(status['active'],(1,));self.assertEqual(status['blocked'],(0,))
        self.assertEqual(len(self.journal.load().entries),2)
        self.backends[0].revoke=original
        self.assertEqual(self.manager.refresh()['blocked'],())

    def test_remove_after_clean_disable_cannot_replay_retired_attachment(self):
        self.manager.enable();self.manager.disable()
        self.journal.remove(0,self.a.request.generation)
        self.manager.refresh();self.assertEqual(self.journal.load().entries,(self.b,))
        with self.assertRaises(SourceDenied):self.journal.reserve(self.a)
        status=self.manager.enable();self.assertEqual(status['active'],(1,));self.assertEqual(status['blocked'],())

    def test_exact_release_after_restart_and_new_generation_only(self):
        self.journal.remove(0,self.a.request.generation)
        self.assertEqual(self.manager.enable()['blocked'],(0,))
        original_b=self.backends[1]
        with self.assertRaises(SourceDenied):
            self.manager.reconcile_removed(0,self.b.request.generation,lambda b:True)
        with self.assertRaises(SourceDenied):
            self.manager.reconcile_removed(0,self.a.request.generation,lambda b:False)
        self.assertEqual(self.manager.status()['blocked'],(0,))
        def confirmed(binding):
            return (binding.request.action=='remove' and binding.slot==0 and
                    binding.request.generation==self.a.request.generation)
        self.assertEqual(self.manager.reconcile_removed(0,self.a.request.generation,confirmed)['blocked'],())
        config=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto']))
        with self.assertRaises(SourceDenied):self.journal.attach(config,source())
        replacement=self.journal.attach(config,source(diskseq=94))
        self.assertEqual(replacement.slot,0)
        self.assertNotEqual(replacement.request.generation,self.a.request.generation)
        self.assertEqual(self.manager.refresh()['active'],(0,1))
        self.assertIs(self.backends[1],original_b)
        self.assertNotIn(('stop',1),self.events)

    def test_no_external_release_when_live_backend_is_uncertain(self):
        self.manager.enable();self.backends[0].fail_stop=True
        self.journal.remove(0,self.a.request.generation);self.manager.refresh()
        with self.assertRaises(SourceDenied):
            self.manager.reconcile_removed(0,self.a.request.generation,lambda b:True)
        self.assertEqual(self.manager.status()['blocked'],(0,))
