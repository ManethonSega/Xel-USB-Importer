"""Xel USB Importer, launched on the NAS from an administrator's web shell."""
import argparse
import hashlib
import os
import ssl
import sys
import zipfile
import json

from manager import Manager, Stop, need, read_seed, network
from payload import Payload


def heading(text):
    print('\n  Xel USB Importer   /   TrueNAS 25.10\n  '+text+'\n')


def summary(api,r):
    lan=r.get('lan')
    if not lan or r.get('fixed_version')==r['current']:
        return f"https://{r['host']}:8765/xel/"
    try:
        address=network(api,lan,dplus=r.get('method')=='D+')[0]
    except Stop:
        address=None
    links=[f'https://{host}:8765/xel/' for host in (lan['dns'],address) if host]
    return '  or  '.join(links) or 'when your network connection returns.'


def location(api,dplus=False):
    pools=[p['name'] for p in api.call('pool.query') if p['status']=='ONLINE'
           and p['name'] not in ('boot-pool','freenas-boot')]
    if dplus:
        print('  Choose storage for a private Xel folder. No disks are formatted.')
        print('  0  Browse only')
        for i,name in enumerate(pools,1):print(' ',i,' ',name)
        pick=input('  Storage number: ').strip()
        need(pick in map(str,range(len(pools)+1)),'Choose a listed number.')
        return pools[int(pick)-1] if pick!='0' else None
    smb=next((s for s in api.call('service.query') if s['service']=='cifs'),{})
    if not smb:
        print('  File sharing unavailable. Browse only until SMB is available.')
        return None
    if not smb.get('enable') or smb.get('state')!='RUNNING':
        print('  Choosing storage will start SMB file sharing and enable it at boot.')
    print('  Where should Xel save imports? A private folder, hidden SMB share and')
    print('  dedicated file-sharing account will be created. No disks are formatted.')
    print('  0  Browse only')
    for i,name in enumerate(pools,1):print(' ',i,' ',name)
    pick=input('  Storage number: ').strip()
    if pick=='0':return None
    need(pick in map(str,range(1,len(pools)+1)),'Choose a listed number.')
    if not smb.get('enable'):api.call('service.update',smb['id'],{'enable':True})
    if smb.get('state')!='RUNNING':
        need(api.call('service.control','START','cifs',job=True),'SMB could not start.')
    return pools[int(pick)-1]


