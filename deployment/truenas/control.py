"""Private, installation-specific controller. No remote command or credential endpoint."""
import http.client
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
    m.need(len(rows)<=1,'Duplicate Xel startup entries. Check the TrueNAS startup list.')
    if rows:
        prior=rows[0]
        m.need(prior['type']=='COMMAND' and prior['when']=='POSTINIT' and
               ('--unit=xel-'+r['id']+' ') in prior['command'] and
               str(manager.base)+'/' in prior['command'],'The Xel startup command changed outside setup.')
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
        for name in ('manager.py','dplus.py','usb_service.py','control.py'):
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


def status(manager,r,endpoint='performance'):
    cfg=m.read_seed(manager.folder(r))
    ctx=ssl.create_default_context(cadata=cfg['server.pem'])
    target=('127.0.0.1',18765) if r.get('method')=='D+' else (m.PRIVATE,8765)
    with socket.create_connection(target,timeout=4) as raw:
        with ctx.wrap_socket(raw,server_hostname=r['host']) as sock:
            sock.sendall(('GET /api/'+endpoint+' HTTP/1.1\r\nHost: '+r['host']+':8765\r\nConnection: close\r\n\r\n').encode())
            reply=http.client.HTTPResponse(sock)
            reply.begin()
            m.need(reply.status==200,'Waiting for the local web service.')
            return json.loads(reply.read(65536))


def resize(manager,r,data):
    if any(data.get(k) for k in ('active_jobs','active_large_previews','active_source_previews')):return
    cpu,ram=(data['requested'][k] for k in ('cpu','ram_gib'))
    if not all(type(v) in (float,int) and math.isfinite(v) and v>0 for v in (cpu,ram)):return
    info=manager.call('system.info')
    if cpu>info['cores'] or ram*m.GIB>info['physmem']:return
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


def run():
    from truenas_api_client import Client
    import usb_service
    base=Path(sys.argv[0]).parent.parent
    m.safe_directory(base)
    original=json.loads((base/'receipt.json').read_text())
    started=time.monotonic()
    helper=None
    def launch():
        thread=threading.Thread(target=usb_service.serve,args=(base/'usb',unused,original.get('web_uid',10001)),daemon=True)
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
                data=status(manager,r)
                if data.get('pending'):
                    with socket.socket(socket.AF_UNIX) as lock:
                        lock.bind(b'\x00xel-truenas-install')
                        if manager.locate()==r:resize(manager,r,status(manager,r))
        except Exception as exc:
            print('Xel management pending',type(exc).__name__,flush=True)
