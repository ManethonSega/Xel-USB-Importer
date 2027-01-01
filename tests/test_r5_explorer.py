"""Managed Explorer: real generated ISO, no USB device or host storage."""
import base64
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from test_hybrid_iso import hybrid_iso, PAYLOAD, create_app, auth, usb, QualificationReader


class Explorer(unittest.TestCase):
    def test_on_demand(self):
        for method in ('C', 'D+', 'Combined'):
            with self.subTest(method=method):
                self.exercise(method)

    def test_preview_pressure_during_unrelated_read(self):
        for method in ('C', 'D+', 'Combined'):
            with self.subTest(method=method):
                self.exercise(method, pressure=True)

    def exercise(self, method, browser=None, metrics=None, pressure=False):
        data = hybrid_iso()
        device = dict(connection='a'*32, eligible=True, read_only=True, model='Hybrid',
                      sector=512, bytes=len(data), port='4', observation='e'*64, medium='one')
        devices = [device]
        reads = []

        def channel(item, active):
            stream = object.__new__(QualificationReader)
            stream.record = SimpleNamespace(size=len(data), sector=512)

            def read(start, n):
                reads.append((start, n))
                start_time=time.monotonic()
                result=data[start:start+n]
                if metrics is not None:
                    metrics["read"]+=time.monotonic()-start_time
                    metrics["bytes"]+=len(result)
                return result
            stream.read = read
            stream.check = lambda: self.assertTrue(active())
            stream.close = lambda: True
            return stream

        origin = 'https://testserver'
        with (tempfile.TemporaryDirectory() as work,
              patch.dict(os.environ, XEL_MANAGED_USB='1'),
              patch.object(usb.c_authority, 'admin_status', return_value=dict(
                  state='docker-hotplug' if method != 'C' else 'disposable-qualification', sources=devices)),
              patch.object(usb, 'channel', side_effect=channel)):
            output = Path(work)/'output'
            output.mkdir()
            st = output.stat()
            app = create_app(Path(work)/'state', 'C' if method == 'C' else 'D+', origin)
            with app.state.db.connect() as c:
                c.execute("INSERT INTO users VALUES (1,'xel',?)", (auth.password_hash('fixture-login'),))
                c.execute("INSERT INTO user_roles VALUES (1,'admin')")
                c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",
                          (str(output), st.st_dev, st.st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,'archive')")
                c.execute('UPDATE import_settings SET min_free_bytes=0 WHERE id=1')
            headers = {'origin': origin, 'x-xel-request': '1'}
            if method == 'Combined':
                os.environ['XEL_COMBINED'] = '[2, 4]'
                device['provider'] = 'C'
            with (TestClient(app, base_url=origin, headers=headers) as client,
                  patch.object(usb, 'combined_status', side_effect=lambda: dict(
                      sources=devices, providers={'C':'online','D+':'online'}, enabled=True,errors=[]))):
                def post(action='browse', **body):
                    response = client.post('/api/usb', json=dict(action=action, **body))
                    self.assertEqual(response.status_code, 200, response.text[:500])
                    return response.json()

                live = dict(connection=device['connection'])
                volumes = post(**live)['rows']
                path = next(r['path'] for r in volumes if r.get('filesystem') == 'iso9660')
                docs = post(parts=path, **live)['rows'][0]['path']
                self.assertEqual(docs[-1], 'DOCS')
                self.assertNotIn((2048*21, 2048), reads, 'entered child before it was opened')
                file = post(parts=docs, **live)['rows'][0]['path']
                self.assertEqual(base64.b64decode(post('preview',parts=file,**live)['content']),PAYLOAD)
                devices.clear()
                reads.clear()
                image = output/'sample.img'
                image.write_bytes(data)
                job, key = app.state.archives.queue_register(1,'archive',[],image.name,'sample',[],512)
                app.state.archives.run_catalog(job)
                if pressure:
                    from xel_importer import performance, explorer
                    second=output/'second.img'
                    second.write_bytes(data)
                    job2,key2=app.state.archives.queue_register(1,'archive',[],second.name,'second',[],512)
                    app.state.archives.run_catalog(job2)
                    with app.state.db.connect() as conn:
                        conn.execute('UPDATE performance SET slots=2 WHERE id=1')
                    with explorer.view(app,key) as held:
                        held.inventory(docs)
                        def waiting(image,reason):
                            r=client.post('/api/usb',json=dict(action='browse',image=image,parts=docs))
                            self.assertGreaterEqual(r.status_code,400,r.text[:200])
                            self.assertIn(reason,r.json()['detail'])
                        waiting(key,'Waiting for')
                        with patch.object(performance,'memory_pressure',return_value=True):
                            waiting(key2,'memory')
                        self.assertEqual(post(image=key2,parts=docs)['rows'][0]['path'],file)
                        with app.state.db.connect() as conn:
                            conn.execute('UPDATE performance SET slots=1 WHERE id=1')
                        waiting(key2,'transfer slot')
                        self.assertEqual(app.state.jobs.preview_count,1)
                    self.assertEqual(post(image=key2,parts=docs)['rows'][0]['path'],file)
                    self.assertEqual(base64.b64decode(post('preview',parts=file,image=key)['content']),PAYLOAD)
                    self.assertFalse(app.state.jobs.preview_active)
                    self.assertEqual(image.read_bytes(),second.read_bytes())
                    return
                first=post(image=key,openFirst=True)
                self.assertEqual(first['opened'],path)
                self.assertEqual(first['rows'][0]['path'],docs)
                self.assertEqual(post(image=key,parts=docs)['rows'][0]['path'], file)
                self.assertEqual(base64.b64decode(post('preview',parts=file,image=key)['content']),PAYLOAD)
                for target in ('New folder', ''):
                    post('copy',image=key,selection=[file],folder=target,direct=True)
                    for _ in range(250):
                        job = client.get('/api/usb').json()['jobs'][0]
                        if not job['running']:break
                        time.sleep(.025)
                    self.assertEqual(job['stage'], 'Verified', job)
                    self.assertEqual((output/target/'HELLO.TXT').read_bytes(), PAYLOAD)
                self.assertFalse(reads)
                self.assertEqual(image.read_bytes(),data)
                (output/'link').symlink_to('/etc/passwd')
                names = {r['path'][0] for r in post(destination='archive')['rows']}
                self.assertEqual(names,{'HELLO.TXT','New folder','sample.img'})
                for path in [['link'],['..','other']]:
                    denied = client.post('/api/usb',json=dict(action='preview',destination='archive',parts=path))
                    self.assertIn(denied.status_code, (400,403))
                preview = post('preview',destination='archive',parts=['New folder','HELLO.TXT'])
                self.assertEqual(base64.b64decode(preview['content']), PAYLOAD)
                if browser:browser(client,key,output,method)
