"""Simulate the host app API to check the D+ settings transaction and rollback."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import copy
import control
import dplus

with TemporaryDirectory() as work, patch.object(control.m,'safe_directory'):
    r=dict(method='D+',keys='v1',current='v1',host='192.168.10.5',capacity=[40,64,20],
           limits=[2,4],lan=dict(name='eno1',mac='00:11:22:33:44:55',dns='test.local'))
    class Server:
        base=Path(work)
        fail_once=False
        active=dplus.app_config(base,r,'v1')
        def portal_owned(self):
            return self.active==dplus.app_config(self.base,r,'v1')
        def portal_spec(self,r,v):
            return dplus.app_config(self.base,r,v)
        def call(self,op,*a,**kw):
            if op=='system.info':return dict(cores=40,physmem=64*2**30)
            assert a[0]=='xel-usb-importer'
            if op=='app.config':return self.active
            assert op=='app.update' and kw.get('job') is True
            self.active=copy.deepcopy(a[1]['custom_compose_config'])
            if self.fail_once:
                self.fail_once=False
                raise RuntimeError('lost response')
    manager=Server()
    request={'requested':dict(cpu=12,ram_gib=20)}
    control.resize(manager,r,dict(request,active_jobs=1))
    assert r['limits']==[2,4] and manager.portal_owned()
    control.resize(manager,r,request)
    app=manager.active['services']['web']
    assert app['cpus']==12 and app['mem_limit']==20*2**30 and manager.portal_owned()
    manager.fail_once=True
    try:control.resize(manager,r,dict(requested=dict(cpu=10,ram_gib=16)))
    except RuntimeError as err:assert str(err)=='lost response'
    else:raise AssertionError
    assert r['limits']==[12,20] and manager.portal_owned()
    print('PASS: D+ waited for idle, changed the compose allocation, and restored it after a lost response.')
