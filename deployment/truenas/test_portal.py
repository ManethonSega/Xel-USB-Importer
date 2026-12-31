"""Exercise the packaged proxy, private HTTPS guest and sign-in across both boots."""
import http.client
import json
import os
from pathlib import Path
import socket
import ssl
import sys
import time
from manager import compose, read_seed

work = Path.cwd()
cfg = read_seed(work)
host = cfg['host']
name = 'xel-test.local'
if sys.argv[1] == 'compose':
    lan = dict(name='xeltest0',mac=Path('/sys/class/net/xeltest0/address').read_text().strip(),dns=name)
    app = compose(work,host,lan=lan)
    assert app['services']['portal']['network_mode']=='host' and 'ports' not in app['services']['portal']
    (work/'test.json').write_text(json.dumps(app))
    sys.exit()

ctx = ssl.create_default_context(cafile='test.pem')
address = sys.argv[2]
def request(path, data=None, authority=name, origin=None, session=None):
    con = http.client.HTTPSConnection(name,8765,context=ctx,timeout=90)
    # Point the same verified name at each test address without relying on DNS in CI.
    con._create_connection=lambda *a,**kw:socket.create_connection((address,8765),timeout=5)
    headers = {'Host':authority+':8765','Origin':origin or 'https://'+authority+':8765',
               'X-Xel-Request':'1','Content-Type':'application/json'}
    if session:headers['Cookie']='foreign=unrelated; '+session
    con.request('POST' if data is not None else 'GET',path, json.dumps(data) if data is not None else None,headers)
    resp = con.getresponse()
    content = resp.read()
    con.close()
    return resp.status,content,resp.getheader('Set-Cookie')

for _ in range(12):
    try:
        status,content,_cookie=request('/xel/ready')
        if (status,content)==(200,b'ready'):break
        print("Waiting for private guest",status)
    except OSError as exc:print("Waiting for portal",type(exc).__name__)
    time.sleep(1)
else:raise RuntimeError('No verified portal response')
assert b'Xel USB Importer' in request('/xel/')[1]
assert request('/xel/',authority='evil.invalid')[0]==421
assert request('/api/login',{},origin='https://evil.invalid')[0]==403
if address!=host:
    assert request('/xel/',authority=host)[0]==421
    bound={line.split()[1] for line in Path('/proc/net/tcp').read_text().splitlines()[1:] if line.split()[3]=='0A'}
    assert socket.inet_aton(host)[::-1].hex().upper()+':223D' not in bound
    assert '00000000:223D' not in bound
for authority in [name,address]:
    assert request('/api/setup',authority=authority)[0]==200
    assert request('/api/pair',dict(key='x'*43),authority)[0]==404
print('PASS: direct local access by name and address without browser pairing',address)

# Exercise the packaged managed UI and real Docker limits over the guest link.
if sys.argv[1]=='login':
    session=None
    assert b'/assets/usb.js' in request('/')[1]
    assert request('/api/usb',session=session)[0]==200
    payload=dict(profile='Custom',cpu=.5,ram_gib=.75,slots=1,priority='high',rate_mib=12)
    status,body,_=request('/api/performance',payload,session=session)
    assert status==200,(status,body[:200])
    for _ in range(35):
        status,body,_=request('/api/performance',session=session)
        result=json.loads(body)
        if result['hard_limits_match']:
            assert result['kernel']['cpu']==.5 and result['kernel']['memory_bytes']==3*2**28
            assert result['requested']['rate_mib']==12 and result['effective_slots']==1
            print('PASS: managed USB home and live CPU, RAM, queue and rate changes verified')
            break
        time.sleep(2)
    else:raise RuntimeError('Guest limits did not match the saved profile')

if sys.argv[1]=='usb':
    session=None
    assert request('/api/usb')[0]==200
    def api(data=None,path='/api/usb'):
        status,body,_=request(path,data,session=session)
        assert status in (200,202),(status,body[:240])
        return json.loads(body)
    api(dict(profile='Custom',cpu=1,ram_gib=1,slots=2,priority='high',rate_mib=None),'/api/performance')
    for _ in range(30):
        state=api()
        devices=state['devices']
        if len(devices)==2 and all(d['eligible'] and d['read_only'] for d in devices):break
        time.sleep(1)
    else:raise RuntimeError(('USB discovery failed',state))
    assert state['free']>0
    if (work/'boot-4.log').exists():
        assert not api(path='/api/images')['images'] and state['method']=='C'
        print('PASS: new C install, authorized archive, two managed USB devices, direct launch')
        sys.exit(0)
    def action(i,name):
        return api(dict(action=name,connection=devices[i]['connection'],parts=[]))
    def completed(job):
        for _ in range(120):
            row=next(r for r in api()['jobs'] if r['job']==job)
            if not row['running']:
                assert 'Verified' in row['stage'],row
                return work/'export'/row['folder']
            time.sleep(1)
        raise TimeoutError(job)
    assert action(0,'browse')['rows']
    assert action(1,'deleted')['rows']
    from installed_ui import capture
    if not (work/'boot-4.log').exists():capture('C',address,'browser')
    entries=api(dict(action='browse',connection=devices[0]['connection'],query='HELLO.TXT'))['rows']
    assert len(entries)==1
    selected=api(dict(action='copy',connection=devices[0]['connection'],selection=[entries[0]['path']]))
    assert next(completed(selected['job']).rglob('HELLO.TXT')).read_bytes().startswith(b'Saved on fixture-')
    copies=[action(i,'copy')['job'] for i in range(2)]
    assert {next(completed(job).rglob('HELLO.TXT')).read_bytes() for job in copies}=={
        b'Saved on fixture-a\n',b'Saved on fixture-b\n'}
    recovered=completed(action(0,'recover')['job'])
    assert any(p.read_bytes().startswith(b'Deleted but still recoverable') for p in recovered.rglob('*') if p.is_file())
    api(dict(profile='Custom',cpu=1,ram_gib=1,slots=2,priority='high',rate_mib=.3),'/api/performance')
    assert api(dict(action='repair'))['connected']
    imaging=api(dict(action='image',connection=devices[1]['connection'],engine='ddrescue'))['job']
    copying=action(0,'copy')['job']
    capture('C',address,'transfer')
    assert next(completed(copying).rglob('HELLO.TXT')).is_file()
    image=completed(imaging)/'disk.img'
    assert (image.parent/'disk.map').is_file()
    assert image.read_bytes() in [Path(k+'.img').read_bytes() for k in 'ab']
    action(1,'release')
    from workflow import saved
    saved(lambda path,**data:api(data or None,path),work/'export',image)
    if not (work/'boot-4.log').exists():capture('C',address,'library')
    print('PASS: emulated four-port controller, parallel verified imports, deleted-file recovery and complete image over encrypted SMB')
