"""First boot and supervised service. Only runs inside the prebuilt guest."""
import json
import os
from pathlib import Path
import subprocess as sp
import time
import ssl
import socket
import signal
import re
import hashlib
import stat

import guest_install
from xel_importer import c_authority

STATE = Path('/var/lib/xel-importer')
JOURNAL = Path('/var/lib/xel-importer-authority')
ETC = Path('/etc/xel-importer')
DATA = Path('/srv/xel')
TLS = Path('/run/xel-tls')
ROOT = Path('/mnt/xel-archive')
PRIVATE = '10.231.79.2'
COMPOSE = ['docker','compose','-p','xel','-f','/run/xel.json']


def run(*args, **kw):
    sp.run(args, check=True, timeout=300, **kw)


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def write(path, content, owner=0, mode=0o600):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(content)
    os.chown(tmp, owner, owner)
    tmp.chmod(mode)
    tmp.replace(path)


def controller():
    cards = [p for p in Path('/sys/bus/pci/devices').iterdir()
             if (p/'vendor').read_text().strip() == '0x1912'
             and (p/'device').read_text().strip() == '0x0014'
             and (p/'class').read_text().startswith('0x0c03')]
    require(len(cards) == 1, 'Expected exactly one Renesas USB controller')
    card = cards[0]
    hubs = [h for h in card.glob('usb*') if re.fullmatch('usb[0-9]+',h.name)]
    require(len(hubs) == 2 and all(int((p/'maxchild').read_text()) == 4 for p in hubs),
            'USB controller firmware or port count needs attention')
    return dict(controller=card.name, ports=sorted(f'{h.name}/{i}' for h in hubs for i in range(1,5)))


def bind_data():
    require(DATA.is_mount() and (DATA/'xel-state-v1').is_file(), 'No Xel state disk')
    for target, uid in ((STATE,10001),(JOURNAL,0)):
        src = DATA/target.name
        if not src.exists():
            require((DATA/'factory').exists(), 'Missing private state')
            src.mkdir(mode=0o700)
            os.chown(src,uid,uid)
        target.mkdir(exist_ok=True)
        if not target.is_mount():
            run('mount','--bind',src,target)
        require(target.samefile(src), 'Wrong state mount')


def mount_share(cfg,root=ROOT):
    if cfg.get('offline'):raise RuntimeError('Import dataset offline')
    name = cfg['share']
    require(re.fullmatch('xel_[a-f0-9]{12}',name), 'Invalid share')
    require(re.fullmatch('[a-zA-Z0-9_-]{32,100}', cfg['secret']), 'Invalid credential')
    source = '//10.231.79.1/' + name
    creds = Path('/run/xel-smb')
    write(creds, 'username='+cfg.get('username',name)+'\npassword='+cfg['secret']+'\n')
    try:
        if not root.is_mount():
            run('mount','-t','cifs',source,root,'-o',
                'credentials=/run/xel-smb,vers=3.1.1,uid=10001,gid=10001,forceuid,forcegid,file_mode=0600,dir_mode=0700,nosuid,nodev,noexec')
    finally:
        creds.unlink(missing_ok=True)
    require(guest_install.mount_source(root) == source,'Wrong archive')
    return source


def budget():
    cores=os.cpu_count() or 1
    gib=os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")/2**30
    return cores,gib


