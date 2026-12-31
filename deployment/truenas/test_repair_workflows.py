"""Focused 23H-R host API checks. No system devices or network required."""
from pathlib import Path
from unittest.mock import patch
import unittest
import json
import test_reinstall as fixture
import control
import manager


SetupDuringPoll = fixture.SetupDuringPoll
PendingChange = fixture.PendingChange

class Combined(unittest.TestCase):
    setUp=fixture.Reinstall.setUp
    retained=fixture.Reinstall.retained
    launch=fixture.Reinstall.launch

    @patch('card_link.ready',return_value=True)
    def test_change_both_directions(self,ready):
        original=self.retained('D+')
        self.launch('7','Combined','SWITCH')
        r=self.manager.locate()
        self.assertTrue(r['combined'])
        self.assertEqual(len(self.server.scripts),1)
        self.assertIn('XEL_COMBINED',self.server.compose['services']['web']['environment'])
        self.assertEqual(self.manager.validate(r['reader'])['status']['state'],'RUNNING')
        self.assertEqual(r['dataset'],original['dataset'])
        self.assertNotIn('secret',manager.read_seed(self.manager.folder(r['reader'])))
        self.launch('3','UPDATE')
        self.launch('6','REINSTALL')
        r=self.manager.locate()
        self.assertEqual((self.manager.base/r['state']/'state.sqlite').read_bytes(),b'old jobs and settings')
        self.launch('7','D+','SWITCH')
        self.assertFalse(self.manager.locate().get('combined'))
        self.assertEqual(self.server.vms[0]['status']['state'],'STOPPED')
        self.launch('7','Combined','SWITCH')
        self.launch('5','REMOVE')
        self.assertFalse(self.server.vms or self.server.apps or self.server.scripts)
        for f,(_,content) in self.snapshot.items():self.assertEqual(f.read_bytes(),content)

    @patch('card_link.ready',return_value=True)
    def test_fresh(self,ready):
        self.launch('Combined','1','INSTALL')
        self.assertTrue(self.manager.locate()['combined'])
        self.assertEqual(len(self.server.vms),1)
        self.assertEqual(len(self.server.apps),1)
        self.assertFalse(self.server.shares)

    @patch('card_link.ready',return_value=False)
    def test_card_missing(self,ready):
        original=self.retained('D+')
        with self.assertRaises(manager.Stop):self.launch('7','Combined','SWITCH')
        self.assertFalse(self.manager.locate().get('combined'))
        self.assertFalse(self.server.vms)
        self.assertTrue(self.manager.portal_owned())
        self.assertEqual(self.manager.locate()['dataset'],original['dataset'])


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
            self.assertEqual(len(self.server.shares),2 if method=='C' else 0)
            for path,expected in self.snapshot.items():
                self.assertEqual((path.stat().st_ino,path.read_bytes()),expected)
    def test_second_pool_c(self):self.multi("C")
    def test_second_pool_d(self):self.multi("D+")


