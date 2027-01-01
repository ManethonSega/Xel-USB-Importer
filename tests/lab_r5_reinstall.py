"""Generated saved scan through the installer option 6 fixture.

Run with deployment/truenas and tests on PYTHONPATH. TrueNAS operations,
guest disk envelope and identity are simulated. SQLite and data are real.
"""
import base64
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from test_r5_recovery import DATA,prepare,register,client,usb
from test_reinstall import Reinstall


def run(method):
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XEL_MANAGED_USB='1'), patch.object(usb,'inventory',return_value=[]):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        base=Path(tmp)
        mode='C' if method=='C' else 'D+'
        app=prepare(base,mode)
        def post(action,**fields):
            r=c.post('/api/recovery',json=dict(action=action,**fields))
            assert r.status_code==200,r.text[:400]
            return r.json()
        with client(app) as c:
            key=register(app)
            session=post('scan',image=key,mode='signature')['session']
            for _ in range(500):
                if not app.state.recovery.active:break
                time.sleep(.02)
            keys=post('select',session=session)['ids']
            assert len(keys)==1
            post('save',session=session,name='My results',selected=keys,query='.pdf')
        db=Path(app.state.db.path)
        stored=db.read_bytes()
        assert stored.startswith(b'SQLite format')
        state=Reinstall()
        try:
            state.setUp()
            with patch('card_link.ready',return_value=True):
                old=state.retained(mode)
                if method=='Combined':
                    state.launch('7','Combined','SWITCH')
                    old=state.manager.locate()
                def private(receipt):
                    if method=='C':return state.manager.folder(receipt)/'state.raw'
                    return state.manager.base / receipt.get('state','app-state') / 'state.sqlite'
                private(old).write_bytes(stored)
                root=Path(old['share']['path'])
                data={'sample.img':(base/'output'/'sample.img').read_bytes(),'.xel-test.partial':DATA,
                      'disk.map':b'known map bytes', 'Recovered/doc.pdf':DATA}
                for name,payload in data.items():
                    (root/name).parent.mkdir(exist_ok=True)
                    (root/name).write_bytes(payload)
                state.launch('6','REINSTALL')
                latest=state.manager.locate()
                assert latest.get('method','C')==mode and bool(latest.get('combined'))==(method=='Combined')
                assert root==Path(latest['share']['path'])
                assert all((root/name).read_bytes()==payload for name,payload in data.items())
                recovered=private(latest).read_bytes()
                assert recovered==stored
        finally:
            state.doCleanups()
        db.write_bytes(recovered)
        with client(prepare(base,mode)) as c:
            lists=post('saved',image=key)['sessions']
            assert lists[0]['name']=='My results'
            assert post('results',session=session)['selected']==keys
            assert base64.b64decode(post('preview',session=session,entry=keys[0])['data'])==DATA
        print('PASS',method,'option 6 retained SQLite, reopened selection and exact preview, image, partial, map, recovered file',flush=True)

if __name__=='__main__':
    for method in ('C','D+','Combined'):run(method)
