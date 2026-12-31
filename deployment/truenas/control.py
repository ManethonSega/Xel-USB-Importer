"""Private, installation-specific controller. No remote command or credential endpoint."""
import http.client
import copy
import hmac
import tempfile
import json
import math
import os
from pathlib import Path
import socket
import shlex
import ssl
import subprocess
import sys
import threading
import time
import zipfile

import manager as m


def startup(manager,r,command=None):
    """Update just the entry belonging to this installation, including after a lost reply."""
    label=m.APP+':'+r['id']
    def entries():
        return manager.call("initshutdownscript.query",[["comment","=",label]])
    rows=entries()
    for prior in rows:
        m.need(prior['type']=='COMMAND' and prior['when']=='POSTINIT' and
               ('--unit=xel-'+r['id']+' ') in prior['command'] and
               str(manager.base)+'/' in prior['command'],'The Xel startup command changed outside setup.')
    for duplicate in rows[1:]:
        manager.call('initshutdownscript.delete',duplicate['id'])
    if command is None:
        if rows:manager.call('initshutdownscript.delete',rows[0]['id'])
        return
    config=dict(type='COMMAND',when='POSTINIT',enabled=True,timeout=60,command=shlex.join(command),comment=label)
    if rows and all(rows[0].get(k)==v for k,v in config.items()):return
    try:
        if rows:manager.call("initshutdownscript.update",rows[0]['id'],config)
        else:manager.call("initshutdownscript.create",config)
    except Exception:
        if not any(all(row.get(k)==v for k,v in config.items()) for row in entries()):raise


def manage(manager,r,stop=False):
    base=manager.base
    m.safe_directory(base)
    unit='xel-'+r['id']
    def running():
        return subprocess.run(['systemctl','is-active','--quiet',unit],check=False).returncode==0
    if running():
        subprocess.run(['systemctl','stop',unit],check=True)
    if stop:
        startup(manager,r)
        return
    binary=manager.folder(r)/'control.pyz'
    temp=binary.with_name('controller-'+os.urandom(8).hex())
    with zipfile.ZipFile(manager.payload.path) as source,zipfile.ZipFile(temp,'x') as out:
        for name in ('manager.py','dplus.py','usb_service.py','card_link.py','control.py','reinstall.py','transition.py','payload.py'):
            out.writestr(name,source.read(name))
        out.writestr('__main__.py','from control import run\nrun()\n')
    temp.chmod(0o600)
    temp.replace(binary)
    command=['/usr/bin/systemd-run','--unit='+unit,'--collect','--property=Restart=on-failure',
             '--property=RestartSec=5','/usr/bin/python3','-I',str(binary)]
    startup(manager,r,command)
    subprocess.run(command,check=True)
    m.need(running(),'Xel controller did not start.')
    if r.get('method')=='D+':
        for _ in range(60):
            try:
                with socket.socket(socket.AF_UNIX) as s:
                    s.settimeout(1)
                    s.connect(str(base/'usb'/'control.sock'))
                    return
            except OSError:time.sleep(.25)
        raise m.Stop('USB helper failed to start. Choose Check and repair.')


def unused():
    from truenas_api_client import Client
    with Client(call_timeout=10) as api:
        rows=api.call('disk.details',{'type':'UNUSED'})
        if isinstance(rows,dict):rows=rows['unused']
        excluded={disk['name'] for disk in api.call('disk.get_used')}
        excluded.update(api.call('boot.get_disks'))
        return {disk['name'] for disk in rows if not disk.get('pool') and not disk.get('exported_zpool')}-excluded


