"""Contract between the ordinary import queue and a separately mounted worker."""
import unittest
from xel_importer.devices import SourceDenied
from xel_importer.queue_mount import choose_paths, reconcile_entries, scope_digest
from xel_importer.importer import encode


class QueueMountTests(unittest.TestCase):
    def setUp(self):
        self.queue=[dict(path=encode(('volume-01',)),kind='dir',bytes=0,status='created'),
                    dict(path=encode(('volume-01','é')),kind='file',bytes=3,status='pending')]
        self.manifest=[dict(volume='volume-01',dest_path='["volume-01","\\u00e9"]',kind='file',
                            bytes=3,status='planned',detail='')]

    def test_explicit_and_whole_selection(self):
        self.assertIsNone(choose_paths(None))
        self.assertIsNone(choose_paths([['volume-01']]))
        self.assertEqual(choose_paths([['volume-01','é']]),(('é'.encode(),),))
        for selection in ([],[['volume-02']], [['volume-01'],['volume-01','x']], [['volume-01','..']]):
            with self.assertRaises(SourceDenied):choose_paths(selection)

    def test_exact_inventory_or_stop_before_copy(self):
        reconcile_entries(self.queue,self.manifest)
        for key,value in [('bytes',4),('dest_path','["volume-01","x"]'),('kind','dir'),('volume','volume-02'),('status','published')]:
            with self.subTest(key=key),self.assertRaises(SourceDenied):
                reconcile_entries(self.queue,[dict(self.manifest[0],**{key:value})])
        with self.assertRaises(SourceDenied):reconcile_entries(self.queue,[])
        with self.assertRaises(SourceDenied):reconcile_entries(self.queue,self.manifest*2)
        with self.assertRaises(SourceDenied):reconcile_entries(self.queue,[*self.manifest,dict(kind='excluded',status='skipped',detail='Unrecognized file')])

    def test_scope_binds_independent_generation_intent_and_reservation(self):
        row=dict(id='job',user_id=1,connection_id='cid',root_id='root',destination_parts='[]',
                 destination_name='archive',stage_name='.xel-work-job',selection='null',medium_id='m',fingerprint='f',
                 parent_device=1,parent_inode=2,root_identity='{}',reserved_bytes=42,estimated_bytes=3,
                 output_device=1,output_inode=3,stage_device=1,stage_inode=4)
        digest=scope_digest(row,'a'*64,(125.0,1))
        for key in row:
            self.assertNotEqual(digest,scope_digest(dict(row,**{key:None}),'a'*64,(125.0,1)))
        self.assertNotEqual(digest,scope_digest(row,'b'*64,(125.0,1)))
        self.assertNotEqual(digest,scope_digest(row,'a'*64,(125.0,2)))
