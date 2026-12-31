"""Local TrueNAS API manager. No root daemon, credentials or middleware socket in the app."""
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import subprocess as sp
import tempfile
import time
import uuid

MNT = Path('/mnt')
APP = 'xel-usb-importer'
VM = 'Xel_USB_Importer'
BRIDGE = 'br238'
GATEWAY = '10.231.79.1'
PRIVATE = '10.231.79.2'
NET = ipaddress.ip_network('10.231.79.0/30')
GIB = 1024**3


class Stop(RuntimeError):
    """Only these curated messages are safe for the console."""


def need(ok, message):
    if not ok:
        raise Stop(message)


def safe_directory(path):
    need(path.resolve(strict=True)==path and path.is_dir(),'Unsafe application path.')
    for parent in (path,*path.parents):
        st=parent.lstat()
        need(st.st_uid==0 and not st.st_mode & 0o022,
             'The installation folder must be private and administrator-owned.')


def usb_inventory(owned=False):
    """Confirm bus scope, host ownership and absence of attached devices on this card."""
    root=Path('/sys/bus/pci/devices')
    cards=[p for p in root.iterdir() if (p/'vendor').read_text().strip()=='0x1912'
           and (p/'device').read_text().strip()=='0x0014'
           and (p/'class').read_text().startswith('0x0c03')]
    need(len(cards)==1,'Expected one Renesas µPD720201. No controller was selected.')
    node=cards[0].resolve(strict=True)
    bdf=node.name
    need(re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]',bdf),'Unexpected controller address.')
    members={p.name for p in (node/'iommu_group/devices').iterdir()}
    need(members=={bdf},'The USB card shares an isolation group.')
    need((node/'reset_method').read_text().strip(),'No supported reset method.')
    siblings={p.name for p in node.parent.iterdir() if (p/'vendor').is_file() and ':' in p.name}
    need(siblings=={bdf},'The card shares its reset path. Leave other controllers with TrueNAS.')
    driver=(node/'driver').resolve(strict=True).name
    if owned and driver=='vfio-pci':
        return bdf
    need(driver in ('xhci-pci-renesas','xhci_hcd'),'The card is in use or its driver is missing.')
    hubs=[p for p in node.glob('usb*') if p.name[3:].isdigit()]
    need(len(hubs)==2,'The card is missing a USB hub.')
    for hub in hubs:
        need(not any((p/'idVendor').is_file() for p in hub.iterdir() if p.name.startswith(hub.name[3:]+'-')),
             'Disconnect all devices from the expansion card before setup.')
    return bdf


def pci(api, owned=False):
    bdf=usb_inventory(owned)
    key='pci_'+re.sub('[:.]','_',bdf)
    item=api.call('vm.device.passthrough_device_choices').get(key,{})
    group=item.get('iommu_group') or {}
    members=group.get('addresses',[])
    need(item.get('critical') is False and item.get('error') is None
         and item.get('reset_mechanism_defined') is True
         and item.get('device_path')=='/sys/bus/pci/devices/'+bdf
         and str(item.get('capability',{}).get('class')).startswith('0x0c03')
         and len(members)==1,'TrueNAS could not confirm isolated USB passthrough.')
    addr=[int(members[0][k],0) for k in ('domain','bus','slot','function')]
    need('%04x:%02x:%02x.%x'%tuple(addr)==bdf,'Controller identity changed.')
    return key


def routes(api):
    return {(r['interface'],r.get('gateway')) for r in api.call('route.system_routes')
            if r.get('network')=='0.0.0.0' and str(r.get('netmask')) in ('0','0.0.0.0')}


def local_name(settings):
    name=(settings.get('hostname_local') or settings.get('hostname') or '').lower()
    if settings.get('service_announcement',{}).get('mdns') and re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',name):
        return name+'.local'
    return ''


