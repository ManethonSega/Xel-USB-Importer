"""Packaged D+ web worker and helper with two generated hotplug disks on hosted CI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess as sp
import sys
import tempfile
import threading
import time
import urllib.request
from types import SimpleNamespace
import zipfile

assert os.geteuid()==0 and os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and not Path('/etc/truenas').exists()
combined='--combined' in sys.argv
artifact=Path('package/Xel-USB-Importer.pyz').resolve()
sys.path.insert(0,str(artifact))
import manager, payload, dplus, usb_service as usb
from workflow import disk
def run(*a,**kw):
    sp.run(a,check=True,**kw)

with tempfile.TemporaryDirectory() as work:
    base=Path(work)
    version='v123456789abc'
    folder=dplus.prepare(SimpleNamespace(base=base,payload=payload.Payload(artifact),
        prepare_portal=lambda folder:manager.Manager.prepare_portal(None,folder)),version)
    run('docker','build','-t','xel-offline-dplus',str(folder/'image'))
    if not combined:
        # The same packaged web worker handles saved images in all three modes.
        # Replay against its real staging policy, without host devices or mounts.
        import base64,zlib
        fs=base/'scratch.ext4'
        run('mkfs.ext4','-q','-F','-b','4096','-O','^orphan_file',str(fs),'16M')
        note=base/'legacy.txt'
        note.write_bytes(b'This document belongs to a generated test fixture only.\n')
        run('debugfs','-w','-R','write legacy.txt /deleted.txt',str(fs),cwd=base)
        run('debugfs','-w','-R','rm /deleted.txt',str(fs),cwd=base)
        encoded=base64.b64encode(zlib.compress(fs.read_bytes()))
        script=b'EXT4_DATA='+repr(encoded).encode()+b'\n'+Path('tests/lab_r5_packaged.py').read_bytes()
        cfg=dplus.app_config(base,dict(host='192.168.10.5',keys=version,lan=dict(name='lab',mac='00',dns=''),
            capacity=[os.cpu_count(),4],limits=[2,2]),version)['services']['web']
        args=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL',
              '--security-opt','no-new-privileges','-i','--entrypoint','python']
        for mount in cfg['tmpfs']:args.extend(['--tmpfs',mount])
        for k,v in cfg['environment'].items():args.extend(['-e',k+'='+v])
        run(*args,'xel-offline-dplus','-',input=script)
    keys=folder/'keys'
    keys.mkdir()
    cfg=manager.read_seed(Path('out')) if combined else manager.seed('192.168.10.5','unused')
    for k in ('server.pem','server.key'):
        (keys/k).write_text(cfg[k])
    for name in ('app-state','usb'):(base/name).mkdir()
    (base/'app-state').chmod(0o700)
    run('chown','-R','10001:10001',str(base/'app-state'),str(keys))
    r=dict(host=cfg['host'],keys=version,lan=dict(name='lab',mac='00',dns=''),capacity=[os.cpu_count(),4],limits=[1,1])
    mac='02:58:45:4c:05:01'
    identity=Path('/sys/class/net/xeltest0/address')
    if not combined:
        # Measure the former create/up/address/read sequence on this runner.
        # A dispatcher can still be applying the dummy link's persistent MAC.
        changes=0
        for _ in range(8):
            run('ip','link','add','xeltest0','type','dummy')
            try:
                run('ip','link','set','xeltest0','up')
                run('ip','addr','add',r['host']+'/24','dev','xeltest0')
                early=identity.read_text().strip()
                run('udevadm','settle','--timeout=10')
                changes+=early!=identity.read_text().strip()
            finally:run('ip','link','del','xeltest0')
        print('Former D+ fixture changed identity after capture:',changes,'of 8',flush=True)
        run('ip','link','add','xeltest0','address',mac,'type','dummy')
        run('udevadm','settle','--timeout=10')
    assert identity.read_text().strip()==mac
    run('ip','link','set','xeltest0','up')
    run('ip','addr','add',r['host']+'/24','dev','xeltest0')
    r['lan'].update(name='xeltest0',mac=mac)
    if combined:
        import card_link
        assert card_link.ready(keys,r['host'],45)
        r.update(combined=True,capacity=[os.cpu_count(),os.sysconf('SC_PHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')/2**30],reader=dict(allocation=[2,4]))
        threading.Thread(target=card_link.serve_local,args=(base/'usb',keys,r['host'],10001),daemon=True).start()
    spec=dplus.app_config(base,r,version)
    app=spec['services']['web']
    del app['build']
    app.update(image='xel-offline-dplus',pull_policy='never')
    # A random scratch directory can end in '_' and yield an invalid '_-portal' image.
    compose=['docker','compose','-p',f'xeltest{os.getpid()}','-f',str(base/'spec.json')]
    (base/'spec.json').write_text(json.dumps(spec))
    # Replace just the disk adapter and ZFS mount with local disposable files.
    # The wire server, read bounds, peer checks, app, reader and jobs are packaged.
    raw={}
    class Pool(usb.Inventory):
        def refresh(self):
            with self.lock:
                self.rows={key:(path,dict(model=key,port='usb1/'+key[-1],sector=512,bytes=path.stat().st_size,
                    medium=key,observation=usb.digest(key),connection=key,eligible=True,read_only=True))
                    for key,path in raw.items() if not self.flag.exists()}
    usb.Inventory=Pool
    usb.inspect=lambda node,_:next((row for path,row in pool.rows.values() if path==node),None)
    usb.protected=lambda node:os.open(node,os.O_RDONLY)
    usb.check=lambda fd,node:os.fstat(fd)
    usb.read_only=lambda fd:True
    pool=Pool(base/'usb',lambda:set(raw))
    usb.Inventory=lambda *a:pool
    threading.Thread(target=usb.serve,args=(base/'usb',pool.unused),daemon=True).start()
    def request(path='/api/usb',**data):
        headers={'Host':'192.168.10.5:8765','Origin':'https://192.168.10.5:8765','X-Xel-Request':'1','Content-Type':'application/json'}
        req=urllib.request.Request('https://127.0.0.1:18765'+path,json.dumps(data).encode() if data else None,headers)
        with urllib.request.urlopen(req,timeout=10,context=ssl.create_default_context(cadata=cfg['server.pem'])) as res:
            return json.load(res)
    def ready(enabled=True):
        # Distinguish a missing helper from a missing portal or a failed TLS relay.
        end=time.monotonic()+60
        last=None
        while time.monotonic()<end:
            phase='worker API'
            try:
                status=request()
                if status['method']!='D+' or status['enabled']!=enabled or (status['error'] and
                        (enabled or not status['error'].startswith('USB access is off.'))):
                    reason=f"USB helper method={status['method']} enabled={status['enabled']} error={status['error'][:160]}"
                elif identity.read_text().strip()!=mac:
                    raise AssertionError('The disposable network identity changed')
                else:
                    phase='portal TLS and upstream'
                    url='https://'+r['host']+':8765/xel/ready'
                    with urllib.request.urlopen(url,timeout=8,context=ssl.create_default_context(cadata=cfg['server.pem'])) as res:
                        if res.status==200 and res.read(16)==b'ready':
                            print('PASS: worker, USB helper and verified portal HTTPS relay, enabled',enabled,flush=True)
                            return
                        reason='unexpected readiness response'
            except OSError as exc:reason=phase+': '+str(exc)
            if reason!=last:
                print('Waiting for',reason,flush=True)
                last=reason
            time.sleep(1)
        raise AssertionError('Startup failed at '+str(last))
    try:
        # Reproduce stale identity without touching a real network device.
        # Never let the portal bind to the wrong adapter, even while the API works.
        run('ip','link','set','xeltest0','down')
        run('ip','link','set','xeltest0','address','02:58:45:4c:05:02')
        run('ip','link','set','xeltest0','up')
        run('ip','addr','replace',r['host']+'/24','dev','xeltest0')
        run(*compose,'up','-d')
        for _ in range(60):
            try:
                if request()['method']=='D+' and 'adapter identity mismatch' in sp.check_output(
                        [*compose,'logs','portal'],text=True,stderr=sp.STDOUT):
                    break
            except OSError:pass
            time.sleep(.5)
        else:raise AssertionError('Expected healthy worker and a portal waiting for its own adapter')
        with socket.socket() as test:
            test.settimeout(2)
            assert test.connect_ex((r['host'],8765))!=0
        print('PASS: healthy worker while portal refused mismatched adapter',flush=True)
        run('ip','link','set','xeltest0','down')
        run('ip','link','set','xeltest0','address',mac)
        run('ip','link','set','xeltest0','up')
        run('ip','addr','replace',r['host']+'/24','dev','xeltest0')
        ready()
        run(*compose,'exec','-T','web','python','-c',"""from pathlib import Path
