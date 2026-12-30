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
    con = http.client.HTTPSConnection(name,8765,context=ctx,timeout=10)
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
session_file=work/'test-session'
if sys.argv[1]=='moved':
    assert request('/api/setup',session=session_file.read_text())[0]==200
    session_file.unlink()
    print('PASS: existing browser session survived the address change')
for authority in [name,address]:
    status,_,cookie = request('/api/login',{'username':'xel','password':cfg['password']},authority)
    assert status == 200 and cookie and 'secure' in cookie.lower(),status
    if authority==name and address==host:
        with os.fdopen(os.open(session_file,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:
            f.write(cookie.split(';')[0])
print('PASS: verified name, current address, protected login, origin checks and secure session',address)
