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
                scan=ws.submit(ia,out,"scan",due=time.time()+300)
                ws.run(scan);self.assertEqual(ws.job(scan)["status"],"queued")
                with ws.connect() as c:c.execute("UPDATE jobs SET due=0 WHERE id=?",(scan,))
                ws.run(scan);self.assertEqual(ws.job(scan)["status"],"completed")
                self.assertGreater(ws.report(scan)["candidate_counts"].get(1,0),0)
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
                image=ws.submit(ia,out,'image')
                # Force one durable checkpoint, then a loss of the authority.
                # Resume must retain the exact stage and verify its prefix.
                from unittest.mock import patch
                checkpoint=ws._raw_checkpoint
                def cut(job,offset,length,sha):
                    checkpoint(job,offset,length,sha)
                    authority.withdraw('a')
                with patch('xel_desktop.jobs.IMAGE_CHECKPOINT',1024*1024):
                    with patch.object(ws,'_raw_checkpoint',side_effect=cut):
                        with self.assertRaises(RuntimeError):ws.run(image)
                    self.assertEqual(ws.job(image)['status'],'waiting-source')
                    with ws.connect() as c:m=c.execute('SELECT * FROM image_maps WHERE job=?',(image,)).fetchone()
                    stage=Path(ws.job(image)['output'])/'staging'/m['stage_name'];raw_inode=stage.stat().st_ino
                    self.assertEqual(stage.stat().st_size,1024*1024)
                    authority.publish(Source('a','returned original',a))
                    with ws.connect() as c:c.execute("UPDATE jobs SET due=0 WHERE id=?",(image,))
                    coordinate(ws,idle_timeout=1)
                    self.assertEqual(ws.job(image)['status'],'verified')
                    final=Path(ws.job(image)['output'])/'files/disk.raw'
                    self.assertEqual(final.stat().st_ino,raw_inode)
                    self.assertEqual(hashlib.sha256(final.read_bytes()).digest(),hashlib.sha256(a.data).digest())
                # The local peer cannot ask the privileged side to open paths,
                # write data or broaden its own scope.
                unauthorized=ClientSession(broker.receipt)
                try:
                    with self.assertRaises(SourceUnavailable):unauthorized.request({'op':'write','path':'/dev/sda'})
                finally:unauthorized.close()
                from xel_desktop.live import release_source,list_sources
                for _ in range(10):
                    try:release_source(ws.state,'a');break
                    except SourceUnavailable:time.sleep(.1)
                self.assertNotIn('a',[s['key'] for s in list_sources(ws.state)])
                self.assertEqual(ws.report(image)['earlier_changes'],'Unknown before protection')
            finally:broker.close()

if __name__=='__main__':unittest.main()
