"""Managed Xel reader resume with real files and simulated USB sources.

Run PYTHONPATH=.:tests:deployment/truenas python tests/r4_resume.py with
the packaged native reader on PATH. No NAS, raw disks or host services.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from test_hybrid_iso import hybrid_iso, usb, QualificationReader, create_app, auth
from xel_importer.c_client import AuthorityReleaseUnconfirmed
from xel_importer.devices import SourceDenied


class Resume(unittest.TestCase):
    def test_partial(self):
        for combined in (False, True):
            for provider in ('C', 'D+'):
                with self.subTest(provider=provider, combined=combined), tempfile.TemporaryDirectory() as work:
                    with patch.dict(os.environ, XEL_MANAGED_USB='1',
                                    XEL_COMBINED='[2,4]' if combined else ''):
                        self.exercise(Path(work), provider, combined)

    def exercise(self, work, provider, combined):
        mode = 'D+' if combined else provider
        data = hybrid_iso() + b''.join(bytes([n])*1024**2 for n in range(1,5))
        prefix = len(data)*2//5
        drive = dict(connection='a'*32, eligible=True, read_only=True, model='Expansion+',
                     sector=512, bytes=len(data), port='usb3/3', observation='a'*64, medium='a')
        state = work/'state'
        target = work/'Trial'
        folder = target/'sega tries'/'mm'
        folder.mkdir(parents=True)
        origin = 'https://testserver'
        phase = 'interrupt'

        def status(path=None):
            which = ('C' if path.name=='card.sock' else 'D+') if combined else provider
            return dict(state='docker-hotplug' if which=='D+' else 'disposable-qualification',
                        sources=[drive.copy()] if which==provider else [])

        def channel(item, active):
            if phase == 'denied':
                raise AuthorityReleaseUnconfirmed('Authority acquisition release unconfirmed')

            def read(start, n):
                if phase=='interrupt' and n>512 and start>=prefix:
                    raise SourceDenied('USB read interrupted')
                if not active():
                    raise SourceDenied('Cancelled')
                return data[start:start+n]

            stream = object.__new__(QualificationReader)
            stream.record = SimpleNamespace(size=len(data), sector=512)
            stream.read = read
            stream.check = lambda: None
            stream.close = lambda: True
            return stream

        def session(app):
            return TestClient(app, base_url=origin, headers={'origin':origin,'x-xel-request':'1'})

        def post(action, **kw):
            r = client.post('/api/usb', json=dict(action=action,connection=drive['connection'],**kw))
            self.assertEqual(r.status_code,200,r.text[:300])
            return r.json()['job']

        def wait(predicate):
            end = time.monotonic()+15
            while time.monotonic()<end:
                row, = client.get('/api/usb').json()['jobs']
                if not row['running'] and predicate(row):
                    return row
                time.sleep(.05)
            self.fail(row['stage'])

        with patch.object(usb,'channel',channel), patch.object(usb.c_authority,'admin_status',status):
            app = create_app(state,mode,origin)
            with app.state.db.connect() as c:
                c.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash('fixture-only'),))
                c.execute("INSERT INTO user_roles VALUES (1,'admin')")
                c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",
                          (str(target),target.stat().st_dev,target.stat().st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,'archive')")
                c.execute('UPDATE import_settings SET min_free_bytes=0 WHERE id=1')
            with session(app) as client:
                job = post('image',engine='xel',parts=['sega tries','mm'],folder='')
                row = wait(lambda r: True)
                self.assertEqual(row['provider'],provider)
                self.assertEqual(row['done'],prefix)
                partial, = folder.glob('.xel-*.partial')
                inode = partial.stat().st_ino
                self.assertEqual(partial.read_bytes(),data[:prefix])
                phase = 'denied'
                self.assertEqual(post('resume',job=job),job)
                failed = wait(lambda r: True)
                self.assertEqual(partial.read_bytes(),data[:prefix])
                self.assertFalse((folder/'disk.img').exists())
                kept = failed['done'],failed['total']
            # Reproduce a legacy job whose R3 retry already reset the counts.
            saved = state/'usb-jobs.json'
            records = json.loads(saved.read_text())
            records[0].update(done=0,total=0)
            saved.write_text(json.dumps(records))
            phase = 'recover'
            drive.update(connection='b'*32,observation='b'*64)
            with session(create_app(state,mode,origin)) as client:
                row = wait(lambda r:r.get('image'))
                self.assertEqual(row['job'],job)
                self.assertIn('Verified',row['stage'])
                self.assertEqual(row['reused'],prefix)
                self.assertEqual(row['done'],len(data))
                image = folder/'disk.img'
                self.assertEqual(image.stat().st_ino,inode)
                self.assertEqual(image.read_bytes(),data)
                self.assertEqual(row['digest'],hashlib.sha256(data).hexdigest())
                self.assertTrue((folder/'disk.map').is_file())
                self.assertFalse(partial.exists())
                self.assertEqual(kept,(prefix,len(data)))


if __name__=='__main__':
    unittest.main()