class SettingsStorage(unittest.TestCase):
    """F25 and F26. Use real setup receipts and seeds with the disposable NAS."""
    setUp = fixture.Reinstall.setUp
    retained = fixture.Reinstall.retained
    launch = fixture.Reinstall.launch

    def setup_pools(self, method):
        self.old = self.retained(method)
        def access(host, receipt, endpoint):
            self.assertEqual(endpoint,'storage-access')
            return {'writable':[it['path'] for it in receipt.get('extra',[])]}
        poll=patch.object(control,'status',side_effect=access)
        poll.start()
        self.addCleanup(poll.stop)
        self.available = {}
        original = self.server.call

        def call(op, *args, **kw):
            rows = original(op, *args, **kw)
            if op == 'pool.query':
                rows.extend(dict(name=k, status=v) for k, v in self.available.items())
            if op in ('user.query', 'sharing.smb.query') and args and args[0]:
                key, _, val = args[0][0]
                return [x for x in rows if x[key] == val]
            return rows

        self.server.call = call
        # The resident service has neither an install ZIP nor a shell session.
        self.host = manager.Manager(self.server, None, lambda msg: None)

    def scan(self):
        before = len(self.server.events)
        receipt = self.host.locate()
        rows = control.pool_inventory(self.host, receipt)
        calls = self.server.events[before:]
        self.assertFalse(any(c.endswith(('.create', '.delete', '.update', '.setperm',
                                         '.start', '.stop')) for c in calls), calls)
        self.assertEqual(self.host.locate(), receipt)
        self.assertNotIn(manager.read_seed(self.host.folder(receipt))['secret'], json.dumps(rows))
        self.assertEqual(len(set(row['name'] for row in rows)), len(rows))
        return {row['name']: row for row in rows}

    def assert_runtime(self, method):
        receipt = self.host.locate()
        self.assertEqual(receipt['share'], self.old['share'])
        self.assertEqual(len(receipt['extra']), 1)
        item = receipt['extra'][0]
        self.assertEqual(Path(item['path']).parent, self.base / 'Trial')
        self.assertEqual(self.scan()['Trial']['location'], item['path'])
        self.assertEqual(len(self.server.users), 1)
        if method == 'C':
            vm = self.host.validate(receipt)
            self.assertEqual(vm['status']['state'], 'RUNNING')
            seed = manager.read_seed(self.host.folder(receipt))
            self.assertEqual(len(seed['extra']), 1)
            additional = seed['extra'][0]
            self.assertEqual(additional['share'], item['name'])
            self.assertEqual(additional['location'], item['path'])
            self.assertEqual(additional['username'], receipt['share']['name'])
            self.assertFalse(additional.get('offline'))
            self.assertEqual([s['path'] for s in self.server.shares
                              if s['name'] == item['name'] and s['enabled']], [item['path']])
        else:
            self.assertFalse(self.server.vms)
            web = self.server.compose['services']['web']
            extra = json.loads(web['environment']['XEL_EXTRA'])
            self.assertEqual(extra, [dict(id=item['name'], location=item['path'],
                                          source='Trial/' + item['name'])])
            binds = [b for b in web['volumes'] if b['source'] == item['path']]
            self.assertEqual(len(binds), 1)
            self.assertEqual(binds[0]['target'], '/mnt/' + item['name'])
            self.assertFalse(binds[0]['read_only'])
            self.assertFalse(binds[0]['bind']['create_host_path'])
        for path, expected in self.snapshot.items():
            self.assertEqual((path.stat().st_ino, path.read_bytes()), expected)
        return item

    def rediscover(self, method):
        self.setup_pools(method)
        self.assertNotIn('Trial', self.scan())
        (self.base / 'Trial').mkdir()
        self.available['Trial'] = 'ONLINE'
        trial = self.scan()['Trial']
        self.assertEqual(trial['status'], 'ONLINE')
        self.assertFalse(trial['location'])
        self.assertEqual(self.scan()['Trial'], trial)
        self.available['Trial'] = 'OFFLINE'
        with self.assertRaises(manager.Stop):
            control.connect_pool(self.host, self.host.locate(), 'Trial')
        self.available['Trial'] = 'ONLINE'
        for invalid in ('boot-pool', 'freenas-boot', 'Missing', '../Trial', 'Trial/another'):
            with self.assertRaises(manager.Stop):
                control.connect_pool(self.host, self.host.locate(), invalid)
        self.assertFalse(list((self.base / 'Trial').iterdir()))
        self.assertEqual(self.host.locate(), self.old)
        self.server.events.clear()
        control.connect_pool(self.host, self.host.locate(), 'Trial')
        trial = self.assert_runtime(method)
        if method == 'D+':
            self.assertNotIn('sharing.smb.create', self.server.events)
            self.assertNotIn('service.control', self.server.events)
        payload = Path(trial['path']) / 'retained.dat'
        payload.write_bytes(b'prior Trial data')
        self.server.events.clear()
        control.connect_pool(self.host, self.host.locate(), 'Trial')
        self.assertEqual(self.assert_runtime(method), trial)
        self.assertFalse(any(c.endswith(('.create', '.delete', '.setperm'))
                             for c in self.server.events))
        self.assertEqual(payload.read_bytes(), b'prior Trial data')

    def reconcile(self, method):
        self.setup_pools(method)
        self.available['Trial'] = 'ONLINE'
        (self.base / 'Trial').mkdir()
        self.launch('2', '2', 'DESTINATION')
        saved = self.host.locate()
        trial = saved['extra'][0]
        self.assertEqual(self.scan()['Trial']['location'], trial['path'])
        payload = Path(trial['path']) / 'previous-image.img'
        payload.write_bytes(b'retained disk image')
        # Retain exactly the host receipt, with an unavailable runtime mapping.
        saved['offline'] = [trial['name']]
        manager.save(self.host.base, saved)
        if method == 'C':
            folder = self.host.folder(saved)
            cfg = manager.read_seed(folder)
            # Simulate the missing guest descriptor despite the saved receipt.
            cfg.pop('extra')
            (folder/'seed.raw').write_bytes(manager.seed_bytes(cfg))
        else:
            self.server.compose = self.host.portal_spec(saved, saved['current'])
            self.assertFalse(any(v['source'] == trial['path']
                                 for v in self.server.compose['services']['web']['volumes']))
        self.server.events.clear()
        self.assertEqual(self.scan()['Trial']['location'], trial['path'])
        control.connect_pool(self.host, self.host.locate(), 'Trial')
        self.assertEqual(self.assert_runtime(method), trial)
        self.assertEqual(payload.read_bytes(), b'retained disk image')
        self.assertNotIn('pool.dataset.create', self.server.events)
        self.assertNotIn('filesystem.setperm', self.server.events)

    def restart_failure(self, method):
        self.setup_pools(method)
        self.available['Trial'] = 'ONLINE'
        trial_pool = self.base / 'Trial'
        trial_pool.mkdir()
        original = self.host.locate()
        seed = manager.read_seed(self.host.folder(original))
        # Fail only the return of the new service. Allow rollback to start.
        with patch.object(manager, 'healthy', side_effect=[False, True, True]):
            with self.assertRaises(manager.Stop):
                control.connect_pool(self.host, self.host.locate(), 'Trial')
        self.assertEqual(self.host.locate(), original)
        self.assertTrue(self.host.portal_owned())
        self.assertEqual(manager.read_seed(self.host.folder(original)), seed)
        created = list(trial_pool.iterdir())
        self.assertEqual(len(created), 1)
        self.server.events.clear()
        control.connect_pool(self.host, self.host.locate(), 'Trial')
        self.assertEqual(Path(self.assert_runtime(method)['path']), created[0])
        self.assertNotIn('pool.dataset.create', self.server.events)

    def test_trial_retry_c(self): self.restart_failure('C')
    def test_trial_retry_dplus(self): self.restart_failure('D+')
    def test_trial_reconnect_c(self): self.reconcile('C')
    def test_trial_reconnect_dplus(self): self.reconcile('D+')
    def test_new_pool_c(self): self.rediscover('C')
    def test_new_pool_dplus(self): self.rediscover('D+')


if __name__=="__main__":
    unittest.main()
