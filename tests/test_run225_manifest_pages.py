"""Approved manifest paging and CAS state repository; no copying or grants."""
import tempfile
from pathlib import Path
import unittest
from xel_importer.db import Database
from xel_importer.manifest_store import ManifestStore, PlanEntry
from xel_importer.devices import SourceDenied


class ManifestPagesTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db=Database(Path(folder.name)/'state')
        with self.db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'owner','x')")
            c.execute("INSERT INTO users VALUES(2,'other','x')")
            c.execute("INSERT INTO jobs VALUES('job',1,NULL,NULL,'[]','import','queued',1,'pending')")
        self.allowed=True
        self.store=ManifestStore(self.db,1,'job',1,'a'*64,'b'*64,lambda:self.allowed)
        self.store.begin()

    def file(self,name,raw=None):
        return PlanEntry('volume-01',(raw if raw is not None else name.encode('utf-8'),),('volume-01',name),'file',3)

    def test_paged_inventory_collision_rollback_and_seal(self):
        self.store.append([self.file('a'),self.file('b')])
        with self.assertRaises((SourceDenied,ValueError)):
            self.store.append([self.file('c'),self.file('A')])
        self.assertEqual(self.store.page(0,10)['count'],2)
        self.store.append([self.file('c'),PlanEntry('volume-01',(b'raw-\xff',),None,'excluded',0,detail='undecodable')])
        first=self.store.page(0,2);self.assertEqual([x['ordinal'] for x in first['entries']],[1,2])
        second=self.store.page(first['next'],2)
        self.assertEqual([x['ordinal'] for x in second['entries']],[3,4]);self.assertIsNone(second['next'])
        self.assertIn('ff',second['entries'][1]['raw_path'])
        with self.assertRaises(SourceDenied): self.store.seal(5,9)
        digest=self.store.seal(4,9);self.assertEqual(len(digest),64)
        with self.assertRaises(SourceDenied): self.store.append([self.file('new')])
        with self.assertRaises(SourceDenied):
            ManifestStore(self.db,2,'job',1,'a'*64,'b'*64,lambda:True).page(0,1)
        self.allowed=False
        with self.assertRaises(SourceDenied):self.store.page(0,1)

    def test_batch_is_atomic_on_late_mismatch_and_revocation(self):
        self.store.append([self.file('a'),self.file('b')])
        self.store.seal(2,6)
        claim=((1,0,None),(2,0,None))
        def state():
            return [(r['status'],r['attempt'],r['stage_ino']) for r in self.store.page()['entries']]
        for invalid in ((),claim*129,claim[::-1],claim[:1]*2,((True,0,None),),
                        ((1,False,None),),((1,0,(1,1)),),((1,0,None),(2,1,None))):
            with self.assertRaises(SourceDenied):self.store.stage_batch(invalid,complete=False)
            self.assertEqual(state(),[('planned',0,None)]*2)
        self.store.stage_batch(claim,complete=False)
        with self.assertRaises(SourceDenied):self.store.stage_batch(claim,complete=False)
        receipt=((1,1,(4,9)),(2,1,(4,10)))
        for invalid in (claim,((1,1,(4,9)),(2,2,(4,10))),((1,1,(4,9)),(2,1,(4,0)))):
            with self.assertRaises(SourceDenied):self.store.stage_batch(invalid,complete=True)
            self.assertEqual(state(),[('transferring',1,None)]*2)
        checks=iter((True,False))
        changed=ManifestStore(self.db,1,'job',1,'a'*64,'b'*64,lambda:next(checks))
        with self.assertRaises(SourceDenied):changed.stage_batch(receipt,complete=True)
        self.assertEqual(state(),[('transferring',1,None)]*2)
        self.store.stage_batch(receipt,complete=True)
        with self.assertRaises(SourceDenied):self.store.stage_batch(receipt,complete=True)
        self.assertEqual(state(),[('staged',1,9),('staged',1,10)])

    def test_attempt_cas_and_independent_digest_records(self):
        self.store.append([self.file('a')]);self.store.seal(1,3)
        with self.assertRaises(SourceDenied):self.store.advance(1,'planned','verified',0)
        self.assertEqual(self.store.advance(1,'planned','transferring',0),1)
        with self.assertRaises(SourceDenied):self.store.advance(1,'planned','transferring',0)
        self.store.advance(1,'transferring','staged',1,stage=(4,9))
        with self.assertRaises(SourceDenied):
            self.store.advance(1,'staged','verified',1,hashes=('a'*64,'b'*64))
        self.store.advance(1,'staged','verified',1,hashes=('a'*64,'a'*64))
        self.store.advance(1,'verified','publishing',1)
        with self.assertRaises(SourceDenied):self.store.advance(1,'publishing','published',1)
        with self.assertRaises(SourceDenied):self.store.advance(1,'publishing','published',1,output=(4,10))
        self.store.advance(1,'publishing','published',1,output=(4,9))
        row=self.store.page(0,1)['entries'][0]
        self.assertEqual((row['status'],row['source_sha256'],row['output_ino']),('published','a'*64,9))
