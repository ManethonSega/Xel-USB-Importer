import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from xel_importer import auth, storage
from xel_importer.app import create_app
from xel_importer.db import Database, MIGRATIONS
from xel_importer.devices import SourceDenied
from deployment.dplus.fd_probe import run_probe, pass_fixture
from deployment.c.inventory import usb_inventory, CandidateObserver
import socket

ORIGIN = "http://127.0.0.1:8765"
HEADERS = {"Origin":ORIGIN,"X-Xel-Request":"1"}
PASSWORD = "fixture-only-passphrase"

class FoundationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state=Path(self.temp.name)
        self.app=create_app(self.state)
        self.db=self.app.state.db
        self.root=self.state/"archive"
        self.root.mkdir()
        st=self.root.stat()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash(PASSWORD),))
            conn.execute("INSERT INTO user_roles VALUES(1,'admin')")
            conn.execute("INSERT INTO roots VALUES ('demo','Fixture archive',?,'demo',NULL,?,?)",(str(self.root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES (1,'demo')")
            conn.execute("INSERT INTO roots VALUES ('hidden','Hidden',?,'demo',NULL,?,?)",(str(self.root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO roots VALUES ('missing','Missing share',?,'cifs','//example/archive',NULL,NULL)",(str(self.state/"absent"),))
            conn.execute("INSERT INTO root_grants VALUES (1,'missing')")
        self.client=TestClient(self.app,base_url=ORIGIN)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)

    def login(self):
        return self.client.post("/api/login",json={"username":"xel","password":PASSWORD},headers=HEADERS)

    def post(self,path,body):
        return self.client.post(path,json=body,headers=HEADERS)

    def test_offline_assets(self):
        for p in ("/","/assets/app.js","/assets/style.css"):
            r=self.client.get(p)
            self.assertEqual(r.status_code,200)
            self.assertNotIn("https://",r.text)
            self.assertIn("connect-src 'self'",r.headers["content-security-policy"])
        self.assertEqual(self.client.get("/assets/../state.sqlite").status_code,404)

    def test_session_auth_and_expiry(self):
        self.assertEqual(self.client.get("/api/setup").status_code,401)
        self.assertEqual(self.post("/api/login",{"username":"xel","password":"wrong"}).status_code,401)
        r=self.login()
        self.assertEqual(r.status_code,200)
        self.assertIn("HttpOnly",r.headers["set-cookie"])
        self.assertIn("SameSite=strict",r.headers["set-cookie"])
        self.assertEqual(self.client.get("/api/setup").status_code,200)
        with self.db.connect() as conn:
            self.assertNotEqual(conn.execute("SELECT token_hash FROM sessions").fetchone()[0],self.client.cookies["xel_session"])
            conn.execute("UPDATE sessions SET expires=?",(time.time()-1,))
        self.assertEqual(self.client.get("/api/setup").status_code,401)

    def test_csrf_and_host(self):
        self.assertEqual(self.client.post("/api/login",json={"username":"xel","password":PASSWORD}).status_code,403)
        self.assertEqual(self.client.post("/api/login",headers={"Origin":"http://wrong","X-Xel-Request":"1"},json={"username":"xel","password":PASSWORD}).status_code,403)
        self.assertEqual(self.client.get("/",headers={"Host":"wrong"}).status_code,400)
        self.login()
        self.assertEqual(self.client.post("/api/folders",json={"root":"demo","name":"wrong"}).status_code,403)
        self.assertFalse((self.root/"wrong").exists())

    def test_logout(self):
        self.login()
        token=self.client.cookies["xel_session"]
        self.assertEqual(self.post("/api/logout",{}).status_code,200)
        self.assertIsNone(auth.lookup(self.db,token))

    def test_root_scope_and_create(self):
        self.login()
        setup=self.client.get("/api/setup").json()
        self.assertEqual({r["id"] for r in setup["roots"]},{"demo","missing"})
        self.assertFalse(next(r for r in setup["roots"] if r["id"]=="missing")["available"])
        self.assertEqual(self.post("/api/folders",{"root":"demo","parts":[],"name":"one"}).status_code,201)
        self.assertEqual(self.post("/api/folders",{"root":"demo","parts":["one"],"name":"مرحبا"}).status_code,201)
        self.assertEqual(self.client.get("/api/folders",params={"root":"demo","parts":"one"}).json(),{"folders":["مرحبا"]})
        for target in ("hidden","missing"):
            self.assertEqual(self.post("/api/folders",{"root":target,"name":"deny"}).status_code,403)
        self.assertEqual(self.post("/api/folder-requests",{"path":"/new"}).status_code,201)
        self.assertEqual(self.client.get("/api/folders",params={"root":"hidden"}).status_code,403)

    def test_revoked_destination_and_missing_tools(self):
        self.login()
        with patch("xel_importer.app.shutil.which",return_value=None):
            data=self.client.get("/api/setup").json()
            self.assertFalse(any(data["tools"].values()))
            self.assertFalse(data["live_usb"])
        with self.db.connect() as conn:
            conn.execute("DELETE FROM root_grants WHERE root_id='demo'")
        self.assertEqual(self.post("/api/folders",{"root":"demo","name":"denied"}).status_code,403)
        self.assertFalse((self.root/"denied").exists())

    def test_path_escape_and_symlink(self):
        self.login()
        outside=self.state/"outside"
        outside.mkdir()
        (self.root/"link").symlink_to(outside,target_is_directory=True)
        for parts in ([".."],["/"],["link"],["a\\b"]):
            self.assertEqual(self.post("/api/folders",{"root":"demo","parts":parts,"name":"escape"}).status_code,403)
        self.assertEqual(list(outside.iterdir()),[])
        self.assertEqual(self.client.get("/api/folders",params={"root":"demo"}).json(),{"folders":[]})
        for name in ("..","x/y","x\\y",""):
            self.assertEqual(self.post("/api/folders",{"root":"demo","name":name}).status_code,403)

    def test_mount_fallback_and_replaced_root(self):
        self.login()
        (self.state/"absent").mkdir()
        self.assertEqual(self.post("/api/folders",{"root":"missing","name":"no"}).status_code,403)
        self.assertFalse((self.state/"absent"/"no").exists())
        self.root.rename(self.state/"old")
        self.root.mkdir()
        self.assertEqual(self.post("/api/folders",{"root":"demo","name":"no"}).status_code,403)

    def test_cifs_validation(self):
        root={"kind":"cifs","path":"/fixture","source":"//example/share"}
        with patch("xel_importer.storage.mount_id",return_value=9):
            with patch("xel_importer.storage.mount_records",return_value=iter([(9,"/fixture","cifs","//example/share",["rw"])])):
                fd=os.open(self.root,os.O_RDONLY)
                try:
                    storage.validate_root(fd,root)
                finally:
                    os.close(fd)
            for record in [(9,"/fixture","ext4","//example/share",["rw"]),(9,"/fixture","cifs","//wrong/share",["rw"]),(9,"/fixture","cifs","//example/share",["ro"])]:
                with patch("xel_importer.storage.mount_records",return_value=iter([record])):
                    fd=os.open(self.root,os.O_RDONLY)
                    try:
                        with self.assertRaises(storage.StorageDenied):storage.validate_root(fd,root)
                    finally:os.close(fd)

    def test_synthetic_source_boundaries(self):
        a=self.app.state.adapter
        for c in (a.attach("internal","pool","Pool",system=True),a.attach("demo-3","unapproved","USB"),a.attach("demo-4","unknown","Unknown",read_only=False)):
            self.assertNotIn(c.id,[x.id for x in a.discover()])
            with self.assertRaises(SourceDenied):a.approve(c.id,1)
        c=a.discover()[0]
        with self.assertRaises(SourceDenied):a.open_readonly(c.id,1)
        a.approve(c.id,1)
        lease=a.open_readonly(c.id,1)
        with self.assertRaises(SourceDenied):a.open_readonly(c.id,1)
        self.assertTrue(a.status(c.id)["busy"])
        self.assertTrue(a.read(c.id,lease,0,8))
        a.revoke(c.id,1)
        self.assertTrue(a.status(c.id)["busy"])
        with self.assertRaises(SourceDenied):a.read(c.id,lease,0,8)
        a.close(c.id,lease)
        self.assertFalse(a.status(c.id)["busy"])
        replacement=a.attach(c.port,c.medium,c.label)
        self.assertNotEqual(c.id,replacement.id)
        with self.assertRaises(SourceDenied):a.open_readonly(c.id,1)
        with self.assertRaises(SourceDenied):a.open_readonly(replacement.id,1)
        with self.assertRaises(SourceDenied):a.open_readonly("/dev/sda",1)

    def test_sample_test_and_durable_manifest(self):
        self.login()
        source=self.client.get("/api/sources").json()["sources"][0]["id"]
        result=self.post("/api/sample-test",{"root":"demo","connection":source}).json()
        self.assertTrue(result["verified"])
        self.assertTrue((self.root/result["file"]).is_file())
        self.assertEqual(self.client.get("/api/jobs").json()[0]["state"],"completed")
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT verified FROM manifests").fetchone()[0],1)
        self.assertEqual(self.post("/api/sample-test",{"root":"demo","connection":"/dev/sda"}).status_code,403)

    def test_setup_sample_report_and_legacy_path(self):
        self.login()
        self.assertEqual(self.post("/api/folders",{"root":"demo","name":"sample-folder"}).status_code,201)
        source=self.client.get("/api/sources").json()["sources"][0]["id"]
        result=self.post("/api/sample-test",{"root":"demo","connection":source,"parts":["sample-folder"]}).json()
        job=result["job"];path="/api/jobs/"+job+"/report"
        data=self.client.get(path)
        self.assertEqual(data.status_code,200,data.text)
        self.assertEqual(data.json()["entries"][0]["path"],[result["file"]])
        self.assertEqual(data.json()["destination"],["demo","sample-folder"])
        self.assertIn("entry,",self.client.get(path+"?format=csv").text)
        self.assertEqual(self.client.get("/api/jobs").json()[0]["destination"],["sample-folder"])
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET relative_path='sample-folder' WHERE id=?",(job,))
            conn.execute("UPDATE manifests SET relative_path=? WHERE job_id=?",(result["file"],job))
        self.assertEqual(self.client.get(path).json()["entries"][0]["path"],[result["file"]])
        self.assertEqual(self.client.get("/api/jobs").json()[0]["destination"],["sample-folder"])

    def test_import_api_end_to_end_and_authorization(self):
        self.assertEqual(self.client.get("/api/device-history").status_code,401)
        self.login()
        source=self.client.get("/api/sources").json()["sources"][0]["id"]
        inventory="/api/sources/"+source+"/inventory"
        self.assertEqual(self.client.get(inventory).status_code,403)
        self.assertEqual(self.post("/api/sources/decision",{"connection":source,"decision":"once"}).status_code,200)
        data=self.client.get(inventory).json()
        self.assertGreater(len(data["volumes"]),1)
        self.assertTrue(data["entries"])
        body={"connection":source,"root":"demo","name":"API archive","selection":None}
        self.assertEqual(self.client.post("/api/imports",json=body).status_code,403)
        self.assertEqual(self.post("/api/import-settings",{"min_free_bytes":0}).json(),{"min_free_bytes":0})
        preview=self.post("/api/imports/preflight",body).json()
        self.assertTrue(preview["can_start"],preview)
        self.assertGreater(preview["files"],0)
        start=self.post("/api/imports",body)
        self.assertEqual(start.status_code,202,start.text)
        job=start.json()["job"]
        for _ in range(250):
            r=self.client.get("/api/imports/"+job)
            self.assertEqual(r.status_code,200)
            result=r.json()
            if result["state"] not in ("queued","running"):break
            time.sleep(.02)
        self.assertEqual(result["state"],"completed",result)
        self.assertEqual(result["verified_files"],preview["files"])
        self.assertTrue(all(e["expected_hash"] for e in result["entries"] if e["kind"]=="file"))
        self.assertTrue((self.root/"API archive").is_dir())
        self.assertEqual(self.client.get(inventory).status_code,403)
        self.assertEqual(self.post("/api/imports/"+job+"/resume",{"connection":source}).status_code,409)
        history=self.client.get("/api/device-history").json()["connections"]
        self.assertTrue(any(j["id"]==job for c in history for j in c["jobs"]))
        self.assertEqual(self.post("/api/sources/release",{"connection":source}).status_code,200)
        new=self.post("/api/demo/reconnect",{"connection":"fixture-a"})
        self.assertEqual(new.status_code,200)
        self.assertNotEqual(new.json()["source"],source)
        self.assertEqual(self.post("/api/logout",{}).status_code,200)
        self.assertEqual(self.client.get("/api/imports/"+job).status_code,401)

    def test_image_api_and_detached_recovery(self):
        self.assertEqual(self.client.get("/api/images").status_code,401)
        self.login()
        source=self.client.get("/api/sources").json()["sources"][0]["id"]
        body={"connection":source,"root":"demo","name":"API image"}
        self.assertEqual(self.post("/api/images/preflight",body).status_code,403)
        self.post("/api/sources/decision",{"connection":source,"decision":"once"})
        preview=self.post("/api/images/preflight",body)
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertGreater(preview.json()["size"],0)
        self.assertEqual(self.client.post("/api/images",json=body).status_code,403)
        start=self.post("/api/images",body)
        self.assertEqual(start.status_code,202,start.text)
        j=start.json()["job"]
        def wait(job):
            for _ in range(500):
                response=self.client.get("/api/archive-jobs/"+job)
                self.assertEqual(response.status_code,200,response.text)
                data=response.json()
                if data["state"] not in ("queued","running"):return data
                time.sleep(.02)
            self.fail("Job did not reach a terminal state")
        self.assertEqual(wait(j)["state"],"completed")
        self.assertEqual(self.post("/api/sources/release",{"connection":source}).status_code,200)
        self.assertTrue(self.post("/api/images/"+j+"/verify",{}).json()["matches"])
        scan=self.client.get("/api/images/"+j+"/inspect").json()
        self.assertTrue(scan["supported"])
        result=self.post("/api/images/"+j+"/recover",{"root":"demo","name":"API recovery","mode":"metadata"})
        self.assertEqual(result.status_code,202,result.text)
        self.assertEqual(wait(result.json()["job"])["state"],"completed")
        self.assertTrue((self.root/"API recovery"/"_OST.TXT").is_file())
        self.assertTrue(self.post("/api/images/"+j+"/verify",{}).json()["matches"])
        all_images=self.client.get("/api/images?q=API").json()["images"]
        self.assertEqual(all_images[0]["id"],j)
        self.assertEqual(len(all_images[0]["recovery_runs"]),1)
        self.assertEqual(self.client.get("/api/jobs").status_code,200)
        self.post("/api/logout",{})
        self.assertEqual(self.client.get("/api/images/"+j+"/inspect").status_code,401)

    def test_recover_restart(self):
        source=self.app.state.adapter.discover()[0]
        self.app.state.adapter.approve(source.id,1)
        with self.db.connect() as conn:
            conn.execute("INSERT INTO jobs VALUES ('j',1,?,'demo','','copy','running',1,'')",(source.id,))
        reopened=Database(self.state)
        reopened.recover()
        with reopened.connect() as conn:
            self.assertEqual(conn.execute("SELECT state FROM jobs WHERE id='j'").fetchone()[0],"interrupted")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_grants").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM connections WHERE attached=1").fetchone()[0],0)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],len(MIGRATIONS))

    def test_real_modes_disabled_and_secure_cookie(self):
        for mode in ("C","D+"):
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(ValueError):create_app(Path(d),mode,ORIGIN)
                app=create_app(Path(d),mode,"https://localhost")
                with app.state.db.connect() as conn:
                    conn.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash(PASSWORD),))
                with TestClient(app,base_url="https://localhost") as client:
                    headers={"Origin":"https://localhost","X-Xel-Request":"1"}
                    r=client.post("/api/login",json={"username":"xel","password":PASSWORD},headers=headers)
                    self.assertIn("Secure",r.headers["set-cookie"])
                    self.assertFalse(client.get("/api/setup").json()["live_usb"])
                    self.assertEqual(client.get("/api/sources").json()["sources"],[])
                    self.assertEqual(client.post("/api/sample-test",json={"root":"fake","connection":"x"},headers=headers).status_code,409)
                    with self.assertRaises(SourceDenied):app.state.adapter.open_readonly("anything",1)

    def test_singleton(self):
        with self.assertRaises(RuntimeError):
            with self.db.singleton():
                pass

class ProbeTests(unittest.TestCase):
    def test_descriptor_transfer(self):
        self.assertIn("PASS",run_probe())
        a,b=socket.socketpair()
        with a,b:
            with self.assertRaises(PermissionError):pass_fixture(a,b,"/dev/sda")

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            self.assertFalse(usb_inventory(base/"missing")["available"])
            for name,cls in [("1-1:1.0","08"),("1-2:1.0","03")]:
                node=base/name;node.mkdir();(node/"bInterfaceClass").write_text(cls)
            r=usb_inventory(base)
            self.assertEqual(r["candidates"],[{"interface":"1-1:1.0","qualified":False}])
            self.assertFalse(r["qualified"])
            observer=CandidateObserver()
            first=observer.update(r)[0]
            self.assertFalse(first["qualified"])
            self.assertEqual(observer.update(r),[])
            (base/"1-1:1.0"/"bInterfaceClass").write_text("03")
            self.assertEqual(observer.update(usb_inventory(base))[0]["id"],first["id"])
            (base/"1-1:1.0"/"bInterfaceClass").write_text("08")
            self.assertNotEqual(observer.update(usb_inventory(base))[0]["id"],first["id"])

if __name__=="__main__":
    unittest.main()
