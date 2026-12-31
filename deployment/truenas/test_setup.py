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
        self.net[0]['state'].update(link_address='02:11:22:33:44:55',link_state='LINK_STATE_UP',flags=['UP','RUNNING'])
        self.routers=[dict(network='0.0.0.0',netmask='0.0.0.0',gateway='192.168.10.1',interface='enp1s0')]
        self.settings=dict(hostname='xel-test',service_announcement={'mdns':True},
                           state={'nameserver1':'192.168.10.1'})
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
                  'route.system_routes':self.routers,'network.configuration.config':self.settings,
                  'interface.checkin_waiting':80,'interface.has_pending_changes':False,'interface.query':self.net,
                  'vm.device.passthrough_device_choices':{'pci_0000_06_00_0':self.pci},
                  'vm.device.nic_attach_choices':{m.BRIDGE:'private'},'vm.device.query':[],
                  'sharing.smb.query':self.shares,'user.query':self.users, 'service.query':[{'service':'cifs','enable':True,'state':'RUNNING'}]}
        if op in normal:
            return copy.deepcopy(normal[op])
        if op=='interface.update':
            assert args==('enp1s0',{'ipv4_dhcp':True})
            return
        if op=='interface.create':
            self.net.append(dict(args[0],state=dict(aliases=args[0]['aliases'],
                flags=['UP','BROADCAST','MULTICAST'],link_state='LINK_STATE_DOWN')))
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
            assert 'quota' not in args[0] and 'refquota' not in args[0]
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
        port=patch.object(m.socket,'socket')
        port.start()
        self.addCleanup(port.stop)
        self.server=Server()
        self.base=base
        self.manager=m.Manager(self.server,TestPayload())

    def test_initial_resources_follow_server(self):
        real=self.server.call
        def smaller(op,*a,**kw):
            if op=='system.info':return dict(cores=2,physmem=10<<30)
            if op=='vm.get_available_memory':return 3<<30
            if op=='pool.dataset.query':return [{'id':'Apps','available':{'parsed':11<<30},'locked':False}]
            return real(op,*a,**kw)
        self.server.call=smaller
        m.Manager(self.server,TestPayload()).install()
        self.assertEqual((self.server.vms[0]['cores'],self.server.vms[0]['memory']),(2,3072))

    def test_managed_resources_and_startup(self):
        import control
        from types import SimpleNamespace
        r=self.manager.install()
        control.resize(self.manager,r,dict(requested=dict(cpu=12,ram_gib=20),guest=dict(ram_gib=7.8)))
        vm=self.server.vms[0]
        self.assertEqual((vm['cores'],vm['status']['state']),(12,'RUNNING'))
        self.assertGreater(vm['memory'],20*1024)
        scripts=[]
        def call(op,*args):
            if op.endswith('.query'):return list(scripts)
            if op.endswith('.create'):scripts.append(dict(id=1,**args[0]))
            if op.endswith('.update'):scripts[0].update(args[1])
            if op.endswith('.delete'):scripts.clear()
        fake=SimpleNamespace(call=call,base=self.manager.base)
        cmd=['/usr/bin/systemd-run','--unit=xel-'+r['id'],'/usr/bin/python3','-I',str(fake.base/'v1/control.pyz')]
        control.startup(fake,r,cmd)
        control.startup(fake,r,cmd)
        cmd[-1]=str(fake.base/'v2/control.pyz')
        control.startup(fake,r,cmd)
        self.assertEqual(len(scripts),1)
        self.assertIn('v2/control.pyz',scripts[0]['command'])
        control.startup(fake,r)
        self.assertFalse(scripts)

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

    def test_interrupted_provisioning_preserves_one_guest_and_portal(self):
        self.dhcp()
        s=self.server
        original=s.call
        # The operation succeeds, but the client never receives the response.
        failures=['vm.create','vm.device.create','vm.start','app.create','vm.update']
        def lost_reply(op,*args,**kw):
            result=original(op,*args,**kw)
            if failures and failures[0]==op:
                failures.pop(0)
                raise ConnectionError('lost reply')
            return result
        with patch.object(s,'call',lost_reply):
            for _ in range(5):
                restart=m.Manager(s,TestPayload())
                with self.assertRaises(ConnectionError):restart.install()
                self.assertFalse(self.manager.locate()['ready'])
            self.assertFalse(failures)
            r=self.manager.install()
        self.assertTrue(r['ready'])
        for op in ('vm.create','vm.start','pool.dataset.create','interface.commit','app.create'):
            self.assertEqual(s.events.count(op),1,op)
        self.assertEqual(s.events.count('vm.device.create'),5)
        self.assertFalse(s.shares or s.users)

    def test_unavailable_portal_does_not_enable_autostart(self):
        self.dhcp()
        with patch.object(m,'healthy',side_effect=[True,False]):
            with self.assertRaisesRegex(m.Stop,'portal'):self.manager.install()
        self.assertFalse(self.server.vms[0]['autostart'])
        self.assertFalse(self.manager.locate()['ready'])
        self.assertTrue(self.manager.install()['ready'])
        self.assertEqual(len(self.server.apps),1)

    def dhcp(self):
        row=self.server.net[0]
        row.update(aliases=[],ipv4_dhcp=True,ipv6_auto=True)
        self.server.net.append(dict(name='eno4',type='PHYSICAL',aliases=[],ipv4_dhcp=True,
                                    state={'aliases':[dict(type='INET',address='169.254.95.120',netmask=24)]}))
        return row

    def test_dhcp_renewal_and_static_change_keep_existing_vm(self):
        row=self.dhcp()
        s=self.server
        a=self.manager
        self.assertEqual(a.preflight()[1],'192.168.10.5')
        self.assertNotIn('interface.update',s.events)
        installed=a.install()
        self.assertLess(s.events.index('interface.update'),s.events.index('interface.create'))
        self.assertNotIn('network.configuration.update',s.events)
        self.assertTrue(row['ipv6_auto'])
        self.assertEqual(s.compose['x-portals'][0]['host'],'xel-test.local')
        self.assertEqual(s.compose['services']['portal']['environment']['LAN_INTERFACE'],'enp1s0')
        row['state']['aliases'][0]['address']='192.168.10.9'
        self.assertEqual(a.preflight()[1],'192.168.10.9')
        a.maintain('repair')
        row.update(ipv4_dhcp=False,aliases=[dict(type='INET',address='192.168.10.10',netmask=24)])
        row['state']['aliases']=row['aliases']
        self.assertEqual(a.preflight()[1],'192.168.10.10')
        a.maintain('update')
        self.assertEqual(a.locate()['vm'],installed['vm'])
        self.assertEqual(s.events.count('interface.commit'),1)
        self.assertEqual(s.events.count('vm.create'),1)
        self.assertEqual(s.events.count('user.create'),0)
        row['state']['link_address']='02:11:22:33:44:66'
        with self.assertRaises(m.Stop):a.maintain('repair')

    def test_resume_after_reverted_bridge(self):
        self.dhcp()
        s=self.server
        original=s.call
        def trial(op,*args,**kw):
            if op=='interface.has_pending_changes':return 'interface.commit' in s.events
            if op=='interface.commit':s.net[-1]['state']['flags']=[]
            if op=='interface.rollback':s.net.pop()
            return original(op,*args,**kw)
        with patch.object(s,'call',trial),patch.object(m.time,'sleep'):
            with self.assertRaisesRegex(m.Stop,'private bridge'):self.manager.install()
        self.assertIn('interface.rollback',s.events)
        self.assertFalse(s.vms)
        receipt=self.manager.locate()
        cfg=m.read_seed(self.manager.folder(receipt))
        with patch.object(m.time,'sleep'):
            resumed=self.manager.install()
        self.assertEqual(receipt['current'],resumed['current'])
        self.assertEqual(cfg,m.read_seed(self.manager.folder(resumed)))
        self.assertEqual(s.events.count('pool.dataset.create'),1)
        self.assertEqual(s.events.count('interface.checkin'),1)
        self.assertTrue(resumed['ready'])
        s.net[-1]['fake']=True
        with self.assertRaisesRegex(m.Stop,'saved private bridge'):m.bridge(s,resumed['lan'])

    def test_lost_lan_or_expired_checkin_does_not_confirm(self):
        for failure in ('lan','timeout','dns'):
            s=Server()
            api=s.call
            def simulate(op,*args,**kw):
                if op=='interface.commit':
                    if failure=='lan':s.net[0]['state'].update(flags=[],link_state='LINK_STATE_UNKNOWN')
                    if failure=='dns':s.settings['state'].clear()
                if op=='interface.checkin_waiting' and failure=='timeout':return None
                if op=='interface.has_pending_changes':return 'interface.commit' in s.events
                return api(op,*args,**kw)
            with self.subTest(failure=failure),patch.object(s,'call',simulate),patch.object(m.time,'sleep'):
                with self.assertRaises(m.Stop):m.bridge(s,m.network(s)[1])
                self.assertNotIn('interface.checkin',s.events)
                self.assertIn('interface.rollback',s.events)

    def test_dhcp_route_loss_rolls_back(self):
        self.dhcp()
        s=self.server
        original=s.call
        def drop_route(op,*args,**kw):
            if op=='interface.commit':s.routers.clear()
            if op=='interface.has_pending_changes':return 'interface.commit' in s.events
            return original(op,*args,**kw)
        with patch.object(s,'call',drop_route),patch.object(m.time,'sleep'):
            with self.assertRaises(m.Stop):self.manager.install()
        self.assertIn('interface.rollback',s.events)
        self.assertNotIn('interface.checkin',s.events)
        self.assertFalse(s.vms)

    def test_prefer_default_route_and_reject_unowned_changes(self):
        self.dhcp()
        self.server.net[1]['state']['aliases'][0]['address']='10.30.0.4'
        with self.assertRaisesRegex(m.Stop,'only save one'):self.manager.preflight()
        self.server.net[1].update(ipv4_dhcp=False,aliases=self.server.net[1]['state']['aliases'])
        self.assertEqual(self.manager.preflight()[1],'192.168.10.5')
        self.server.routers.clear()
        with self.assertRaises(m.Stop):self.manager.preflight()
        self.assertNotIn('interface.commit',self.server.events)

    def test_update_fixed_port_without_changing_guest(self):
        a=self.manager
        r=a.install()
        s=self.server
        r.pop('lan')
        m.save(a.base,r)
        s.compose=a.portal_spec(r,r['current'])
        self.assertIn('ports',s.compose['services']['portal'])
        updated=a.maintain('update')
        self.assertEqual(updated['vm'],r['vm'])
        self.assertEqual(s.compose['services']['portal']['network_mode'],'host')
        a.maintain('rollback')
        self.assertNotIn('network_mode',s.compose['services']['portal'])
        with self.assertRaises(m.Stop):a.maintain('destination','Apps')
        self.assertFalse(s.shares)

    def test_in_place_upgrade_and_new_destination(self):
        a=self.manager
        rec=a.install()
        original=m.read_seed(a.folder(rec))
        state=a.folder(rec)/'state.raw'
        state.write_bytes(b'preserved db')
        updated=a.maintain('update','Apps')
        cfg=m.read_seed(a.folder(updated))
        self.assertEqual(updated['vm'],rec['vm'])
        self.assertEqual(cfg['card'],rec['card'])
        self.assertNotEqual(cfg['password'],original['password'])
        self.assertEqual(cfg['server.pem'],original['server.pem'])
        self.assertEqual((a.folder(updated)/'state.raw').read_bytes(),state.read_bytes())
        self.assertEqual(cfg['share'],updated['share']['name'])
        self.assertNotIn('pair',cfg)
        again=a.maintain('update')
        self.assertEqual(m.read_seed(a.folder(again))['share'],cfg['share'])
        self.assertEqual(len(self.server.shares),1)

    def test_new_with_destination(self):
        r=self.manager.install('Apps')
        self.assertEqual(m.read_seed(self.manager.folder(r))['share'],r['share']['name'])
        self.assertEqual(len(self.server.vms),1)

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
