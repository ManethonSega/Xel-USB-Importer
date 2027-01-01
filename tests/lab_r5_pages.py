"""Inject parser findings, exercise real aggregation, SQLite paging and export."""
import base64
import hashlib
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from test_r5_recovery import prepare, register, client, usb, DATA
from xel_importer.recovery_workspace import Task, PAGE


def run(method):
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XEL_MANAGED_USB='1'), patch.object(usb,'inventory',return_value=[]):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        base=Path(tmp)
        app=prepare(base,'C' if method=='C' else 'D+')
        payload=base64.b64encode(DATA).decode()
        sha=hashlib.sha256(DATA).hexdigest()
        filenames=['a.jpg','b.mp4','c.wav','d.zip','e.bin']
        def findings(task,reader):
            def entry(i,path):
                return dict(id=str(i),path=path,bytes=len(DATA),note='Fixture')
            entries=[entry(i,['Reports',str(i)+'.pdf']) for i in range(PAGE+1)]
            entries.extend(entry(i+PAGE+1,[name]) for i,name in enumerate(filenames))
            task.store('Deleted record',entries)
            task.store('Signature',[dict(entry('raw',['found.bin']),sha256=sha)])
            assert task.ws.request(dict(action='results',session=task.key))['counts']['Other files']==2
            task.store('Deleted record',[dict(entry('late',['Records','file.pdf']),sha256=sha)])
            for key in ('A','B'):
                task.store('Unearth',[dict(entry(key,[key,'same.pdf']),sha256=sha)],{key:payload})
            task.status.update(complete=True,stage='Search finished')
        with client(app) as c:
            key=register(app)
            def post(action,**fields):
                r=c.post('/api/recovery',json=dict(action=action,**fields))
                assert r.status_code==200,r.text[:400]
                return r.json()
            def wait():
                for _ in range(500):
                    if not app.state.recovery.active:return post('results',session=run)
                    time.sleep(.02)
                raise TimeoutError()
            with patch.object(Task,'search',findings):
                run=post('scan',image=key,mode='advanced')['session']
                result=wait()
                assert not result.get('error'),result.get('error')
            expected={'Pictures':1,'Audio':1,'Video':1,'Other files':1,'Documents':PAGE+4,'Archives':1}
            assert result['counts']==expected and result['total']==sum(expected.values()),result['counts']
            for cat,n in expected.items():
                group=post('results',session=run,category=cat)
                assert group['total']==n and group['counts']==expected
                assert len(post('select',session=run,category=cat)['ids'])==n
            extra=post('results',session=run,page=1,category='Documents')['entries']
            assert len(extra)==4
            assert extra[1]['path']==['Records','file.pdf'] and not extra[1]['generated']
            assert set(extra[1]['methods'])=={'Deleted record','Signature'}
            assert len(post('select',session=run,folder=['Reports'])['ids'])==PAGE+1
            keys=post('select',session=run,query='same.pdf')['ids']
            assert len(keys)==2
            args=dict(session=run,selected=keys,root='archive',parts=[],folder='')
            post('recover',**args)
            done=wait()
            assert done['files']==2 and not done.get('error'),done.get('error')
            post('recover',**args)
            done=wait()
            assert done['files']==0 and len(done['skipped'])==2
            for k in ('A','B'):
                assert (base/'output'/k/'same.pdf').read_bytes()==DATA
            assert (base/'output'/'sample.img').read_bytes()==(b'\0'*(2**20-3)+DATA).ljust(2**21,b'\0')
            print('PASS',method,'six types, two pages, filtered folder, late name, identical bytes at distinct paths, blank output, collision',flush=True)

if __name__=='__main__':
    for method in ('C','D+','Combined'):run(method)