def status(manager,r,endpoint='performance',snapshot=None):
    cfg=m.read_seed(manager.folder(r))
    ctx=ssl.create_default_context(cadata=cfg['server.pem'])
    target=('127.0.0.1',18765) if r.get('method')=='D+' else (m.PRIVATE,8765)
    with socket.create_connection(target,timeout=4) as raw:
        with ctx.wrap_socket(raw,server_hostname=r['host']) as sock:
            host=r['host']+':8765'
            headers='Host: '+host+'\r\nConnection: close\r\n'
            body=b''
            verb='GET'
            if snapshot is not None:
                verb='POST'
                body=json.dumps(snapshot).encode()
                sig=hmac.digest(cfg['server.key'].encode(),body,'sha256').hex()
                headers+=('Content-Type: application/json\r\nOrigin: https://'+host+
                          '\r\nX-Xel-Request: 1\r\nX-Xel-Inventory: '+sig+'\r\nContent-Length: '+str(len(body))+'\r\n')
            sock.sendall((verb+' /api/'+endpoint+' HTTP/1.1\r\n'+headers+'\r\n').encode()+body)
            reply=http.client.HTTPResponse(sock)
            reply.begin()
            m.need(reply.status==200,'Waiting for the local web service.')
            return json.loads(reply.read(65536))


def resize(manager,r,data):
    if any(data.get(k) for k in ('active_jobs','active_large_previews','active_source_previews')):return
    cpu,ram=(data['requested'][k] for k in ('cpu','ram_gib'))
    if not all(type(v) in (float,int) and math.isfinite(v) and v>0 for v in (cpu,ram)):return
    info=manager.call('system.info')
    reserved=r['reader']['allocation'][1] if r.get('combined') else 0
    if cpu>info['cores'] or (ram+reserved)*m.GIB>info['physmem']:return
    if r.get('method')=='D+':
        if [cpu,ram]==r['limits']:return
        m.need(manager.portal_owned(),'Unexpected app configuration.')
        old=r['limits']
        r['limits']=[cpu,ram]
        try:
            manager.call('app.update',m.APP,dict(custom_compose_config=manager.portal_spec(r,r['current'])),job=True)
            m.need(manager.call('app.config',m.APP)==manager.portal_spec(r,r['current']),'App settings changed.')
            m.save(manager.base,r)
        except Exception:
            r['limits']=old
            manager.call('app.update',m.APP,dict(custom_compose_config=manager.portal_spec(r,r['current'])),job=True)
            raise
        return
    vm=manager.validate(r)
    if vm['status']['state']!='RUNNING':return
    current=vm['cores']*vm['vcpus']*vm['threads']
    actual=data['guest']
    if cpu<=current and ram<=actual['ram_gib']:return
    overhead=max(0,vm['memory']-math.floor(actual['ram_gib']*1024))
    memory=max(vm['memory'],math.ceil(ram*1024)+overhead)
    if (memory-vm['memory'])*2**20>manager.call('vm.get_available_memory',False):return
    old={k:vm[k] for k in ('cores','memory','threads','vcpus')}
    desired=dict(cores=max(current,math.ceil(cpu)),memory=memory,vcpus=1,threads=1)
    if desired==old:return
    manager.stop(r)
    try:
        manager.call('vm.update',r['vm'],desired)
        m.need(all(manager.owned(r)[k]==v for k,v in desired.items()),'VM resize failed')
        manager.start(r)
    except Exception:
        if manager.owned(r)['status']['state']=='RUNNING':manager.stop(r)
        manager.call('vm.update',r['vm'],old)
        manager.start(r)
        raise


def pool_inventory(manager,r):
    import reinstall
    online={p['name']:p for p in manager.call('pool.query')
            if p['name'] not in ('boot-pool','freenas-boot')}
    saved={Path(d['path']).parent.name:d['path'] for d in reinstall.shares(r)}
    return [dict(name=k,status=online.get(k,{}).get('status','OFFLINE'),location=saved.get(k,''),
                 free=online.get(k,{}).get('free'),size=online.get(k,{}).get('size'))
            for k in sorted(online.keys()|saved.keys())]


def replace_seed(folder,cfg):
    draft=folder/('seed-'+os.urandom(8).hex())
    m.private_file(draft,m.seed_bytes(cfg))
    draft.replace(folder/'seed.raw')