def run(api,args,payload):
    manager=Manager(api,payload,lambda line:print('  •',line,flush=True))
    heading('Install or update on TrueNAS')
    r=manager.locate()
    if r and (manager.base/'card-change.json').is_file() and not args.check:
        import transition
        print('  Restoring your previous card settings after an interruption.')
        r=transition.recover_reader(manager)
    if r and (manager.base/'transition.json').is_file() and not args.check:
        import transition
        print('  Restoring your previous configuration after an interrupted switch.')
        r=transition.restore(manager,json.loads((manager.base/'transition.json').read_text()))
    if r and (manager.base/'method-change.json').is_file() and not args.check:
        import transition
        r=transition.restore_selection(manager)
    if r and r.get('method')=='D+' and (manager.base/'reinstall.json').is_file() and not args.check:
        marker=manager.base/'reinstall.json'
        data=json.loads(marker.read_text())
        old=data['before']
        need(old['id']==r['id'],'Private reinstall record belongs to a different app.')
        if manager.apps() and api.call('app.config','xel-usb-importer')==manager.portal_spec(old,old['current']):
            import manager as runtime
            runtime.save(manager.base,old)
            r=old
        elif r.get('state')==data['staging'] and not r.get('ready'):
            if manager.apps():
                need(manager.portal_owned(),'Unexpected application. Original files retained.')
                manager.service(r)
                manager.portal(r)
                import manager as runtime
                r['ready']=True
                runtime.save(manager.base,r)
            else:
                import manager as runtime
                runtime.save(manager.base,old)
                r=old
        marker.unlink()
    action='install'
    method=(r or {}).get('method','C')
    if args.check:
        host=network(api,dplus=True)[0] if method=='D+' else manager.preflight()[1]
        print('  Read-only checks passed. Server address:',host)
        print('  No app, VM, permissions or network settings changed.')
        return
    add_card=False
    if not r:
        print('  C   Dedicated USB expansion card (managed VM)')
        print('  D+  Standard USB ports (TrueNAS app and local USB helper)')
        print('  Combined  Both at once (recommended with the dedicated card and standard ports)')
        method=input('  Choose C, D+ or Combined: ').strip().upper()
        need(method in ('C','D+','COMBINED'),'Choose C, D+ or Combined.')
        if method=='COMBINED':
            from manager import pci
            pci(api)
            method='D+'
            add_card=True
    print('  Option','Combined' if add_card or (r or {}).get('combined') else method)
    if add_card:print('  Setup adds a read-only card VM and a private bridge. Network access may pause briefly.')
    print('  Setup registers a local startup service for Xel resources and D+ USB reads.')
    print('  Anyone who can reach the Xel address can read connected files and change settings.')
    import reinstall
    if r and (r.get('ready') or r.get('removed')):
        missing=reinstall.report(manager,r)
        if not missing:print('  Open Xel at',summary(api,r))
        print('  1  Check and repair      2  Add storage')
        print('  3  Update                4  Return to previous version')
        print('  6  Clean reinstall and keep my data')
        print('  5  Remove application     7  Change method    0  Exit')
        action={'1':'repair','2':'destination','3':'update','4':'rollback','5':'remove','6':'reinstall','7':'change'}.get(input('  Choose an option: ').strip())
        if not action:return
    if r and method=='C' and r.get('pending') and r.get('restore') and manager.vms() and action=='change':
        r=manager.maintain('repair')
    if action in ('reinstall','repair') and r and (r.get('ready') or r.get('removed')):
        print('  Keep existing folders, imports, images and history. Reconnect private Xel shares.')
        print('  Finish or pause transfers first. Xel will restart.')
        if action=='reinstall' and input('  Type REINSTALL to continue: ').strip()!='REINSTALL':return
        if method=='C' and r.get('pending') and r.get('restore') and manager.vms():
            r=manager.maintain('repair')
            if action=='reinstall':r=reinstall.rebuild(manager,r)
        elif not missing and action=='repair' and method=='C':
            reinstall.check_idle(manager,r)
            manager.stop(r)
            r=manager.maintain('repair')
        else:
            r=reinstall.rebuild(manager,r)
        print('  Xel started. Open Connected drives to see the current USB status.')
    elif action=='change':
        import transition
        current='COMBINED' if r.get('combined') else method
        print('  Current method:',current)
        print('  C  Dedicated card     D+  Standard ports     Combined  Both at once')
        target=input('  Choose C, D+ or Combined (0 to exit): ').strip().upper()
        if target in ('0',current):return
        need(target in ('C','D+','COMBINED'),'Choose C, D+ or Combined.')
        print('  Xel will restart. Finish or pause transfers and unplug USB drives. Imports stay in place.')
        if target=='COMBINED':print('  The host app will use both sources. The card VM reads over its private bridge.')
        if input('  Type SWITCH to proceed: ').strip()!='SWITCH':return
        r=transition.select(manager,r,target)
    elif method=='D+':
        import dplus
        pool=None
        if action=='destination' or action in ('install','update') and not (r or {}).get('dataset'):
            pool=location(api,dplus=True)
            if action=='destination' and not pool:return
        if action!='repair' and input('  Type '+action.upper()+' to proceed: ').strip()!=action.upper():return
        r=dplus.deploy(manager,r,action,pool)
        if action=='remove':
            print('  Removed the app. Your files are retained.')
            return
    elif action=='install':
        r,host,card=manager.preflight()
        print('  Apps pool:',manager.pool,'  USB card:',card)
        if not (r or {}).get('vm'):
            vm=manager.vm_defaults()
            print(f"  Xel starts with {vm['cores']} virtual CPUs and {vm['memory']} MiB of RAM. You can adjust both in Settings.")
        print('  Xel manages the virtual machine and its private network link.')
        print('  The portal uses host networking and follows address changes on the selected adapter.')
        print('  DHCP stays enabled if in use. Access may pause briefly. Keep the USB card empty.')
        print('  Storage can also be added later.')
        print('  Browser address: https://'+host+':8765/xel/')
        if input('  Type INSTALL to continue: ').strip()!='INSTALL':return
        r=manager.install(None if r else location(api))
    else:
        pool=None
        if action=='destination' or action=='update' and not r.get('share'):
            pool=location(api)
            if action=='destination' and not pool:return
        if action!='repair':
            print('  Finish all transfers. Shut down only when drives have been released.')
            if action=='remove':print('  Remove disconnects Xel. Files and imports are preserved.')
            if input('  Type '+action.upper()+' to proceed: ').strip()!=action.upper():return
        r=manager.maintain(action,pool)
        if action=='remove':
            print('  Removed the app and VM. Private disks and imports are retained.')
            return
    if add_card or r.get('combined') and action in ('reinstall','repair','update'):
        import transition
        r=transition.combined(manager,r,True)
    cfg=read_seed(manager.folder(r))
    if isinstance(payload,Payload):
        import control
        try:
            state=control.status(manager,r,'usb')
            if state.get('connected'):
                print('  USB service connected.' if state.get('enabled') else '  USB remains off in Settings.')
            else:print('  USB needs attention.',state.get('error','Open Settings and choose Repair USB service.'))
        except (OSError,Stop,ValueError):
            print('  USB status unavailable. Open Settings and choose Repair USB service.')
    if action=='install':print('\n  Installation complete.')
    print('\n  Open',summary(api,r))
    print('  Certificate SHA-256:',hashlib.sha256(ssl.PEM_cert_to_DER_cert(cfg['server.pem'])).hexdigest())
    print('  Open TrueNAS > Apps > Xel USB Importer > Web UI. No Xel password is needed.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='check compatibility without changes')
    parser.add_argument('--verify',action='store_true',help='verify installer contents offline')
    args=parser.parse_args()
    payload=Payload(sys.argv[0])
    if args.verify:
        with zipfile.ZipFile(payload.path) as z:
            need(z.testzip() is None,'Corrupt installer.')
            print('Verified installer archive',json.loads(z.read('images.json'))['revision'])
        return
    need(os.geteuid()==0,'Open the TrueNAS administrator shell and run the installer with sudo.')
    try:from truenas_api_client import Client
    except ImportError:raise Stop('Install directly on TrueNAS 25.10. No software is needed on your computer.')
    os.umask(0o077)
    with socket_lock(),Client(call_timeout=300) as api:
        run(api,args,payload)


def socket_lock():
    import socket
    import errno,time,contextlib
    @contextlib.contextmanager
    def acquire():
        with socket.socket(socket.AF_UNIX) as installer,socket.socket(socket.AF_UNIX) as lock:
            try:installer.bind(b'\x00xel-interactive-setup')
            except OSError as exc:
                if exc.errno==errno.EADDRINUSE:raise Stop('Setup is open in another shell. Finish there first.')
                raise Stop('The server could not open the setup lock: '+str(exc.strerror))
            # Earlier controllers held the installation socket during polling.
            # Wait through the poll, without terminating or bypassing a writer.
            waiting=False
            while True:
                try:
                    lock.bind(b'\x00xel-truenas-install')
                    break
                except OSError as exc:
                    if exc.errno!=errno.EADDRINUSE:raise Stop('Setup lock failed: '+str(exc.strerror))
                    if not waiting:print('  Waiting for a previous Xel operation. Ctrl+C cancels this attempt.')
                    waiting=True
                    time.sleep(.15)
            yield
    return acquire()


if __name__=='__main__':
    try:main()
    except Stop as exc:sys.exit('  Setup stopped. '+str(exc))
    except (KeyboardInterrupt,EOFError):sys.exit('  Cancelled. No automatic deletion.')
    except Exception as exc:
        # Never echo API requests, account secrets, private paths or passwords.
        sys.exit('  Setup stopped ('+type(exc).__name__+'). Check the last step and TrueNAS alerts. Keep all Xel folders.')
