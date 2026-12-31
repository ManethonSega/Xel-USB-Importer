"""Focused 23H-R host API checks. No system devices or network required."""
from pathlib import Path
from unittest.mock import patch
import unittest
import test_reinstall as fixture
import control
import manager


SetupDuringPoll = fixture.SetupDuringPoll

class Lifecycle(fixture.Reinstall):
    def enlarge(self, method):
        r=self.retained(method)
        self.server.events.clear()
        request=dict(requested=dict(cpu=12,ram_gib=18),guest=dict(ram_gib=6))
        control.resize(self.manager,r,dict(request,active_jobs=1))
        self.assertNotIn("vm.update",self.server.events)
        self.assertNotIn("app.update",self.server.events)
        control.resize(self.manager,r,request)
        if method=='C':
            vm=self.server.vms[0]
            self.assertEqual(vm['cores'],12)
            self.assertGreaterEqual(vm['memory'],18*1024)
        else:
            web=self.server.compose['services']['web']
            self.assertEqual(web['cpus'],12)
            self.assertEqual(web['mem_limit'],18<<30)
        self.assertEqual(len(self.server.scripts),1)

    def test_raise_c(self):self.enlarge('C')
    def test_raise_d(self):self.enlarge('D+')

    def test_missing_primary_receipt(self):
        old=self.retained('C')
        self.manual_delete()
        (self.manager.base/'receipt.json').unlink()
        self.launch('6','REINSTALL')
        self.assertEqual(self.manager.locate()['id'],old['id'])
        self.assertEqual(len(self.server.vms),1)

    def offline(self,method):
        old=self.retained(method)
        self.manual_delete()
        folder=Path(old['share']['path'])
        folder.rename(folder.with_suffix('.offline'))
        self.server.events.clear()
        self.launch('6','REINSTALL')
        r=self.manager.locate()
        self.assertEqual(r['offline'],[old['share']['name']])
        self.assertFalse(folder.exists())
        self.assertNotIn('pool.dataset.create',self.server.events)
        if method=='D+':
            web=self.server.compose['services']['web']
            self.assertNotIn('XEL_DATASET',web['environment'])
            self.assertFalse(any(v['target']=='/mnt/xel-archive' for v in web['volumes']))
        else:
            self.assertTrue(manager.read_seed(self.manager.folder(r))['offline'])
        folder.with_suffix('.offline').rename(folder)
        self.launch('6','REINSTALL')
        r=self.manager.locate()
        self.assertFalse(r.get('offline'))
        self.assertEqual(r.get('quotas'),{'archive':150<<30})
        if method=='D+':
            web=self.server.compose['services']['web']
            self.assertEqual(web['environment']['XEL_DATASET'],old['dataset'])
        else:self.assertFalse(manager.read_seed(self.manager.folder(r)).get('offline'))
        for p, expected in self.snapshot.items():self.assertEqual((p.stat().st_ino,p.read_bytes()),expected)

    def test_dataset_offline_c(self):self.offline('C')
    def test_dataset_offline_dplus(self):self.offline('D+')

    def test_direct_even_without_smb(self):
        old=self.retained('D+')
        self.manual_delete()
        self.server.shares.clear()
        self.launch('6','REINSTALL')
        web=self.server.compose['services']['web']
        self.assertEqual(web['environment']['XEL_DATASET'],old['dataset'])
        self.assertFalse(self.server.shares)

    def test_missing_database_dplus(self):
        self.retained('D+')
        self.manual_delete()
        (self.manager.base/'app-state'/'state.sqlite').unlink()
        with self.assertRaisesRegex(manager.Stop,'database missing'):self.launch('6','REINSTALL')
        self.assertFalse(self.server.apps)

    def multi(self, method):
        old=self.retained(method)
        (self.base/'Photos').mkdir()
        original=self.server.call
        def call(op,*args,**kw):
            if op=='pool.query':
                return original(op,*args,**kw)+[dict(name='Photos',status='ONLINE')]
            if op in ('user.query','sharing.smb.query') and args:
                key,_,val=args[0][0]
                return [x for x in original(op,*args,**kw) if x[key]==val]
            return original(op,*args,**kw)
        with patch.object(self.server,'call',side_effect=call):
            self.launch('2','2','DESTINATION')
            r=self.manager.locate()
            self.assertEqual(len(r['extra']),1)
            item=r['extra'][0]
            self.assertEqual(Path(item['path']).parent,self.base/'Photos')
            self.assertEqual(r['share'],old['share'])
            self.assertEqual(len(self.server.users),1)
            extra=Path(item['path'])/'existing.txt'
            extra.write_text('prior')
            self.manual_delete()
            self.launch('6','REINSTALL')
            self.assertEqual(self.manager.locate()['extra'],[item])
            self.assertEqual(extra.read_text(),'prior')
            self.assertEqual(len(self.server.shares),2)
            for path,expected in self.snapshot.items():
                self.assertEqual((path.stat().st_ino,path.read_bytes()),expected)
    def test_second_pool_c(self):self.multi("C")
    def test_second_pool_d(self):self.multi("D+")


if __name__=="__main__":
    unittest.main()
