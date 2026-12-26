"""Scale harness scheduling and fail-closed checks without live disks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import lab_run225_scale as scale


class ScaleTrials(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.area=self.root/'generated'
        self.area.mkdir()
        self.stream=io.StringIO()
        self.enterContext(redirect_stdout(self.stream))
        def prepare(folder,workload):
            image=folder/'image'
            image.write_bytes(b'fixture')
            return image,{}
        def make(*args,**kwargs):return str(self.area)
        self.enterContext(patch.object(scale,'prepare_payload',prepare))
        self.enterContext(patch.object(scale,'counters',return_value=({'cpu_s':1},100)))
        self.enterContext(patch('xel_importer.performance.limits',return_value={'memory_used':1,'memory_events':{}}))
        # Change only the outer generated location. Never touch /mnt.
        self.enterContext(patch.object(scale,'tempfile',type('Folders',(),dict(
            mkdtemp=staticmethod(make),TemporaryDirectory=tempfile.TemporaryDirectory))))
        self.calls=[]

    def execute(self,wrong=False):
        def trial(*args,mounted,bench,scale,**kw):
            self.calls.append((mounted,bench[2]))
            name='browser-dplus-'+('mounted-' if mounted else '')+'full-timing.json'
            (self.root/name).write_text(json.dumps(dict(mounted=not mounted if wrong else mounted,
                verified_files=scale['files'],bytes=scale['bytes'])))
        scale.run(trial,None,None,None,1,1,self.root,'D+','payload-mixed-1gib')

    def test_exact_engine_pair_and_cleanup(self):
        self.execute()
        self.assertEqual([x[0] for x in self.calls],[True,False])
        self.assertEqual(len(set(x[1] for x in self.calls)),1)
        self.assertEqual(self.stream.getvalue().count('RUN225_SCALE '),2)
        self.assertFalse(self.area.exists())

    def test_mismatch_stops_second_leg_and_preserves_input(self):
        with self.assertRaises(ValueError):self.execute(True)
        self.assertEqual(len(self.calls),1)
        self.assertTrue((self.area/'fixture.img').exists())
        self.assertIn('"status": "failed"',self.stream.getvalue())

    def test_qualification_covers_both_orders_and_cache_states(self):
        for workload in scale.PAYLOAD_WORKLOADS:
            cases={scale.qualification_routes(f'pair{i}-{workload}')[1:] for i in range(4)}
            self.assertEqual(cases,{(cold,order) for cold in (True,False)
                                for order in ((True,False),(False,True))})
        for case in ('pair4-payload-10000-small','pair1-dual-eco','pair0-invalid'):
            with self.assertRaises(ValueError):scale.qualification_routes(case)

    def test_small_routes_remain_separate(self):
        self.assertEqual(scale.scale_routes('payload-10000-small'),(True,))
        self.assertEqual(scale.scale_routes('control-payload-10000-small'),(False,))
        with self.assertRaises(ValueError):scale.scale_routes('/arbitrary')
