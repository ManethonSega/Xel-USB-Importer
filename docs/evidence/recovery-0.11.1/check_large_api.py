import time, base64, hashlib
from test_foundation import FoundationTests
from xel_importer.raw_fixture import png
t=FoundationTests()
t.setUp()
try:
    p=t.root/'test.raw'
    with p.open('wb') as f:
        f.seek(16*1024**2-4);f.write(png());f.truncate(132*1024**2)
    def digest():
        with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    original=digest()
    t.login()
    def post(path,body={}):
        r=t.post('/api/'+path,body);assert r.status_code<300,r.text;return r.json()
    def done(k):
        for _ in range(500):
            r=t.client.get('/api/archive-jobs/'+k).json()
            if r['state']=='completed':return r
            assert r['state'] in ('queued','running'),r
            time.sleep(.025)
        raise TimeoutError
    start=post('images/register-job',dict(root='demo',filename=p.name,label='Image'))
    done(start['job']);url='images/'+start['image']+'/'
    assert t.client.post('/api/'+url+'search/start',json={}).status_code==403
    state=post(url+'search/start')
    while state['running']:
        time.sleep(.05);state=post(url+'search/status')
    assert state['offset']==p.stat().st_size and len(state['entries'])==1,state
    e=state['entries'][0]
    assert base64.b64decode(post(url+'preview',dict(mode='carve',entry=e['id']))['data'])==png()
    report=done(post(url+'recover',dict(mode='carve',selection=[e['id']],name='Selected',root='demo',free_only=False))['job'])
    assert (t.root/'Selected'/e['path'][0]).read_bytes()==png() and digest()==original
    assert t.client.get('/api/images').json()['images'][0]['scan_updated']
    post('logout')
    assert t.post('/api/'+url+'search/status',{}).status_code==401
    print('PASS: authenticated API, 132 MiB registered raw image, cross-checkpoint PNG, preview and queued recovery byte equality, unchanged source, denied missing CSRF and signed-out search.')
finally:t.doCleanups()
