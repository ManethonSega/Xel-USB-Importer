"""Exercise the packaged proxy, private HTTPS guest and sign-in across both boots."""
import http.client
import json
from pathlib import Path
import ssl
import sys
import time
from manager import compose, read_seed

work = Path.cwd()
cfg = read_seed(work)
host = cfg['host']
if sys.argv[1] == 'compose':
    app = compose(work,host)
    portal = app['services']['portal']
    portal['ports'] = ['127.0.0.1:18765:8765']
    # The gateway on this disposable Docker network forwards only the guest port.
    app['networks'] = {'default':{'external':True, 'name':'xel-ci'}}
    (work/'test.json').write_text(json.dumps(app))
    sys.exit()

ctx = ssl.create_default_context(cafile='test.pem')
def request(path, data=None):
    con = http.client.HTTPSConnection('127.0.0.1',18765,context=ctx,timeout=10)
    headers = {'Host':host+':8765','Origin':'https://'+host+':8765',
               'X-Xel-Request':'1','Content-Type':'application/json'}
    con.request('POST' if data else 'GET',path, json.dumps(data) if data else None,headers)
    resp = con.getresponse()
    content = resp.read()
    con.close()
    return resp.status,content,resp.getheader('Set-Cookie')

for _ in range(25):
    try:
        if request('/xel/ready')[:2] == (200,b'ready'):break
    except OSError:pass
    time.sleep(1)
else:raise RuntimeError('No verified portal response')
assert b'Xel USB Importer' in request('/xel/')[1]
status,_,cookie = request('/api/login',{'username':'xel','password':cfg['password']})
assert status == 200 and cookie and 'secure' in cookie.lower(),status
print('PASS: packaged portal, TLS verification, Xel login and secure session')
