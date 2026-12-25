"""Durable v2 journal exact generation and receipt boundaries, no host devices."""
from dataclasses import replace
from pathlib import Path
import tempfile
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