def connect_pool(manager,r,pool):
    """Inside the install lock, after the app has reported idle."""
    import reinstall,transition
    m.require_pool(manager.api,pool)
    if not manager.portal_owned():
        stale=dict(r,offline=[*r.get('offline',[]),*[d['name'] for d in r.get('extra',[])
                    if Path(d['path']).parent==m.MNT/pool]])
        m.need(r.get('method')=='D+' and manager.call('app.config',m.APP)==manager.portal_spec(stale,r['current']),
               'Xel configuration changed. Run Check and repair.')
    folder=manager.folder(r)
    original=m.read_seed(folder)
    cfg=copy.deepcopy(original)
    old=copy.deepcopy(r)
    direct=r.get('method')=='D+'
    records=reinstall.shares(r)
    existing=next((d for d in records if Path(d['path']).parent==m.MNT/pool),None)
    previous=manager.portal_spec(r,r['current'])
    # An uncommitted mapping may already exist after a failed restart.
    pending=manager.base/('storage-'+r['id']+'-'+hmac.digest(b'pool',pool.encode(),'sha256').hex()+'.json')
    if not existing and pending.exists():
        plan=json.loads(pending.read_text())
        rec=plan['destination']
        m.need(Path(rec['path']).parent==m.MNT/pool,'Pending destination changed.')
        if r.get('share'):
            m.need(rec['account']==r['share']['account'],'Import account changed. Check storage in setup.')
            r.setdefault('extra',[]).append(rec)
        else:
            r['share']=rec
            cfg.update(share=rec['name'],location=rec['path'],secret=plan['secret'])
    elif not existing:
        with tempfile.TemporaryDirectory(dir=manager.base) as stage:
            manager.destination(r,Path(stage),pool,cfg,direct=direct)
        rec=reinstall.shares(r)[-1]
        m.private_file(pending,json.dumps(dict(destination=rec,secret=cfg['secret'])).encode())
    # Restore a missing runtime descriptor only from the private receipt.
    if r.get('extra'):
        by_name={it['share']:it for it in cfg.get('extra',[])}
        cfg['extra']=[by_name.get(it['name'],dict(share=it['name'],location=it['path'],
                      username=r['share']['name'])) for it in r['extra']]
    if direct:
        r.update(dataset=str(Path(r['share']['path']).relative_to(m.MNT)),
                 web_uid=r['share'].get('uid',r.get('web_uid',10001)))
    if not direct:manager.stop(r)
    try:
        reinstall.restore_storage(manager,r,cfg)
        wanted=next(d for d in reinstall.shares(r) if Path(d['path']).parent==m.MNT/pool)
        m.need(wanted['name'] not in r.get('offline',[]),'The saved dataset is offline or locked.')
        if direct:
            uid=r['web_uid']
            if uid!=old.get('web_uid',10001):
                manager.call('app.stop',m.APP,job=True)
                r['state']='state-'+os.urandom(8).hex()
                transition.take_state(manager.base/old.get('state','app-state'),manager.base/r['state'],uid)
                ver='v'+os.urandom(6).hex()
                keys=manager.base/ver/'web-keys'
                keys.mkdir(parents=True)
                keys.parent.chmod(0o711)
                os.chown(keys,uid,10001)
                for name in ('server.pem','server.key'):
                    m.private_file(keys/name,cfg[name].encode())
                    os.chown(keys/name,uid,10001)
                r['tls_version']=ver
            replace_seed(folder,cfg)
            spec=manager.portal_spec(r,r['current'])
            manager.call('app.update',m.APP,dict(custom_compose_config=spec),job=True)
            m.need(manager.call('app.config',m.APP)==spec,'Storage settings were not applied.')
            if manager.apps()[0]['state']=='STOPPED':manager.call('app.start',m.APP,job=True)
            address=m.network(manager.api,r.get('lan'),dplus=True)[0]
            m.need(m.healthy(dict(cfg,address=address),True,120),'The app did not return after connecting storage.')
            m.save(manager.base,r)
        else:
            replace_seed(folder,cfg)
            manager.start(r)
        m.need(wanted['path'] in status(manager,r,'storage-access')['writable'],
               'Xel cannot write to this destination. Check the dataset and permissions.')
    except Exception:
        if not direct:manager.stop(r)
        replace_seed(folder,original)
        m.save(manager.base,old)
        if direct:
            if manager.call('app.config',m.APP)!=previous:
                manager.call('app.update',m.APP,dict(custom_compose_config=previous),job=True)
            if manager.apps()[0]['state']=='STOPPED':manager.call('app.start',m.APP,job=True)
        else:manager.start(old)
        raise
    pending.unlink(missing_ok=True)


