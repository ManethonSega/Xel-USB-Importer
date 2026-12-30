"""One disposable management-flow exercise across anticipated failure cases."""
from pathlib import Path
import tempfile,sys
from unittest.mock import patch
sys.path.insert(0,str(Path('deployment/truenas').absolute()))
from test_setup import Server, TestPayload
import manager as m

def failed(fn):
    try:fn()
    except m.Stop:return
    raise AssertionError('Expected setup to stop')

def server(root):
    m.MNT=Path(root)
    (m.MNT/'Apps').mkdir()
    api=Server()
    row=api.net[0]
    row.update(aliases=[],ipv4_dhcp=True,ipv6_auto=True)
    row['state']['aliases'].append(dict(type='INET6',address='2001:db8::8',netmask=64))
    api.net.extend([dict(name='eno2',type='PHYSICAL',ipv4_dhcp=True,state={'aliases':[]},aliases=[]),
                    dict(name='eno3',type='PHYSICAL',ipv4_dhcp=True,aliases=[],
                         state={'aliases':[dict(type='INET',address='169.254.95.120',netmask=24)]})])
    return api

def preflight():
    with tempfile.TemporaryDirectory() as root:
        s=server(root)
        original=s.call
        answers={}
        def call(op,*args,**kw):
            return answers[op] if op in answers else original(op,*args,**kw)
        s.call=call
        a=m.Manager(s,TestPayload(),lambda *_:None)
        assert a.preflight()[1]=='192.168.10.5'
        for method,bad in [('docker.config',{'pool':None}),
                       ('pool.query',[{'name':'Apps','status':'OFFLINE'}]),
                       ('pool.dataset.query',[{'id':'Apps','available':{'parsed':'4096'},'locked':False}]),
                       ('pool.dataset.query',[{'id':'Apps','locked':True}]),
                       ('interface.has_pending_changes',True),
                       ('vm.get_available_memory',1<<30),
                       ('vm.device.query',[{'vm':98,'attributes':{'pptdev':'pci_0000_06_00_0'}}]),
                       ('sharing.smb.query',[{'path':str(m.MNT/'Apps')}]),
                       ('app.query',[{'id':m.APP}])]:
            answers[method]=bad
            failed(a.install)
            answers.clear()
        with patch.object(m.socket.socket.return_value.__enter__.return_value,'bind',side_effect=OSError):
            failed(a.install)
        assert not any(e.endswith('.create') or e.endswith('.commit') or e.endswith('.update') for e in s.events)
        assert not (m.MNT/'Apps'/m.APP).exists()
        print('PASS: DHCP, IPv6 and link-local mixture accepted. Ten preflight conflicts blocked before provisioning.')

def interrupted():
    with tempfile.TemporaryDirectory() as root:
        s=server(root)
        class Cut(TestPayload):
            def unpack(self,path,*a,**kw):
                (path/'system.raw').write_bytes(b'partial')
                raise OSError('interrupted')
        try:m.Manager(s,Cut(),lambda *_:None).install()
        except OSError:pass
        else:raise AssertionError
        assert not s.vms and not s.apps
        payload=TestPayload()
        a=m.Manager(s,payload,lambda *_:None)
        assert a.locate()['ready']==False
        s.net[0]['state']['aliases'][0]['address']='192.168.10.28'
        with patch.object(m,'healthy',return_value=False):
            failed(a.install)
        assert not s.vms[0]['autostart'] and not s.apps
        with patch.object(m,'healthy',return_value=True):
            s.pci.update(available=False,drivers=['xhci-pci-renesas'])
            failed(a.install)
            assert not s.apps and not s.vms[0]['autostart']
            s.pci.update(available=True,drivers=['vfio-pci'])
            rec=a.install()
            assert rec['ready'] and s.vms[0]['autostart']
            assert s.events.count('vm.create')==s.events.count('pool.dataset.create')==1
            s.compose['services']['portal']['user']='root'
            failed(a.install)
            assert not ('app.update' in s.events or 'app.delete' in s.events)
            assert len(s.apps)==len(s.vms)==1
        print('PASS: interrupted extraction, changed lease, guest timeout, unconfirmed card ownership, retry without duplication, altered portal rejected.')

with patch.object(m,'usb_inventory',lambda *_:'0000:06:00.0'),patch.object(m.socket,'socket'),patch.object(m,'safe_directory',lambda *_:None):
    preflight()
    interrupted()
