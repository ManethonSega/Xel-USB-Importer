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

    def test_administrator_protocol_revokes_both_and_retains_uncertain_release(self):
        from xel_importer.generation_controller import supervisor_session
        with supervisor_session(self.journal,self.factory) as controller:
            self.assertEqual(controller.control({'op':'status'})['state'],'disabled')
            for invalid in ({'op':'set-enabled','enabled':1},{'op':'status','device':'sdb'},
                            {'op':'slots-set-enabled','enabled':True,'slot':1},{'op':'release'}):
                with self.assertRaises(SourceDenied):controller.control(invalid)
            self.assertFalse(controller.status()['enabled'])
            controller.enable()
            self.assertEqual(controller.control({'op':'slots-status'}),
                dict(protocol='generation-v2',enabled=True,state='active',active=True))
            self.backends[0].fail_stop=True
            result=controller.control({'op':'slots-set-enabled','enabled':False})
            self.assertEqual(result,dict(protocol='generation-v2',enabled=False,state='blocked',active=True))
            self.assertEqual(controller.status()['blocked'],(0,))
            self.assertEqual(controller.status()['active'],())
            with self.assertRaises(SourceDenied):controller.control({'op':'set-enabled','enabled':True})
            self.backends[0].fail_stop=False
            self.assertEqual(controller.control({'op':'set-enabled','enabled':False})['state'],'disabled')
            with self.assertRaises(SourceDenied):controller.control({'op':'set-enabled','enabled':True})
            for item in (self.a,self.b):
                controller.withdraw(item.slot,item.request.generation)
                controller.refresh()
            self.assertEqual(controller.control({'op':'set-enabled','enabled':True})['state'],'waiting')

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

    def session(self):
        from xel_importer.generation_controller import supervisor_session
        return supervisor_session(self.journal,self.factory)

    def test_no_startup_discovery_over_unconfirmed_ownership(self):
        from xel_importer.generation_controller import supervisor_session
        from unittest.mock import Mock
        callback=Mock()
        with self.assertRaises(SourceDenied):
            with self.session() as manager:
                manager.enable()
                self.backends[0].fail_stop=True
        with supervisor_session(self.journal,self.factory,rediscover=callback) as manager:
            self.assertEqual(manager.status()['blocked'],(0,))
            callback.assert_not_called()

    def test_remember_choice_never_reuse_workers_or_receipts(self):
        with self.session() as manager:
            self.assertFalse(manager.status()['enabled'])
            self.assertEqual(self.events,[])
            self.assertEqual(manager.enable()['active'],(0,1))
            old=dict(self.backends)
            with self.assertRaises(SourceDenied),self.session():pass
        self.assertIn(('remove',0),self.events)
        self.assertIn(('remove',1),self.events)
        with self.session() as manager:
            self.assertEqual(manager.status()['active'],(0,1))
            for slot in (0,1):
                self.assertIsNot(old[slot],self.backends[slot])
                self.assertEqual(self.events.count(('validate',slot)),2)
            self.assertFalse(manager.disable()['enabled'])
        with self.session() as manager:
            self.assertEqual(manager.status(),dict(enabled=False,active=(),blocked=()))
        with self.assertRaises(SourceDenied):manager.enable()

    def test_uncertain_shutdown_never_restarts_a_before_exact_release(self):
        with self.assertRaises(SourceDenied):
            with self.session() as manager:
                manager.enable()
                self.backends[0].fail_stop=True
        with self.session() as manager:
            self.assertEqual(manager.status(),dict(enabled=True,active=(1,),blocked=(0,)))
            self.assertEqual(self.events.count(('create',0)),1)
            self.journal.remove(0,self.a.request.generation)
            manager.refresh()
            with self.assertRaises(SourceDenied):
                manager.reconcile_removed(0,self.a.request.generation,lambda b:False)
            self.assertEqual(manager.status()['blocked'],(0,))
            manager.reconcile_removed(0,self.a.request.generation,lambda b:b.request.action=='remove')
            self.assertEqual(manager.status(),dict(enabled=True,active=(1,),blocked=()))
        with self.session() as manager:
            self.assertEqual(manager.status()['active'],(1,))

    def test_missing_ownership_state_denies_restart(self):
        (self.journal.root/'supervisor.json').unlink()
        with self.assertRaises(SourceDenied),self.session():pass
        self.assertFalse(self.events)

    def test_disable_revokes_all_workers_even_on_persistence_error(self):
        from unittest.mock import patch
        with self.session() as manager:
            manager.enable()
            with patch.object(manager.ownership,'preference',side_effect=OSError('full')):
                with self.assertRaises(OSError):manager.disable()
            self.assertFalse(manager.status()['active'])
            for slot in (0,1):self.assertIn(('revoke',slot),self.events)
            manager.disable()

    def test_missing_live_state_cannot_be_recreated_by_enable(self):
        with self.session() as manager:
            path=self.journal.root/'supervisor.json'
            path.unlink()
            with self.assertRaises(SourceDenied):manager.enable()
            self.assertFalse(path.exists())
            self.assertFalse(self.events)

    def test_loss_of_trusted_root_revokes_all_active_slots(self):
        import shutil
        root=self.journal.root
        with tempfile.TemporaryDirectory() as sibling:
            prior=Path(sibling)/'old'
            session=self.session()
            manager=session.__enter__()
            try:
                manager.enable()
                root.rename(prior)
                shutil.copytree(prior,root)
                with self.assertRaises(SourceDenied):manager.refresh()
                self.assertFalse(manager.status()['active'])
                for slot in (0,1):self.assertIn(('revoke',slot),self.events)
            finally:
                with self.assertRaises(SourceDenied):session.__exit__(None,None,None)

    def test_invalid_preference_never_starts_workers(self):
        path=self.journal.root/'supervisor.json'
        path.write_text('{"enabled":true,"enabled":false,"held":{}}')
        path.chmod(0o600)
        with self.assertRaises(SourceDenied),self.session():pass
        self.assertFalse(self.events)


