import errno
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from xel_importer.db import Database
from xel_importer import storage
from xel_importer.devices import SyntheticAdapter, SourceDenied
from xel_importer.fixtures import Entry, Volume, STAMP, built_in, fingerprint
from xel_importer.filesystems import access_decision, POLICIES
from xel_importer.importer import ImportEngine, ImportDenied, CHUNK, rename_exclusive, descend, encode
from xel_importer.source_tree import DirectoryReader
from deployment.c.udev_inventory import records, Inventory

class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state=Path(self.temp.name)
        self.db=Database(self.state)
        self.root=self.state/"archive";self.root.mkdir()
        st=self.root.stat()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'xel','placeholder')")
            conn.execute("INSERT INTO users VALUES(2,'other','placeholder')")
            conn.execute("INSERT INTO roots VALUES('root','Demo archive',?,'demo',NULL,?,?)",(str(self.root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            conn.execute("UPDATE import_settings SET min_free_bytes=0")
        self.adapter=SyntheticAdapter(self.db)
        self.engine=ImportEngine(self.db,self.adapter)
        self.addCleanup(self.engine.shutdown)
        self.a,self.b=self.adapter.discover()
    
    def approved(self,source=None):
        source=source or self.a
        self.adapter.approve(source.id,1)
        return source

    def prepare(self,name="test",source=None,selection=None):
        source=self.approved(source)
        return self.engine.prepare(1,source.id,"root",[],name,selection)

    def complete(self,name="test",source=None,selection=None):
        job=self.prepare(name,source,selection)
        self.engine.run(job)
        return job,self.engine.report(1,job)

    def test_repeated_verification_never_double_counts(self):
        job,report=self.complete()
        with self.db.connect() as conn:
            entry=conn.execute("SELECT * FROM import_entries WHERE job_id=? AND kind='file' AND bytes>0 LIMIT 1",(job,)).fetchone()
        self.engine._verified(dict(id=job),entry,entry['expected_hash'])
        self.assertEqual(self.engine.report(1,job)['bytes_verified'],report['bytes_verified'])
        with self.assertRaises(ImportDenied):
            self.engine._verified(dict(id=job),dict(entry,bytes=entry['bytes']+1),entry['expected_hash'])

    def test_reviewed_import_history_outlives_profile_and_refuses_generic_resume(self):
        for kind in ('reviewed-import','mounted-open'):
            job=self.prepare(name=kind)
            with self.db.connect() as conn:
                conn.execute("UPDATE jobs SET state='interrupted' WHERE id=?",(job,))
                conn.execute("DELETE FROM reservations WHERE job_id=?",(job,))
                self.engine._event(conn,job,kind,'former profile')
                if kind=='mounted-open':
                    self.engine._event(conn,job,'mounted-released','confirmed')
            self.assertTrue(self.engine.report(1,job)['reviewed_import'])
            with self.assertRaisesRegex(ImportDenied,'fresh review'):
                self.engine.resume(1,job,self.a.id)
            with self.db.connect() as conn:
                self.assertFalse(conn.execute("SELECT 1 FROM reservations WHERE job_id=?",(job,)).fetchone())
        self.assertFalse(self.engine.report(1,self.prepare(name='ordinary')).get('reviewed_import'))

    def test_complete_multivolume_inventory_and_bytes(self):
        before=fingerprint(self.adapter.trees[self.a.id])
        job,report=self.complete()
        self.assertEqual(report["state"],"completed",report["detail"])
        self.assertEqual(report["verified_files"],6)
        root=self.root/"test"
        expected=set()
        for v in built_in(self.a.medium):
            expected.add(v.id)
            for e in v.entries:
                path=root/v.id
                for part in e.path:path=path/part
                expected.add(str(path.relative_to(root)))
                if e.kind=="dir":
                    self.assertTrue(path.is_dir())
                    self.assertEqual(path.stat().st_mtime_ns,e.mtime_ns)
                else:
                    self.assertEqual(path.stat().st_mtime_ns,e.mtime_ns)
                    self.assertEqual(path.read_bytes(),e.data)
                    record=next(x for x in report["entries"] if x["path"]==[v.id,*e.path])
                    self.assertEqual(record["expected_hash"],hashlib.sha256(e.data).hexdigest())
        self.assertEqual({str(p.relative_to(root)) for p in root.rglob("*")},expected)
        self.assertEqual(fingerprint(self.adapter.trees[self.a.id]),before)
        self.assertTrue(self.adapter.status(self.a.id)["safe_to_remove"])
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],0)
        self.assertNotIn(".xel",str(list(root.iterdir())))
    
    def test_tracked_ancestor_reuses_connection_without_stale_snapshot(self):
        job,report=self.complete()
        self.assertEqual(report["state"],"completed",report["detail"])
        row=self.engine._record(job)
        path=("volume-01","Documents","Nested")
        fd=storage.absolute_directory(self.root/"test")
        try:
            with patch.object(self.db,"connect",wraps=self.db.connect) as connections:
                with self.engine._tracked_dir(row,fd,path) as child:
                    self.assertEqual(os.fstat(child).st_ino,(self.root/"test"/Path(*path)).stat().st_ino)
                self.assertEqual(connections.call_count,1)
            real_open=os.open
            def change_entry(name,*args,**kwargs):
                if name=="Nested":
                    with self.db.connect() as conn:
                        conn.execute("UPDATE import_entries SET inode=inode+1 WHERE job_id=? AND path=?",
                                     (job,encode(path)))
                return real_open(name,*args,**kwargs)
            with patch("xel_importer.importer.os.open",side_effect=change_entry):
                with self.assertRaisesRegex(ImportDenied,"Tracked directory changed"):
                    with self.engine._tracked_dir(row,fd,path):pass
        finally:os.close(fd)

    def test_run17a_post_release_corruption_not_completed(self):
        job=self.prepare()
        close=self.adapter.close
        def tamper(*args):
            close(*args)
            target=next(p for p in (self.root/"test").rglob("*") if p.is_file())
            target.write_bytes(b"corrupted after source release")
        with patch.object(self.adapter,"close",side_effect=tamper):
            self.engine.run(job)
        self.assertNotEqual(self.engine.report(1,job)["state"],"completed")

    def test_run17a_hardlinked_published_file_not_completed(self):
        job=self.prepare()
        close=self.adapter.close
        injected=False
        def tamper(*args):
            nonlocal injected
            close(*args)
            target=next(p for p in (self.root/"test").rglob("*") if p.is_file())
            os.link(target,self.state/"unexpected-hardlink")
            injected=True
        with patch.object(self.adapter,"close",side_effect=tamper):
            self.engine.run(job)
        self.assertTrue(injected)
        self.assertNotEqual(self.engine.report(1,job)["state"],"completed")

    def test_select_deep_subtree_and_single_file(self):
        selection=[["volume-01","Documents","Nested"],["volume-02","Photos","photo.txt"]]
        _,report=self.complete(selection=selection)
        self.assertEqual(report["state"],"completed",report["detail"])
        self.assertEqual(report["selection"],selection)
        self.assertEqual(report["verified_files"],2)
        self.assertTrue((self.root/"test/volume-01/Documents/Nested/sample.bin").is_file())
        self.assertTrue((self.root/"test/volume-02/Photos/photo.txt").is_file())
        self.assertFalse((self.root/"test/volume-01/.hidden.txt").exists())
        self.assertFalse((self.root/"test/volume-02/Empty album").exists())

    def test_approval_scope_remember_block_and_ambiguity(self):
        with self.assertRaises(SourceDenied):self.engine.inventory(1,self.a.id)
        self.adapter.decide(self.a.id,1,"remember")
        self.assertEqual(self.adapter.describe(self.a.id,1)["authorization"],"remembered")
        self.assertNotEqual(self.adapter.describe(self.a.id,2)["authorization"],"remembered")
        old=self.a
        self.adapter.disconnect(old.id)
        a=self.adapter.attach(old.port,old.medium,old.label,device=old.device,model=old.model)
        self.assertEqual(self.adapter.describe(a.id,1)["authorization"],"remembered")
        self.adapter.attach("demo-2",a.medium,a.label,device="second-reader",model=a.model)
        self.assertFalse(self.adapter.describe(a.id,1)["recognition_reliable"])
        self.assertEqual(self.adapter.describe(a.id,1)["authorization"],"ask")
        with self.assertRaises(SourceDenied):self.adapter.decide(a.id,1,"remember")
        self.adapter.disconnect(self.adapter.discover()[1].id)
        self.adapter.decide(a.id,1,"block")
        with self.assertRaises(SourceDenied):self.adapter.approve(a.id,1)
        self.adapter.decide(a.id,1,"unblock")
        self.assertEqual(self.adapter.describe(a.id,1)["authorization"],"ask")
        self.adapter.approve(a.id,1);lease=self.adapter.open_readonly(a.id,1)
        self.assertFalse(self.adapter.status(a.id)["safe_to_remove"])
        with self.assertRaises(SourceDenied):self.adapter.release(a.id)
        self.adapter.revoke(a.id,1)
        with self.assertRaises(SourceDenied):self.adapter.read_file(a.id,lease,"volume-01",("source.txt",),0,1)
        self.assertFalse(self.adapter.status(a.id)["safe_to_remove"])
        self.adapter.close(a.id,lease)
        self.assertTrue(self.adapter.status(a.id)["safe_to_remove"])
        self.adapter.release(a.id)
        with self.assertRaises(SourceDenied):self.adapter.inspect(a.id,1)
        replacement=self.adapter.attach(old.port,"different-card",old.label,device=old.device,model=old.model,reliable=False)
        self.assertEqual(self.adapter.describe(replacement.id,1)["authorization"],"ask")
        with self.db.connect() as conn:
            self.assertGreaterEqual(conn.execute("SELECT COUNT(*) FROM source_events").fetchone()[0],10)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM devices WHERE id=?",(old.device,)).fetchone()[0],1)
    
    def test_revoke_cannot_erase_a_remembered_block(self):
        self.adapter.decide(self.a.id,1,"block")
        self.adapter.decide(self.a.id,1,"revoke")
        self.adapter.disconnect(self.a.id)
        again=self.adapter.attach(self.a.port,self.a.medium,self.a.label)
        self.assertEqual(self.adapter.describe(again.id,1)["authorization"],"blocked")
        with self.assertRaises(SourceDenied):self.adapter.approve(again.id,1)
        self.adapter.decide(again.id,1,"unblock")
        self.assertEqual(self.adapter.describe(again.id,1)["authorization"],"ask")

    def test_filesystem_policy_and_partial_explicit_report(self):
        volumes=tuple(Volume("volume-"+str(i),fs,fs,(Entry(("sample",),"file",fs.encode()),))
                      for i,fs in enumerate(("ntfs","exfat","fat32","ext4")))
        volumes+=(
            Volume("dirty","Dirty","ntfs",(Entry(("secret",),"file",b"never read"),),clean=False),
            Volume("locked","Locked","ntfs",(),locked=True),
            Volume("unknown","Unknown","hfs",()),
            Volume("unsafe","Unsafe","ext4",(),block_read_only=False),
        )
        source=self.adapter.attach("demo-1","multi","Multi",volumes=volumes)
        self.approved(source)
        inventory=self.engine.inventory(1,source.id)
        self.assertEqual([x["status"] for x in inventory["volumes"]],
                         ["readable"]*4+["dirty","locked","unsupported","unsafe"])
        self.assertNotIn(["dirty","secret"],[e["path"] for e in inventory["entries"]])
        before=fingerprint(volumes)
        _,report=self.complete(source=source)
        self.assertEqual(report["state"],"failed")
        self.assertEqual(report["verified_files"],4)
        self.assertIn("Partial import",report["detail"])
        self.assertFalse((self.root/"test/dirty").exists())
        self.assertEqual(fingerprint(volumes),before)
        for fs in POLICIES:
            self.assertEqual(access_decision(fs,block_read_only=True,clean=True,locked=False,driver_qualified=False)[0],"unqualified")
        self.assertIn("noload",POLICIES["ext4"].options)
        self.assertEqual(access_decision("ext4",block_read_only=True,clean=None,locked=False,driver_qualified=True)[0],"dirty")

    def test_deep_paths_collisions_invalid_names_and_links(self):
        components=tuple("d"*105+str(i) for i in range(40))
        entries=tuple(Entry(components[:i],"dir") for i in range(1,len(components)+1))
        deep=(*components,"résumé.txt")
        entries+=(Entry(deep,"file",b"deep"),Entry(("A.txt",),"file",b"A"),Entry(("a.txt",),"file",b"a"),
                  Entry(("x"*256,),"file",b"too long"),Entry(("link",),"link",note="Symbolic link target not copied"),
                  Entry(("bad\\name",),"file",b"unrepresentable"),Entry(("safe",),"file",b"ok"))
        source=self.adapter.attach("demo-1","deep","Deep",volumes=(Volume("volume-01","Data","ext4",entries),))
        _,report=self.complete(source=source)
        self.assertEqual(report["state"],"failed",report["detail"])
        self.assertEqual(report["verified_files"],2)
        errors=[e for e in report["issues"] if e["severity"]=="error"]
        self.assertEqual({e["path"][-1] for e in errors},{"A.txt","a.txt","x"*256,"link","bad\\name"})
        fd=os.open(self.root/"test"/"volume-01",os.O_RDONLY|os.O_DIRECTORY)
        try:
            with descend(fd,deep[:-1]) as parent:
                raw=os.open(deep[-1],os.O_RDONLY,dir_fd=parent)
                with os.fdopen(raw,"rb") as f:self.assertEqual(f.read(),b"deep")
        finally:os.close(fd)

    def test_preflight_reservation_conflicts_and_revoked_root(self):
        self.approved(self.a);self.approved(self.b)
        a=self.engine.preview(1,self.a.id,"root",[],"first",None)
        b=self.engine.preview(1,self.b.id,"root",[],"second",None)
        free=max(a["estimated_allocation_bytes"],b["estimated_allocation_bytes"])+4096
        with patch("xel_importer.importer.free_bytes",return_value=free):
            job=self.engine.prepare(1,self.a.id,"root",[],"first",None)
            self.assertFalse(self.engine.preview(1,self.b.id,"root",[],"second",None)["can_start"])
            with self.assertRaises(ImportDenied):self.engine.prepare(1,self.b.id,"root",[],"second",None)
            self.assertFalse(self.engine.preview(1,self.b.id,"root",[],"first",None)["can_start"])
        with self.db.connect() as conn:
            conn.execute("DELETE FROM root_grants WHERE user_id=1")
        self.engine.run(job)
        with self.assertRaises(storage.StorageDenied):self.engine.report(1,job)
        with self.db.connect() as conn:self.assertEqual(conn.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone()[0],"interrupted")
        self.assertFalse((self.root/"first").exists())
        with self.db.connect() as conn:self.assertEqual(conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],0)

    def test_disconnect_resume_wrong_media_then_correct_and_other_job(self):
        first=self.prepare("first");second=self.prepare("second",self.b)
        read=self.adapter.read_file
        triggered=False
        def unplug(cid,lease,volume,path,offset,length):
            nonlocal triggered
            if cid==self.a.id and path[-1]=="sample.bin" and offset>=CHUNK and not triggered:
                triggered=True;self.adapter.disconnect(cid)
            return read(cid,lease,volume,path,offset,length)
        with patch.object(self.adapter,"read_file",side_effect=unplug):self.engine.run(first)
        report=self.engine.report(1,first)
        self.assertEqual(report["state"],"interrupted")
        self.assertTrue(any(p.stat().st_size>=CHUNK for p in (self.root/report["retained_staging"]).iterdir()))
        self.assertGreater(report["verified_files"],0)
        self.engine.run(second)
        self.assertEqual(self.engine.report(1,second)["state"],"completed")
        wrong=self.adapter.attach("demo-1","wrong","Sample USB A")
        self.approved(wrong)
        with self.assertRaises(ImportDenied):self.engine.resume(1,first,wrong.id)
        correct=self.adapter.attach("demo-1",self.a.medium,self.a.label)
        self.approved(correct)
        self.engine.resume(1,first,correct.id);self.engine.run(first)
        self.assertEqual(self.engine.report(1,first)["state"],"completed")

    def test_source_revoke_mid_file_and_resume(self):
        job=self.prepare();read=self.adapter.read_file
        def revoke(cid,lease,volume,path,offset,length):
            data=read(cid,lease,volume,path,offset,length)
            if path[-1]=="sample.bin" and offset==0:
                self.adapter.revoke(cid,1)
            return data
        with patch.object(self.adapter,"read_file",side_effect=revoke):self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        self.assertTrue(self.adapter.status(self.a.id)["safe_to_remove"])
        self.assertEqual(self.adapter.describe(self.a.id,1)["authorization"],"ask")
        self.approved();self.engine.resume(1,job,self.a.id);self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"completed")

    def test_checksum_mismatch_retains_partial_then_retries(self):
        job=self.prepare()
        with patch.object(self.engine,"_hash_destination",return_value=(0,"bad")):self.engine.run(job)
        report=self.engine.report(1,job)
        self.assertEqual(report["state"],"interrupted")
        self.assertTrue(any("Checksum mismatch" in e["detail"] for e in report["issues"]))
        stages=list((self.root/report["retained_staging"]).iterdir())
        self.assertTrue(stages)
        self.assertFalse((self.root/"test/volume-01/.hidden.txt").exists())
        retained=stages[0].read_bytes()
        self.approved();self.engine.resume(1,job,self.a.id);self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"completed")
        self.assertEqual(stages[0].read_bytes(),retained)

    def test_exclusive_publication_race_never_replaces(self):
        job=self.prepare()
        def race(sfd,src,dfd,dst):
            fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600,dir_fd=dfd)
            with os.fdopen(fd,"wb") as w:w.write(b"existing")
            rename_exclusive(sfd,src,dfd,dst)
        with patch("xel_importer.importer.rename_exclusive",side_effect=race):self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        dest=self.root/"test/volume-01/.hidden.txt"
        self.assertEqual(dest.read_bytes(),b"existing")
        self.approved();self.engine.resume(1,job,self.a.id);self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        self.assertEqual(dest.read_bytes(),b"existing")

    def test_crash_after_rename_reconciles_verified_identity(self):
        job=self.prepare()
        with patch.object(self.engine,"_verified",side_effect=RuntimeError("simulated crash")):self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        dest=self.root/"test/volume-01/.hidden.txt";ino=dest.stat().st_ino
        self.approved();self.engine.resume(1,job,self.a.id);self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"completed")
        self.assertEqual(dest.stat().st_ino,ino)

    def test_previous_file_tampering_blocks_resume(self):
        job=self.prepare();original=self.adapter.read_file
        def fault(cid,lease,volume,path,offset,length):
            if path[-1]=="sample.bin" and offset>=CHUNK:raise SourceDenied("Simulated unplug")
            return original(cid,lease,volume,path,offset,length)
        with patch.object(self.adapter,"read_file",side_effect=fault):self.engine.run(job)
        dest=self.root/"test/volume-01/.hidden.txt"
        dest.write_bytes(b"changed")
        self.approved();self.engine.resume(1,job,self.a.id);self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        self.assertEqual(dest.read_bytes(),b"changed")

    def test_missing_empty_directory_detected(self):
        job=self.prepare()
        finish=self.engine._finish_inventory
        def lose(row,lease):
            (self.root/"test/volume-01/Documents/Empty").rmdir() # expendable fixture only
            finish(row,lease)
        with patch.object(self.engine,"_finish_inventory",side_effect=lose):self.engine.run(job)
        r=self.engine.report(1,job)
        self.assertEqual(r["state"],"interrupted")
        self.assertIn("Missing destination entries",r["detail"])
    
    def test_quota_failure_and_destination_loss(self):
        job=self.prepare()
        with patch("xel_importer.importer.free_bytes",return_value=0):self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        self.approved();self.engine.resume(1,job,self.a.id)
        self.root.rename(self.state/"old")
        self.root.mkdir()
        self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        self.assertEqual(list(self.root.iterdir()),[])

    def test_actual_quota_error_preserves_staging(self):
        job=self.prepare()
        with patch("xel_importer.importer.rename_exclusive",side_effect=OSError(errno.EDQUOT,"Quota exceeded")):
            self.engine.run(job)
        r=self.engine.report(1,job)
        self.assertEqual(r["state"],"interrupted")
        self.assertIn("EDQUOT",r["detail"])
        self.assertTrue(any((self.root/r["retained_staging"]).iterdir()))
        self.approved();self.engine.resume(1,job,self.a.id)
        self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"completed")

    def test_partial_publication_proof_is_historical_and_job_scoped(self):
        import json
        from xel_importer.jobs import csv_report
        from xel_importer.manifest_store import ManifestStore,PlanEntry
        job=self.prepare()
        with self.db.connect() as conn:
            entry=conn.execute("SELECT path,bytes FROM import_entries WHERE job_id=? AND kind='file' LIMIT 1",(job,)).fetchone()
            self.engine._event(conn,job,'mounted-open','Independent worker admitted')
            conn.execute("UPDATE jobs SET state='interrupted' WHERE id=?",(job,))
        path=tuple(json.loads(entry['path']))
        store=ManifestStore(self.db,1,job,1,'a'*64,'b'*64,lambda:True)
        store.begin()
        store.append([PlanEntry(path[0],tuple(name.encode() for name in path[1:]),path,'file',entry['bytes'])])
        store.seal(1,entry['bytes'])
        store.advance(1,'planned','transferring',0)
        store.advance(1,'transferring','staged',1,stage=(7,19))
        store.advance(1,'staged','verified',1,hashes=('c'*64,'c'*64))
        store.advance(1,'verified','publishing',1)
        def proofs(report):
            return [(tuple(e['path']),e['publication']) for e in report['entries'] if 'publication' in e]
        self.assertEqual(proofs(self.engine.report(1,job)),[])
        store.advance(1,'publishing','published',1,output=(7,19))
        report=self.engine.report(1,job)
        self.assertEqual(proofs(report),[(path,dict(revision=1,sha256='c'*64))])
        self.assertEqual((report['state'],report['verified_files'],report['bytes_verified']),('interrupted',0,0))
        self.assertIn('publication,',csv_report(report))
        self.assertIn('c'*64,csv_report(report))
        with self.assertRaises(ImportDenied):self.engine.report(2,job)
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError),self.db.connect() as conn:
            conn.execute("UPDATE import_plan_entries SET staged_sha256=? WHERE job_id=?",('d'*64,job))
        with self.db.connect() as conn:
            conn.execute("UPDATE import_entries SET bytes=bytes+1 WHERE job_id=? AND kind='file'",(job,))
        self.assertEqual(proofs(self.engine.report(1,job)),[])
        with self.db.connect() as conn:
            conn.execute("UPDATE import_entries SET bytes=bytes-1 WHERE job_id=? AND kind='file'",(job,))
        self.assertEqual(len(proofs(self.engine.report(1,job))),1)
        ManifestStore(self.db,1,job,2,'d'*64,'e'*64,lambda:True).begin()
        self.assertEqual(proofs(self.engine.report(1,job)),[])
        with self.db.connect() as conn:
            conn.execute("DELETE FROM root_grants WHERE user_id=1")
        with self.assertRaises(storage.StorageDenied):self.engine.report(1,job)

    def test_unconfirmed_mounted_cancel_switch_and_restore(self):
        from xel_importer.jobs import finish_state
        from xel_importer.maintenance import switch_mode,restore
        self.db.bind_mode("C")
        job=self.prepare()
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
            conn.execute("INSERT OR REPLACE INTO job_controls(job_id,queue_order,request) VALUES(?,1,'cancel')",(job,))
            self.engine._event(conn,job,'mounted-open','Independent worker admitted')
            state,detail=finish_state(conn,job,'interrupted','Release unconfirmed')
            self.assertEqual(state,'interrupted')
            self.assertIn('unconfirmed',detail.lower())
            conn.execute("UPDATE jobs SET state=?,detail=? WHERE id=?",(state,detail,job))
        with self.db.connect() as conn:
            from xel_importer.jobs import source_release_unconfirmed
            self.assertTrue(source_release_unconfirmed(conn,self.a.device))
        with patch.object(self.engine,'_source_preview',side_effect=AssertionError('premature source preview')):
            with self.assertRaisesRegex(ImportDenied,'release unconfirmed'):
                self.engine.resume(1,job,self.a.id)
        report=self.engine.report(1,job)
        self.assertGreater(report['held_reservation_bytes'],0)
        self.assertEqual(report['mounted_transfer'],dict(attempt=1,release='unconfirmed',publication_verified=False))
        area=tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        backup=Path(area.name)/'prior-mode'
        with self.assertRaisesRegex(RuntimeError,'release'):
            switch_mode(self.db,'C','D+',Path(area.name)/'denied')
        self.db.bind_mode('C')
        from xel_importer import maintenance
        maintenance.backup(self.db.state,backup)
        restored=Path(area.name)/'restored'
        restore(restored,backup)
        for db in (self.db,Database(restored)):
            db.recover()
            with db.connect() as conn:
                self.assertEqual(conn.execute('SELECT bytes FROM reservations WHERE job_id=?',(job,)).fetchone()[0],
                                 report['held_reservation_bytes'])

    def test_transfer_report_separates_release_from_verification(self):
        job=self.prepare()
        self.assertNotIn('mounted_transfer',self.engine.report(1,job))
        def event(kind):
            with self.db.connect() as conn:
                self.engine._event(conn,job,kind,'test')
            return self.engine.report(1,job)['mounted_transfer']
        self.assertEqual(event('mounted-open'),dict(attempt=1,release='pending',publication_verified=False))
        self.assertEqual(event('mounted-released'),dict(attempt=1,release='confirmed',publication_verified=False))
        self.assertEqual(event('mounted-open'),dict(attempt=2,release='pending',publication_verified=False))
        self.assertEqual(event('mounted-rsync'),dict(attempt=2,release='pending',publication_verified=True))
        self.assertEqual(event('mounted-released'),dict(attempt=2,release='confirmed',publication_verified=True))
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET state='interrupted',detail='Final check interrupted' WHERE id=?",(job,))
        report=self.engine.report(1,job)
        self.assertEqual(report['state'],'interrupted')
        self.assertTrue(report['mounted_transfer']['publication_verified'])
        self.assertEqual(event('mounted-open'),dict(attempt=3,release='unconfirmed',publication_verified=False))
        with self.assertRaises(ImportDenied):self.engine.report(2,job)

    def test_restart_preserves_unconfirmed_mounted_reservation(self):
        job=self.prepare()
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET state='running' WHERE id=?",(job,))
            self.engine._event(conn,job,'mounted-open','Independent worker admitted')
        self.db.recover()
        self.db.recover()
        report=self.engine.report(1,job)
        self.assertIn("Service restarted",report["detail"])
        self.assertNotIn("resum",report["detail"])
        self.assertEqual(report["mounted_transfer"]["release"],"unconfirmed")
        with self.db.connect() as conn:
            self.assertTrue(conn.execute('SELECT bytes FROM reservations WHERE job_id=?',(job,)).fetchone())
            self.assertTrue(conn.execute('SELECT 1 FROM source_quarantine WHERE device_id=?',(self.a.device,)).fetchone())
            self.engine._event(conn,job,'mounted-released','Independent release confirmed')
        self.db.recover()
        with self.db.connect() as conn:
            self.assertFalse(conn.execute('SELECT bytes FROM reservations WHERE job_id=?',(job,)).fetchone())

    def test_restart_recovers_queued_job_and_releases_reservation(self):
        job=self.prepare()
        self.db.recover()
        self.assertEqual(self.engine.report(1,job)["state"],"interrupted")
        with self.db.connect() as conn:self.assertEqual(conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0],0)
        new=SyntheticAdapter(self.db)
        self.engine.adapter=new
        source=new.discover()[0]
        new.approve(source.id,1)
        self.engine.resume(1,job,source.id);self.engine.run(job)
        self.assertEqual(self.engine.report(1,job)["state"],"completed")
        with self.assertRaises(ImportDenied):self.engine.report(2,job)

