"""Reproduce the 1 x 8 x 16 topology change with an isolated TrueNAS API double."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import copy
import os
import tempfile

DEPLOYMENT=str(Path(__file__).resolve().parents[1]/'deployment'/'truenas')
with patch.object(sys,'path',[DEPLOYMENT,*sys.path]):
    import control
    import manager

class Host:
    def __init__(self):
        self.vm=dict(vcpus=1,cores=8,threads=16,memory=16834,status=dict(state='RUNNING'))
        self.stops=0
        self.changes=[]
        self.free=20<<30
        self.base=Path('/unused')
        self.spec={}
    def call(self,op,*args,**kwargs):
        if op=='system.info':return dict(cores=40,physmem=64<<30)
        if op=='vm.get_available_memory':return self.free
        if op=='vm.update':
            self.changes.append(args[1])
            self.vm.update(args[1])
            return
        if op=='app.update':
            self.spec=args[1]['custom_compose_config']
            return
        if op=='app.config':return self.spec
        raise AssertionError(op)
    def portal_owned(self):return True
    def portal_spec(self,r,version):return dict(allocation=r['reader']['allocation'])
    def validate(self,r):
        assert r['vm']==42
        return copy.deepcopy(self.vm)
    owned=validate
    def start(self,r):self.vm['status']['state']='RUNNING'
    def stop(self,r):
        self.stops+=1
        self.vm['status']['state']='STOPPED'

class Resources(unittest.TestCase):
    def setUp(self):
        self.host=Host()
        self.r=dict(vm=42)
        self.data=dict(requested=dict(cpu=10,ram_gib=16),guest=dict(cpu=128,ram_gib=16))
    def explicit(self,**changes):
        old={k:self.host.vm[k] for k in ('vcpus','cores','threads','memory')}
        self.data['vm_request']=dict(before=old,after=dict(old,**changes),id='test')
    def resize(self):
        return control.resize(self.host,self.r,self.data)
    def test_ram_only(self):
        self.data['requested']['ram_gib']=18
        self.resize()
        self.assertEqual(self.host.vm['cores'],8)
        self.assertEqual(self.host.vm['threads'],16)
        self.assertEqual(set(self.host.changes[0]),{'memory'})
    def test_manual_configuration_left_alone(self):
        self.data.update(vm_growth=False,guest=dict(cpu=128,ram_gib=15.99))
        self.resize()
        self.assertFalse(self.host.changes)
    def test_explicit_shrink_waits_for_previews(self):
        self.explicit(cores=12,threads=1,memory=18*1024)
        for k in ['active_jobs','active_large_previews','active_source_previews']:
            control.resize(self.host,self.r,{**self.data,k:1})
        self.assertEqual(self.host.stops,0)
        self.resize()
        self.assertEqual(self.host.stops,1)
        self.assertEqual(self.host.vm['cores'],12)
        self.assertEqual(self.host.vm['threads'],1)
        self.assertEqual(self.host.vm['memory'],18*1024)
    def test_explicit_is_bound_to_original(self):
        self.explicit(cores=12,threads=1)
        self.host.vm.update(cores=7)
        with self.assertRaises(manager.Stop):self.resize()
        self.assertEqual(self.host.stops,0)
    def test_auto_growth_preserves_threads_and_sockets(self):
        self.host.vm.update(vcpus=2,cores=2,threads=2)
        self.data['requested']['cpu']=12
        self.resize()
        self.assertEqual(self.host.changes,[{'cores':3}])
    def test_insufficient_ram_does_not_stop(self):
        self.explicit(memory=48*1024)
        with self.assertRaises(manager.Stop):self.resize()
        self.assertEqual(self.host.stops,0)
    def test_topology_validation(self):
        for changes in [dict(cores=-1),dict(threads=False),dict(memory=0),dict(device=1)]:
            self.explicit(**changes)
            with self.assertRaises(manager.Stop):self.resize()
        self.assertFalse(self.host.stops)
    def test_combined_reader_resize(self):
        self.r=dict(method='D+',combined=True,reader=dict(vm=42,allocation=[128,16]),limits=[10,16],current='v1')
        self.explicit(cores=4,threads=1,memory=8192)
        def start(host,r):
            host.start(r['reader'])
            vm=host.vm
            r['reader']['allocation']=[vm['cores']*vm['threads']*vm['vcpus'],vm['memory']/1024]
        with patch.object(sys,'path',[DEPLOYMENT,*sys.path]),patch('transition.start_reader',side_effect=start),patch('manager.save') as save:
            self.resize()
        self.assertEqual(self.host.spec,{'allocation':[4,8]})
        save.assert_called_once()
    def test_rollback(self):
        self.explicit(cores=10,threads=1)
        old=copy.deepcopy(self.host.vm)
        with patch.object(self.host,'start',side_effect=[manager.Stop('failed'),None]) as start:
            with self.assertRaises(manager.Stop):self.resize()
            self.assertEqual(start.call_count,2)
        self.assertTrue(all(old[k]==self.host.vm[k] for k in ('cores','vcpus','threads','memory')))

class PerformanceAPI(unittest.TestCase):
    def test_controller_and_operator(self):
        import hmac
        import json
        from fastapi.testclient import TestClient
        from xel_importer import auth,managed_usb
        from xel_importer.app import create_app
        env=dict(XEL_MANAGED_USB='1',XEL_VM_BUDGET='[128,16]',XEL_HOST_CAPACITY='[40,62.2,20]')
        service=dict(state='disposable-qualification',sources=[])
        origin='https://testserver'
        with patch.dict(os.environ,env),tempfile.TemporaryDirectory() as td,patch.object(
                managed_usb.c_authority,'admin_status',return_value=service):
            app=create_app(Path(td)/'state','C',origin)
            with app.state.db.connect() as c:
                c.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash('fixture-login'),))
                c.execute("INSERT INTO user_roles VALUES (1,'admin')")
            with TestClient(app,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}) as client:
                vm=dict(vcpus=1,cores=8,threads=16,memory=16834)
                def publish(feedback):
                    data=json.dumps(dict(resources=dict(vm=vm,feedback=feedback))).encode()
                    with patch.object(Path,'read_bytes',return_value=b'fixture'):
                        headers={'x-xel-inventory':hmac.digest(b'fixture',data,'sha256').hex()}
                        result=client.post('/api/storage-sync',content=data,headers=headers)
                    self.assertEqual(result.status_code,200,result.text)
                plan=dict(before=vm,after=dict(vm,threads=1,cores=10))
                path='/api/performance/vm'
                self.assertEqual(client.post(path,json=plan).status_code,409)
                publish(None)
                self.assertEqual(client.post(path,json=dict(plan,after=dict(vm,memory=1))).status_code,409)
                self.assertEqual(client.post(path,json=dict(plan,after=dict(vm,cores=True))).status_code,422)
                self.assertEqual(client.post(path,json=dict(plan,before=dict(vm,cores=3))).status_code,409)
                result=client.post(path,json=plan)
                self.assertEqual(result.status_code,200,result.text)
                cmd=result.json()['vm_request']
                self.assertEqual(cmd['after'],plan['after'])
                publish(dict(id=cmd['id'],error=True,message='Low memory'))
                status=client.get('/api/performance').json()
                self.assertIsNone(status['vm_request'])
                self.assertEqual(status['vm_feedback']['message'],'Low memory')
                self.assertEqual(status['vm'],vm)
                self.assertEqual(status['physical'],20)

if __name__=='__main__':unittest.main()
