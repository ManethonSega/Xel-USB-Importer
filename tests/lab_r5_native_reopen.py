from test_r5_recovery import *
from xel_importer import raw_fixture
from statistics import median
import hashlib
for method in ['C','D+','Combined']:
 with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XEL_MANAGED_USB='1'), patch.object(usb,'inventory',return_value=[]):
    if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
    base=Path(tmp)
    out=base/'output'
    app=prepare(base,'C' if method=='C' else 'D+')
    data=raw_fixture.whole_disk('fixture-a')
    (out/'sample.img').write_bytes(data)
    def call(action,url='recovery',**args):
        res=c.post('/api/'+url,json=dict(action=action,**args))
        assert res.status_code==200,res.text[:300]
        return res.json()
    def wait():
        for _ in range(600):
            status=call('results',session=session)
            if not status['busy']:return status
            time.sleep(.025)
        raise Exception('timeout')
    with client(app) as c:
        image=register(app)
        start=time.monotonic()
        first=call('browse','usb',image=image,openFirst=True,root='archive',parts=[])
        docs=next(row['path'] for row in first['rows'] if row['path'][-1]=='DOCS')
        hello=call('browse','usb',image=image,parts=docs,root='archive')['rows'][0]['path']
        print(method,'browse ms',round(1000*(time.monotonic()-start),1),hello)
        assert base64.b64decode(call('preview','usb',parts=hello,image=image,root='archive')['content'])==b'Saved on fixture-a\n'
        for mode in ('fast','advanced'):
            session=call('scan',image=image,mode=mode)['session']
            s=wait()
            print(mode,s['methods'],[r['name'] for r in s['entries']])
            lost=next(row for row in s['entries'] if row['name'].endswith('OST.TXT'))
            assert base64.b64decode(call('preview',session=session,entry=lost['id'])['data'])==b'Deleted but still recoverable on fixture-a\n'
        chosen=[lost['id']]
        session=call('save',session=session,name='Test',selected=chosen,query='OST')['session']
    with client(prepare(base,'C' if method=='C' else 'D+')) as c,patch.object(recovery_scan,'advance',side_effect=AssertionError('repeated scan')):
        t=time.monotonic()
        assert call('saved',image=image)['sessions'][0]['session']==session
        assert wait()['selected']==chosen
        print('list and reopen after restart ms',round((time.monotonic()-t)*1000,1))
        call('recover',session=session,selected=chosen,root='archive',parts=[],folder='Saved')
        s=wait()
        assert s['files']==1,s
        assert next((out/'Saved').rglob('*OST.TXT')).read_bytes()==b'Deleted but still recoverable on fixture-a\n'
        assert (out/'sample.img').read_bytes()==data
        print('PASS native',method)
