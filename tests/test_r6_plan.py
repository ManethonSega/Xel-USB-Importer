"""Planner coverage. The offline package exercises actual Unearth binaries."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from xel_importer import native_recovery, unearth_recovery, recovery_workspace
from xel_importer.devices import SourceDenied


class Advanced(unittest.TestCase):
    def test_scopes_and_retry(self):
        calls=[]
        volumes=[SimpleNamespace(id=label,filesystem=label,status='readable',
                                 slice=SimpleNamespace(length=4096)) for label in ('ntfs','ext3','unsupported')]
        reader=SimpleNamespace(volumes=volumes,authorized=lambda:True)
        task=object.__new__(recovery_workspace.Task)
        task.mode='advanced'
        task.status=dict(methods={})
        task.binding=dict(sector=4096)
        task.size=40960
        task.checkpoint={}
        task.saved=False
        task.check=lambda:True
        task.records=lambda _:True
        task.named_volume=lambda r,v:calls.append(('name',v.id))
        task.advanced=lambda *args:None
        task.lost_ue=lambda _:calls.append(('lost',None))
        task.store=lambda *args,**kwargs:None
        def carve(reader,v=None):
            calls.append(('carve',v.id if v else None))
            if v and v.id=='ext3':
                raise SourceDenied('No verified allocation map')
        task.carve_ue=carve
        with (patch.object(native_recovery,'available',return_value=True),
              patch.object(unearth_recovery,'available',return_value=True)):
            task.search(reader)
        self.assertIn(('carve','ntfs'),calls)
        self.assertIn(('carve','ext3'),calls)
        self.assertNotIn(('carve','unsupported'),calls)
        self.assertEqual(calls.count(('carve',None)),1)
        self.assertFalse(task.status['complete'])
        self.assertIn('Unearth free space ntfs',task.checkpoint['completed'])
        self.assertNotIn('Unearth free space ext3',task.checkpoint['completed'])
        self.assertIn('No verified allocation map',task.status['methods']['Unearth free space ext3'])
