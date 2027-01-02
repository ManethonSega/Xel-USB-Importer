"""Fresh workspaces, partial method failures and independently verified output receipts."""
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import os

from test_r5_recovery import DATA,prepare,register,client,usb
from xel_importer import recovery_workspace as rw


class Acceptance(unittest.TestCase):
    def cases(self,check):
        for mode in ('C','D+','Combined'):
            with (self.subTest(mode=mode),tempfile.TemporaryDirectory() as work,
                  patch.dict(os.environ,XEL_MANAGED_USB='1'),patch.object(usb,'inventory',return_value=[])):
                if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
                app=prepare(Path(work),'C' if mode=='C' else 'D+')
                out=Path(work)/'output'
                self.other=DATA.replace(b'Test',b'Also')
                self.content=DATA.ljust(1024,b'\0')+self.other.ljust(1024,b'\0')
                (out/'sample.img').write_bytes(self.content)
                with client(app):
                    self.img=register(app)
                    self.ws=app.state.recovery
                    check(app,out)

    def launch(self,mode):
        self.run_id=self.ws.request(dict(action='scan',mode=mode,image=self.img))['session']
        return self.wait()

    def call(self,action,**kw):
        return self.ws.request(dict(action=action,session=self.run_id,**kw))

    def wait(self):
        for _ in range(600):
            r=self.call('results')
            if not r['busy']:return r
            time.sleep(.025)
        self.fail('Worker did not finish')

    def test_partial_method(self):
        def check(app,out):
            with patch.object(rw.Task,'records',side_effect=rw.SourceDenied('read failed')),patch.object(rw.native_recovery,'available',return_value=False):
                r=self.launch('advanced')
                self.assertEqual(len(r['entries']),2)
                self.assertFalse(r['complete'])
                self.assertIn('Incomplete',r['methods']['Deleted records'])
                self.call('recover',selected=[r['entries'][0]['id']],root='archive',parts=[],folder='Saved')
                done=self.wait()
                self.assertTrue(done['complete'])
                self.assertFalse(done['scanComplete'])
                self.call('resume')
                self.assertFalse(self.wait()['complete'])
        self.cases(check)

    def test_persisted_receipt(self):
        def check(app,out):
            r=self.launch('signature')
            ids=[e['id'] for e in r['entries']]
            self.assertEqual(len(ids),2)
            self.call('save',selected=ids,name='A')
            gate=threading.Event()
            entered=threading.Event()
            original=usb.verified_file
            def pause(fd,name,*args,**kw):
                if len(list((out/'Saved').glob('*.pdf')))==1:
                    entered.set()
                    if not gate.wait(30):raise TimeoutError()
                return original(fd,name,*args,**kw)
            with patch.object(usb,'verified_file',pause):
                job=self.call('recover',selected=ids,root='archive',parts=[],folder='Saved')['job']
                try:
                    self.assertTrue(entered.wait(10))
                    live=self.call('results')
                    old=rw.Workspace(app).request(dict(action='results',session=self.run_id,job=job))
                finally:
                    self.call('stop',job=job)
                    gate.set()
                stopped=self.wait()
            for item in (live,old,stopped):
                self.assertFalse(item['complete'])
                self.assertTrue(item['scanComplete'])
                self.assertEqual(item['files'],1)
                self.assertEqual(item['done'],len(DATA))
                self.assertEqual(item['export']['processed'],1)
            self.assertEqual(old['stage'],'Interrupted')
            self.assertTrue(old['error'])
            other=self.call('save',selected=ids[1:],name='B')['session']
            fresh=self.ws.request(dict(action='results',session=other))
            self.assertEqual(fresh['kind'],'scan')
            self.assertEqual(fresh['selected'],ids[1:])
            self.assertFalse(fresh.get('destination'))
            self.assertTrue(fresh['complete'])
            self.assertEqual(self.call('results',job=job)['stage'],'Stopped')
        self.cases(check)

    def test_changed_source_preserves_lists_and_sector_bounds(self):
        def check(app,out):
            r=self.launch('signature')
            self.call('save',name='A',selected=[])
            self.call('save',name='B',selected=[r['entries'][0]['id']])
            sector=self.call('sector',offset=1040)
            self.assertEqual(sector['start'],1024)
            self.assertTrue(sector['hex'].startswith('25 50 44 46'))
            for n in (-1,2048):
                with self.assertRaises(ValueError):self.call('sector',offset=n)
            (out/'sample.img').write_bytes(self.content[::-1])
            with self.assertRaises((rw.ImportDenied,rw.SourceDenied,ValueError)):
                self.call('sector',offset=0)
            with app.state.db.connect() as c:
                self.assertEqual(c.execute('SELECT count(*) FROM recovery_runs_r5 WHERE name IS NOT NULL').fetchone()[0],2)
        self.cases(check)

    def test_abort_before_committing_candidates(self):
        def check(app,out):
            store=rw.Task.store
            def abort(task,method,entries,*args,**kw):
                if method=='File signature' and entries:task.cancel.set()
                return store(task,method,entries,*args,**kw)
            with patch.object(rw.Task,'store',abort):
                stopped=self.launch('signature')
                self.assertFalse(stopped['complete'])
                self.assertEqual(stopped['total'],0)
            self.call('resume')
            state=self.wait()
            self.assertTrue(state['complete'])
            self.assertEqual(state['counts']['Documents'],2)
        self.cases(check)

    def test_capacity_revocation_and_matching_child_names(self):
        def check(app,out):
            from types import SimpleNamespace
            records=self.launch('signature')
            ids=[e['id'] for e in records['entries']]
            self.assertEqual(len(ids),2)
            args=dict(selected=ids,root='archive',parts=['Pair'],folder='Pair')
            (out/'Pair').mkdir()
            dest=out/'Pair'/'Pair'
            with patch.object(rw.os,'fstatvfs',return_value=SimpleNamespace(f_bavail=0,f_frsize=4096,f_flag=0)):
                with self.assertRaisesRegex(ValueError,'Insufficient free space'):
                    self.call('recover',**args)
            self.assertFalse(dest.exists())
            with patch.object(usb,'reachable',return_value=False):
                self.call('recover',**args)
                stopped=self.wait()
            self.assertFalse(stopped['complete'])
            self.assertEqual(stopped['files'],0)
            self.assertTrue(stopped['error'])
            self.assertEqual(list(dest.glob('*.pdf')),[])
            self.call('recover',**args)
            final=self.wait()
            self.assertTrue(final['complete'],final)
            self.assertEqual(final['files'],2)
            self.assertTrue(final['destination'].endswith('/Pair/Pair'))
            self.assertEqual({p.read_bytes() for p in dest.glob('*.pdf')},{DATA,self.other})
            self.assertEqual((out/'sample.img').read_bytes(),self.content)
        self.cases(check)

    def test_change_overlap_between_windows(self):
        def check(app,out):
            settings=rw.performance.settings
            limits=rw.performance.limits
            threads=[]
            def current(db):
                return dict(settings(db),cpu=1 if len(threads)==1 else 4)
            def live():
                index=len(threads)
                return dict(limits(),cpu=1 if index==3 else 4, affinity=1 if index==5 else 4,
                            memory_bytes=1024**3,memory_used=1024**3 if index==2 else 1024**2,
                            reclaimable_cache=0)
            def search(tool,data,mode,allowed,*,on_batch=None):
                if tool=='testdisk':
                    raise rw.SourceDenied('No recognizable lost FAT16 layout')
                self.assertTrue(callable(on_batch))
                threads.append(threading.current_thread().name.startswith('xel-photorec'))
                return []
            with (patch.object(rw.native_recovery,'available',return_value=True),
                  patch.object(rw.native_recovery,'execute',side_effect=search),
                  patch.object(rw.performance,'settings',side_effect=current),
                  patch.object(rw.performance,'limits',side_effect=live),
                  patch.object(rw.scan,'_windows',lambda size:((max(0,i-rw.scan.OVERLAP),i+256) for i in range(0,size,256)))):
                r=self.launch('advanced')
            self.assertEqual(len(r['entries']),2,r)
            self.assertEqual(threads,[True,False,False,False,True,False,True,True])
            self.assertEqual(r['methods']['PhotoRec'],'Finished')
            with app.state.db.connect() as db:
                import json
                state=json.loads(db.execute('SELECT checkpoint FROM recovery_runs_r5 WHERE id=?',(self.run_id,)).fetchone()[0])
            self.assertEqual(state['photo'],len(self.content))
            self.assertEqual(state['signature']['offset'],len(self.content))
            self.assertEqual((out/'sample.img').read_bytes(),self.content)
        self.cases(check)
