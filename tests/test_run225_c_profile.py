"""Ordinary C profile admission, distinct from private fixture composition."""
from dataclasses import replace
from pathlib import Path
import tempfile
import os
import io
import stat
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

from xel_importer import auth, storage
from xel_importer.c_authority import Authority, record_token, trusted_json
from xel_importer.c_profile import CDeploymentReview, CDeploymentGrantBroker, _parent
from xel_importer.c_adapter import CAdapter
from xel_importer.devices import SourceDenied
from xel_importer.app import create_app
import test_c_authority


def profile(cid, rec, **kw):
    return dict(version=1,purpose='disposable-c-browser',epoch=cid,observation=record_token(rec),
        operator=1,expires=time.time()+180,root='archive',root_path='/mnt/xel',
        source='//nas/archive',root_identity=[1,2],parts=['folder'],parent=[1,3],
        name='output',preflight='preview',job='import-job',**kw)


class CProfileTests(unittest.TestCase):
    def setUp(self):
        # Reuse the ordinary authority fixture, not a second acquisition implementation.
        self.fixture=test_c_authority.CAuthorityTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.authority=self.fixture.authority
        self.cid=self.authority.status()['sources'][0]['connection']
        self.record=self.authority.current[self.cid]
        self.row=profile(self.cid,self.record)
        self.review=CDeploymentReview.parse(self.row)
        self.broker=CDeploymentGrantBroker(self.fixture.config,loader=lambda:self.review,
                                            writer_current=lambda profile,root,uid,gid:True)
        self.authority.grant_broker=self.broker

    def test_strict_scope(self):
        for changed in ({'version':True},{'epoch':'x'*32},{'observation':'x'*64},
                        {'operator':True},{'parent':[1,True]},{'root_identity':[1,0]},
                        {'source':'/some/path'},{'root_path':'/mnt/../etc'},
                        {'parts':['..']},{'job':'preview'},{'extra':1},
                        {'expires':time.time()-1}):
            with self.subTest(changed=changed),self.assertRaises((ValueError,storage.StorageDenied)):
                CDeploymentReview.parse({**self.row,**changed})

    def test_normal_authority_issues_both_receipts_and_denies_replay(self):
        for wrong in [(self.cid,'other',1,'archive'),(self.cid,'preview',2,'archive'),
                      (self.cid,'preview',1,'other')]:
            with self.assertRaises(SourceDenied):self.authority.acquire(*wrong)
        preflight=self.authority.acquire(self.cid,'preview',1,'archive')
        self.assertEqual(preflight.read(0,1),b'x')
        with self.assertRaises(SourceDenied):self.authority.acquire(self.cid,'import-job',1,'archive')
        self.authority.release(self.cid,preflight)
        worker=self.authority.acquire(self.cid,'import-job',1,'archive')
        self.assertEqual(worker.read(0,1),b'x')
        self.authority.release(self.cid,worker)
        with self.assertRaises(SourceDenied):self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_profile_epoch_and_digest_not_interchangeable(self):
        with self.assertRaises(SourceDenied):
            self.broker.issue_record(self.cid,'preview',1,'archive',self.fixture.config.peer_uid,
                                  replace(self.record,diskseq=self.record.diskseq+1))
        with self.assertRaises(SourceDenied):
            self.broker.issue_record('b'*32,'preview',1,'archive',self.fixture.config.peer_uid,self.record)
        self.review=replace(self.review,root_path='/mnt/other')
        with self.assertRaises(SourceDenied):self.authority.acquire(self.cid,'preview',1,'archive')

    def test_profile_revocation_and_writer_denial_never_revive(self):
        worker=self.authority.acquire(self.cid,'preview',1,'archive')
        original=self.review
        self.review=replace(original,name='different')
        with self.assertRaises(SourceDenied):worker.read(0,1)
        self.review=original
        with self.assertRaises(SourceDenied):worker.read(0,1)
        self.authority.release(self.cid,worker)
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_normal_http_profile_requires_operator_and_stays_revoked(self):
        from fastapi.testclient import TestClient
        from xel_importer.reviewed_import import ReviewedImportAdapter
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); origin="https://testserver"
            def observe(db):
                inventory=SimpleNamespace(policy=SimpleNamespace(ports={self.record.port}),
                                          scan=lambda:[self.record])
                return CAdapter(db,inventory)
            app=create_app(base/"state","C",origin)
            with app.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash("fixture-only-password"),))
            headers={"Origin":origin,"X-Xel-Request":"1"}
            current=[None]
            def load():
                if current[0] is None:raise FileNotFoundError()
                return current[0]
            with (patch.object(CAdapter,"from_guest",side_effect=observe),
                  patch.object(CDeploymentReview,"load",side_effect=load),
                  patch.object(CDeploymentReview,"authority_current",return_value=True),
                  patch.object(CDeploymentReview,"parent_pin",return_value=((1,3),1)),
                  patch.object(ReviewedImportAdapter,"_open") as opened,
                  TestClient(app,base_url=origin,headers=headers) as client):
                self.assertEqual(client.post("/api/login",json={"username":"fixture","password":"fixture-only-password"}).status_code,200)
                self.assertFalse(client.get("/api/setup").json()["reviewed_c_import"])
                current[0]=self.review
                self.assertTrue(client.get("/api/setup").json()["reviewed_c_import"])
                sources=client.get("/api/sources").json()
                self.assertFalse(sources["live_usb"])
                source,=sources["sources"]
                self.assertTrue(source["reviewed_c_import"])
                req={"connection":source["id"],"root":"archive","parts":["folder"],"name":"output"}
                self.assertEqual(client.post("/api/imports/inventory",json=req).status_code,403)
                self.assertEqual(client.post("/api/sources/decision",json={"connection":source["id"],"decision":"once"}).status_code,200)
                current[0]=None
                self.assertEqual(client.post("/api/imports/inventory",json=req).status_code,409)
                current[0]=self.review
                self.assertFalse(client.get("/api/setup").json()["reviewed_c_import"])
                self.assertEqual(client.post("/api/imports/inventory",json=req).status_code,409)
                opened.assert_not_called()

    def test_companion_receipt_cannot_be_rebound_after_preflight_release(self):
        worker=self.authority.acquire(self.cid,'preview',1,'archive')
        self.authority.release(self.cid,worker)
        self.review=replace(self.review,name='another',parent=(1,44))
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_missing_profile_between_receipts_is_sticky(self):
        worker=self.authority.acquire(self.cid,'preview',1,'archive')
        self.authority.release(self.cid,worker)
        original=self.broker.loader
        def missing():raise FileNotFoundError()
        self.broker.loader=missing
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')
        self.broker.loader=original
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_malformed_nested_json_between_receipts_is_sticky(self):
        worker=self.authority.acquire(self.cid,'preview',1,'archive')
        self.authority.release(self.cid,worker)
        original=self.broker.loader
        def corrupt():
            # Simulate trusted filesystem metadata, but use the actual JSON
            # decoder on a bounded, deeply nested malformed profile.
            with (patch.object(Path,'lstat',return_value=SimpleNamespace(st_mode=stat.S_IFDIR|0o700,st_uid=0)),
                  patch('xel_importer.c_authority.os.open',return_value=9),
                  patch('xel_importer.c_authority.os.fstat',return_value=SimpleNamespace(st_mode=stat.S_IFREG|0o600,st_uid=0,st_size=4000)),
                  patch('xel_importer.c_authority.os.fdopen',return_value=io.StringIO('['*2000+']'*2000)),
                  patch('xel_importer.c_authority.os.close')):
                return CDeploymentReview.parse(trusted_json('/etc/xel-importer/c-review/profile.json'))
        self.broker.loader=corrupt
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')
        self.broker.loader=original
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_import_cannot_be_issued_before_preflight(self):
        with self.assertRaises(SourceDenied):
            self.authority.acquire(self.cid,'import-job',1,'archive')

    def test_parent_rewalk_detects_rename_during_authority_check(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); folder=base/'folder';folder.mkdir()
            root=base.stat();parent=folder.stat()
            identities=((root.st_dev,root.st_ino),(parent.st_dev,parent.st_ino))
            grant={'path':str(base),'kind':'cifs','source':'//nas/archive'}
            original=os.access
            def swap(*args,**kw):
                folder.rename(base/'moved')
                folder.mkdir()
                return original(*args,**kw)
            with patch.object(storage,'validate_root'),patch('xel_importer.c_profile.os.access',side_effect=swap):
                with self.assertRaises((SourceDenied,storage.StorageDenied)):
                    _parent(grant,('folder',),*identities)

    def test_wrong_parent_denied_before_open(self):
        self.broker.writer_current=lambda *args:False
        with self.assertRaises(SourceDenied):self.authority.acquire(self.cid,'preview',1,'archive')
        self.assertFalse(self.authority.leases)


if __name__=='__main__':unittest.main()