def apply_limits(previous):
    # Untrusted request in the app state volume. Only two numbers, a fixed
    # compose service and guest-specific ceilings. No user arguments or shell.
    try:
        fd=os.open(STATE/'resources.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return previous
    try:
        info=os.fstat(fd)
        if not (stat.S_ISREG(info.st_mode) and info.st_uid==10001 and info.st_nlink==1 and info.st_size<=128):
            return previous
        request=json.loads(os.read(fd,129))
    finally:os.close(fd)
    if type(request) is not list or len(request)!=2:return previous
    if not all(type(v) in (float,int) and 0<v<=cap for v,cap in zip(request,budget())):
        return previous
    if request==previous:return previous
    cid=sp.check_output([*COMPOSE,'ps','-q','web'],timeout=10,text=True).strip()
    if not re.fullmatch('[a-f0-9]{12,64}',cid):return previous
    memory=str(int(request[1]*2**30))
    sp.run(['docker','update','--cpus',str(request[0]),'--memory',memory,
            '--memory-swap',memory,cid],timeout=15,check=True,stdout=sp.DEVNULL)
    return request


def setup(cfg):
    require(c_authority.guest_guard(), 'Automount guard failed')
    bind_data()
    if cfg.get('reader_only'):
        import card_link
        TLS.mkdir(exist_ok=True)
        for name in ('server.pem','server.key'):
            write(TLS/name,cfg[name])
        write(ETC/'c-source-policy.json',json.dumps(controller()),mode=0o644)
        write(ETC/'c-authority-policy.json',json.dumps({
            'purpose':'disposable-guest-qualification','peer_uid':10001,'peer_gid':10001,
            'worker_uid':10002,'worker_gid':10002,'destinations':[]}))
        if (DATA/'factory').exists():
            c_authority.init_state()
            (DATA/'factory').unlink()
        run('systemctl','start','xel-c-authority')
        return card_link.serve_guest()
    bundle = Path('xel-dev-linux-amd64.tar')
    image = guest_install.verify(bundle)
    require(image == Path('image-id').read_text().strip(), 'Image identity mismatch')
    if sp.run(['docker','image','inspect',image],stdout=sp.DEVNULL,stderr=sp.DEVNULL).returncode:
        run('docker','load','-i',bundle)
    require(guest_install.run('docker','inspect','--format','{{.Id}}',image)==image,'Wrong image')
    TLS.mkdir(exist_ok=True)
    TLS.chmod(0o755)
    for name in ('server.pem','server.key','ca.pem'):
        write(TLS/name,cfg[name],10001)
    host = cfg['host']
    origin = f'https://{host}:8765'
    cpu,ram=budget()
    if cfg.get("card"):
        controller()
    try:source = mount_share(cfg) if cfg.get('share') else None
    except (OSError,sp.SubprocessError,RuntimeError):
        print('Archive offline. Continuing with other destinations and USB browsing.',flush=True)
        source=None
    if source:
        conf = guest_install.configuration(image,STATE,TLS,origin,cpu,ram,ROOT,bind_ip=PRIVATE)
        web = conf['services']['web']
        web['volumes'][-1]['target'] = str(ROOT)
    else:
        # Standalone onboarding with no archive, device, grant or writable fallback.
        guest_install.check_tls(TLS,host)
        conf = guest_install.configuration(image,STATE,TLS,'https://127.0.0.1:8765',cpu,ram,lab=True)
        web = conf['services']['web']
        del web['network_mode']
        web['ports']=[PRIVATE+':8765:8765']
        web['command']=['serve','--mode','C','--origin',origin,'--bind','0.0.0.0',
                        '--cert','/tls/server.pem','--key','/tls/server.key']
    tag = 'xel-offline:'+image.split(':')[1]
    run('docker','tag',image,tag)
    web['image']=tag
    web['environment']['XEL_EXPERIMENTAL_UNEARTH']='1'
    write(Path('/run/xel.json'),json.dumps(conf))
    one = COMPOSE+['run','--rm','--no-deps','-T','web']
    if (DATA/'switching').exists():
        c_authority.init_state()
        (DATA/'switching').unlink()
    if (DATA/'factory').exists():
        require(not (STATE/'state.sqlite').exists(), 'Partial initialization. Retain the state.')
        c_authority.init_state()
        run(*one,'init','--username','xel',input=((cfg['password']+'\n')*2).encode())
        (DATA/'factory').unlink()
    require((STATE/'state.sqlite').exists(),'Missing database')
    if cfg.get('card') or cfg.get('rotate'):
        web['environment']['XEL_MANAGED_USB']='1'
        if cfg.get('location'):web['environment']['XEL_LOCATION']=cfg['location']
        if source:web['environment']['XEL_SHARE_SOURCE']=source
        if cfg.get('quotas'):web['environment']['XEL_QUOTAS']=json.dumps(cfg['quotas'])
        if cfg.get('capacity'):
            web['environment']['XEL_HOST_CAPACITY']=json.dumps(cfg['capacity'])
            web['environment']['XEL_VM_BUDGET']=json.dumps([cpu,ram])
    if cfg.get("extra"):
        destinations=[]
        for item in cfg['extra']:
            target=Path('/mnt')/item['share']
            require(re.fullmatch('xel_[a-f0-9]{12}',item['share']), 'Unrecognized import folder')
            target.mkdir(exist_ok=True)
            try:share=mount_share(dict(item,secret=cfg['secret']),target)
            except (OSError,sp.SubprocessError,RuntimeError):
                destinations.append(dict(id=item['share'],location=item['location'],source='//10.231.79.1/'+item['share']))
                continue
            web['volumes'].append(dict(type='bind',source=str(target),target=str(target),read_only=False,bind={'create_host_path':False}))
            destinations.append(dict(id=item['share'],location=item['location'],source=share))
        web['environment']['XEL_EXTRA']=json.dumps(destinations)
    if source or cfg.get('extra'):
        mounts=[line.split() for line in Path('/proc/self/mounts').read_text().splitlines()]
        shares=[fields[3].split(',') for fields in mounts if len(fields)>3 and fields[2]=='cifs'
                and fields[0].startswith('//10.231.79.1/xel_')]
        sealed=sum('seal' in options for options in shares)
        if shares:
            web['environment']['XEL_SMB_STATUS']=(
                'SMB 3.1.1 · Encryption is active on all mounted Xel shares under server policy.' if sealed==len(shares) else
                f'SMB 3.1.1 · Server policy applies. The guest reports encryption on {sealed} of {len(shares)} shares. Other shares have no encryption status.')
    if cfg.get('rotate') and not (DATA/('rotated-'+cfg['rotate'])).exists():
        run(*one,'rotate-managed',input=(cfg['password']+'\n').encode())
        write(DATA/('rotated-'+cfg['rotate']),'done')
    if source:
        if not (DATA/'destination').exists():
            run(*one,'grant-share','--id','archive','--label','Xel imports','--mount',str(ROOT),
                '--source',source,'--user','xel')
            write(DATA/'destination',source)
        require((DATA/'destination').read_text()==source,'Unexpected archive change')
    if cfg.get('card'):
        ports = controller()
        write(ETC/'c-source-policy.json',json.dumps(ports),mode=0o644)
        write(ETC/'c-authority-policy.json',json.dumps({
            'purpose':'disposable-guest-qualification','peer_uid':10001,'peer_gid':10001,
            'worker_uid':10002,'worker_gid':10002,'destinations':[
                dict(id='archive',path=str(ROOT),source=source,operators=[1])] if source else []}))
        # The guest daemon handles the four physical sockets, even before
        # storage is configured. No device or host path enters the web app.
        sp.run(['systemctl','start','xel-c-authority'],check=False)
        for _ in range(30):
            if c_authority.SOCKET.is_socket(): break
            time.sleep(1)
        try:monitor_usb()
        except (OSError,sp.SubprocessError):print('Restarting the USB monitor',flush=True)
        for path in (c_authority.SOCKET.parent,ETC/'c-source-policy.json'):
            web['volumes'].append(dict(type='bind',source=str(path),target=str(path),
                                  read_only=True,bind={'create_host_path':False}))
    write(Path('/run/xel.json'),json.dumps(conf))
    run(*COMPOSE,'up','-d','--pull','never','--no-build','--force-recreate')
    return ssl.create_default_context(cafile=str(TLS/'ca.pem'))


def monitor_usb():
    try:
        status=c_authority.admin_status()
        if status["state"]=="disposable-qualification" or status.get("busy"):
            return
    except (OSError,ValueError,c_authority.SourceDenied):
        # If still starting or serving jobs, leave its monitor to refresh.
        if sp.run(["systemctl","is-active","--quiet","xel-c-authority"]).returncode==0:return
    run("systemctl","restart","xel-c-authority")


def main():
    os.umask(0o077)
    run('systemd-detect-virt','--vm','--quiet')
    with open('/dev/vdc','rb') as f:
        cfg=json.loads(f.read(65536).rstrip(b'\0'))
    require(cfg['schema']==1, 'Invalid seed')
    ctx = setup(cfg)
    applied=None
    # Check verified TLS and the actual HTTP service before declaring readiness.
    failures = 0
    healthy = False
    while True:
        try:
            with socket.create_connection((PRIVATE,8765),timeout=4) as raw:
                with ctx.wrap_socket(raw,server_hostname=cfg['host']) as client:
                    client.sendall(('GET / HTTP/1.1\r\nHost: '+cfg['host']+':8765\r\nConnection: close\r\n\r\n').encode())
                    require(client.recv(100).startswith((b'HTTP/1.1 2',b'HTTP/1.1 3')),'Unexpected web status')
            if cfg.get('card'):
                try:monitor_usb()
                except sp.SubprocessError:print("Retrying USB service",flush=True)
            if not healthy:
                os.sync()
                print('XEL_GUEST_READY', 'archive' if cfg.get('share') else 'setup')
            healthy = True
            failures = 0
        except (OSError, RuntimeError):
            failures += 1
            if failures >= 12: raise
        try:applied=apply_limits(applied)
        except (ValueError,TypeError,OSError,sp.SubprocessError,RecursionError):
            print('Resource change pending. The app shows current limits.',flush=True)
        time.sleep(3)


if __name__ == '__main__':
    signal.signal(signal.SIGTERM,lambda *_: exit(0))
    try:
        main()
    finally:
        if Path('/run/xel.json').exists():
            sp.run([*COMPOSE,'stop','-t','60'],timeout=80)
