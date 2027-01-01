"""Generated multi-block Explorer copy and Advanced recovery export through both job APIs."""
import hashlib
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from test_hybrid_iso import hybrid_iso
from test_r5_recovery import client, prepare, register, usb


def disk():
    # Keep the ISO tree, omit hybrid boot partitions, enlarge the one file.
    header=bytearray(hybrid_iso()[:22*2048])
    header[:16*2048]=bytes(16*2048)
    body=b'%PDF-1.6\n'+b''.join(bytes([65+i])*usb.CHUNK for i in range(10))+b'\n%%EOF'
    def both(at,n):
        header[at:at+8]=n.to_bytes(4,'little')+n.to_bytes(4,'big')
    sectors=(len(header)+len(body)+2047)//2048
    both(16*2048+80,sectors)
    both(header.index(b'HELLO.TXT;1')-33+10,len(body))
    return (bytes(header)+body).ljust(sectors*2048,b'\0'),body


def exercise(mode):
    source,expected=disk()
    with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[]),
          patch.object(usb.performance,'limits',return_value=dict(usb.performance.limits(),
                       cpu=4,affinity=4,memory_bytes=4*2**30,memory_used=0))):
        if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        base=Path(work)
        out=base/'output'
        out.mkdir()
        (out/'sample.img').write_bytes(source)
        app=prepare(base,'C' if mode=='C' else 'D+')
        with app.state.db.connect() as db:
            db.execute('UPDATE performance SET cpu=4')
        with client(app) as c:
            def post(api,action,**kw):
                r=c.post('/api/'+api,json=dict(action=action,**kw))
                assert r.status_code==200,r.text[:300]
                return r.json()
            image=register(app)
            docs=post('usb','browse',image=image,openFirst=True,parts=[])['rows'][0]['path']
            path=post('usb','browse',image=image,parts=docs)['rows'][0]['path']
            post('usb','copy',image=image,selection=[path],folder='Copied',direct=True)
            for _ in range(1000):
                job=c.get('/api/usb').json()['jobs'][0]
                if not job['running']:break
                time.sleep(.05)
            assert job['stage']=='Verified',job['stage']
            assert (out/'Copied'/'HELLO.TXT').read_bytes()==expected
            print('PASS',mode,'Explorer copied',len(expected),'bytes',flush=True)
            session=post('recovery','scan',image=image,mode='advanced')['session']
            def finished():
                for _ in range(1000):
                    status=post('recovery','results',session=session)
                    if not status['busy']:return status
                    time.sleep(.05)
                raise AssertionError('No terminal receipt')
            result=finished()
            entry=next(e for e in result['entries'] if e['name'].endswith('.pdf') and e['size']==len(expected))
            post('recovery','recover',session=session,selected=[entry['id']],root='archive',parts=[],folder='Exported')
            assert finished()['files']==1
            assert next((out/'Exported').rglob('*.pdf')).read_bytes()==expected
            assert (out/'sample.img').read_bytes()==source
            print('PASS',mode,'Advanced export matched, source unchanged',hashlib.sha256(expected).hexdigest(),flush=True)

if __name__=='__main__':
    for mode in ('C','D+','Combined'):exercise(mode)
