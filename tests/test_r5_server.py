"""Client-independent operation using generated, registered disk images."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from test_r5_recovery import prepare, register, client, DATA, usb

class ServerJobs(unittest.TestCase):
    def exercise(self,mode):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XEL_MANAGED_USB='1'), patch.object(usb,'inventory',return_value=[]):
            if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
            app=prepare(Path(tmp),'C' if mode=='C' else 'D+')
            with client(app) as c:
                image=register(app)
                def post(action,**fields):
                    r=c.post('/api/recovery',json=dict(action=action,**fields))
                    self.assertEqual(r.status_code,200,r.text[:300])
                    return r.json()
                scan=dict(mode='advanced',image=image,requestId='a'*32)
                run=post('scan',**scan)['session']
                self.assertEqual(post('scan',**scan)['session'],run)
                def wait():
                    for _ in range(500):
                        state=post('results',session=run)
                        if not state['busy']:return state
                        time.sleep(.02)
                    self.fail('Background worker stalled')
                result=wait()
                self.assertEqual(result['counts']['Documents'],1)
                self.assertEqual(sum(result['counts'].values()),result['total'])
                self.assertEqual(post('results',session=run,category='Audio')['total'],0)
                keys=post('select',session=run,category='Documents')['ids']
                self.assertEqual(len(keys),1)
                post('save',session=run,name='List',selected=keys,category='Documents')
                export=dict(session=run,requestId='b'*32,selected=keys,root='archive',parts=[],folder='Saved')
                job=post('recover',**export)['job']
                self.assertEqual(post('lookup',requestId='b'*32)['job'],job)
                wait()
                post('recover',**export)
                self.assertEqual(wait()['files'],1)
                self.assertEqual(next((Path(tmp)/'output'/'Saved').rglob('*.pdf')).read_bytes(),DATA)
                self.assertEqual(len(post('monitor')['jobs']),2)
                self.assertEqual(post('results',session=run)['category'],'Documents')
                post('recover',**dict(export,requestId='c'*32,folder='Other'))
                wait()
                original=post('results',session=run,job=job)
                self.assertEqual(original['export']['folder'],'Saved')
                self.assertTrue(original['destination'].endswith('/Saved'))
                self.assertIsNone(post('results',session=run)['export'])
    def test_all_modes(self):
        for mode in ('C','D+','Combined'):
            with self.subTest(mode=mode):self.exercise(mode)

    def parallel(self,mode,mixed):
        import threading
        from types import SimpleNamespace
        from xel_importer import recovery_workspace as rw
        from contextlib import contextmanager
        size=2097152
        devices=[dict(connection=str(i)*32,eligible=True,read_only=True,model=f'Disk {i}',
                      sector=512,bytes=size,port=str(i),observation=str(i)*64,medium=str(i),
                      provider=('D+' if i%2 else 'C') if mode=='Combined' else mode) for i in range(1,6)]
        gate=threading.Event()
        ready=threading.Event()
        seen=set()
        lock=threading.Lock()
        def sync(key):
            with lock:
                seen.add(key)
                if len(seen)==4:ready.set()
            if not gate.wait(25):raise TimeoutError()
        def channel(item,active):
            stream=object.__new__(usb.QualificationReader)
            stream.record=SimpleNamespace(size=size,sector=512)
            def read(start,n):
                sync(item['connection'])
                return item['medium'].encode()*min(size-start,n)
            stream.read=read
            stream.check=lambda:self.assertTrue(active())
            stream.close=lambda:True
            return stream
        reader=rw.Task.reader
        @contextmanager
        def hold(task,*args,**kwargs):
            with reader(task,*args,**kwargs) as obj:
                sync(task.key)
                yield obj
        with (tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,XEL_MANAGED_USB='1'),
              patch.object(usb.c_authority,'admin_status',return_value=dict(state='docker-hotplug',enabled=True,sources=devices)),
              patch.object(usb,'combined_status',return_value=dict(enabled=True,sources=devices,providers={'C':'ready','D+':'ready'},errors=[])),
              patch.object(usb,'channel',side_effect=channel)):
            if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
            base=Path(tmp)
            out=base/'output'
            app=prepare(base,'C' if mode=='C' else 'D+')
            with app.state.db.connect() as db:
                db.execute('UPDATE performance SET slots=4,deep_slots=4,cpu=4')
            with client(app) as c:
                def post(api,**args):
                    r=c.post('/api/'+api,json=args)
                    self.assertEqual(r.status_code,200,r.text[:300])
                    return r.json()
                if mixed:
                    image=register(app)
                    run=post('recovery',action='scan',mode='signature',image=image)['session']
                    for _ in range(500):
                        state=post('recovery',action='results',session=run)
                        if not state['busy']:break
                        time.sleep(.02)
                    keys=post('recovery',action='select',session=run)['ids']
                    targets=[]
                    for m in ['fast','advanced']:
                        (out/(m+'.img')).write_bytes((out/'sample.img').read_bytes())
                        job,key=app.state.archives.queue_register(1,'archive',[],m+'.img',m,[],512)
                        app.state.archives.run_catalog(job)
                        targets.append(dict(mode=m,image=key))
                ids=set()
                with patch.object(rw.Task,'reader',hold):
                    try:
                        if mixed:
                            for args in targets:ids.add(post('recovery',action='scan',**args)['job'])
                            ids.add(post('recovery',action='recover',session=run,selected=keys,root='archive',parts=[],folder='Saved')['job'])
                        for d in devices[:1 if mixed else 5]:
                            args=dict(action='image',connection=d['connection'],parts=[],root='archive',folder=d['medium'],requestId=d['connection'])
                            response=post('usb',**args)
                            self.assertEqual(response,post('usb',**args))
                            self.assertEqual(response,post('usb',action='lookup',requestId=d['connection']))
                            ids.add(response['job'])
                        self.assertTrue(ready.wait(8),(seen,app.state.usb.history,post('recovery',action='monitor')))
                        self.assertEqual(len(seen),4)
                        self.assertEqual(len(ids),4 if mixed else 5)
                    finally:gate.set()
                    for _ in range(1000):
                        if not app.state.usb.active and (not mixed or (out/'Saved').exists() and list((out/'Saved').rglob('*.pdf'))):break
                        time.sleep(.02)
                    fresh=client(app)
                    summary=fresh.get('/api/usb').json()
                    for d in devices[:1 if mixed else 5]:
                        f=out/d['medium']/'disk.img'
                        self.assertTrue(f.exists(),summary['jobs'])
                        self.assertEqual(f.read_bytes(),d['medium'].encode()*size)
                        row=next(r for r in summary['jobs'] if r['connection']==d['connection'])
                        for action in ('pause','stop'):
                            post('usb',action=action,connection=d['connection'],job=row['job'])
                        current=next(r for r in fresh.get('/api/usb').json()['jobs'] if r['job']==row['job'])
                        self.assertEqual(current['stage'],row['stage'])
                        self.assertFalse(current.get('paused') or current.get('cancelled'))
                    if mixed:
                        self.assertEqual(next((out/'Saved').rglob('*.pdf')).read_bytes(),DATA)
                        for _ in range(500):
                            rows=fresh.post('/api/recovery',json={'action':'monitor'}).json()['jobs']
                            if not any(r['working'] for r in rows):break
                            time.sleep(.02)
                        self.assertEqual(len(rows),4)
                        self.assertFalse(any(r['working'] or r.get('error') for r in rows),rows)
    def test_batch(self):
        for mixed in (False,True):
            for mode in ('C','D+','Combined'):
                with self.subTest(mode=mode,mixed=mixed):self.parallel(mode,mixed)
