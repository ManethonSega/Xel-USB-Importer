"""Grouped Run W/L saved-image workflows, using disposable data only."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

try:
    import pytsk3
except ImportError:
    pytsk3=None
from xel_importer.raw_fixture import whole_disk

@unittest.skipUnless(pytsk3,"Desktop-only parser dependency")
class DesktopWorkflows(unittest.TestCase):
    def setUp(self):
        from xel_desktop.jobs import Workspace
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.ws=Workspace(self.root/"state")
        self.out=self.root/"output";self.out.mkdir()
        self.originals=[]
    def source(self,name):
        data=whole_disk(name);path=self.root/(name+".raw");path.write_bytes(data)
        self.originals.append((path,hashlib.sha256(data).hexdigest()))
        key=self.ws.register(path);self.ws.index(key);return key
    def tearDown(self):
        for p,digest in self.originals:
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),digest)
    def target(self,key):
        return Path(self.ws.job(key)["output"])/"files"
    def test_A_D_complete_workflow(self):
        from xel_desktop.selftest import exercise
        exercise(self.ws)
    def test_B_parallel_and_crash_resume(self):
        a,b=self.source("fixture-a"),self.source("fixture-b")
        first=self.ws.submit(a,self.out); second=self.ws.submit(b,self.out)
        def crash(_):raise RuntimeError("Simulated interruption after publication")
        with ThreadPoolExecutor(max_workers=2) as pool:
            f=pool.submit(self.ws.run,first,after_publish=crash)
            g=pool.submit(self.ws.run,second)
            with self.assertRaises(RuntimeError):f.result()
            g.result()
        self.assertEqual(self.ws.job(second)["status"],"verified")
        self.assertEqual(self.ws.status(first).get("publishing"),1)
        path=self.target(first)/"volume-2/DOCS/HELLO.TXT"
        before=path.stat().st_ino
        self.ws.control(first,"resume");self.ws.run(first)
        self.assertEqual(self.ws.job(first)["status"],"verified")
        self.assertEqual(path.stat().st_ino,before)
        self.assertEqual(path.read_bytes(),b"Saved on fixture-a\n")
        self.assertEqual((self.target(second)/"volume-2/DOCS/HELLO.TXT").read_bytes(),b"Saved on fixture-b\n")
    def test_C_output_conflict_and_replaced_root(self):
        key=self.source("fixture-a")
        job=self.ws.submit(key,self.out,"image")
        target=self.target(job)/"disk.raw";target.write_bytes(b"keep")
        with self.assertRaises(RuntimeError):self.ws.run(job)
        self.assertEqual(target.read_bytes(),b"keep")
        self.assertEqual(self.ws.job(job)["status"],"interrupted")
        other=self.ws.submit(key,self.out,"image")
        target2=self.target(other).parent
        target2.rename(target2.with_name(target2.name+"-held"))
        target2.mkdir()
        with self.assertRaises(RuntimeError):self.ws.run(other)
        self.assertEqual(self.ws.job(other)["status"],"interrupted")
    def test_C_full_index_search_and_selection(self):
        # Exercise paging beyond the historical 100,000-entry boundary.
        # This is database scale evidence, not a million-entry native-media test.
        key=self.source("fixture-a")
        with self.ws.connect() as c:
            c.executemany("INSERT INTO entries(image,path,parent,volume,offset,inode,kind,size,deleted,problem) VALUES(?,?,?,?,?,?,?,?,?,?)",
                ((key,json.dumps(["volume-2",f"generated-{i}"],separators=(",",":")),'["volume-2"]',2,16384,-1,"file",1,0,"generated index only")
                 for i in range(100001)))
        rows=self.ws.page(key,search="generated-100000")
        self.assertEqual(len(rows),1)
        self.assertIn("generated-100000",rows[0]["path"])
        selected=self.ws.page(key,search="HELLO.TXT")
        job=self.ws.submit(key,self.out,selection=[selected[0]["id"]]);self.ws.run(job)
        self.assertEqual(self.ws.job(job)["status"],"verified")
        self.assertEqual((self.target(job)/"volume-2/DOCS/HELLO.TXT").read_bytes(),b"Saved on fixture-a\n")
        self.assertFalse((self.target(job)/"volume-2/EMPTY").exists())
    def test_E_schedule_and_pause(self):
        key=self.source("fixture-a")
        job=self.ws.submit(key,self.out,"image",due=time.time()+300)
        self.ws.run(job)
        self.assertEqual(self.ws.job(job)["status"],"queued")
        self.ws.control(job,"pause")
        self.ws.run(job)
        self.assertEqual(self.ws.job(job)["status"],"paused")
        self.ws.control(job,"cancel")
        self.assertEqual(self.ws.job(job)["status"],"cancelled")
        # A manual cancelled state cannot be requeued.
        self.ws.control(job,"resume")
        self.assertEqual(self.ws.job(job)["status"],"cancelled")
    def test_F_restore_workspace_and_changed_image(self):
        from xel_desktop.jobs import Workspace
        key=self.source("fixture-a")
        job=self.ws.submit(key,self.out)
        reopened=Workspace(self.ws.state);reopened.run(job)
        self.assertEqual(reopened.job(job)["status"],"verified")
        self.assertEqual(reopened.image(key)["status"],"indexed")
        from xel_desktop.maintenance import backup,restore
        second=reopened.submit(key,self.out,"image")
        receipt=backup(reopened,self.root/"backup")
        restored=restore(receipt,self.root/"restored")
        self.assertEqual(restored.job(second)["status"],"paused")
        self.assertEqual(restored.job(job)["status"],"verified")
        self.assertEqual(restored.image(key)["status"],"indexed")
        with self.assertRaises((OSError,RuntimeError)):
            restore(receipt,self.root/"restored")
        original=Path(reopened.image(key)["path"])
        held=original.with_suffix(".held")
        original.rename(held)
        original.write_bytes(whole_disk("fixture-b"))
        try:
            with self.assertRaises(RuntimeError):reopened.run(second)
            self.assertFalse((self.target(second)/"disk.raw").exists())
        finally:
            original.unlink();held.rename(original)
if __name__=="__main__":unittest.main()
