"""Two generated drives per method. Disconnect one during a GNU read.
Run with the same dependencies as lab_23hr_browser.py. No host USB access.
"""
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import os
import tempfile
import threading
import time

from fastapi.testclient import TestClient
from test_hybrid_iso import hybrid_iso, usb, QualificationReader, create_app, auth, PAYLOAD
from xel_importer import managed_rescue
from xel_importer.devices import SourceDenied


def exercise(method, work):
    data = hybrid_iso() + bytes(3 * 1024**2)
    origin = 'https://testserver'
    devices = [dict(connection=k*32, eligible=True, read_only=True, model='Hybrid ISO',
                    sector=512, bytes=len(data), port=str(index), observation=k*64, medium=k)
               for index,k in enumerate('ab', 1)]
    former, peer = devices
    fault = threading.Event()
    available = threading.Event()
    available.set()

    def status():
        if not available.is_set():
            raise ConnectionRefusedError()
        return dict(state='docker-hotplug' if method == 'D+' else 'disposable-qualification',
                    sources=list(devices))

    def channel(item, active):
        stream = object.__new__(QualificationReader)
        stream.record = SimpleNamespace(size=len(data), sector=512)

        def read(start, n):
            if item['connection'] == former['connection'] and n > 512 and start >= 524288:
                if not fault.is_set():
                    fault.set()
                    devices.remove(former)
                raise SourceDenied('Unplugged')
            if not active():
                raise SourceDenied('Cancelled')
            return data[start:start+n]

        stream.read = read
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

            def idle():
                end = time.monotonic()+45
                while time.monotonic() < end:
                    rows = info()['jobs']
                    if len(rows)==2 and not any(r['running'] for r in rows):
                        return rows
                    time.sleep(.25)
                raise AssertionError(rows)

            assert len(info()['devices']) == 2
            post('image',connection=former['connection'],engine='ddrescue',parts=[])
            post('copy',connection=peer['connection'],parts=[])
            assert fault.wait(15)
            rows = idle()
            image = next(row for row in rows if row['action']=='image')
            assert image['resume'] and not list(out.rglob('disk.img')),image
            assert next(out.rglob('HELLO.TXT')).read_bytes()==PAYLOAD
            available.clear()
            assert not info()['connected']
            timer = threading.Timer(.5,available.set)
            timer.start()
            assert post('repair')['connected']
            timer.join()
            devices.append(dict(former,connection='c'*32,read_only=False,eligible=False))
            time.sleep(3.2)
            assert not list(out.rglob('disk.img'))
            devices[-1] = dict(former,connection='d'*32)
            for _ in range(120):
                time.sleep(.25)
                if list(out.rglob('disk.img')):break
            rows = idle()
            new = next(row for row in rows if row['action']=='image')
            assert new['job']==image['job'] and new['folder']==image['folder'],new
            assert 'Verified' in new['stage'],new
            assert (out/new['folder']/'disk.img').read_bytes()==data
            print('PASS',method,'other copy, outage, repair, rejected writable source, automatic reconnect',flush=True)


if __name__=='__main__':
    os.environ['XEL_MANAGED_USB']='1'
    if os.getenv('TEST_ADAPTER'):managed_rescue.ADAPTER=Path(os.environ['TEST_ADAPTER'])
    for method in ('C','D+'):
        with tempfile.TemporaryDirectory() as work:exercise(method,Path(work))
