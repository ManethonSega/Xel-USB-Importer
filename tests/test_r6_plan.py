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


class SignatureNames(unittest.TestCase):
    def test_distinct_ends_same_start_can_be_exported_together(self):
        for suffix in ('gif','pdf'):
            task=object.__new__(recovery_workspace.Task)
            task.size=8192
            task.checkpoint={}
            task.status={}
            hits=[]
            task.store=lambda name,entries:hits.extend(entries)
            def feed(*args,**kwargs):
                kwargs['on_batch']([(1024,303,suffix,'a'*64)])
            with patch.object(native_recovery,'supervised',feed):
                task.carve_ue(SimpleNamespace(authorized=lambda:True))
            short=recovery_workspace.scan.match(suffix,1024,1325)
            self.assertNotEqual(hits[0]['path'],short['path'])
            self.assertTrue(hits[0]['path'][0].endswith('.'+suffix))


class FastStatus(unittest.TestCase):
    def test_readable_records_do_not_claim_unsupported_media(self):
        for fs in ('fat12','fat16','fat32','ntfs','exfat'):
            with self.subTest(fs=fs):
                volume=SimpleNamespace(id='v',filesystem=fs,status='readable')
                reader=SimpleNamespace(volumes=[volume],authorized=lambda:True)
                task=object.__new__(recovery_workspace.Task)
                task.mode='fast'
                task.status=dict(methods={})
                task.binding=dict(sector=512)
                task.size=40960
                task.checkpoint={}
                task.saved=False
                task.check=lambda:True
                task.records=lambda _:True
                with patch.object(unearth_recovery,'available',return_value=True):
                    task.search(reader)
                self.assertEqual(task.status['methods']['Deleted records'],'Finished')
                self.assertNotIn('No readable',str(task.status['methods']))
                self.assertTrue(task.status['complete'])
