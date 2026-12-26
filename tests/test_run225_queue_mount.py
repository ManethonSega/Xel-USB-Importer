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

    def test_selected_volumes_match_reviewed_offsets_and_paths(self):
        from xel_importer.queue_mount import volume_mask, selected_routes, volume_selection
        from xel_importer.native_reader import Slice
        routes=[(Slice(0,4096,512),'dirty'),(Slice(4096,4096,512),'ext4'),
                (Slice(8192,4096,512),'ntfs')]
        chosen=[['volume-03','file'],['volume-02']]
        mask=volume_mask(chosen,3)
        self.assertEqual(mask,6)
        self.assertEqual(selected_routes(routes,mask),[[2,'ext4',4096,4096,512],[3,'ntfs',8192,4096,512]])
        self.assertIsNone(volume_selection(chosen,'volume-02'))
        self.assertEqual(volume_selection(chosen,'volume-03'),((b'file',),))
        for value in (True,0,-1,7,8,2**128):
            with self.assertRaises(SourceDenied):selected_routes(routes,value)
        for value in ([],[['volume-3']],[['volume-04']],[['volume-00']],[[]]):
            with self.assertRaises(SourceDenied):volume_mask(value,3)
        with self.assertRaises(SourceDenied):volume_selection(chosen,'volume-01')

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
        route=['ext4',0,4096,512]
        digest=scope_digest(row,'a'*64,(125.0,1),route)
        for different in (['fat32',0,4096,512],['ext4',512,4096,512],['ext4',0,8192,512],['ext4',0,4096,4096]):
            self.assertNotEqual(digest,scope_digest(row,'a'*64,(125.0,1),different))
        for key in row:
            self.assertNotEqual(digest,scope_digest(dict(row,**{key:None}),'a'*64,(125.0,1),route))
        self.assertNotEqual(digest,scope_digest(row,'b'*64,(125.0,1),route))
        self.assertNotEqual(digest,scope_digest(row,'a'*64,(125.0,2),route))

    def test_batch_space_counts_shared_parents_once_and_new_batches_again(self):
        from xel_importer.queue_mount import batch_space
        rows=[dict(self.manifest[0],dest_path=encode(('volume-01','dir',name))) for name in ('one','two')]
        rows.append(dict(kind='excluded'))
        self.assertEqual(batch_space(rows,4096),4*4096)
        self.assertEqual(batch_space(rows[:1],4096)+batch_space(rows[1:],4096),6*4096)
        self.assertEqual(batch_space([dict(kind='dir',dest_path=encode(('volume-01','dir')),bytes=0)],4096),3*4096)

    def test_limited_copy_policy_never_bypassed(self):
        from xel_importer.queue_mount import require_unlimited
        import sqlite3
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE performance(id,rate_mib)')
            db.execute('INSERT INTO performance VALUES(1, NULL)')
            require_unlimited(db)
            db.execute('UPDATE performance SET rate_mib=1')
            with self.assertRaises(SourceDenied):require_unlimited(db)

    def test_delegated_mount_denies_changed_credential_and_record(self):
        import socket, os
        from xel_importer.dplus_mounted import receive_claim, send_claim
        local,peer=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        with local,peer,open(__file__,'rb') as f:
            local.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
            for pid,uid,generation in ((os.getpid()+1,os.getuid(),'a'*64),(os.getpid(),os.getuid()+1,'a'*64),
                                       (os.getpid(),os.getuid(),'d'*64)):
                send_claim(peer,f.fileno(),'a'*64,'b'*64,'c'*64)
                with self.assertRaises(SourceDenied):receive_claim(local,pid,uid,generation,'b'*64)
            send_claim(peer,f.fileno(),'a'*64,'b'*64,'c'*64,2**127+1)
            fd,digest,mask=receive_claim(local,os.getpid(),os.getuid(),'a'*64,'b'*64)
            try:
                self.assertEqual(digest,'c'*64)
                self.assertEqual(mask,2**127+1)
                self.assertFalse(os.get_inheritable(fd))
                self.assertEqual(os.fstat(fd).st_ino,os.fstat(f.fileno()).st_ino)
            finally:os.close(fd)

    def test_only_confirmed_consumer_exit_allows_release(self):
        from xel_importer.mounted_session import confirm_consumer
        from xel_importer.native_process import NativeReleaseUnconfirmed
        for code in (0,20):confirm_consumer(code)
        for code in (None,1,21,-9,127):
            with self.assertRaises(NativeReleaseUnconfirmed):confirm_consumer(code)

    def test_operator_and_grant_denials_after_clean_unwind(self):
        from xel_importer.queue_mount import consumer_result
        from xel_importer.importer import ImportDenied
        from xel_importer.storage import StorageDenied
        from xel_importer.native_process import NativeReleaseUnconfirmed
        def fail(exc):
            def run():raise exc
            return run
        for reason in ('pause','cancel'):
            self.assertEqual(consumer_result(fail(ImportDenied(reason))),20)
        self.assertEqual(consumer_result(fail(StorageDenied('revoked'))),20)
        self.assertEqual(consumer_result(fail(NativeReleaseUnconfirmed('unreaped'))),21)
        with self.assertRaises(RuntimeError):consumer_result(fail(RuntimeError('unknown')))
