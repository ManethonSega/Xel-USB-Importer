"""Regression cases for issues observed during the Run 23H-R5 review."""
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from test_r5_recovery import prepare, register, client, DATA, usb, recovery_scan as scan
from xel_importer.c_client import QualificationReader
from xel_importer import native_recovery


class Audit(unittest.TestCase):
    def call(self,action,**kw):
        r=self.c.post('/api/recovery',json={'action':action,**kw})
        self.assertEqual(r.status_code,200,r.text[:300])
        return r.json()

    def wait(self,session):
        for _ in range(500):
            value=self.call('results',session=session)
            if not value['busy']:return value
            time.sleep(.025)
        self.fail('No terminal state')

    def test_window_length(self):
        data=bytes(59)+b'RIFF'+(128).to_bytes(4,'little')+b'WAVE'+bytes(180)
        state={'offset':0,'pending':{},'entries':[]}
        for end in (78,len(data)):
            scan.advance(None,state,len(data),read_range=lambda p,n:data[p:p+n],window_end=end)
        self.assertEqual(state['entries'][0]['bytes'],136)

    def test_live_scan_stop_resume_and_recover(self):
        for method in ('C','D+','Combined'):
            with self.subTest(method=method),tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'):
                data=(bytes(4096)+DATA).ljust(2097152,b'\0')
                item=dict(connection='d'*32,eligible=True,read_only=True,observation='e'*64,
                          bytes=len(data),sector=512,model='Live fixture',port='1',provider='C' if method!='D+' else 'D+')
                if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
                gate=threading.Event()
                ready=threading.Event()
                def channel(item,active):
                    reader=object.__new__(QualificationReader)
                    reader.record=SimpleNamespace(size=len(data),sector=512)
                    def read(p,n):
                        ready.set()
                        gate.wait(5)
                        return data[p:p+n]
                    reader.read=read
                    reader.close=lambda:True
                    reader.check=lambda:None
                    return reader
                app=prepare(Path(work),'C' if method=='C' else 'D+')
                with (patch.object(usb,'inventory',return_value=[item]), patch.object(usb,'channel',side_effect=channel),
                      patch.object(native_recovery,'available',return_value=False),client(app) as self.c):
                    # A second reader must wait and release the preview slot.
                    observed=threading.Event()
                    from xel_importer.recovery_workspace import Task
                    waiting=Task.waiting
                    def notice(task,message):
                        if 'current operation' in message:observed.set()
                        return waiting(task,message)
                    with patch.object(Task,'waiting',notice):
                        with app.state.usb.view(item):
                            queued=self.call('scan',connection=item['connection'],mode='advanced')['session']
                            self.assertTrue(observed.wait(8))
                            self.assertFalse(ready.is_set())
                            self.call('stop',session=queued)
                            self.assertFalse(self.wait(queued)['complete'])
                            self.assertFalse(app.state.jobs.preview_count)
                            observed.clear()
                            session=self.call('scan',connection=item['connection'],mode='advanced')['session']
                            self.assertTrue(observed.wait(8))
                            self.assertFalse(ready.is_set())
                    try:
                        self.assertTrue(ready.wait(8))
                        self.call('stop',session=session)
                    finally:gate.set()
                    self.assertFalse(self.wait(session)['complete'])
                    self.call('resume',session=session)
                    info=self.wait(session)
                    self.assertTrue(info['complete'],info)
                    self.assertTrue(info['entries'],info)
                    key=info['entries'][0]['id']
                    self.call('recover',session=session,selected=[key],parts=[],root='archive',folder='Rescued')
                    self.assertEqual(self.wait(session)['files'],1)
                    self.assertEqual(next((Path(work)/'output'/'Rescued').rglob('*.pdf')).read_bytes(),DATA)

    def test_saved_snapshots_change_detection_and_detached_output(self):
        with tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),patch.object(usb,'inventory',return_value=[]):
            app=prepare(Path(work),'C')
            with (client(app) as self.c,patch.object(native_recovery,'available',return_value=True),
                  patch.object(native_recovery,'execute',return_value=[('.pdf',DATA)])):
                image=register(app)
                session=self.call('scan',image=image,mode='photorec')['session']
                rows=self.wait(session)
                self.assertTrue(rows['entries'],rows)
                key=rows['entries'][0]['id']
                for name in ('A','B'):
                    self.call('save',session=session,name=name,selected=[key],query=name)
                lists=self.call('saved',image=image)['sessions']
                self.assertEqual([s['name'] for s in lists],['B','A'])
                for s in lists:
                    self.assertEqual(self.wait(s['session'])['query'],s['name'])
                with (Path(work)/'output'/'sample.img').open('r+b') as f:f.write(b'x')
                for action in ('preview','results'):
                    self.assertGreaterEqual(self.c.post('/api/recovery',json=dict(action=action,session=session,entry=key)).status_code,400)
