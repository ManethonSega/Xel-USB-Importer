"""One grouped live-source job journey over the exact broker protocol.
The memory fixture is not OS protection evidence; native hosted lab separately
exercises the same broker with disposable block handles.
"""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import time
import unittest
try:import pytsk3
except ImportError:pytsk3=None
from xel_importer.raw_fixture import whole_disk
from xel_desktop.live import Authority,Broker,Source,SourceUnavailable,ClientSession
from xel_desktop.paths import Denied

class Fixture:
    sector=512
    def __init__(self,name):self.data=whole_disk(name);self.length=len(self.data);self.ok=True
    def check(self):
        if not self.ok:raise Denied('Removed fixture')
    def read_at(self,o,n):self.check();return self.data[o:o+n]

@unittest.skipUnless(pytsk3,'Desktop parser dependency')
class LiveWorkflow(unittest.TestCase):
    def test_two_sources_revoke_resume_and_recovery(self):
        from xel_desktop.jobs import Workspace
        from xel_desktop.runtime import coordinate
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);ws=Workspace(base/'state');out=base/'out';out.mkdir()
            authority=Authority();broker=Broker(authority).start()
            try:
                (ws.state/'device-authority.json').write_text(json.dumps(broker.receipt))
                a,b=Fixture('fixture-a'),Fixture('fixture-b')
                authority.publish(Source('a','fixture-a',a));authority.publish(Source('b','fixture-b',b))
                ia,ib=ws.register_live('a'),ws.register_live('b')
                ws.index(ia);ws.index(ib)
                j,k=ws.submit(ia,out),ws.submit(ib,out)
                def withdraw(_):authority.withdraw('a')
                with ThreadPoolExecutor(max_workers=2) as pool:
                    first=pool.submit(ws.run,j,after_publish=withdraw);second=pool.submit(ws.run,k)
                    with self.assertRaises(RuntimeError):first.result()
                    second.result()
                self.assertEqual(ws.job(j)['status'],'waiting-source');self.assertEqual(ws.job(k)['status'],'verified')
                target=Path(ws.job(j)['output'])/'files/volume-2/DOCS/HELLO.TXT';ino=target.stat().st_ino
                # Same-size different contents do not resume the old job.
                authority.publish(Source('a','substitute',b))
                with ws.connect() as c:c.execute("UPDATE jobs SET status='queued',due=0 WHERE id=?",(j,))
                with self.assertRaises(Denied):ws.run(j)
                self.assertEqual(ws.job(j)['status'],'interrupted');self.assertEqual(target.stat().st_ino,ino)
                authority.withdraw('a');authority.publish(Source('a','returned original',a))
                # Simulate the waiting job from a restored connected-medium event.
                with ws.connect() as c:c.execute("UPDATE jobs SET status='waiting-source',due=0 WHERE id=?",(j,))
                coordinate(ws,idle_timeout=1)
                self.assertEqual(ws.job(j)['status'],'verified');self.assertEqual(target.stat().st_ino,ino)
                self.assertEqual(target.read_bytes(),b'Saved on fixture-a\n')
                candidates=[r for r in ws.page(ia,deleted=1) if r['kind']=='file' and not r['problem']]
                rec=ws.submit(ia,out,'deleted',[r['id'] for r in candidates]);ws.run(rec)
                self.assertIn(b'Deleted but still recoverable on fixture-a\n',[p.read_bytes() for p in (Path(ws.job(rec)['output'])/'files').glob('*.bin')])
                image=ws.submit(ia,out,'image');ws.run(image)
                self.assertEqual(hashlib.sha256((Path(ws.job(image)['output'])/'files/disk.raw').read_bytes()).digest(),hashlib.sha256(a.data).digest())
                # The local peer cannot ask the privileged side to open paths,
                # write data or broaden its own scope.
                unauthorized=ClientSession(broker.receipt)
                try:
                    with self.assertRaises(SourceUnavailable):unauthorized.request({'op':'write','path':'/dev/sda'})
                finally:unauthorized.close()
                authority.withdraw('a')
                self.assertEqual(ws.report(image)['earlier_changes'],'Unknown before protection')
            finally:broker.close()

if __name__=='__main__':unittest.main()
