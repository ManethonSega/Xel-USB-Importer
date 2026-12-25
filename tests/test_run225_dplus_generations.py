"""Approved v2 per-generation architecture, no device operations."""
import unittest
from dataclasses import replace
from xel_importer.dplus_hotplug import HostHotplugPolicy, admit, current_boot_id, removal_request
from xel_importer.dplus_generations import GenerationJournal, GenerationSet
from xel_importer.devices import SourceDenied
from xel_importer.c_source import Partition
from test_dplus_hotplug import source, policy_row


class Backend:
    def __init__(self, events, slot):
        self.events=events; self.slot=slot; self.fail_stop=False
    def validate(self, binding): self.events.append(('validate', self.slot))
    def create(self, binding): self.events.append(('create', self.slot))
    def start(self, binding): self.events.append(('start', self.slot))
    def revoke(self): self.events.append(('revoke', self.slot))
    def stop(self, binding):
        self.events.append(('stop', self.slot))
        if self.fail_stop: raise RuntimeError('unconfirmed release')
    def remove(self, binding): self.events.append(('remove', self.slot))


class IndependentGenerationsTests(unittest.TestCase):
    def setUp(self):
        p=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto']))
        a=source(partitions=(Partition(1,(8,17),1048576,True),))
        b=replace(a, host_name='sdc',sysfs_path=a.sysfs_path.replace('1-2','1-3').replace('/sdb','/sdc'),
                  dev=(8,32),diskseq=92,port='usb1/3',partitions=(Partition(1,(8,33),1048576,True),))
        self.a,_=admit(p,a);self.b,_=admit(p,b)
        self.boot=current_boot_id()
        self.events=[];self.backends={}
        def factory(binding):
            self.backends[binding.slot]=Backend(self.events,binding.slot)
            return self.backends[binding.slot]
        self.mapper=GenerationSet(factory)
        self.mapper.enable()

    def journal(self,*pairs):
        return GenerationJournal.parse({'version':2,'boot_id':self.boot,'entries':[
            {'slot':slot,'request':request.row()} for slot,request in pairs]}, current_boot=self.boot)

    def test_strict_identity_slots_and_duplicate_serial(self):
        journal=self.journal((0,self.a),(1,self.b))
        a,b=journal.entries
        self.assertEqual(a.request.serial_hint,b.request.serial_hint)
        self.assertNotEqual(a.request.generation,b.request.generation)
        self.assertNotEqual(a.node,b.node)
        self.assertNotEqual(a.uid,b.uid)
        self.assertNotEqual(a.gid,b.gid)
        for pairs in (((0,self.a),(0,self.b)),((0,self.a),(1,self.a)),((64,self.a),),((True,self.a),)):
            with self.assertRaises(ValueError): self.journal(*pairs)

    def test_independent_activation_and_stale_remove(self):
        a,b=self.journal((0,self.a),(1,self.b)).entries
        self.mapper.apply(a); self.mapper.apply(b)
        self.assertEqual(set(self.mapper.active),{0,1})
        self.assertFalse(any(op=='stop' for op,slot in self.events))
        self.mapper.apply(self.journal((0,removal_request(self.a,'sdb'))).entries[0])
        self.assertEqual(set(self.mapper.active),{1})
        self.assertEqual(self.mapper.released[0],self.a.generation)
        self.mapper.apply(self.journal((1,removal_request(self.a,'sdb'))).entries[0])
        self.assertEqual(set(self.mapper.active),{1})
        self.assertNotIn(('stop',1),self.events)

    def test_uncertain_release_pins_only_affected_slot(self):
        a,b=self.journal((0,self.a),(1,self.b)).entries
        self.mapper.apply(a);self.mapper.apply(b)
        self.backends[0].fail_stop=True
        with self.assertRaises(RuntimeError):
            self.mapper.apply(self.journal((0,removal_request(self.a,'sdb'))).entries[0])
        self.assertEqual(set(self.mapper.active),{0,1})
        self.assertEqual(self.mapper.blocked,{0})
        self.assertNotIn(('stop',1),self.events)
        self.assertNotIn(0,self.mapper.released)
        self.events.clear()
        self.assertEqual(self.mapper.disable(),{0})
        self.assertEqual(self.events[:2],[('revoke',0),('revoke',1)])
        self.assertEqual(set(self.mapper.active),{0})
        self.assertIn(1,self.mapper.released)

    def test_default_off_and_cross_slot_backend_reuse_denied(self):
        a,b=self.journal((0,self.a),(1,self.b)).entries
        shared=Backend(self.events,0)
        disabled=GenerationSet(lambda _: shared)
        with self.assertRaises(SourceDenied):
            disabled.apply(a)
        self.assertEqual(self.events,[])
        disabled.enable()
        disabled.apply(a)
        with self.assertRaises(SourceDenied):
            disabled.apply(b)
        self.assertEqual(set(disabled.active),{0})

    def test_stale_boot_journal_and_partial_creation_are_not_reused(self):
        a,b=self.journal((0,self.a),(1,self.b)).entries
        with self.assertRaises(ValueError):
            GenerationJournal.parse({'version':2,'boot_id':self.boot,'entries':[]},
                                    current_boot='00000000-0000-0000-0000-000000000000')
        backend=Backend(self.events,0)
        def fail(_): raise RuntimeError('uncertain create')
        backend.create=fail
        mapper=GenerationSet(lambda binding: backend if binding.slot==0 else Backend(self.events,1))
        mapper.enable()
        with self.assertRaises(RuntimeError): mapper.apply(a)
        self.assertEqual(mapper.blocked,{0})
        with self.assertRaises(SourceDenied): mapper.apply(a)
        mapper.apply(b)
        self.assertEqual(set(mapper.active),{0,1})
        self.assertNotIn(0,mapper.released)

    def test_selective_event_invalidation_uses_exact_disk_and_partition(self):
        a,b=self.journal((0,self.a),(1,self.b)).entries
        self.mapper.apply(a);self.mapper.apply(b)
        path=a.request.sysfs_path.removeprefix('/sys')
        self.assertEqual(self.mapper.invalidate_events(frozenset({(path,'disk')})),set())
        self.assertEqual(set(self.mapper.active),{1})
        self.assertIn(('revoke',0),self.events)
        self.assertNotIn(('revoke',1),self.events)
        with self.assertRaises(SourceDenied):self.mapper.apply(a)

    def test_unknown_event_invalidates_all_and_does_not_skip_other_release(self):
        a,b=self.journal((0,self.a),(1,self.b)).entries
        self.mapper.apply(a);self.mapper.apply(b)
        self.backends[0].fail_stop=True
        self.events.clear()
        path=a.request.sysfs_path.removeprefix('/sys')+'-unknown'
        self.assertEqual(self.mapper.invalidate_events(frozenset({(path,'disk')})),{0})
        self.assertEqual(self.events[:2],[('revoke',0),('revoke',1)])
        self.assertEqual(set(self.mapper.active),{0})
        self.assertNotIn(0,self.mapper.released)
        self.assertIn(1,self.mapper.released)

    def test_known_partition_event_only_invalidates_parent(self):
        a,b=self.journal((0,self.a),(1,self.b)).entries
        self.assertTrue(a.request.partitions)
        self.mapper.apply(a);self.mapper.apply(b)
        part=a.request.partitions[0]
        path=a.request.sysfs_path.removeprefix('/sys')+'/'+a.request.host_name+str(part.number)
        self.assertEqual(self.mapper.invalidate_events(frozenset({(path,'partition')})),set())
        self.assertEqual(set(self.mapper.active),{1})

    def test_clean_disable_then_enable_requires_new_backend_not_new_attachment(self):
        a,b=self.journal((0,self.a),(1,self.b)).entries
        self.mapper.apply(a);self.mapper.apply(b)
        old=dict(self.mapper.backends)
        self.mapper.disable()
        self.assertFalse(self.mapper.active)
        self.mapper.enable();self.mapper.apply(a);self.mapper.apply(b)
        self.assertIsNot(self.mapper.backends[0],old[0]);self.assertIsNot(self.mapper.backends[1],old[1])
        self.assertEqual(self.events.count(('validate',0)),2)
        self.assertNotIn(0,self.mapper.released)

    def test_exact_distinct_lun_same_port_but_ambiguous_path_denied(self):
        config=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto']))
        baseline=source();another=replace(baseline,host_name='sdc',dev=(8,32),diskseq=92,
            sysfs_path=baseline.sysfs_path.replace('0:0:0:0/block/sdb','0:0:0:1/block/sdc'))
        left,_=admit(config,baseline);right,_=admit(config,another)
        a,b=self.journal((0,left),(1,right)).entries
        self.mapper.apply(a);self.mapper.apply(b)
        self.assertEqual(set(self.mapper.active),{0,1})
        ambiguous=replace(another,sysfs_path=baseline.sysfs_path.replace('/block/sdb','/block/sdc'))
        right,_=admit(config,ambiguous)
        with self.assertRaises(ValueError):self.journal((0,left),(1,right))
