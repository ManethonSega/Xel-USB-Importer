"""Exercise installation and lifecycle against the documented 25.10 API shapes."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import manager as m


class Server:
    def __init__(self):
        self.events = []
        self.vms = []
        self.apps = []
        self.shares = []
        self.users = []
        self.net = [{'name':'enp1s0','type':'PHYSICAL','aliases':[dict(type='INET',address='192.168.10.5',netmask=24)],
                     'state':{'aliases':[dict(type='INET',address='192.168.10.5',netmask=24)]}}]
        self.pci = dict(critical=False,error=None,reset_mechanism_defined=True,available=False,
                        device_path='/sys/bus/pci/devices/0000:06:00.0',
                        drivers=['xhci-pci-renesas'],capability={'class':'0x0c0330'},
                        iommu_group=dict(number=21,addresses=[dict(domain='0x0000',bus='0x06',slot='0x00',function='0x0')]))
        self.fail = None

    def call(self,op,*args,**kw):
        self.events.append(op)
        if self.fail == op:
            raise RuntimeError('interrupted')
        normal = {'system.version':'TrueNAS-25.10.9','system.info':{'cores':40,'physmem':64<<30},
                  'docker.config':{'pool':'Apps'},'pool.query':[{'name':'Apps','status':'ONLINE'}],
                  'boot.get_disks':['sda'],'pool.get_disks':['nvme0n1'],
                  'pool.dataset.query':[{'id':'Apps','available':{'parsed':100<<30},'locked':False}],
                  'vm.get_available_memory':20<<30,'vm.query':self.vms,'app.query':self.apps,
                  'interface.has_pending_changes':False,'interface.query':self.net,
                  'vm.device.passthrough_device_choices':{'pci_0000_06_00_0':self.pci},
                  'vm.device.nic_attach_choices':{m.BRIDGE:'private'},'vm.device.query':[],
                  'sharing.smb.query':self.shares,'user.query':self.users, 'service.query':[{'service':'cifs','enable':True,'state':'RUNNING'}]}
        if op in normal:
            return copy.deepcopy(normal[op])
        if op=='interface.create':
            self.net.append(dict(args[0],state=dict(aliases=args[0]['aliases'])))
        elif op=='vm.create':
            self.vms.append(dict(args[0],id=4,status={'state':'STOPPED'},devices=[]))
            return copy.deepcopy(self.vms[-1])
        elif op=='vm.device.create':
            self.vms[0]['devices'].append(dict(args[0],id=10+len(self.vms[0]['devices'])))
        elif op=='vm.device.update':
            next(d for d in self.vms[0]['devices'] if d['id']==args[0]).update(args[1])
        elif op=='vm.start':
            self.vms[0]['status']['state']='RUNNING'
            self.pci.update(available=True,drivers=['vfio-pci'])
        elif op=='vm.stop':self.vms[0]['status']['state']='STOPPED'
        elif op=='vm.update':self.vms[0].update(args[1])
        elif op=='vm.delete':
            assert not args[1]['zvols'] and not args[1]['force']
            self.vms.clear()
        elif op=='app.create':
            self.apps.append(dict(id=m.APP,name=m.APP,state='RUNNING',custom_app=True))
            self.compose=args[0]['custom_compose_config']
        elif op=="app.update":self.compose=args[1]["custom_compose_config"]
        elif op=='app.config':return self.compose
        elif op=='app.delete':self.apps.clear()
        elif op=='user.create':
            self.users.append({'uid':3131,'id':73,'username':args[0]['username'],'builtin':False,'roles':[]})
            return self.users[-1]
        elif op=='sharing.smb.create':
            self.shares.append(dict(args[0],id=332))
            return self.shares[-1]
        elif op=='sharing.smb.update':self.shares[-1].update(args[1])
        elif op=='user.update':self.users[-1].update(args[1])
        elif op=='pool.dataset.create':
            path=m.MNT/args[0]['name']
            path.mkdir()
            return dict(id=args[0]['name'],mountpoint=str(path))
        elif op not in ('interface.commit','interface.checkin','interface.rollback','user.update',
                         'filesystem.setperm','sharing.smb.create','sharing.smb.update','app.start'):
            raise AssertionError(op)
        return True


class Install(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name)
        (base/'Apps').mkdir()
        for attr,value in dict(MNT=base,usb_inventory=lambda *_:'0000:06:00.0',
                               healthy=lambda *_: True, safe_directory=lambda *_:None).items():
            p=patch.object(m,attr,value)
            p.start()
            self.addCleanup(p.stop)
        self.server=Server()
        self.base=base
        self.manager=m.Manager(self.server,TestPayload())

    def test_one_install_no_destination_repair_upgrade_remove(self):
        a=self.manager
        rec=a.install()
        s=self.server
        self.assertEqual(len(s.vms),1)
        self.assertTrue(s.vms[0]['autostart'])
        self.assertFalse('user.create' in s.events or 'sharing.smb.create' in s.events)
        self.assertEqual([d['attributes']['pptdev'] for d in s.vms[0]['devices']
                          if d['attributes']['dtype']=='PCI'],['pci_0000_06_00_0'])
        a.install()
        self.assertEqual(s.events.count('vm.create'),1)
        self.assertNotIn('interface.update',s.events)
        s.vms[0]['status']['state']='STOPPED'
        a.maintain('repair')
        self.assertEqual(s.vms[0]['status']['state'],'RUNNING')
        a.maintain('update')
        a.maintain('rollback')
        a.maintain('remove')
        self.assertFalse(s.vms or s.apps)
        self.assertNotIn('pool.dataset.delete',s.events)
        self.assertTrue(list(self.base.rglob('state.raw')))

    def test_reject_unsafe_hardware_before_changes(self):
        s=self.server
        s.pci['iommu_group']['addresses'] *= 2
        with self.assertRaises(m.Stop):self.manager.install()
        self.assertFalse(any(x.endswith('.create') for x in s.events))
        s.pci['iommu_group']['addresses'].pop()
        s.pci['critical']=True
        with self.assertRaises(m.Stop):self.manager.install()
        self.assertFalse(any(x.endswith('.create') for x in s.events))

    def test_no_takeover_on_foreign_vm_or_unsafe_network(self):
        self.server.vms.append(dict(name=m.VM,id=22))
        with self.assertRaises(m.Stop):self.manager.install()
        self.assertFalse(any(x.endswith('.create') for x in self.server.events))
        self.server.vms.clear()
        self.server.net[0]['aliases']=[]
        with self.assertRaises(m.Stop):self.manager.install()
        self.assertNotIn('interface.commit',self.server.events)

    def test_failure_does_not_publish_success_or_force_cleanup(self):
        self.server.fail='vm.start'
        with self.assertRaises(RuntimeError):self.manager.install()
        self.assertFalse(self.server.vms[0]['autostart'])
        self.assertNotIn('vm.delete',self.server.events)
        self.server.fail=None
        self.manager.install()
        self.assertEqual(self.server.events.count('vm.create'),1)

    def test_optional_destination_and_retention(self):
        a=self.manager
        rec=a.install()
        self.assertNotIn('share',m.read_seed(a.folder(rec)))
        dest=a.maintain('destination','Apps')
        self.assertEqual(m.read_seed(a.folder(dest))['share'],dest['share']['name'])
        self.assertIsNone(dest['previous'])
        a.maintain('remove')
        self.assertTrue(self.server.users[-1]['locked'])
        self.assertFalse(self.server.shares[-1]['enabled'])
        self.assertTrue(Path(dest['share']['path']).is_dir())

    def test_partial_disk_switch_recovers_from_receipt(self):
        a=self.manager
        r=a.install()
        orig=self.server.call
        def fail_on_second(op,*args,**kwargs):
            if op=='vm.device.update' and args[0]==11:raise KeyboardInterrupt
            return orig(op,*args,**kwargs)
        with patch.object(a,'call',fail_on_second),self.assertRaises(KeyboardInterrupt):
            a.maintain('update')
        repaired=a.maintain('repair')
        self.assertEqual(repaired['current'],r['current'])
        self.assertNotIn('pending',repaired)
        self.assertTrue(a.validate(repaired)['autostart'])

    def test_failed_upgrade_restores_previous_disks(self):
        self.manager.install()
        orig=copy.deepcopy(self.server.vms[0]['devices'])
        with patch.object(m,'healthy',side_effect=[False,True,True]):
            with self.assertRaises(m.Stop):self.manager.maintain('update')
        self.assertEqual([d['attributes'].get('path') for d in orig],
                         [d['attributes'].get('path') for d in self.server.vms[0]['devices']])
        self.assertEqual(self.server.vms[0]['status']['state'],'RUNNING')


class TestPayload:
    def unpack(self,path,system_only=False):
        for name in (["system.raw","portal"] if system_only else ["system.raw","state.raw","portal"]):
            (path/name).write_bytes(b'generated fixture')


if __name__=='__main__':unittest.main()