from xel_importer.db import Database
root=Path('/var/lib/xel-importer')
target=root/'fixture'
target.mkdir()
with Database(root).connect() as conn:
    st=target.stat()
    conn.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",(str(target),st.st_dev,st.st_ino))
    conn.execute("INSERT INTO root_grants VALUES(1,'archive')")""")
        for letter in 'ab':
            target=base/(letter+'.img')
            target.write_bytes(disk(letter))
            raw[letter*32]=target
        pool.refresh()
        def action(key,name):
            return request(action=name,connection=key*32,parts=[])
        def complete(job):
            for _ in range(150):
                row=next(x for x in request()['jobs'] if x['job']==job['job'])
                if not row['running']:
                    assert 'Verified' in row['stage'],row
                    return base/'app-state'/'fixture'/row['folder']
                time.sleep(.2)
            raise AssertionError(job)
        if combined:
            for _ in range(25):
                state=request()
                if len(state['devices'])==4:break
                time.sleep(.4)
            assert state['combined'] and len(state['devices'])==4,state
            card=next(i for i in state['devices'] if i['provider']=='C')
            assert request(action='browse',connection=card['connection'])['rows']
            assert action('a','browse')['rows']
            from installed_ui import capture
            capture('Combined',r['host'],'sources')
            request('/api/performance',profile='Custom',cpu=1,ram_gib=1,slots=2,priority='normal',rate_mib=2)
            for i,(copy_src,image_src) in enumerate([(card['connection'],'a'*32),('b'*32,card['connection'])]):
                name='Trial folder '+str(i)
                request(action='mkdir',name=name,parts=[])
                job=request(action='image',connection=image_src,parts=[name],folder='',engine='ddrescue' if i else 'xel')
                copy=request(action='copy',connection=copy_src,parts=[])
                assert next(complete(copy).rglob('HELLO.TXT')).read_bytes().startswith(b'Saved on fixture-')
                target=complete(job)/'disk.img'
                both=[j for j in request()['jobs'] if j['job'] in (job['job'],copy['job'])]
                assert len(both)==2 and max(j['began'] for j in both)<min(j['finished'] for j in both),both
                duration=max(j['finished'] for j in both)-min(j['began'] for j in both)
                print('Combined verified payload (rate 2 MiB/s)',round(sum(j['done'] for j in both)/1e6/duration,3),'MB/s in',round(duration,3),'seconds')
                assert target.parent.name==name and target.read_bytes() in [disk('a'),disk('b')]
                assert (target.parent/'disk.map').is_file()
                print('PASS: Combined concurrent verified file copy and blank-folder imaging, card', 'image' if i else 'copy')
            raw.clear()
            pool.refresh()
            assert {d['provider'] for d in request()['devices']}=={'C'}
            request(action='release',connection=card['connection'])
            assert request('/api/images')['images'][0]['status']=='registered'
            run(*compose,'up','-d','--force-recreate')
            ready()
            assert request()['combined'] and len(request()['jobs'])==4
            print('PASS: Combined reload, guest reader over private link and simulated standard ports')
            sys.exit(0)
        assert len(request()['devices'])==2 and action('a','browse')['rows']
        from installed_ui import capture
        capture('D+',r['host'],'browser')
        selected=request(action='browse',connection='a'*32,query='HELLO.TXT')['rows']
        assert len(selected)==1
        copied=request(action='copy',connection='a'*32,selection=[selected[0]['path']])
        assert next(complete(copied).rglob('HELLO.TXT')).read_bytes()==b'Saved on fixture-a\n'
        copies=[action(k,'copy') for k in 'ab']
        for k,job in zip('ab',copies):
            assert next(complete(job).rglob('HELLO.TXT')).read_bytes()==f'Saved on fixture-{k}\n'.encode()
        assert action('a','deleted')['rows']
        assert any(p.read_bytes().startswith(b'Deleted but still recoverable') for p in complete(action('a','recover')).rglob('*') if p.is_file())
        request('/api/performance',profile='Custom',cpu=1,ram_gib=1,slots=2,priority='normal',rate_mib=.3)
        assert request(action='repair')['connected']
        imaging=request(action='image',connection='b'*32,engine='ddrescue')
        copying=action('a','copy')
        capture('D+',r['host'],'transfer')
        assert next(complete(copying).rglob('HELLO.TXT')).is_file()
        image=complete(imaging)/'disk.img'
        assert (image.parent/'disk.map').is_file()
        assert image.read_bytes()==raw['b'*32].read_bytes()
        raw.clear()
        pool.refresh()
        assert not request()['devices']
        from workflow import saved
        saved(request,base/'app-state'/'fixture',image)
        capture('D+',r['host'],'library')
        request(action='helper',enabled=False)
        run(*compose,'up','-d','--force-recreate')
        ready(False)
        assert not request()['enabled']
        assert request('/api/images')['images'][0]['status']=='registered'
        request(action='helper',enabled=True)
        assert request()['enabled']
        print('PASS: packaged D+ helper and app with emulated drive reads, parallel copy, recovery, verified image and restart.')
    finally:
        run(*compose,'logs','--tail','50')
        run(*compose,'down')
        if not combined:run('ip','link','del','xeltest0')
