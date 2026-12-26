"""Durable v2 journal exact generation and receipt boundaries, no host devices."""
from dataclasses import replace
from pathlib import Path
import tempfile
import json
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import unittest

from xel_importer.dplus_hotplug import HostHotplugPolicy, admit, current_boot_id
from xel_importer.dplus_generations import GenerationBinding
from xel_importer.generation_journal import JournalStore
from xel_importer.devices import SourceDenied
from test_dplus_hotplug import source, policy_row


class DurableJournalTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        config=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto']))
        a=source();b=replace(a,host_name='sdc',sysfs_path=a.sysfs_path.replace('1-2','1-3').replace('/sdb','/sdc'),
                            dev=(8,32),diskseq=92,port='usb1/3')
        self.a,_=admit(config,a);self.b,_=admit(config,b)
        self.store=JournalStore(self.root,expected_uid=self.root.stat().st_uid)
        self.store.initialize()

    def test_missing_or_corrupt_initialized_journal_never_admits_another_generation(self):
        self.store.reserve(GenerationBinding(0,self.a))
        (self.root/'generations.json').unlink()
        restarted=JournalStore(self.root,expected_uid=self.root.stat().st_uid)
        with self.assertRaises((OSError,SourceDenied)):restarted.load()
        with self.assertRaises((OSError,SourceDenied)):restarted.reserve(GenerationBinding(0,self.b))
        with self.assertRaises((OSError,SourceDenied)):restarted.initialize()

    def test_explicit_initialization_never_resets_existing_lock_or_payload(self):
        with self.assertRaises((OSError,SourceDenied)):self.store.initialize()
        self.store.reserve(GenerationBinding(0,self.a))
        (self.root/'generations.lock').unlink()
        with self.assertRaises((OSError,SourceDenied)):self.store.load()
        with self.assertRaises((OSError,SourceDenied)):self.store.initialize()

    def test_acknowledged_generation_cannot_replay_after_restart_or_change_slot(self):
        self.store.reserve(GenerationBinding(0,self.a))
        self.store.remove(0,self.a.generation)
        self.store.acknowledge(0,self.a.generation,current_boot_id())
        restarted=JournalStore(self.root,expected_uid=self.root.stat().st_uid)
        for slot in (0,1):
            with self.assertRaises(SourceDenied):restarted.reserve(GenerationBinding(slot,self.a))
        restarted.reserve(GenerationBinding(0,self.b))
        restarted.remove(0,self.b.generation)
        with self.assertRaises(SourceDenied):restarted.acknowledge(0,self.a.generation,current_boot_id())
        self.assertEqual(len(restarted.load().entries),1)

    def test_concurrent_initialization_and_interrupted_initialization(self):
        with tempfile.TemporaryDirectory() as d:
            store=JournalStore(d,expected_uid=Path(d).stat().st_uid)
            with self.assertRaises((OSError,SourceDenied)):store.load()
            with self.assertRaises((OSError,SourceDenied)):store.reserve(GenerationBinding(0,self.a))
            def setup(_):
                try:store.initialize();return True
                except (OSError,SourceDenied):return False
            with ThreadPoolExecutor(max_workers=8) as pool:
                self.assertEqual(sum(pool.map(setup,range(8))),1)
            self.assertEqual(store.load().entries,())
        with tempfile.TemporaryDirectory() as d:
            store=JournalStore(d,expected_uid=Path(d).stat().st_uid)
            with patch.object(store,'_write',side_effect=OSError('injected initialization crash')):
                with self.assertRaises(OSError):store.initialize()
            for operation in (store.load,store.initialize,lambda:store.reserve(GenerationBinding(0,self.a))):
                with self.assertRaises((OSError,SourceDenied)):operation()

    def test_corrupt_or_duplicate_journal_and_stale_boot_deny_reservations(self):
        path=self.root/'generations.json';valid=path.read_text()
        for bad in ('{bad','['*2000+']'*2000,valid.replace('"version":2','"version":2,"version":2'),json.dumps({**json.loads(valid),'boot_id':'00000000-0000-0000-0000-000000000000'})):
            with self.subTest(bad=bad):
                path.write_text(bad)
                with self.assertRaises(SourceDenied):self.store.reserve(GenerationBinding(0,self.a))
        path.write_text(valid)
        self.assertEqual(self.store.load().entries,())

    def test_byte_capacity_reserves_remove_transition_headroom(self):
        import json
        entry=GenerationBinding(0,self.a)
        row={'version':2,'boot_id':current_boot_id(),'entries':[{'slot':0,'request':self.a.row()}],'retired':[]}
        size=len((json.dumps(row,sort_keys=True,separators=(',',':'))+'\n').encode())
        with patch('xel_importer.generation_journal.MAX_BYTES',size):
            with self.assertRaises(SourceDenied):self.store.reserve(entry)
            self.assertEqual(self.store.load().entries,())
        with patch('xel_importer.generation_journal.MAX_BYTES',size+3):
            self.store.reserve(entry)
            self.store.remove(0,self.a.generation)
            self.store.acknowledge(0,self.a.generation,current_boot_id())
            self.assertEqual(self.store.load().entries,())

    def test_tombstone_capacity_is_reserved_before_admission(self):
        with patch('xel_importer.generation_journal.MAX_RETIRED',1):
            self.store.reserve(GenerationBinding(0,self.a))
            self.store.reserve(GenerationBinding(0,self.a))
            with self.assertRaises(SourceDenied):self.store.reserve(GenerationBinding(1,self.b))
            self.store.remove(0,self.a.generation)
            self.store.acknowledge(0,self.a.generation,current_boot_id())
            with self.assertRaises(SourceDenied):self.store.reserve(GenerationBinding(1,self.b))
            self.assertEqual(self.store.load().entries,())

    def test_persistent_distinct_reservations_release_and_stale_ack(self):
        self.store.reserve(GenerationBinding(0,self.a))
        self.store.reserve(GenerationBinding(1,self.b))
        restarted=JournalStore(self.root,expected_uid=self.root.stat().st_uid)
        self.assertEqual(len(restarted.load().entries),2)
        with self.assertRaises(SourceDenied):restarted.remove(True,self.b.generation)
        restarted.remove(0,self.a.generation)
        self.assertEqual([x.request.action for x in restarted.load().entries],['remove','add'])
        with self.assertRaises(SourceDenied):
            restarted.acknowledge(0,self.b.generation,current_boot_id())
        self.assertEqual(len(restarted.load().entries),2)
        restarted.acknowledge(0,self.a.generation,current_boot_id())
        self.assertEqual([x.slot for x in restarted.load().entries],[1])
        self.assertEqual((self.root/'generations.json').stat().st_mode&0o077,0)

    def test_reject_duplicate_and_untrusted_journal(self):
        self.store.reserve(GenerationBinding(0,self.a))
        with self.assertRaises(SourceDenied):self.store.reserve(GenerationBinding(1,self.a))
        self.assertEqual(len(self.store.load().entries),1)
        path=self.root/'generations.json';path.chmod(0o666)
        with self.assertRaises(SourceDenied):self.store.load()

    def test_atomic_slot_assignment_duplicate_events_and_admission(self):
        config=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto']))
        other=source(host_name='sdc',sysfs_path=source().sysfs_path.replace('1-2','1-3').replace('/sdb','/sdc'),
                     dev=(8,32),diskseq=92,port='usb1/3')
        with ThreadPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(lambda s:self.store.attach(config,s),[source(),other]*4))
        self.assertEqual(len(set(result)),2)
        self.assertEqual({entry.slot for entry in result},{0,1})
        for change in (dict(pool_member=True),dict(in_use=True),dict(read_only=False)):
            with self.assertRaises(ValueError):self.store.attach(config,source(**change))
        old=result[0]
        self.store.remove(old.slot,old.request.generation)
        with self.assertRaises(SourceDenied):self.store.attach(config,source())
        with self.assertRaises(SourceDenied):self.store.attach(config,source(diskseq=94))