class ProbeTests(unittest.TestCase):
    def test_udev_startup_partition_and_swap(self):
        text="""E: DEVPATH=/devices/usb/block/sdb
E: SUBSYSTEM=block
E: DEVTYPE=disk
E: ID_BUS=usb
E: ID_SERIAL_SHORT=identical
E: DISKSEQ=11

E: DEVPATH=/devices/usb/block/sdb/sdb1
E: SUBSYSTEM=block
E: DEVTYPE=partition
E: ID_FS_TYPE=ntfs
E: ID_PART_ENTRY_NUMBER=1

E: DEVPATH=/devices/pci/block/sda
E: SUBSYSTEM=block
E: DEVTYPE=disk
E: ID_BUS=ata
"""
        inv=Inventory()
        for r in records(text.splitlines()):inv.event(r)
        self.assertEqual(len(inv.snapshot()),1)
        self.assertEqual(inv.snapshot()[0]["partitions"][0]["filesystem"],"ntfs")
        first=inv.snapshot()[0]["connection"]
        inv.event({"DEVPATH":"/devices/usb/block/sdb","SUBSYSTEM":"block","DEVTYPE":"disk","ID_BUS":"usb","ACTION":"change","DISKSEQ":"12"})
        self.assertNotEqual(inv.snapshot()[0]["connection"],first)
        self.assertFalse(inv.snapshot()[0]["qualified"])
        inv.event({"DEVPATH":"/devices/usb/block/sdb","ACTION":"remove"})
        self.assertEqual(inv.snapshot(),[])

    def test_real_directory_reader_refuses_unqualified_and_never_follows_links(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"file").write_bytes(b"safe")
            (root/"empty").mkdir();(root/"link").symlink_to("/etc/passwd")
            fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
            try:
                with self.assertRaises(SourceDenied):DirectoryReader(fd,block_protected=True,driver_qualified=True)
                reader=DirectoryReader(fd,fixture=True)
                try:
                    inventory=list(reader.inventory())
                    self.assertEqual({x["path"][-1]:x["kind"] for x in inventory},{"file":"file","link":"link","empty":"dir"})
                    self.assertEqual(reader.read(("file",),0,4),b"safe")
                    with self.assertRaises(SourceDenied):reader.read(("link",),0,20)
                    (root/"file").write_bytes(b"updated")
                    with self.assertRaises(SourceDenied):reader.read(("file",),0,4)
                finally:reader.close()
            finally:os.close(fd)

if __name__=="__main__":
    unittest.main()