def network(api, saved=None, dplus=False):
    need(not api.call('interface.has_pending_changes'),'Finish pending TrueNAS network changes first.')
    rows=api.call('interface.query')
    candidates=[]
    for row in rows:
        if row['name']==BRIDGE and not dplus:
            need(row['type']=='BRIDGE' and not row['bridge_members'] and row['description']==APP
                 and len(row['aliases'])==1 and any(x['address']==GATEWAY and str(x['netmask'])=='30' for x in row['aliases']),
                 'An unrelated interface uses the reserved Xel bridge name.')
            continue
        state=row['state']
        for ip in state.get('aliases',[]):
            if ip['type']!='INET':
                continue
            address=ipaddress.ip_interface(f"{ip['address']}/{ip['netmask']}")
            need(dplus or not NET.overlaps(address.network),'The private Xel network is already in use.')
            if row.get('fake') or state.get('link_state') in ('DOWN','LINK_STATE_DOWN'):
                continue
            if not any(address.ip in ipaddress.ip_network(n) for n in ('192.168.0.0/16','10.0.0.0/8','172.16.0.0/12')):
                continue
            if not (row.get('ipv4_dhcp') or any(x['address']==ip['address'] for x in row['aliases'])):
                continue
            mac=(state.get('link_address') or '').lower()
            if saved and (row['name'],mac)!=(saved['name'],saved['mac']):
                continue
            candidates.append((ip['address'],row,mac))
    if len(candidates)>1:
        primary={nic for nic,_ in routes(api)}
        candidates=[item for item in candidates if item[1]['name'] in primary]
    need(len(candidates)==1,'Cannot identify one active private network connection. Check the TrueNAS network status.')
    host,row,mac=candidates[0]
    need(re.fullmatch(r'[0-9a-f]{2}(:[0-9a-f]{2}){5}',mac),'TrueNAS has not reported the network adapter identity yet.')
    exists=any(r['name']==BRIDGE for r in rows)
    # With no saved interfaces TrueNAS can run DHCP on every physical port.
    # Saving the first one disables implicit DHCP elsewhere. A link-local
    # management adapter alone does not represent a second routed LAN.
    if not dplus and not exists and row.get('ipv4_dhcp'):
        for other in rows:
            if other is row or not other.get('ipv4_dhcp') or other.get('fake'):
                continue
            for ip in other['state'].get('aliases',[]):
                if ip['type'] in ('INET','INET6') and not ipaddress.ip_address(ip['address']).is_link_local:
                    raise Stop('Two network connections use automatic addressing. TrueNAS can only save one. No network changes made.')
    lan=saved or dict(name=row['name'],mac=mac,dns=local_name(api.call('network.configuration.config')))
    return host,lan,bool(row.get('ipv4_dhcp')),exists


def lan_status(link,host):
    state=link.get('state',{})
    flags=state.get('flags',[])
    active=state.get('link_state') in ('LINK_STATE_UP','UP')
    if (link.get('fake') or 'UP' not in flags or state.get('link_state') in ('DOWN','LINK_STATE_DOWN')
        or not (active or 'LOWER_UP' in flags)):
        return None
    for alias in state.get('aliases',[]):
        if alias['address']==host:
            return ((state.get('link_address') or '').lower(),str(alias['netmask']),
                    bool(link.get('ipv4_dhcp')),bool(link.get('ipv6_auto')),link.get('type'))


def dns_active(api):
    settings=api.call('network.configuration.config')
    return {v for k,v in settings.get('state',{}).items() if k.startswith('nameserver') and v}


def ready_bridge(br):
    state=br.get('state',{})
    return (br.get('type')=='BRIDGE' and not br.get('fake')
            and br.get('description')==APP and br.get('bridge_members')==[]
            and 'UP' in state.get('flags',[])
            and any(a.get('address')==GATEWAY and str(a.get('netmask'))=='30'
                    for a in state.get('aliases',[])))


def bridge(api, lan):
    host,_,dhcp,exists=network(api,lan)
    if exists:
        need(any(ready_bridge(r) for r in api.call('interface.query') if r['name']==BRIDGE),
             'The saved private bridge is unavailable. No settings changed.')
    else:
        status=lan_status(next(r for r in api.call('interface.query') if r['name']==lan['name']),host)
        need(status and status[0]==lan['mac'] and status[2]==dhcp,'Connection changed. Run setup again.')
        before=routes(api)
        dns=dns_active(api)
        try:
            # TrueNAS initially runs DHCP without a saved interface record. Persist
            # that same setting before the first bridge would turn off implicit DHCP.
            if dhcp:
                api.call('interface.update',lan['name'],{'ipv4_dhcp':True})
            api.call('interface.create',dict(name=BRIDGE,type='BRIDGE',description=APP,
                     bridge_members=[],stp=False,aliases=[dict(type='INET',address=GATEWAY,netmask=30)]))
            api.call('interface.commit',dict(rollback=True,checkin_timeout=90))
            for _ in range(25):
                rows={row['name']:row for row in api.call('interface.query')}
                br=rows.get(BRIDGE,{})
                # No guest NIC exists yet. Require administrative UP and the
                # private address here. Only the physical LAN needs carrier.
                if lan_status(rows.get(lan['name'],{}),host)!=status:
                    problem='original network adapter or address'
                elif not ready_bridge(br):
                    problem='private bridge or its address'
                elif not before<=routes(api):
                    problem='router connection'
                elif not dns<=dns_active(api):
                    problem='DNS settings'
                elif BRIDGE not in api.call('vm.device.nic_attach_choices'):
                    problem='private bridge availability for the VM'
                else:
                    break
                time.sleep(1)
            else:
                raise Stop(f'TrueNAS did not confirm the {problem}. Reverting the private link.')
            need((api.call('interface.checkin_waiting') or 0)>3,'The TrueNAS network check timed out.')
            api.call('interface.checkin')
        except BaseException:
            if api.call('interface.has_pending_changes'):
                api.call('interface.rollback')
            raise
    need(BRIDGE in api.call('vm.device.nic_attach_choices'),'Private connection unavailable.')


