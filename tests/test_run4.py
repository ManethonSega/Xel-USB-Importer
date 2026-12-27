"""Run 4 workflows against real worker code and durable fixture storage."""
import os
from datetime import datetime, timedelta, timezone
import csv
import io
import threading
import time
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile

from xel_importer import auth, performance, raw_fixture
from xel_importer.app import create_app
from xel_importer.jobs import csv_report, schedule_time, progress
from xel_importer.fixtures import Entry, Volume
from xel_importer.importer import ImportDenied
from fastapi.testclient import TestClient

ORIGIN="http://127.0.0.1:8765"
HEADERS={"Origin":ORIGIN,"X-Xel-Request":"1"}

class Run4Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"archive";self.root.mkdir()
        self.app=create_app(Path(tmp.name));self.db=self.app.state.db
        st=self.root.stat()
        with self.db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'xel',?)",(auth.password_hash("fixture-only-password"),))
            c.execute("INSERT INTO users VALUES(2,'other',?)",(auth.password_hash("fixture-only-password"),))
            c.execute("INSERT INTO user_roles VALUES(1,'admin')")
            c.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(self.root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("UPDATE import_settings SET min_free_bytes=0")
        self.client=TestClient(self.app,base_url=ORIGIN);self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)
        self.post("login",{"username":"xel","password":"fixture-only-password"},200)
        self.adapter=self.app.state.adapter
        self.a,self.b=self.adapter.discover()
        for source in (self.a,self.b):self.adapter.decide(source.id,1,"remember")

    def post(self,path,body,code=202):
        r=self.client.post("/api/"+path,json=body,headers=HEADERS)
        self.assertEqual(r.status_code,code,r.text)
        return r.json()

    def jobs(self):
        r=self.client.get("/api/jobs");self.assertEqual(r.status_code,200)
        return {j["id"]:j for j in r.json()}

    def wait(self,predicate,timeout=12):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            value=predicate()
            if value:return value
            time.sleep(.025)
        self.fail("Timed out: "+str(self.jobs()))

    def terminal(self,j,state):
        row=self.wait(lambda:(r if (r:=self.jobs()[j])["state"] not in ("queued","running") else None))
        self.assertEqual(row["state"],state,row)
        self.wait(lambda:j not in self.app.state.jobs.active)
        return row

    def image(self,name,source=None,**extra):
        return self.post("images",{"connection":(source or self.a).id,"root":"root","name":name,**extra})["job"]

    def test_two_images_same_device_queue_disconnect_other_progress(self):
        entered={self.a.id:threading.Event(),self.b.id:threading.Event()};release=threading.Event()
        self.addCleanup(release.set)
        original=self.adapter.read_raw
        def gate(cid,lease,offset,length):
            if offset==0:
                entered[cid].set()
                if not release.wait(8):raise RuntimeError("Gate timeout")
            return original(cid,lease,offset,length)
        with patch.object(self.adapter,"read_raw",side_effect=gate):
            j1=self.image("one");j2=self.image("two",self.b)
            self.assertTrue(entered[self.a.id].wait(4));self.assertTrue(entered[self.b.id].wait(4))
            j3=self.post("imports",{"connection":self.a.id,"root":"root","name":"three","selection":[["volume-01"]]})["job"]
            q=self.wait(lambda:(r if (r:=self.jobs()[j3])["queue_reason"]=="Waiting for physical source" else None))
            self.assertEqual(q["state"],"queued")
            self.post("jobs/"+j3+"/action",{"action":"first"},200)
            self.adapter.disconnect(self.a.id);release.set()
            self.terminal(j1,"interrupted");self.terminal(j2,"completed");self.terminal(j3,"interrupted")
        self.assertEqual((self.root/"two"/"disk.img").read_bytes(),raw_fixture.whole_disk(self.b.medium))
        self.assertTrue(self.adapter.status(self.b.id)["safe_to_remove"])
        self.assertFalse((self.root/"three").exists())

    def test_cancel_active_and_queue_pause_repeat_safe(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        original=self.adapter.read_raw
        def gate(cid,lease,offset,length):
            if offset==raw_fixture.CHUNK:
                entered.set()
                if not release.wait(8):raise RuntimeError("Gate timeout")
            return original(cid,lease,offset,length)
        with patch.object(self.adapter,"read_raw",side_effect=gate):
            j=self.image("active");self.assertTrue(entered.wait(4))
            k=self.image("queued")
            self.post("jobs/"+k+"/action",{"action":"pause"},200)
            self.post("jobs/"+k+"/action",{"action":"pause"},200)
            self.terminal(k,"interrupted")
            self.post("jobs/"+j+"/action",{"action":"cancel"},200)
            self.post("jobs/"+j+"/action",{"action":"cancel"},200)
            release.set();self.terminal(j,"cancelled")
        self.assertTrue((self.root/"active"/"disk.img").is_file())
        self.assertFalse((self.root/"queued").exists())
        self.assertTrue(self.adapter.status(self.a.id)["safe_to_remove"])
        self.post("images/"+k+"/resume",{"connection":self.a.id})
        self.terminal(k,"completed")
        n=self.post("jobs/"+j+"/retry",{"name":"new-image","connection":self.a.id})["job"]
        self.terminal(n,"completed")
        self.assertNotEqual(n,j)
        self.assertTrue((self.root/"active"/"disk.img").is_file())

    def test_schedule_changed_source_and_cancelled_scan_restart(self):
        due=(datetime.now(timezone.utc)+timedelta(seconds=1.5)).isoformat()
        j=self.image("scheduled",local_time=due,timezone="UTC")
        self.adapter.disconnect(self.a.id)
        other=self.adapter.attach("demo-1","fixture-b","Different medium")
        self.adapter.approve(other.id,1)
        self.terminal(j,"interrupted")
        self.assertFalse((self.root/"scheduled").exists())
        self.post("images/"+j+"/resume",{"connection":other.id},403)
        self.adapter.disconnect(other.id)
        i=self.image("valid",self.b);self.terminal(i,"completed")
        due=(datetime.now(timezone.utc)+timedelta(minutes=1)).isoformat()
        r=self.post("images/"+i+"/recover",{"root":"root","name":"held","mode":"metadata","local_time":due,"timezone":"UTC"})["job"]
        self.post("jobs/"+r+"/action",{"action":"cancel"},200);self.terminal(r,"cancelled")
        retry=self.post("jobs/"+r+"/retry",{"name":"fresh"})["job"];self.terminal(retry,"completed")
        self.assertTrue((self.root/"fresh"/"_OST.TXT").is_file());self.assertFalse((self.root/"held").exists())

    def test_large_report_paging_and_complete_download(self):
        import json
        j=self.post("imports",{"connection":self.a.id,"root":"root","name":"report"})["job"]
        self.terminal(j,"completed")
        with self.db.connect() as c:
            c.executemany("INSERT INTO import_entries(job_id,path,kind,bytes,status) VALUES(?,?,'file',1,'pending')",
                          ((j,json.dumps(["item-%05d"%n])) for n in range(2400)))
            c.execute("UPDATE jobs SET state='interrupted' WHERE id=?",(j,))
            total=c.execute("SELECT COUNT(*) FROM import_entries WHERE job_id=?",(j,)).fetchone()[0]
        api="/api/imports/"+j
        first=self.client.get(api).json()
        self.assertEqual(len(first["entries"]),1024)
        self.assertEqual(first["transfer_summary"]["remaining_files"],2400)
        rows=list(first["entries"])
        while first.get("next_offset") is not None:
            first=self.client.get(api+"?offset="+str(first["next_offset"])).json()
            rows.extend(first["entries"])
        self.assertEqual(len(rows),total)
        url="/api/jobs/"+j+"/report?format="
        for fmt in ("json","text"):
            data=self.client.get(url+fmt).text
            if fmt=="text":data=data.split(chr(10),1)[1]
            self.assertEqual(json.loads(data)["entries"],rows)
        output=csv.reader(io.StringIO(self.client.get(url+"csv").text))
        self.assertEqual(sum(r[0]=="entry" for r in output),total)

    def test_duplicate_reports_and_scope(self):
        for name in ("copy1","copy2"):
            j=self.post("imports",{"connection":self.a.id,"root":"root","name":name})["job"]
            self.terminal(j,"completed")
        report=self.client.get("/api/jobs/"+j+"/report").json()
        self.assertTrue(report["duplicates"])
        self.assertTrue(all(d["sha256"] for d in report["duplicates"]))
        self.assertTrue((self.root/"copy1").exists() and (self.root/"copy2").exists())
        csvdata=self.client.get("/api/jobs/"+j+"/report?format=csv")
        self.assertEqual(csvdata.status_code,200);self.assertIn("duplicate,",csvdata.text)
        self.post("logout",{},200)
        self.post("login",{"username":"other","password":"fixture-only-password"},200)
        self.assertEqual(self.client.get("/api/jobs/"+j+"/report").status_code,409)
        self.assertEqual(self.client.get("/api/jobs").json(),[])

    def test_effective_io_limits_are_per_device_and_hierarchical(self):
        with tempfile.TemporaryDirectory() as root:
            top=Path(root);parent=top/"parent";child=parent/"child"
            child.mkdir(parents=True)
            (parent/"io.max").write_text("8:0 rbps=1048576 wbps=max riops=120 wiops=max\n")
            (child/"io.max").write_text("8:0 rbps=2097152 wbps=524288 riops=max wiops=40\n8:1 rbps=max wbps=123 riops=max wiops=max\n")
            self.assertEqual(performance.io_limits([child,parent,top]),{
                "8:0":{"rbps":1048576,"wbps":524288,"riops":120,"wiops":40},
                "8:1":{"wbps":123}})
            (child/"io.max").write_text("bad cap")
            self.assertIsNone(performance.io_limits([child,parent,top]))
            (child/"io.max").unlink()
            self.assertIsNone(performance.io_limits([child,parent,top]))

    def test_io_only_cgroup_uses_actual_membership_without_cpu_controller(self):
        with tempfile.TemporaryDirectory() as root:
            top=Path(root);child=top/"system.slice"/"xel-io.service";child.mkdir(parents=True)
            (top/"cgroup.controllers").write_text("cpu memory io")
            (child/"cgroup.procs").write_text(str(os.getpid()))
            (child.parent/"io.max").write_text("")
            (child/"io.max").write_text("252:0 rbps=2097152 wbps=max riops=max wiops=max")
            (child/"io.stat").write_text("252:0 rbytes=4096 wbytes=512")
            (top/"io.stat").write_text("252:0 rbytes=99999 wbytes=99999")
            real_read=performance._read
            def read(path):
                return "0::/system.slice/xel-io.service" if path==Path("/proc/self/cgroup") else real_read(path)
            with patch.object(performance,"_read",side_effect=read):
                observed=performance.limits(top)
            self.assertTrue(observed["cgroup_v2"])
            self.assertIsNone(observed["cpu"])
            self.assertEqual(observed["io_limits"],{"252:0":{"rbps":2097152}})
            self.assertEqual(observed["io_bytes"],{"rbytes":4096,"wbytes":512})

    def test_settings_validate_and_persist(self):
        observed={"cpu":2,"memory_bytes":4*2**30,"memory_used":1,"cpu_usage_usec":1,"affinity":8,"cgroup_v2":True}
        with patch("xel_importer.performance.limits",return_value=observed):
            config=self.client.get("/api/performance").json()
            self.assertTrue(config["hard_limits_match"])
            self.assertFalse(config["profiles"]["Performance"]["available"])
            base={"cpu":2,"ram_gib":4,"slots":2,"priority":"normal","rate_mib":None}
            self.post("performance",{"profile":"Intensive",**base},409)
            result=self.post("performance",{"profile":"Eco",**base},200)
            self.assertTrue(result["pending"]);self.assertEqual(result["effective_slots"],1)
            self.assertEqual(performance.settings(self.db)["profile"],"Eco")
            result=self.post("performance",{"profile":"Custom",**base,"rate_mib":2},200)
            self.assertTrue(result["hard_limits_match"])
        for name,vals in performance.PROFILES.items():
            big={**observed,"cpu":8,"memory_bytes":16*2**30}
            self.assertEqual(performance.validate({"profile":name,**base,"deep_slots":1},big)["slots"],vals[2])

    def test_deep_scan_slot_and_aggregate_copy_rate(self):
        image=self.image("base");self.terminal(image,"completed")
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        engine=self.app.state.archives;original=engine._selection
        def gate(*args,**kwargs):
            if threading.current_thread().name.startswith("xel-job"):
                entered.set()
                if not release.wait(8):raise RuntimeError("Gate timeout")
            return original(*args,**kwargs)
        with patch.object(engine,"_selection",side_effect=gate):
            j=self.post("images/"+image+"/recover",{"root":"root","name":"deep1","mode":"deep","types":["png"]})["job"]
            self.assertTrue(entered.wait(4))
            k=self.post("images/"+image+"/recover",{"root":"root","name":"deep2","mode":"deep","types":["png"]})["job"]
            self.wait(lambda:self.jobs()[k]["queue_reason"]=="Waiting for deep-scan slot")
            self.assertEqual(self.jobs()[k]["state"],"queued")
            release.set();self.terminal(j,"completed");self.terminal(k,"completed")
        # A real shared limiter across two active copy workers, not per-job caps.
        with self.db.connect() as c:c.execute("UPDATE performance SET rate_mib=4")
        start=time.monotonic();jobs=[]
        for name,source in (("paced1",self.a),("paced2",self.b)):
            jobs.append(self.post("imports",{"connection":source.id,"root":"root","name":name})["job"])
        count=sum(self.terminal(j,"completed")["bytes_verified"] for j in jobs)
        self.assertGreaterEqual(time.monotonic()-start,count/(4*2**20)-.05)

    def test_scheduled_approval_revocation_and_space_floor(self):
        due=(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat()
        j=self.image("revoked",local_time=due,timezone="UTC")
        self.adapter.revoke(self.a.id,1)
        self.terminal(j,"interrupted")
        self.assertFalse((self.root/"revoked").exists())
        self.adapter.decide(self.a.id,1,"remember")
        due=(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat()
        j=self.image("floor",local_time=due,timezone="UTC")
        self.post("import-settings",{"min_free_bytes":2**50},200)
        row=self.terminal(j,"interrupted")
        self.assertIn("capacity",row["detail"])
        self.assertFalse((self.root/"floor").exists())

    def test_schedule_missed_on_recovery_and_dst_validation(self):
        with self.assertRaises(ImportDenied):schedule_time("2027-03-28T02:30:00+01:00","Europe/Berlin")
        with self.assertRaises(ImportDenied):schedule_time("2027-03-28T03:30:00","Europe/Berlin")
        due=(datetime.now(timezone.utc)+timedelta(minutes=1)).isoformat()
        j=self.image("future",local_time=due,timezone="UTC")
        self.app.state.jobs.shutdown()
        self.db.recover()
        row=self.jobs()[j];self.assertEqual(row["state"],"interrupted")
        self.assertIn("Schedule held",row["queue_reason"])

    def test_fast_chunk_sampling_and_exact_duplicate_distinction(self):
        due=(datetime.now(timezone.utc)+timedelta(minutes=1)).isoformat()
        j=self.image("sample",local_time=due,timezone="UTC")
        # Fast chunks across several sub-250ms calls must accumulate a real rate.
        for when,count in ((10.,0),(10.1,100),(10.2,200),(10.3,300)):
            with patch("xel_importer.jobs.time.time",return_value=when),self.db.connect() as c:
                progress(c,j,count,"copying payload")
        with self.db.connect() as c:
            row=c.execute("SELECT progress_bytes,speed FROM job_controls WHERE job_id=?",(j,)).fetchone()
        self.assertEqual(row["progress_bytes"],300);self.assertAlmostEqual(row["speed"],1000,places=4)
        self.post("jobs/"+j+"/action",{"action":"cancel"},200)
        source=self.adapter.attach("demo-1","custom-medium","Exact match fixture",volumes=(Volume("volume-01","Data","ext4",(
            Entry(("match1",),"file",b"abc"),Entry(("match2",),"file",b"abc"),Entry(("different",),"file",b"xyz"))),))
        self.adapter.approve(source.id,1)
        j=self.post("imports",{"connection":source.id,"root":"root","name":"exact"})["job"]
        self.terminal(j,"completed")
        duplicates=self.client.get("/api/jobs/"+j+"/report").json()["duplicates"]
        self.assertEqual({(d["path"][-1],d["other_path"][-1]) for d in duplicates},{("match1","match2"),("match2","match1")})
        self.assertEqual((self.root/"exact"/"volume-01"/"different").read_bytes(),b"xyz")

    def test_csv_formula_escaping(self):
        data={"id":"job","state":"failed","detail":"=1+1","entries":[{"path":["=HYPERLINK(1)"],"bytes":1,"status":"skipped","detail":"  @SUM(1)"}]}
        rows=list(csv.reader(io.StringIO(csv_report(data))))
        self.assertEqual(rows[1][-1],"'=1+1")
        self.assertEqual(rows[2][1],"'=HYPERLINK(1)")
        self.assertEqual(rows[2][-1],"'  @SUM(1)")

    def test_source_preview_reserves_physical_key_and_shared_slot(self):
        manager=self.app.state.jobs
        with manager.source_preview(self.a.device):
            same=self.image('source-wait',self.a)
            other=self.image('independent-preview-peer',self.b)
            self.wait(lambda:self.jobs()[same]['queue_reason']=='Waiting for physical source')
            self.terminal(other,'completed')
            with self.assertRaises(ImportDenied):
                with manager.source_preview(self.b.device):pass
            with self.assertRaises(ImportDenied):
                with manager.large_preview('unrelated'):pass
            self.assertEqual(self.jobs()[same]['state'],'queued')
        self.terminal(same,'completed')
        with manager.source_preview(self.a.device):pass

    def test_disk_cache_cannot_permanently_block_next_usb_import(self):
        machine=dict(memory_bytes=1000,memory_used=998)
        stats='inactive_file 800\nfile 900\nfile_dirty 25\nfile_writeback 25\nshmem 50'
        machine['reclaimable_cache']=performance.clean_cache(stats,998)
        self.assertEqual(machine['reclaimable_cache'],700)
        with patch("xel_importer.performance.limits",return_value=machine):
            with self.app.state.jobs.source_preview(self.b.device):pass
            for unsafe in (None,'file 999',stats.replace('800','1100'),
                           stats.replace('25','-1'),stats.replace('800','125')):
                machine['reclaimable_cache']=performance.clean_cache(unsafe,998)
                with self.assertRaises(ImportDenied):
                    with self.app.state.jobs.source_preview(self.b.device):pass

    def test_source_preview_quarantine_pressure_and_exception_release(self):
        manager=self.app.state.jobs
        with self.db.connect() as c:
            c.execute("INSERT INTO source_quarantine VALUES(?,?,?)",(self.a.device,"Test unconfirmed release",time.time()))
        with self.assertRaisesRegex(ImportDenied,"release unconfirmed"):
            with manager.source_preview(self.a.device):pass
        with patch("xel_importer.performance.limits",return_value={"memory_bytes":100,"memory_used":90}):
            with self.assertRaisesRegex(ImportDenied,"source preview"):
                with manager.source_preview(self.b.device):pass
        with self.assertRaisesRegex(RuntimeError,"preflight interrupted"):
            with manager.source_preview(self.b.device):
                raise RuntimeError("preflight interrupted")
        with manager.source_preview(self.b.device):pass

    def test_shutdown_drains_source_preview(self):
        manager=self.app.state.jobs
        finished=threading.Event()
        with manager.source_preview(self.a.device):
            t=threading.Thread(target=lambda:(manager.shutdown(),finished.set()))
            t.start()
            self.wait(lambda:manager.stopping)
            self.assertFalse(finished.wait(.2))
        t.join(3)
        self.assertTrue(finished.is_set())

    def test_active_source_blocks_preview_even_with_spare_slot(self):
        manager=self.app.state.jobs
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        original=self.adapter.read_raw
        def gate(cid,lease,offset,length):
            entered.set()
            if not release.wait(5):raise RuntimeError("Gate timeout")
            return original(cid,lease,offset,length)
        with patch.object(self.adapter,"read_raw",side_effect=gate):
            j=self.image("only-active-source")
            self.assertTrue(entered.wait(4))
            with self.assertRaisesRegex(ImportDenied,"source preview"):
                with manager.source_preview(self.a.device):pass
            with manager.source_preview(self.b.device):pass
            release.set()
            self.terminal(j,"completed")
