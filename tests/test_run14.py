"""Reviewed native import controls. Actual parser and socket lab runs separately."""
from dataclasses import replace
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock,patch

from xel_importer.import_grants import GrantBroker,Review,exact_writer_check
from xel_importer.devices import SourceDenied
from xel_importer.native_reader import AuthorityStream
from xel_importer.c_source import BlockIdentity
from xel_importer.c_authority import Authority,AuthorityConfig,Destination
from xel_importer.storage import StorageDenied
from xel_importer.importer import ImportEngine,ImportDenied

class Tests(unittest.TestCase):
    def setUp(self):
        self.now=time.time()
        self.r=Review("a"*32,"job",1,"archive",("folder",),"output",1000,self.now+30)
        self.s=Mock(return_value=True);self.d=Mock(return_value=True)
        self.b=GrantBroker([self.r],[self.r],self.s,self.d,clock=lambda:self.now)
        self.addCleanup(self.b.close)
    def issue(self,b=None,**changes):
        args=dict(connection=self.r.connection,job=self.r.job,operator=self.r.operator,root=self.r.root,peer_uid=self.r.peer_uid)
        return (b or self.b).issue(**{**args,**changes})
    def test_exact_independent_receipts_and_replay(self):
        for change in ({"connection":"b"*32},{"job":"other"},{"operator":2},{"operator":True},{"root":"other"},{"peer_uid":1001}):
            with self.assertRaises(SourceDenied):self.issue(**change)
        ticket=self.issue()
        self.assertEqual(self.b.checks(ticket),(True,True))
        self.assertEqual(self.b.checks(replace(ticket,expires=ticket.expires+1)),(False,False))
        with self.assertRaises(SourceDenied):self.issue()
    def test_mismatched_destination_scope(self):
        for d in (replace(self.r,name="other"),replace(self.r,parts=("elsewhere",)),replace(self.r,expires=self.now+31),replace(self.r,peer_uid=1001)):
            b=GrantBroker([self.r],[d],self.s,self.d)
            with self.assertRaises(SourceDenied):self.issue(b)
    def test_denial_each_independent_side(self):
        for current in (self.s,self.d):
            current.return_value=False
            with self.assertRaises(SourceDenied):self.issue()
            current.return_value=True
        ticket=self.issue();self.d.return_value=False
        self.assertEqual(self.b.checks(ticket),(True,False))
        self.s.return_value=False
        self.assertEqual(self.b.checks(ticket),(False,False))
    def test_revocation_and_expiry(self):
        ticket=self.issue()
        self.b.revoke("job","destination");self.assertEqual(self.b.checks(ticket),(True,False))
        self.b.revoke("job","source");self.assertEqual(self.b.checks(ticket),(False,False))
        self.now+=60;self.assertEqual(self.b.checks(ticket),(False,False))
    def test_expiry_without_revocation(self):
        ticket=self.issue();self.now+=31
        self.assertEqual(self.b.checks(ticket),(False,False))
    def test_broker_restart_discards_receipts(self):
        ticket=self.issue()
        other=GrantBroker([replace(self.r,connection="b"*32)],[replace(self.r,connection="b"*32)],self.s,self.d)
        self.assertEqual(other.checks(ticket),(False,False))
        with self.assertRaises(SourceDenied):self.issue(other)
        self.b.close();self.assertEqual(self.b.checks(ticket),(False,False))
    def test_invalid_reviews_and_duplicate_job(self):
        for changes in ({"parts":("..",)},{"name":"bad/name"},{"peer_uid":0},{"operator":False},{"expires":float("nan")}):
            with self.assertRaises((ValueError,TypeError,StorageDenied)):replace(self.r,**changes)
        with self.assertRaises(ValueError):GrantBroker([self.r,self.r],[self.r],self.s,self.d)
    def test_writer_exact_folder_replacement_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/"folder";folder.mkdir()
            rs=root.stat();fs=folder.stat()
            grant={"kind":"demo","path":tmp,"device":rs.st_dev,"inode":rs.st_ino}
            args=self.r,grant,(rs.st_dev,rs.st_ino),(fs.st_dev,fs.st_ino)
            self.assertTrue(exact_writer_check(*args))
            folder.rename(root/"old");folder.mkdir()
            self.assertFalse(exact_writer_check(*args))
            folder.rmdir();folder.symlink_to(root/"old",target_is_directory=True)
            self.assertFalse(exact_writer_check(*args))
    def test_no_local_fallback_for_cifs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"folder").mkdir();rs=root.stat();fs=(root/"folder").stat()
            self.assertFalse(exact_writer_check(self.r,{"kind":"cifs","path":tmp,"source":"//127.0.0.1/archive"},
                                                (rs.st_dev,rs.st_ino),(fs.st_dev,fs.st_ino)))
    def test_authority_stream_refuses_arbitrary_reader_or_path(self):
        for item in ("/dev/sda",object(),Mock()):
            with self.assertRaises(SourceDenied):AuthorityStream(item)
    def test_private_job_id_not_accepted_by_normal_adapter(self):
        engine=ImportEngine(Mock(),Mock(spec=[]))
        try:
            with self.assertRaises(ImportDenied):engine.prepare(1,"cid","root",[],"name",None,reviewed_job="forged")
        finally:engine.shutdown()
    def test_legacy_c_ticket_replay_with_new_expiry_denied(self):
        r=BlockIdentity("sda","/sys/devices/disposable",(8,0),12,1048576,512,"usb1/2","Fixture","reader",(),True,True,"LAB")
        cfg=AuthorityConfig(1000,1000,1001,1001,(Destination("archive","/mnt/lab","//lab/archive",(1,)),))
        inventory=Mock();inventory.scan.return_value=[r]
        monitor=Mock();monitor.changed.return_value=False
        ticket={};worker=Mock();worker.released=True
        a=Authority(cfg,inventory,monitor,guard=lambda:True,policy_current=lambda:True,ticket=lambda:ticket,
                    destination=lambda *a:True,worker_factory=lambda *a,**kw:worker)
        cid=a.status()["sources"][0]["connection"]
        ticket.update(connection=cid,job="job",operator=1,destination="archive",expires=time.time()+30)
        a.release(cid,a.acquire(cid,"job",1,"archive"));ticket["expires"]+=1
        with self.assertRaises(SourceDenied):a.acquire(cid,"job",1,"archive")
if __name__=="__main__":unittest.main()