def private_file(path,data):
    with open(path,'xb') as f:
        os.fchmod(f.fileno(),0o600)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def seed(host,password,dns=''):
    with tempfile.TemporaryDirectory() as tmp:
        key=Path(tmp)/'key'
        cert=Path(tmp)/'cert'
        sp.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-days','730',
                '-subj','/CN=Xel USB Importer','-addext',f'subjectAltName=IP:{host},IP:127.0.0.1'+(',DNS:'+dns if dns else ''),
                '-keyout',str(key),'-out',str(cert)],check=True,stderr=sp.DEVNULL)
        return {'schema':1,'host':host,'password':password,'server.key':key.read_text(),
                'server.pem':cert.read_text(),'ca.pem':cert.read_text()}


def seed_bytes(cfg):
    raw=json.dumps(cfg).encode()
    need(len(raw)<65536,'Configuration too large.')
    return raw.ljust(1024*1024,b'\0')


def healthy(cfg,via_portal=False,seconds=210):
    ctx=ssl.create_default_context(cadata=cfg['ca.pem'])
    end=time.monotonic()+seconds
    ip=cfg.get('address',cfg['host']) if via_portal else PRIVATE
    while time.monotonic()<end:
        try:
            with socket.create_connection((ip,8765),timeout=4) as raw:
                with ctx.wrap_socket(raw,server_hostname=cfg['host']) as client:
                    client.sendall(('GET / HTTP/1.1\r\nHost: '+(ip if via_portal else cfg['host'])+':8765\r\nConnection: close\r\n\r\n').encode())
                    if client.recv(128).startswith((b'HTTP/1.1 2',b'HTTP/1.1 3')):
                        return True
        except OSError:
            pass
        time.sleep(3)
    return False


def copy_sparse(src,dst):
    import errno
    with open(src,'rb',buffering=0) as r,open(dst,'xb') as w:
        os.fchmod(w.fileno(),0o600)
        size=os.fstat(r.fileno()).st_size
        at=0
        while at<size:
            try:
                at=os.lseek(r.fileno(),at,os.SEEK_DATA)
            except OSError as e:
                if e.errno==errno.ENXIO:break
                raise
            end=min(os.lseek(r.fileno(),at,os.SEEK_HOLE),size)
            r.seek(at)
            w.seek(at)
            while at<end:
                data=r.read(min(end-at,1024*1024))
                need(data,'State could not be copied.')
                w.write(data)
                at+=len(data)
        w.truncate(size)
        w.flush()
        os.fsync(w.fileno())


def disk(path):
    return {'dtype':'RAW','type':'VIRTIO','path':str(path),'exists':True,'size':path.stat().st_size}


def devices(folder,card):
    return [disk(folder/name) for name in ('system.raw','state.raw','seed.raw')]+[
        dict(dtype='NIC',type='VIRTIO',nic_attach=BRIDGE),dict(dtype='PCI',pptdev=card)]


def compose(base,host,version=None,keys=None,lan=None):
    context=base/version/'portal-build' if version else base/'portal'
    spec={'x-portals':[dict(name='Xel USB Importer',scheme='https',host=host,port=8765,path='/xel/')],
            'services':{'portal':{
                'build':{'context':str(context)},'pull_policy':'build','restart':'unless-stopped',
                'user':'10001:10001','read_only':True,'cap_drop':['ALL'],
                'security_opt':['no-new-privileges:true'],'pids_limit':64,
                'environment':{'HOST_IP':host},
                'ports':[host+':8765:8765'],
                'volumes':[{'type':'bind','source':str((base/keys if keys else base)/'keys'),'target':'/keys','read_only':True}]}}}

    if lan:
        spec['x-portals'][0]['host']=lan['dns'] or '0.0.0.0'
        portal=spec['services']['portal']
        del portal['ports']
        portal['network_mode']='host'
        portal['environment'].update(LAN_INTERFACE=lan['name'],LAN_MAC=lan['mac'],LAN_DNS=lan['dns'])
    return spec


