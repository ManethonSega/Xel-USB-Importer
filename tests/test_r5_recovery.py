"""Saved scans use real registration, persisted metadata and independent expected bytes."""
import base64
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from xel_importer import auth, managed_usb as usb, recovery_scan
from xel_importer.app import create_app

DATA = b'%PDF-1.6\nTest recovery\n%%EOF'
ORIGIN = 'https://testserver'

def prepare(base, method):
    out = base / 'output'
    out.mkdir(exist_ok=True)
    file = out / 'sample.img'
    if not file.exists():
        file.write_bytes((b'\0' * (2**20 - 3) + DATA).ljust(2**21, b'\0'))
    st = out.stat()
    app = create_app(base/'state', method, ORIGIN)
    with app.state.db.connect() as c:
        if not c.execute('SELECT 1 FROM users').fetchone():
            c.execute("INSERT INTO users VALUES (1,'xel',?)", (auth.password_hash('fixture-only'),))
            c.execute("INSERT INTO user_roles VALUES (1,'admin')")
            c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",
                      (str(out), st.st_dev, st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'archive')")
            c.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
    return app

def register(app):
    job, key = app.state.archives.queue_register(1,'archive',[],'sample.img','Sample disk',[],512)
    app.state.archives.run_catalog(job)
    return key

def client(app):
    return TestClient(app,base_url=ORIGIN,headers={'origin':ORIGIN,'x-xel-request':'1'})

class SavedResults(unittest.TestCase):
    def exercise(self, method, combined=False):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XEL_MANAGED_USB='1'), patch.object(usb,'inventory',return_value=[]):
            if combined:os.environ['XEL_COMBINED']='[4,4]'
            base = Path(tmp)
            out = base/'output'
            def call(action,**args):
                res=c.post('/api/recovery',json=dict(action=action,**args))
                self.assertEqual(res.status_code,200,res.text[:300])
                return res.json()
            def wait():
                for _ in range(500):
                    status=call('results',session=session)
                    if not status['busy']:return status
                    time.sleep(.02)
                self.fail('No terminal result')
            app=prepare(base,method)
            with client(app) as c:
                image=register(app)
                session=call('scan',image=image,mode='advanced')['session']
                rows=wait()
                pdf=next(e for e in rows['entries'] if e['name'].endswith('.pdf'))
                chosen=[pdf['id']]
                call('save',session=session,name='My results',selected=chosen,query='.pdf')
                self.assertEqual(base64.b64decode(call('preview',session=session,entry=pdf['id'])['data']), DATA)
            with client(prepare(base,method)) as c, patch.object(recovery_scan,'advance',side_effect=AssertionError('repeated scan')):
                saved=call('saved',image=image)['sessions']
                self.assertEqual(saved[0]['session'],session)
                self.assertEqual(wait()['selected'],chosen)
                args=dict(session=session,selected=chosen,root='archive',parts=[],folder='Selected')
                call('recover',**args)
                finished=wait();self.assertEqual(finished['files'],1,finished)
                self.assertEqual(next((out/'Selected').rglob('*.pdf')).read_bytes(),DATA)
                self.assertGreaterEqual(c.post('/api/recovery',json=dict(action='recover',**dict(args,folder='../x'))).status_code,400)
                (out/'sample.img').rename(out/'moved.img')
                self.assertGreaterEqual(c.post('/api/recovery',json=dict(action='results',session=session)).status_code,400)
    def test_card(self):self.exercise('C')
    def test_standard(self):self.exercise('D+')
    def test_combined(self):self.exercise('D+',True)
