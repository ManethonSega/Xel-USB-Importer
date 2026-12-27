"""Offline install configuration, redacted diagnostics and archive portability."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from deployment.standalone import guest_install
from xel_importer import archive_portability, diagnostics, maintenance, storage, verified_image
from xel_importer.db import Database
from xel_importer.imaging import map_text

class GuestConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name)
        self.state=base/"state";self.state.mkdir(mode=0o700)
        self.tls=base/"tls";self.tls.mkdir()
        self.archive=base/"archive";self.archive.mkdir()
        self.addCleanup(patch.stopall)
        patch.object(guest_install,"UID",os.getuid()).start()
        patch.object(guest_install,"check_tls").start()

    def config(self,**kw):
        opts=dict(image="sha256:"+"a"*64,state=self.state,tls=self.tls,
                  origin="https://127.0.0.1:8765",cpu=2,ram=4,lab=True)
        return guest_install.configuration(**{**opts,**kw})["services"]["web"]

    def test_dplus_clean_guest_starts_without_device_or_capabilities(self):
        config=self.config(mode="D+")
        self.assertIn("D+",config["command"])
        self.assertEqual(config["cap_drop"],["ALL"])
        self.assertEqual(config["network_mode"],"none")
        self.assertFalse(any(k in config for k in ("privileged","devices","device_cgroup_rules")))
        with self.assertRaises(ValueError):self.config(mode="unexpected")

    def test_isolated_config(self):
        c=self.config()
        self.assertEqual(c["network_mode"],"none")
        self.assertEqual(c["pull_policy"],"never")
        self.assertEqual(c["user"],"10001:10001")
        self.assertTrue(c["read_only"])
        self.assertEqual(c["cap_drop"],["ALL"])
        self.assertEqual(c["mem_limit"],4*2**30)
        for key in ("devices","privileged","ports"):self.assertNotIn(key,c)
        self.assertTrue(all(not v["bind"]["create_host_path"] for v in c["volumes"]))
        self.assertTrue(c["volumes"][1]["read_only"])

    def test_lan_bind_is_explicit_and_private(self):
        with patch.object(guest_install,"mount_source",return_value="//nas/archive"):
            c=self.config(lab=False,archive=self.archive,origin="https://nas.local:8765",bind_ip="192.168.1.20")
            self.assertEqual(c["ports"],["192.168.1.20:8765:8765"])
            for ip in ("0.0.0.0","8.8.8.8","224.0.0.1"):
                with self.assertRaises(ValueError):self.config(lab=False,archive=self.archive,bind_ip=ip)

    def test_reject_unsafe_inputs(self):
        for kw in (dict(origin="http://127.0.0.1:8765"),dict(origin="https://other:8765"),
                   dict(origin="https://127.0.0.1:8765/path"),dict(cpu=float("nan")),dict(archive=self.archive),
                   dict(tls=self.state),dict(lab=False),dict(lab=False,archive=self.archive)):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.config(**kw)
        symlink=self.tls/"alias";symlink.symlink_to(self.state)
        with self.assertRaises(ValueError):self.config(state=symlink)
        self.state.chmod(0o755)
        with self.assertRaises(ValueError):self.config()

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name);self.db=Database(self.base/"private-state")
        self.db.bind_mode("demo")
        self.root=self.base/"archive";self.root.mkdir()
        self.data=b"a"*verified_image.CHUNK+b"b"*512
        self.img=self.root/"disk.img";self.img.write_bytes(self.data)
        self.map=self.root/"disk.map"
        rootstat=self.root.stat();imgstat=self.img.stat()
        digest=hashlib.sha256(self.data).hexdigest()
        self.digest=digest
        with self.db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'private-user','private-hash')")
            c.execute("INSERT INTO roots VALUES('root','secret-label',?,'demo',NULL,?,?)",(str(self.root),rootstat.st_dev,rootstat.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            root=json.dumps(dict(c.execute("SELECT * FROM roots").fetchone()),sort_keys=True)
            c.execute("INSERT INTO jobs(id,user_id,root_id,relative_path,operation,state,created) VALUES('job',1,'root','[]','image','completed',0)")
            c.execute("""INSERT INTO archive_tasks(job_id,parent_device,parent_inode,root_identity,parent_parts,name,output_device,output_inode,mode,byte_budget)
                      VALUES('job',?,?,?,'[]','archive',?,?,'image',?)""",(rootstat.st_dev,rootstat.st_ino,root,rootstat.st_dev,rootstat.st_ino,len(self.data)))
            c.execute("""INSERT INTO images(id,user_id,job_id,root_id,parts,filename,label,fingerprint,size,sector,engine,status,created,hash,root_identity,device,inode)
                     VALUES('i',1,'job','root','[]','disk.img','secret-image','private-fingerprint',?,512,'synthetic','completed',0,?,?,?,?)""",
                      (len(self.data),digest,root,imgstat.st_dev,imgstat.st_ino))
            c.execute("INSERT INTO image_ranges VALUES('i',0,?,'+',1,?)",(len(self.data),digest))
            image=dict(c.execute("SELECT * FROM images").fetchone())
            rows=[dict(r) for r in c.execute("SELECT * FROM image_ranges")]
            self.map.write_bytes(map_text(image,rows))
            mp=self.map.stat();c.execute("UPDATE images SET map_device=?,map_inode=?",(mp.st_dev,mp.st_ino))
            chunks=b"".join(hashlib.sha256(self.data[o:o+verified_image.CHUNK]).digest() for o in range(0,len(self.data),verified_image.CHUNK))
            c.execute("INSERT INTO verified_chunks VALUES('i',?,?,?,?,0)",(len(self.data),digest,verified_image.CHUNK,chunks))
        self.manifest=self.base/"manifest.json"

    def test_reconcile_copy_and_failures(self):
        result=archive_portability.write(self.db,"root",self.manifest)
        self.assertEqual(len(result["entries"]),2)
        copied=self.base/"copy";shutil.copytree(self.root,copied)
        self.assertEqual(archive_portability.verify_copy(self.manifest,copied),2)
        with (copied/"disk.img").open("r+b") as f:f.seek(verified_image.CHUNK);f.write(b"X")
        with self.assertRaises(RuntimeError):archive_portability.verify_copy(self.manifest,copied)
        shutil.copyfile(self.img,copied/"disk.img")
        (copied/"disk.map").unlink()
        with self.assertRaises(OSError):archive_portability.verify_copy(self.manifest,copied)
        (copied/"disk.map").symlink_to(self.map)
        with self.assertRaises(OSError):archive_portability.verify_copy(self.manifest,copied)
        self.assertEqual(self.img.read_bytes(),self.data)
        with self.assertRaises(RuntimeError):archive_portability.write(self.db,"root",self.manifest)

    def test_retained_chunk_and_map_mismatch(self):
        original=self.map.read_bytes()
        self.map.write_bytes(b"x"*len(original))
        with self.assertRaisesRegex(RuntimeError,"map differs"):archive_portability.build(self.db,"root")
        self.map.write_bytes(original)
        with self.img.open("r+b") as f:f.seek(verified_image.CHUNK);f.write(b"z")
        with self.assertRaisesRegex(RuntimeError,"chunk digest"):archive_portability.build(self.db,"root")

    def test_restore_review_and_chunks_preserved(self):
        with self.db.connect() as c:c.execute("UPDATE images SET status='indexing'")
        backup=self.base/"backup";maintenance.backup(self.db.state,backup)
        new=self.base/"new";maintenance.restore(new,backup)
        restored=Database(new)
        with restored.connect() as c:
            self.assertEqual(c.execute("SELECT status FROM images").fetchone()[0],"index interrupted")
            self.assertEqual(c.execute("SELECT sha256 FROM verified_chunks").fetchone()[0],self.digest)
        with self.assertRaises(storage.StorageDenied):archive_portability.build(restored,"root")
        maintenance.review_root(restored,"root")
        self.assertEqual(len(archive_portability.build(restored,"root")["entries"]),2)
        self.assertEqual(self.img.read_bytes(),self.data)

    def test_setup_requires_matching_verified_sample(self):
        def status():
            return diagnostics.report(self.db,1,"demo",True)["setup_steps"][-1]["status"]
        with self.db.connect() as c:
            c.execute("INSERT INTO jobs VALUES('ordinary',1,NULL,'root','[]','import','completed',1,'verified')")
        self.assertEqual(status(),"Pending")
        with self.db.connect() as c:
            c.execute("INSERT INTO jobs VALUES('sample',1,NULL,'root','[]','sample','completed',2,'setup')")
            c.execute("INSERT INTO manifests VALUES('sample','example',16,?,0)",("a"*64,))
        self.assertEqual(status(),"Pending")
        with self.db.connect() as c:
            c.execute("UPDATE manifests SET verified=1 WHERE job_id='sample'")
        self.assertEqual(status(),"Review")

    def test_diagnostics_redacted_and_blocked(self):
        result=diagnostics.report(self.db,1,"C",True)
        self.assertEqual(result["setup_steps"][0]["status"],"Blocked")
        self.assertFalse(result["activation"]["effective"])
        self.assertIn("resources",result)
        raw=json.dumps(result)
        for secret in ("private-user","private-hash","secret-label","secret-image","private-fingerprint",str(self.base)):
            self.assertNotIn(secret,raw)

    def test_tool_digest_mismatch_and_absence(self):
        tool=self.base/"ddrescue";tool.write_bytes(b"tool")
        manifest=self.base/"hashes";manifest.write_text(hashlib.sha256(b"tool").hexdigest()+"  "+str(tool)+"\n")
        with patch.object(diagnostics,"TOOL_HASHES",manifest),patch.object(diagnostics.shutil,"which",return_value=str(tool)):
            self.assertEqual(diagnostics.tool_integrity({"ddrescue":True})["ddrescue"],"matches")
            tool.write_bytes(b"changed")
            self.assertEqual(diagnostics.tool_integrity({"ddrescue":True})["ddrescue"],"mismatch")
            self.assertEqual(diagnostics.tool_integrity({"ddrescue":False})["ddrescue"],"missing")