def one(items,msg):
    need(len(items)==1,msg)
    return items[0]


def storage_flags(cfg,r):
    if r.get('quotas'):cfg['quotas']=r['quotas']
    else:cfg.pop('quotas',None)
    for entry in [cfg,*cfg.get('extra',[])]:
        if entry.get('share') in r.get('offline',[]):entry['offline']=True
        else:entry.pop('offline',None)


def save(base,info):
    safe_directory(base)
    tmp=base/('pending-'+secrets.token_hex(8))
    private_file(tmp,json.dumps(info,sort_keys=True).encode())
    tmp.replace(base/'receipt.json')
    mirror=base/('pending-'+secrets.token_hex(8))
    private_file(mirror,json.dumps(info,sort_keys=True).encode())
    mirror.replace(base/'receipt.backup.json')
    fd=os.open(base,os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)


def read_seed(folder):
    with open(folder/'seed.raw','rb') as f:
        return json.loads(f.read(65536).rstrip(b'\0'))


def private_location(api,path):
    for share in api.call('sharing.smb.query'):
        location=Path(share['path'])
        need(not (location==path or location in path.parents or path in location.parents),
             'An SMB share overlaps the private Xel folder. Keep the application separate.')


def new_dataset(api,name,**options):
    private_location(api,MNT/name)
    r=api.call('pool.dataset.create',dict(name=name,type='FILESYSTEM',acltype='POSIX',**options))
    path=MNT/name
    need(r['id']==name and r['mountpoint']==str(path),'Unexpected dataset location.')
    safe_directory(path)
    return path


def require_pool(api,pool):
    need(re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]*',pool or '') and pool not in ('boot-pool','freenas-boot'),
         'Choose a TrueNAS Apps pool first. Xel never formats a disk.')
    one([x for x in api.call('pool.query') if x['name']==pool and x['status']=='ONLINE'],
        'Storage pool must be online.')
    return pool