def exchange(manager,r,message):
    return status(manager,r,'storage-sync',dict(pools=pool_inventory(manager,r),message=message,
                  time=int(time.time())))


def run():
    from truenas_api_client import Client
    import usb_service
    base=Path(sys.argv[0]).parent.parent
    m.safe_directory(base)
    original=json.loads((base/'receipt.json').read_text())
    started=time.monotonic()
    message=""
    helper=None
    card=original.get('reader',{}).get('card') if original.get('combined') else None
    def allowed():
        names=unused()
        if not card:return names
        return {name for name in names if all('pci_'+p.name.replace(':','_').replace('.','_')!=card
                for p in (Path('/sys/class/block')/name).resolve().parents)}
    def relay():
        import card_link
        thread=threading.Thread(target=card_link.serve_local,args=(base/'usb',base/original['keys']/'keys',
                       original['host'],original.get('web_uid',10001)),daemon=True)
        thread.start()
        return thread
    bridge=relay() if card else None
    def launch():
        thread=threading.Thread(target=usb_service.serve,args=(base/'usb',allowed,original.get('web_uid',10001)),daemon=True)
        thread.start()
        return thread
    if original.get('method')=='D+':helper=launch()
    while True:
        time.sleep(5)
        try:
            with Client(call_timeout=300) as api:
                manager=m.Manager(api,None,lambda *_:None)
                r=manager.locate()
                if not r or manager.base!=base or r.get('removed') or r['id']!=original['id'] or r.get('current')!=original['current']:return
                if r.get('pending') or not r.get('ready'):continue
                if not manager.apps() and (r.get('method')=='D+' or not manager.vms()):
                    if not r.get('pending') and time.monotonic()-started>120:return
                    continue
                if original.get('method')=='D+' and (helper is None or not helper.is_alive()):
                    helper=launch()
                if card and not bridge.is_alive():bridge=relay()
                data=status(manager,r)
                request=exchange(manager,r,message)
                if request and 'pool' in request:
                    message='Waiting for current work to finish before reconnecting storage.'
                    with socket.socket(socket.AF_UNIX) as lock:
                        lock.bind(b'\x00xel-truenas-install')
                        if manager.locate()!=r:continue
                        fresh=status(manager,r)
                        if any(fresh.get(k) for k in ('active_jobs','active_large_previews','active_source_previews')):continue
                        pool=request['pool']
                        if not exchange(manager,r,'Connecting '+pool+'. Xel may restart.').get('pool')==pool:continue
                        try:
                            connect_pool(manager,r,pool)
                            message='Storage refreshed. Check destination access below.'
                            status(manager,r,'storage-sync',dict(pools=pool_inventory(manager,r),message=message,
                                   time=int(time.time()),finished=request['id']))
                            if r.get('web_uid',10001)!=original.get('web_uid',10001):
                                sys.exit(1)  # Restart the D+ helper under the new account.
                        except Exception as exc:
                            message=str(exc) if isinstance(exc,m.Stop) else 'Could not connect storage. Check pool status and Xel permissions.'
                            status(manager,r,'storage-sync',dict(pools=pool_inventory(manager,r),message=message,
                                   time=int(time.time()),finished=request['id']))
                            raise
                    continue
                if data.get('pending'):
                    with socket.socket(socket.AF_UNIX) as lock:
                        lock.bind(b'\x00xel-truenas-install')
                        if manager.locate()==r:resize(manager,r,status(manager,r))
        except Exception as exc:
            print('Xel management pending',type(exc).__name__,flush=True)
