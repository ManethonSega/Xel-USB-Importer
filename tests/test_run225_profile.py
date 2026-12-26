"""Contract tests only. Browser imports and release checks run in the hosted lab."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import lab_run225_inventory_scale as fixtures
from lab_run225_profile import small_tree


class ProfileTests(unittest.TestCase):
    def exercise(self,change=None):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            before=dict(fixtures.PAYLOAD_WORKLOADS)
            calls=[]
            def run(args,**kw):
                if args[0]=='mkfs.ext4':
                    self.assertEqual(len(list(Path(args[-2]).rglob('*.bin'))),256)
                    Path(args[-1]).write_bytes(b'disposable')
                else:self.assertEqual(args[0],'debugfs')
            def trial(*args,mounted,bench,scale):
                calls.append((mounted,bench[2]))
                self.assertEqual(len(bench[1]),259)
                self.assertEqual(scale,dict(sample='file-00000.bin',files=256,bytes=262144))
                if change=='image':bench[0].write_bytes(b'changed')
                file=root/('browser-'+('mounted-' if mounted else '')+'full-timing.json')
                file.write_text(json.dumps(dict(mounted=not mounted if change=='route' else mounted,
                    verified_files=255 if change=='count' else 256,bytes=262144)))
            original=tempfile.mkdtemp
            def isolated_directory(*args,**kwargs):
                if kwargs.get('dir')=='/mnt':kwargs['dir']=root
                return original(*args,**kwargs)
            with patch('builtins.print'), patch('run225_paired.counters'), patch('subprocess.run',side_effect=run), \
                    patch('tempfile.mkdtemp',side_effect=isolated_directory):
                small_tree(trial,root,None,None,None,None,root,'C','profile-small-256')
            self.assertEqual([m for m,h in calls],[True,False])
            self.assertEqual(calls[0][1],calls[1][1])
            self.assertEqual(fixtures.PAYLOAD_WORKLOADS,before)
    def test_isolated_small_profile(self):
        self.exercise()
    def test_rejects_changed_source_route_or_count(self):
        for change in ('image','route','count'):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.exercise(change)
