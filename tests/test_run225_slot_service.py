import os
import tempfile
import unittest
from pathlib import Path
from test_run225_multi import envelope, load
from xel_importer.dplus_slot import SlotInventory, Withdrawal, worker_kind
from xel_importer.devices import SourceDenied


class SlotServiceTests(unittest.TestCase):
    def setUp(self):
        row,policy=envelope()
        self.binding,self.review=load(row).entries[0]
        self.policy=policy

    def test_pinned_inventory_rechecks_actual_read_only_geometry(self):
        with tempfile.TemporaryDirectory() as folder:
            req=self.binding.request
            node=Path(folder)/Path(req.sysfs_path).relative_to('/sys')
            (node/'queue').mkdir(parents=True)
            for name,value in [('dev','%d:%d'%req.dev),('diskseq',req.diskseq),('size',req.size//512),
                               ('queue/logical_block_size',req.sector),('ro',1)]:
                (node/name).write_text(str(value))
            inv=SlotInventory(self.policy,self.binding,sysfs=Path(folder))
            self.assertEqual(inv.scan(),[req.record()])
            (node/'ro').write_text('0')
            self.assertEqual(inv.scan(),[])
            (node/'ro').write_text('1')
            (node/'diskseq').write_text(str(req.diskseq+1))
            self.assertEqual(inv.scan(),[])

    def test_only_exact_claim_can_select_mounted_worker(self):
        _,preview,job=self.review.import_review
        self.assertEqual(worker_kind(self.review,self.binding.request.record(),preview),'native')
        self.assertEqual(worker_kind(self.review,self.binding.request.record(),job),'mounted')
        with self.assertRaises(SourceDenied):worker_kind(self.review,self.binding.request.record(),'bad')
        with self.assertRaises(SourceDenied):worker_kind(self.review,load(envelope()[0]).entries[1][0].request.record(),job)

    def test_withdrawal_is_selective(self):
        a,b=os.pipe()
        c,d=os.pipe()
        try:
            self.assertFalse(Withdrawal(a).changed())
            os.write(b,b'1')
            self.assertTrue(Withdrawal(a).changed())
            self.assertFalse(Withdrawal(c).changed())
        finally:
            for fd in (a,b,c,d):os.close(fd)