class Manager:
    def __init__(self,api,payload,report=print):
        self.api=api
        self.call=api.call
        self.payload=payload
        self.report=report

    def vms(self):
        return [v for v in self.call('vm.query') if v['name']==VM]

    def apps(self):
        return [a for a in self.call('app.query') if a['id']==APP]

    def locate(self):
        need(re.fullmatch(r'TrueNAS-25\.10(?:\.\d+)*',self.call('system.version')),
             'This package supports TrueNAS 25.10 only.')
        pool=require_pool(self.api,self.call('docker.config')['pool'])
        self.pool=pool
        self.base=MNT/pool/APP
        private_location(self.api,self.base)
        if not self.base.exists():
            need(not self.base.is_symlink() and not self.apps() and not self.vms(),
                 'An existing installation needs review. No resources were adopted.')
            return None
        safe_directory(self.base)
        path=self.base/'receipt.json'
        if not path.exists() and not path.is_symlink():
            path=self.base/'receipt.backup.json'
        need(path.is_file() and not path.is_symlink() and not path.stat().st_mode & 0o077,
             'Existing folder has no private Xel receipt. Kept untouched.')
        rec=json.loads(path.read_text())
        need(rec.get('schema')==1 and rec['pool']==self.pool and re.fullmatch('[0-9a-f]{32}',rec['id']),
             'Installation receipt mismatch.')
        for key in ('current','previous','pending','restore','keys'):
            if rec.get(key):
                need(re.fullmatch('v[0-9a-f]{12}',rec[key]),'Invalid version directory.')
                safe_directory(self.base/rec[key])
        if rec.get('state'):need(re.fullmatch(r'state-[0-9a-f]{16}',rec['state']),'State path changed.')
        if rec.get('tls_version'):need(re.fullmatch(r'v[0-9a-f]{12}',rec['tls_version']),'TLS path changed.')
        return rec

    def preflight(self):
        r=self.locate()
        host,self.lan,_,exists=network(self.api,(r or {}).get('lan'))
        need(r or not exists,'A bridge named br238 already exists. It was left alone.')
        card=pci(self.api,bool(r))
        need(not any(d['attributes'].get('pptdev')==card and d.get('vm')!=(r or {}).get('vm')
                     for d in self.call('vm.device.query')),'Another VM already has the USB controller.')
        if not r:
            with socket.socket() as test:
                try:test.bind((host,8765))
                except OSError:raise Stop('Port 8765 is already in use. No services were replaced.')
        if r:
            need(r['card']==card,'USB hardware changed. Review before resuming.')
            if not r.get('lan') or r.get('fixed_version')==r.get('current',''):
                need(host==r['host'],'Update the older fixed-port installation while its original address is active.')
        else:
            self.vm_defaults()
            ds=one(self.call('pool.dataset.query',[['id','=',self.pool]],{'extra':{'retrieve_children':False}}),
                   'Apps storage could not be verified.')
            need(not ds.get('locked'),'Unlock your Apps storage in TrueNAS first.')
            if hasattr(self.payload,'initial_bytes'):
                available=int(ds['available']['parsed'])
                needed=self.payload.initial_bytes()
                need(available>=needed,f'Xel needs {needed:,} bytes to unpack. Apps storage has {available:,} bytes free.')

        return r,host,card

    def folder(self,r):
        return self.base/r['current']

    def owned(self,r):
        vm=one(self.vms(),'Xel virtual machine was not found.')
        need(vm['id']==r['vm'] and vm['uuid']==str(uuid.UUID(hex=r['id']))
             and vm['description']==APP+':'+r['id'],'VM identity has changed.')
        return vm

    def validate(self,r,partial=False):
        vm=self.owned(r)
        expected=devices(self.folder(r),r['card'])
        actual=sorted(vm['devices'],key=lambda x:x['order'])
        need(len(actual)<=len(expected) and (partial or len(actual)==len(expected)),
             'Unexpected devices on the Xel VM.')
        for i,d in enumerate(actual):
            attrs=d['attributes']
            need(d['order']==i+1 and all(attrs.get(k)==v for k,v in expected[i].items()
                if k not in ('size','exists')),'VM device or disk path changed.')
        return vm

    def vm_defaults(self):
        info=self.call('system.info')
        free=self.call('vm.get_available_memory',False)
        memory=min(8192,free//2**20,info['physmem']//2**21)
        cores=min(4,info['cores'])
        need(cores>0 and memory>0,'TrueNAS has no resources available for the VM.')
        return dict(memory=memory,vcpus=1,cores=cores,threads=1)

    def host_capacity(self):
        info=self.call('system.info')
        return [info['cores'],info['physmem']/GIB,info.get('physical_cores')]

    def service(self,r,stop=False):
        if not hasattr(self.payload,'path'):return
        import control
        control.manage(self,r,stop)

    def portal_spec(self,r,version):
        if r.get('method')=='D+':
            import dplus
            return dplus.app_config(self.base,r,version)
        # A previous fixed-port binary must never run with host networking.
        lan=None if version==r.get('fixed_version') else r.get('lan')
        return compose(self.base,r['host'],version,r['keys'],lan)

    def portal_owned(self):
        cfg=self.call('app.config',APP)
        r=self.locate()
        return any(cfg==self.portal_spec(r,r[k])
                   for k in ('current','previous','pending','restore') if r.get(k))

    def portal(self,r):
        spec=self.portal_spec(r,r['current'])
        if not self.apps():
            self.call('app.create',dict(app_name=APP,custom_app=True,custom_compose_config=spec),job=True)
        need(self.portal_owned(),'Unexpected application with the Xel name.')
        if self.call('app.config',APP)!=spec:
            self.call('app.update',APP,dict(custom_compose_config=spec),job=True)
        if self.apps()[0]['state']=='STOPPED':
            self.call('app.start',APP,job=True)

    def prepare_portal(self,folder):
        portal=folder/'portal-build'
        portal.mkdir(mode=0o700)
        (folder/'portal').rename(portal/'portal')
        (portal/'portal').chmod(0o555)
        private_file(portal/'Dockerfile',b'FROM scratch\nCOPY portal /portal\nUSER 10001:10001\nENTRYPOINT ["/portal"]\n')

    def start(self,r):
        vm=self.validate(r)
        need(vm['status']['state'] in ('STOPPED','RUNNING'),'The VM is unavailable.')
        if vm['status']['state']=='STOPPED':
            need(pci(self.api,True)==r['card'],'Controller changed while stopped.')
            self.call('vm.start',vm['id'],{'overcommit':False})
        cfg=read_seed(self.folder(r))
        self.report('Waiting for Xel to start inside its virtual machine')
        need(healthy(cfg),'Guest startup did not pass. Keep original media disconnected.')
        assigned=self.call("vm.device.passthrough_device_choices").get(r["card"],{})
        need(assigned.get("drivers")==["vfio-pci"] and assigned.get("available") is True,
             "TrueNAS could not confirm exclusive assignment of the USB card.")
        self.report('Opening Xel on the local network')
        self.portal(r)
        address=network(self.api,r.get('lan'))[0]
        need(healthy(dict(cfg,address=address),True,60),'Xel opened inside its VM but the TrueNAS portal is unavailable.')
        # Only allow automatic starts after guest identity and HTTPS were tested.
        self.call('vm.update',r['vm'],{'autostart':True})
        r['ready']=True
        save(self.base,r)
        self.service(r)

    def install(self,pool=None):
        r,host,card=self.preflight()
        if r and r.get('ready'):
            self.validate(r)
            need(self.portal_owned(),'The Xel app needs repair.')
            return r
        if not r:
            self.report('Preparing private app storage')
            self.base=new_dataset(self.api,self.pool+'/'+APP)
            token=uuid.uuid4().hex
            os.chmod(self.base,0o711)
            r=dict(schema=1,id=token,pool=self.pool,host=host,card=card,ready=False,lan=self.lan)
            save(self.base,r)
        if 'current' not in r:
            release='v'+secrets.token_hex(6)
            folder=self.base/release
            folder.mkdir(mode=0o711)
            os.chmod(folder,0o711)
            self.payload.unpack(folder)
            cfg=seed(r['host'],secrets.token_urlsafe(21),r.get('lan',{}).get('dns',''))
            cfg.update(card=card,rotate=release,capacity=self.host_capacity())
            if pool:
                self.destination(r,folder,pool,cfg)
            else:
                private_file(folder/'seed.raw',seed_bytes(cfg))
            keys=folder/'keys'
            keys.mkdir()
            os.chmod(keys,0o711)
            for name in ('server.pem','server.key'):
                private_file(keys/name,cfg[name].encode())
                if os.getuid()==0:os.chown(keys/name,10001,10001)
            self.prepare_portal(folder)
            r['current']=release
            r['keys']=release
            save(self.base,r)
        need(not r.get('pending') and not r.get('removed'),'Maintenance needs review.')
        self.report('Checking the private network')
        bridge(self.api,self.lan)
        self.attach(r,lambda:save(self.base,r))
        self.report('Starting Xel and checking secure access')
        self.start(r)
        return r

    def attach(self,r,persist):
        if 'vm' not in r:
            self.report('Preparing the Xel virtual machine')
            candidates=self.vms()
            if candidates:
                vm=one(candidates,'Unexpected VM. Refusing to take it over.')
                need(vm['uuid']==str(uuid.UUID(hex=r['id'])) and vm['description']==APP+':'+r['id']
                     and not vm['devices'] and vm['status']['state']=='STOPPED','VM identity changed.')
            else:
                vm=self.call('vm.create',dict(name=VM,description=APP+':'+r['id'],
                     uuid=str(uuid.UUID(hex=r['id'])),**self.vm_defaults(),
                     cpu_mode='HOST-MODEL',bootloader='UEFI',autostart=False,ensure_display_device=False,
                     time='UTC',shutdown_timeout=180))
            r['vm']=vm['id']
            persist()
        self.report('Connecting Xel storage and the dedicated USB card')
        vm=self.validate(r,partial=True)
        for i,attrs in enumerate(devices(self.folder(r),r["card"])):
            if i>=len(vm['devices']):
                need(vm['status']['state']=='STOPPED','The guest must be stopped before adding hardware.')
                self.call('vm.device.create',dict(vm=r['vm'],order=i+1,attributes=attrs))

    def stop(self,r):
        self.shutdown(r,self.validate(r))

    def shutdown(self,r,vm):
        self.call('vm.update',r['vm'],{'autostart':False})
        try:
            if vm['status']['state']=='RUNNING':
                try:self.call('vm.stop',r['vm'],{'force':False,'force_after_timeout':False},job=True)
                except Exception:
                    if self.owned(r)['status']['state']!='STOPPED':raise
            need(self.owned(r)['status']['state']=='STOPPED','Wait for the Xel VM to shut down, then retry.')
        except Exception as exc:
            if vm.get('autostart') and self.owned(r)['status']['state']=='RUNNING':
                self.call('vm.update',r['vm'],{'autostart':True})
            raise Stop('Xel could not shut down. Finish transfers and retry. Disks unchanged.') from exc

    def switch(self,r,target,*,persist=True):
        # Recovery is only allowed between the two recorded Xel disk sets.
        vm=self.owned(r)
        need(vm['status']['state']=='STOPPED','Only stopped Xel guests can change versions.')
        actual=sorted(vm['devices'],key=lambda x:x['order'])
        need(len(actual)==5,'Unexpected VM layout.')
        for idx,d in enumerate(actual[:3]):
            attrs=d['attributes']
            name=('system.raw','state.raw','seed.raw')[idx]
            need(d['order']==idx+1 and attrs['dtype']=='RAW' and attrs['path'] in
                 {str(self.base/v/name) for v in (r['current'],r['pending'])},'Unrecognized private disk.')
            if attrs['path']!=str(self.base/target/name):
                self.call('vm.device.update',d['id'],{'attributes':disk(self.base/target/name)})
        r['pending']=r['current'] if target!=r['current'] else r['pending']
        r['current']=target
        if persist:save(self.base,r)

    def destination(self,r,folder,pool,cfg=None,*,direct=False):
        require_pool(self.api,pool)
        # A dedicated child dataset can also live on Apps storage.
        primary=r.get('share')
        if cfg is None:cfg=read_seed(self.folder(r))
        name='xel_'+secrets.token_hex(6)
        if not direct:
            service=one([s for s in self.call('service.query') if s['service']=='cifs'],'SMB service missing.')
            need(service['state']=='RUNNING' and service['enable'],'Enable the TrueNAS SMB service before saving files.')
        path=new_dataset(self.api,pool+'/'+name)
        if primary:
            acct=one(self.call('user.query',[['id','=',primary['account']]]),'Xel account missing.')
            need(acct['username']==primary['name'] and not acct['builtin'] and not acct['roles'] and acct['uid']>0,
                 'The import account has changed.')
        else:
            secret=secrets.token_urlsafe(36)
            acct=self.call('user.create',dict(username=name,full_name='Xel USB imports',
                      group_create=True,shell='/usr/sbin/nologin',smb=True,password=secret))
            need(acct['username']==name and acct['uid']>0,'Unexpected SMB user.')
        self.call('filesystem.setperm',dict(path=str(path),uid=acct['uid'],mode='700',
                  options={'stripacl':True}),job=True)
        share={'id':None} if direct else self.call('sharing.smb.create',dict(name=name,path=str(path),browsable=False))
        record=dict(uid=acct['uid'],id=share['id'],account=acct['id'],path=str(path),name=name)
        if primary:
            record['username']=primary['name']
            r['extra']=[*r.get('extra',[]),record]
            cfg.setdefault('extra',[]).append(dict(share=name,username=primary['name'],location=str(path)))
        else:
            r['share']=record
            cfg.update(share=name,secret=secret,location=str(path))
        private_file(folder/'seed.raw',seed_bytes(cfg))

    def disable_share(self,rec):
        if not rec or rec.get('id') is None:return
        if not self.call('sharing.smb.query',[['id','=',rec['id']]]):return
        share=one(self.call('sharing.smb.query',[['id','=',rec['id']]]),'Check the Xel share.')
        account=one(self.call('user.query',[['id','=',rec['account']]]),'Check the Xel account.')
        need(share['name']==rec['name'] and account['username']==rec.get('username',rec['name']) and share['path']==rec['path']
             and not account['builtin'] and not account['roles'],'The SMB configuration changed.')
        self.call('sharing.smb.update',rec['id'],{'enabled':False})
        if 'username' not in rec:self.call('user.update',rec['account'],{'locked':True})

    def restore(self,r,reconcile=False):
        old=r['restore']
        import reinstall
        vm=self.owned(r)
        actual=sorted(vm['devices'],key=lambda x:x['order'])
        desired=devices(self.base/old,r['card'])
        need(old in (r['current'],r['pending']) and len(actual)==len(desired),'Unexpected repair layout.')
        same=True
        for i,(entry,spec) in enumerate(zip(actual,desired)):
            attrs=entry['attributes']
            need(entry['order']==i+1 and all(attrs.get(k)==v for k,v in spec.items()
                 if k not in ('size','exists','path')),'Unexpected device in the Xel VM.')
            if i<3:
                allowed={str(self.base/v/Path(spec['path']).name) for v in (r['current'],r['pending'])}
                need(attrs.get('path') in allowed,'Unexpected Xel disk. Both copies retained.')
                same &= attrs['path']==spec['path']
        if reconcile and not same and r['current']!=old and vm['status']['state']=='RUNNING' and all(
                actual[i]['attributes']['path']==str(self.folder(r)/name)
                for i,name in enumerate(('system.raw','state.raw','seed.raw'))):
            # A completed startup may only have lost its final acknowledgement.
            self.start(r)
            r['previous']=None if r.get('adding') else old
            for k in ('restore','pending','adding'):r.pop(k,None)
            save(self.base,r)
            return
        if not same:
            reinstall.check_idle(self,r)
            self.shutdown(r,vm)
            self.switch(r,old)
        else:
            r['current']=old
        self.validate(r)
        if r.get('adding'):
            self.disable_share(r['extra'].pop() if r.get('extra') else r.pop('share',None))
        self.start(r)
        for k in ('restore','pending','adding'):r.pop(k,None)
        save(self.base,r)

    def maintain(self,action,pool=None):
        r=self.locate()
        if r and r.get('restore') and r.get('pending'):
            self.report('Recovering the interrupted change and keeping your data')
            self.preflight()
            self.restore(r,reconcile=True)
            if action=='repair':return r
        need(r and r.get('ready') and not r.get('pending') and not r.get('removed'),
             'No complete managed installation. Use the standard installer to finish setup.')
        self.validate(r)
        if action=='repair':
            self.preflight()
            self.start(r)
            return r
        need(action in ('remove','update','rollback','destination'),'Unknown operation.')
        need(not self.apps() or self.portal_owned(),'Application identity changed.')
        if action=='destination':
            need(r.get('fixed_version')!=r['current'],'Update the restored fixed-port version before adding a destination.')
        if action=='rollback':
            need(r.get('previous'),'No previous version to restore.')
        if action!='remove':
            _,current_ip,_=self.preflight()
            if action=='rollback' and r.get('fixed_version')==r.get('previous'):
                need(current_ip==r['host'],'The previous portal needs the original server address.')
        import reinstall
        reinstall.check_idle(self,r)
        self.stop(r)
        if action=='remove':
            self.service(r,stop=True)
            for rec in r.get('extra',[]):self.disable_share(rec)
            self.disable_share(r.get('share'))
            if self.apps():
                self.call('app.delete',APP,{'remove_images':False,'remove_ix_volumes':False},job=True)
            self.call('vm.delete',r['vm'],{'zvols':False,'force':False})
            r['removed']=True
            save(self.base,r)
            return r
        old=r['current']
        new=r.get('previous') if action=='rollback' else 'v'+secrets.token_hex(6)
        dest=self.base/new
        try:
            if action=='rollback':
                # Revert software, retaining both catalogs and using current data.
                backup=dest/('retained-'+secrets.token_hex(8)+'.raw')
                temp=dest/('staged-'+secrets.token_hex(8)+'.raw')
                copy_sparse(self.folder(r)/'state.raw',temp)
                os.link(dest/'state.raw',backup)
                temp.replace(dest/'state.raw')
            else:
                dest.mkdir()
                dest.chmod(0o711)
                if action=='update':
                    self.payload.unpack(dest,system_only=True)
                else:
                    copy_sparse(self.folder(r)/'system.raw',dest/'system.raw')
                    copy_sparse(self.folder(r)/'portal-build'/'portal',dest/'portal')
                self.prepare_portal(dest)
                copy_sparse(self.folder(r)/'state.raw',dest/'state.raw')
                cfg=read_seed(self.folder(r))
                storage_flags(cfg,r)
                if action=='update':
                    cfg.pop('pair',None)
                    if r.get('share'):cfg['location']=r['share']['path']
                    cfg.update(card=r['card'],capacity=self.host_capacity(),password=secrets.token_urlsafe(24),
                               rotate=new)
                if action=='destination' or (action=='update' and pool and not r.get('share')):
                    self.destination(r,dest,pool,cfg)
                    r['adding']=True
                else:
                    private_file(dest/'seed.raw',seed_bytes(cfg))
        except Exception:
            self.start(self.locate())
            raise
        if action=='update' and not r.get('lan'):
            # Retain the old certificate, password and fallback port configuration.
            r.update(lan=dict(self.lan,dns=''),fixed_version=old)
        r.update(pending=new,restore=old)
        save(self.base,r)
        try:
            self.switch(r,new)
            self.start(r)
        except Exception as exc:
            self.restore(r)
            raise Stop('Change failed. The previous installation restarted.') from exc
        r['previous']=None if r.get('adding') else old
        for k in ('pending','restore','adding'):r.pop(k,None)
        save(self.base,r)
        return r
