"""R3-19/20. Blank root, recovery and restart with the managed FAT fixture.

Run with PYTHONPATH=.:tests:deployment/truenas and the packaged native reader.
"""
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import os
import tempfile
import time

from fastapi.testclient import TestClient
from test_hybrid_iso import usb, QualificationReader, create_app, auth
from workflow import disk


def exercise(method, work):
    data = disk('b')
    origin = 'https://testserver'
    peer = dict(connection='b'*32, eligible=True, read_only=True, model='FAT fixture',
                sector=512, bytes=len(data), port='1', observation='b'*64, medium='b')

    def status():
        return dict(state='docker-hotplug' if method == 'D+' else 'disposable-qualification',
                    sources=[peer])

    def channel(item, active):
        stream = object.__new__(QualificationReader)
        stream.record = SimpleNamespace(size=len(data), sector=512)
        stream.read = lambda start, n: data[start:start+n]
        stream.check = lambda: None
        stream.close = lambda: True
        return stream

    out = work/'output'
    out.mkdir()
    with patch.object(usb, 'channel', channel), patch.object(usb.c_authority, 'admin_status', status):
        app = create_app(work/'state',method,origin)
        with app.state.db.connect() as c:
            c.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash('fixture-only'),))
            c.execute("INSERT INTO user_roles VALUES (1,'admin')")
            c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",
                      (str(out),out.stat().st_dev,out.stat().st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'archive')")
            c.execute('UPDATE import_settings SET min_free_bytes=0 WHERE id=1')
        with TestClient(app,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}) as client:
            def post(action, **body):
                r = client.post('/api/usb',json=dict(action=action,**body))
                assert r.status_code == 200,r.text[:300]
                return r.json()

            def info():
                return client.get('/api/usb').json()

            def send(**params):
                return client.post('/api/usb',json=dict(action='image',connection=peer['connection'],parts=[],folder='  ',**params))
            def idle(id):
                for _ in range(300):
                    j=next(i for i in info()['jobs'] if i['job']==id)
                    if not j['running']:return j
                    time.sleep(.05)
                raise AssertionError('timeout')
            marker=out/'disk.map'
            marker.write_bytes(b'old')
            assert send().status_code>=400 and marker.read_bytes()==b'old'
            marker.unlink()
            waiting=send(when=int(time.time())+600).json()['job']
            assert send().status_code>=400
            post('stop',job=waiting,connection=peer['connection'])
            assert idle(waiting)['cancelled'] and not list(out.iterdir())
            result=post('transfer-history',ids=['usb:'+waiting])
            assert result['ids']==['usb:'+waiting]
            image=send(chain=True)
            assert image.status_code==200,image.text
            row=idle(image.json()['job'])
            assert (out/'disk.img').read_bytes()==data and row.get('recovery_job'),row
            for _ in range(220):
                j=next(j for j in client.get('/api/jobs').json() if j['id']==row['recovery_job'])
                if j['state'] not in ('running','queued'):break
                time.sleep(.1)
            assert j['state']=='completed',j
            assert send().status_code>=400
            assert any(f.read_bytes().startswith(b'Deleted but still recoverable')
                       for f in out.rglob('*') if f.is_file() and f.name!='disk.img')
            print('PASS',method,'blank at root, reserved name and map, scheduled cancel, chained recovery')
        app=create_app(work/'state',method,origin)
        with TestClient(app,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}) as client:
            assert 'usb:'+waiting in info()['transfer_history']['hidden']
            assert (out/'disk.img').read_bytes()==data
            post('transfer-history',ids=['usb:'+waiting],undo=result['token'])
            assert 'usb:'+waiting in info()['transfer_history']['eligible']
            print('PASS',method,'restart and Undo preserve history and media')
if __name__=='__main__':
    os.environ['XEL_MANAGED_USB']='1'
    for method in ('C','D+'):
        with tempfile.TemporaryDirectory() as work:exercise(method,Path(work))