class CleanBootTests(unittest.TestCase):
    """Simulated kernel boot change. No device grant may cross it."""
    def setUp(self):
        import uuid
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.store=JournalStore(self.root,expected_uid=self.root.stat().st_uid)
        self.store.initialize()
        self.new=str(uuid.uuid4())
        self.events=[]
        self.policy=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto']))

    def boot(self):
        from unittest.mock import patch
        for mod in ('generation_journal','dplus_hotplug','dplus_generations'):
            self.enterContext(patch('xel_importer.'+mod+'.current_boot_id',return_value=self.new))

    def session(self):
        from xel_importer.generation_controller import supervisor_session
        return supervisor_session(self.store,lambda b:Backend(self.events,b.slot))

    def test_clean_boundary_requires_fresh_observations_and_preserves_receipts(self):
        import json
        receipts=self.root/'issued.json'
        history=json.dumps(['1'*64,'2'*64,'3'*64]).encode()
        receipts.write_bytes(history)
        with self.session() as m:
            m.enable()
            old,_=m.attach_host(lambda:(self.policy,source()))
            self.assertEqual(m.refresh()['active'],(0,))
            m.withdraw(old.slot,old.request.generation)
            self.assertEqual(m.refresh()['blocked'],())
        self.events.clear()
        self.boot()
        with self.assertRaises(SourceDenied):self.store.load()
        with self.session() as m:
            self.assertEqual(m.status(),dict(enabled=True,active=(),blocked=()))
            self.assertFalse(self.events)
            self.assertEqual(receipts.read_bytes(),history)
            self.assertIn(old.request.generation,json.loads((self.root/'generations.json').read_text())['retired'])
            with self.assertRaises(SourceDenied):self.store.reserve(old)
            observations=[]
            def current():
                observations.append(1)
                return self.policy,source()
            new,_=m.attach_host(current)
            self.assertEqual(len(observations),2)
            self.assertNotEqual(new.request.generation,old.request.generation)
            self.assertEqual(new.request.boot_id,self.new)
            self.assertEqual(m.refresh()['active'],(0,))

    def test_disabled_stays_off(self):
        with self.session() as m:
            m.enable()
            m.disable()
        self.boot()
        with self.session() as m:
            self.assertEqual(m.status(),dict(enabled=False,active=(),blocked=()))
            with self.assertRaises(SourceDenied):m.attach_host(lambda:self.fail('Unexpected discovery'))

    def test_unclean_restart_cannot_reuse_preceding_clean_exit(self):
        with self.session() as m:m.enable()
        with self.assertRaises(RuntimeError),self.session():
            raise RuntimeError('interrupted')
        self.boot()
        with self.assertRaises(SourceDenied),self.session():pass
        self.assertFalse(self.events)

    def test_old_add_is_never_promoted_to_current_boot(self):
        with self.session() as m:
            m.enable()
            m.attach_host(lambda:(self.policy,source()))
        self.boot()
        with self.assertRaises(SourceDenied),self.session():pass
        self.assertFalse(self.events)

    def test_mismatched_retirement_receipt_or_preference_blocks_rotation(self):
        with self.session() as m:m.enable()
        self.boot()
        for name in ('generations.json','issued.json','supervisor.json'):
            path=self.root/name
            original=path.read_bytes()
            with self.subTest(name=name):
                path.write_bytes(original+b' ')
                with self.assertRaises(SourceDenied),self.session():pass
                self.assertEqual(path.read_bytes(),original+b' ')
                path.write_bytes(original)
        self.assertFalse(self.events)

    def test_failed_release_prevents_new_boot_and_keeps_ownership(self):
        def failing(binding):
            backend=Backend(self.events,binding.slot)
            backend.fail_stop=True
            return backend
        from xel_importer.generation_controller import supervisor_session
        with self.assertRaises(SourceDenied),supervisor_session(self.store,failing) as m:
            m.enable()
            binding,_=m.attach_host(lambda:(self.policy,source()))
            self.assertEqual(m.refresh()['active'],(0,))
        path=self.root/'supervisor.json'
        saved=path.read_bytes()
        self.assertIn(binding.request.generation.encode(),saved)
        self.boot()
        with self.assertRaises(SourceDenied),self.session():pass
        self.assertEqual(path.read_bytes(),saved)
        self.assertEqual(self.events.count(('start',0)),1)

    def test_failure_after_boot_rotation_before_supervisor_starts(self):
        from unittest.mock import patch
        from xel_importer.generation_journal import CLEAN_BOOT
        with self.session() as m:m.enable()
        self.boot()
        replace=self.store._replace
        def fail(fd,name,data):
            if name==CLEAN_BOOT:raise OSError('simulated write failure')
            return replace(fd,name,data)
        with patch.object(self.store,'_replace',side_effect=fail):
            with self.assertRaises(OSError),self.session():pass
        self.assertEqual(self.store.load().boot_id,self.new)
        with self.session() as m:
            self.assertEqual(m.status(),dict(enabled=True,active=(),blocked=()))
        self.assertFalse(self.events)
