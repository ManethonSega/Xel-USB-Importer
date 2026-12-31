"""Real offline state transfer with disposable ext4 images and a simulated NAS API."""
from pathlib import Path
import tempfile, os, json, subprocess, zipfile
from unittest.mock import patch
from test_setup import Server, TestPayload
import manager as m
import transition, dplus, control

assert os.geteuid()==0 and os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and not Path('/etc/truenas').exists()

class Offline(TestPayload):
    def unpack(self,path,system_only=False,portal_only=False):
        if portal_only:(path/'portal').write_bytes(b'test portal')
        else:super().unpack(path,system_only)

class NAS(Server):
    def call(self,op,*args,**kw):
        if op=='app.stop':
            self.apps[0]['state']='STOPPED'
            return True
        return super().call(op,*args,**kw)

with tempfile.TemporaryDirectory() as work, patch.object(m,'safe_directory'),patch.object(m,'healthy',return_value=True),patch.object(m,'usb_inventory',return_value='0000:06:00.0'),patch.object(control,'status',return_value={'requested':dict(cpu=12,ram_gib=20)}):
    base=m.MNT=Path(work)
    (base/'Apps').mkdir()
    api=NAS()
    payload=Offline()
    payload.path=base/'offline.zip'
    with zipfile.ZipFile(payload.path,'x') as out:out.writestr('dplus.tar',b'lab')
    manager=m.Manager(api,payload)
    manager.service=lambda *args,**kw:None
    assert manager.locate() is None
    d=dplus.deploy(manager,None,'install','Apps')
    first=m.read_seed(manager.folder(d))
    state=manager.base/'app-state'/'state.sqlite'
    state.write_bytes(b'private transfer history')
    os.chown(state,d['web_uid'],10001)
    d=dplus.deploy(manager,manager.locate(),'update')
    assert first==m.read_seed(manager.folder(d)) and len(api.users)==1
    assert state.read_bytes()==b'private transfer history'
    c=transition.change(manager,d)
    assert c['method']=='C' and c['share']==d['share'] and manager.validate(c)
    assert m.read_seed(manager.folder(c))['secret']==first['secret']
    d2=transition.change(manager,c)
    assert d2['method']=='D+' and d2['dataset']==d['dataset']
    assert (manager.base/d2['state']/'state.sqlite').read_bytes()==state.read_bytes()
    assert len(api.apps)==1 and api.vms[0]['status']['state']=='STOPPED'
    with patch('card_link.ready',return_value=True):
        dual=transition.combined(manager,d2,True)
        assert dual['combined'] and len(api.vms)==1 and api.vms[0]['status']['state']=='RUNNING'
        assert (manager.base/dual['state']/'state.sqlite').read_bytes()==state.read_bytes()
        (manager.base/dual['state']/'transfer-history.json').write_bytes(b'{}')
        c2=transition.select(manager,dual,'C')
    assert c2['vm']==c['vm'] and len(api.vms)==1 and manager.validate(c2)
    print('PASS: offline state, share identity and method changes with a simulated NAS API.')
