"""Run 17 security/API regressions, all simulated or disposable."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from xel_importer import auth, destination_access, storage
from xel_importer.app import create_app
import test_c_authority
import test_imaging


class SecurityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app=create_app(Path(tmp.name)/'state')
        self.db=self.app.state.db
        self.root=Path(tmp.name)/'archive'
        self.root.mkdir()
        st=self.root.stat()
        with self.db.connect() as c:
            for uid,name in [(1,'admin'),(2,'operator')]:
                c.execute('INSERT INTO users VALUES(?,?,?)',(uid,name,auth.password_hash('fixture-only-password')))
            c.execute("INSERT INTO user_roles VALUES(1,'admin')")
            c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(self.root),st.st_dev,st.st_ino))
            c.execute('INSERT INTO folder_requests VALUES(1,2,?,0)',(str(self.root/'subtree'),))
        self.origin='http://127.0.0.1:8765'
        self.headers={'Origin':self.origin,'X-Xel-Request':'1'}
        self.client=TestClient(self.app,base_url=self.origin)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)

    def post(self,path,body):
        return self.client.post(path,json=body,headers=self.headers)

    def login(self,name,password='fixture-only-password'):
        return self.post('/api/login',{'username':name,'password':password})

    def test_operator_cannot_mutate_global_settings(self):
        self.assertEqual(self.login('operator').status_code,200)
        for endpoint,payload in [('/api/activation',{'requested':True}),('/api/import-settings',{'min_free_bytes':0}),
                                 ('/api/performance',self.client.get('/api/performance').json()['requested'])]:
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.post(endpoint,payload).status_code,403)
        self.post('/api/logout',{})
        self.assertEqual(self.login('admin').status_code,200)
        self.assertEqual(self.post('/api/import-settings',{'min_free_bytes':0}).status_code,200)

    def test_unknown_users_do_not_globally_lock_out_operator(self):
        for i in range(5):
            self.assertEqual(self.login('unknown'+str(i),'wrong').status_code,401)
        self.assertEqual(self.login('operator').status_code,200)

    def test_account_rate_limit_is_not_global(self):
        for _ in range(5):
            self.assertEqual(self.login('operator','wrong').status_code,401)
        self.assertEqual(self.login('operator').status_code,429)
        self.assertEqual(self.login('admin').status_code,200)

    def test_subtree_request_cannot_grant_parent(self):
        with self.assertRaises(storage.StorageDenied):
            destination_access.decide(self.db,1,1,'approve','root')
        with self.assertRaises(storage.StorageDenied):
            storage.granted_root(self.db,2,'root')


class SourceLockTests(unittest.TestCase):
    def test_uncertain_worker_open_retains_reservation(self):
        x=test_c_authority.CAuthorityTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        old=x.issue()
        with patch.object(x.authority,'worker_factory',side_effect=test_c_authority.SourceDenied("injected partial worker start")):
            with self.assertRaises(test_c_authority.SourceDenied):
                x.acquire(old)
        x.inventory.scan.return_value=[test_c_authority.record(diskseq=13)]
        new=x.issue()
        with self.assertRaises(test_c_authority.SourceDenied):
            x.acquire(new)
        self.assertEqual(x.authority.status()['busy'],1)

    def test_new_connection_epoch_cannot_acquire_existing_source(self):
        x=test_c_authority.CAuthorityTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        old=x.issue()
        worker=x.acquire(old)
        x.inventory.scan.return_value=[test_c_authority.record(diskseq=13)]
        new=x.issue()
        self.assertNotEqual(old,new)
        with self.assertRaises(test_c_authority.SourceDenied):
            x.acquire(new)
        x.authority.release(old,worker)
        # Fresh ticket after confirmed release.
        x.issue(job='job2')
        next_worker=x.authority.acquire(new,'job2',1,'archive')
        x.authority.release(new,next_worker)


class PreflightTests(unittest.TestCase):
    def test_image_preview_rejects_write_denial(self):
        x=test_imaging.ArchiveTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        x.approve()
        orig=storage.os.open
        def deny_write(path,flags,*a,**kw):
            if flags & storage.os.O_CREAT:raise PermissionError(13,'injected ACL refusal')
            return orig(path,flags,*a,**kw)
        with patch.object(storage.os,'open',side_effect=deny_write):
            with self.assertRaises(storage.StorageDenied):
                x.engine.preview(1,x.a.id,'root',[],'image')


if __name__=='__main__':unittest.main()
