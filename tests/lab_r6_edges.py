"""Exercise real registered images, signature search, last byte and whole-file export."""
import base64,hashlib,os,time,tempfile
from pathlib import Path
from unittest.mock import patch
from test_r5_recovery import prepare,client,register,usb


def exercise(method,threshold):
    with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[])):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        unit=1024**2
        sizes=[threshold*unit+i for i in (-1,1)]
        if threshold==4096:
            sizes=[threshold*unit+4097]
        expected={}
        head=b'%PDF-1.6\n'
        end=b'\n%%EOF'
        with img.open('wb') as f:
            for n in sizes:
                block=bytes([65+int(n>threshold*unit)])*unit
                h=hashlib.sha256(head)
                f.write(head)
                left=n-len(head)-len(end)
                while left:
                    buf=block[:left]
                    f.write(buf)
                    h.update(buf)
                    left-=len(buf)
                f.write(end)
                h.update(end)
                expected[n]=h.hexdigest()
                f.write(bytes(-f.tell()%512))
        if threshold==4096:
            assert img.stat().st_blocks*512>=sizes[0]
        with client(app):
            key=register(app)
            dispatch=app.state.recovery.request
            session=dispatch(dict(action='scan',mode='signature',image=key))['session']
            def call(action,**args):
                return dispatch(dict(action=action,session=session,**args))
            def wait():
                limit=time.monotonic()+1200
                while (r:=call('results'))['busy']:
                    assert time.monotonic()<limit
                    time.sleep(.15)
                return r
            r=wait()
            assert sorted(e['size'] for e in r['entries'])==sizes, str(r)[:480]
            for e in r['entries']:
                assert base64.b64decode(call('preview',entry=e['id'],offset=e['size']-1)['data'])==end[-1:]
            call('recover',selected=[e['id'] for e in r['entries']],root='archive',parts=[],folder='Export')
            r=wait()
            files=list((root/'output/Export').rglob('*.pdf'))
            assert len(files)==len(sizes),r.get('error')
            for p in files:
                with p.open('rb') as f:
                    assert hashlib.file_digest(f,'sha256').hexdigest()==expected[p.stat().st_size]
            print('PASS',method,'last byte and full export',expected,flush=True)


if __name__=='__main__':
    for n in ((4096,) if os.getenv('R6_OVER_4G') else (16,128,256,1025)):
        for method in ('C','D+','Combined'):exercise(method,n)
