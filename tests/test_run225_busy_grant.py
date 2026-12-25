"""One-use receipts must not be consumed by a busy rejection."""
import os
import threading
import time
import unittest

from deployment.standalone.qualify_run14 import BytesWorker, Inventory, Monitor
from xel_importer.c_authority import Authority, AuthorityConfig, Destination, record_token
from xel_importer.c_source import BlockIdentity
from xel_importer.devices import SourceDenied
from xel_importer.dplus_authority import DplusAuthority, DplusPolicy
from xel_importer.import_grants import GrantBroker, Review


class BusyGrantTests(unittest.TestCase):
    def authority(self, mode):
        uid=os.getuid() or 65534
        gid=os.getgid() or 65534
        data=b'x'*4096
        record=BlockIdentity('sdz','/sys/devices/disposable',(8,240),44,len(data),512,
                             'usb1/2','Disposable','reader',(),True,True,'DISPOSABLE_ONLY')
        inventory=Inventory(record)
        common=dict(guard=lambda:True,policy_current=lambda:True,ticket=lambda:{},
                    worker_factory=lambda r,checks,**kw:BytesWorker(r,checks,data))
        if mode=='C':
            config=AuthorityConfig(uid,gid,uid+1,gid+1,(Destination('root','/mnt/lab','//lab/archive',(1,)),))
            authority=Authority(config,inventory,Monitor(),destination=lambda *a:True,**common)
        else:
            config=DplusPolicy('0000:01:00.0',record.port,record.name,record.dev,record.diskseq,
                               record_token(record),(('root',(1,)),),peer_uid=uid)
            authority=DplusAuthority(config,inventory,Monitor(),destination=lambda:{},**common)
        cid=authority.status()['sources'][0]['connection']
        reviews=[Review(cid,job,1,'root',(),job,uid,time.time()+60) for job in ('job1','job2')]
        authority.grant_broker=GrantBroker(reviews,reviews,lambda r:True,lambda r:True)
        self.addCleanup(authority.stop)
        self.addCleanup(authority.grant_broker.close)
        return authority,cid

    def test_busy_rejection_preserves_second_exact_receipt(self):
        for mode in ('C','D+'):
            with self.subTest(mode=mode):
                authority,cid=self.authority(mode)
                first=authority.acquire(cid,'job1',1,'root')
                try:
                    with self.assertRaises(SourceDenied):
                        authority.acquire(cid,'job2',1,'root')
                    self.assertEqual(first.read(0,1),b'x')
                finally:authority.release(cid,first)
                second=authority.acquire(cid,'job2',1,'root')
                authority.release(cid,second)
                with self.assertRaises(SourceDenied):
                    authority.acquire(cid,'job2',1,'root')

    def test_concurrent_busy_loser_can_retry_exact_receipt(self):
        for mode in ('C','D+'):
            with self.subTest(mode=mode):
                authority,cid=self.authority(mode)
                ready=threading.Barrier(2)
                results={}
                def acquire(job):
                    ready.wait(timeout=5)
                    try:results[job]=authority.acquire(cid,job,1,'root')
                    except SourceDenied:results[job]=None
                threads=[threading.Thread(target=acquire,args=(job,)) for job in ('job1','job2')]
                for thread in threads:thread.start()
                for thread in threads:thread.join(10)
                self.assertFalse(any(thread.is_alive() for thread in threads))
                self.assertEqual(set(results),{'job1','job2'})
                winners=[worker for worker in results.values() if worker is not None]
                self.assertEqual(len(winners),1)
                authority.release(cid,winners[0])
                loser=next(job for job,worker in results.items() if worker is None)
                retry=authority.acquire(cid,loser,1,'root')
                authority.release(cid,retry)
