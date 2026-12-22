"""Run 21 catalog, history and migration contracts."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest

from xel_importer.db import Database, MIGRATIONS, restore_migration_backup
from xel_importer import recovery_catalog
from xel_importer import storage


class Run21CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.db=Database(self.base/"state")
        root=self.base/"archive";root.mkdir();st=root.stat()
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            conn.execute("INSERT INTO users VALUES(2,'other','x')")
            conn.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,?,?)",(str(root),st.st_dev,st.st_ino))
            conn.execute("INSERT INTO root_grants VALUES(1,'root')")
            conn.execute("INSERT INTO images(id,user_id,root_id,parts,filename,label,size,sector,engine,status,created,tags,root_identity) VALUES('image',1,'root','[]','disk.img','Disk',4096,512,'test','complete',1,'[]','id')")

    def test_scoped_fts_filters_paging_and_saved_session(self):
        state={"entries":[
            {"id":"a","path":["Photos","été.jpg"],"kind":"file","bytes":3000,"mtime_ns":1700000000000000000,"deleted":False,"reconstructed":False,"note":"allocated"},
            {"id":"b","path":["Lost","résumé.pdf"],"kind":"file","bytes":9000,"mtime_ns":1600000000000000000,"deleted":True,"reconstructed":False,"note":"deleted metadata"},
            {"id":"c","path":["Lost","clip.mp4"],"kind":"file","bytes":12000,"mtime_ns":None,"deleted":None,"reconstructed":True,"note":"signature candidate"}]}
        recovery_catalog.replace(self.db,1,"image","d"*64,state)
        found=recovery_catalog.search(self.db,1,"image",query="resume",types=["pdf"],deleted=True,limit=1,offset=0)
        self.assertEqual(found["total"],1);self.assertEqual(found["entries"][0]["id"],"b")
        self.assertEqual(recovery_catalog.search(self.db,1,"image",query="lost",limit=2,offset=0)["total"],2)
        with self.assertRaises(PermissionError):recovery_catalog.search(self.db,2,"image")
        session=recovery_catalog.save_session(self.db,1,"image","My search",{"query":"résumé","types":["pdf"]})
        self.assertEqual(recovery_catalog.sessions(self.db,1,"image")[0]["id"],session)
        recovery_catalog.delete_session(self.db,1,"image",session)
        self.assertEqual(recovery_catalog.sessions(self.db,1,"image"),[])
        with self.db.connect() as conn:
            conn.execute("INSERT INTO images(id,user_id,root_id,parts,filename,label,size,sector,engine,status,created,tags,root_identity) VALUES('other-image',1,'root','[]','other.img','Other',4096,512,'test','complete',1,'[]','id')")
        other=recovery_catalog.save_session(self.db,1,"other-image","Other search",{"query":"other"})
        with self.assertRaises(PermissionError):recovery_catalog.delete_session(self.db,1,"image",other)
        self.assertEqual(recovery_catalog.sessions(self.db,1,"other-image")[0]["id"],other)
        with self.db.connect() as conn:conn.execute("DELETE FROM root_grants")
        with self.assertRaises(storage.StorageDenied):recovery_catalog.search(self.db,1,"image")

    def test_history_and_durable_notification_are_user_scoped(self):
        with self.db.connect() as conn:
            conn.execute("INSERT INTO jobs VALUES('j',1,NULL,'root','[]','recovery','completed',1,'done')")
            conn.execute("INSERT INTO job_controls(job_id,queue_order,finished,stage,settings) VALUES('j',1,2,'completed','{}')")
            conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES('j','completed','Recovered with one partial item',3)")
        rows=recovery_catalog.history(self.db,1,query="partial",states=["completed"],limit=20,offset=0)
        self.assertEqual(rows["total"],1);self.assertEqual(rows["jobs"][0]["id"],"j")
        notices=recovery_catalog.notifications(self.db,1)
        self.assertEqual(notices[0]["job"],"j");self.assertFalse(notices[0]["read"])
        recovery_catalog.acknowledge(self.db,1,[notices[0]["id"]])
        self.assertTrue(recovery_catalog.notifications(self.db,1,unread=False)[0]["read"])
        self.assertEqual(recovery_catalog.history(self.db,2)["total"],0)
        self.assertEqual(recovery_catalog.notifications(self.db,2),[])

    def test_schema_upgrade_creates_verified_private_backup(self):
        state=self.base/"old";state.mkdir(mode=0o700)
        path=state/"state.sqlite"
        conn=sqlite3.connect(path)
        for version,sql in enumerate(MIGRATIONS[:-1],1):
            conn.executescript(sql);conn.execute(f"PRAGMA user_version={version}")
        st=self.base.stat()
        conn.execute("INSERT INTO users VALUES(1,'rollback-user','x')")
        conn.execute("INSERT INTO sessions VALUES('token',1,9999999999)")
        conn.execute("INSERT INTO roots VALUES('rollback-root','Rollback',?,'demo',NULL,?,?)",(str(self.base),st.st_dev,st.st_ino))
        conn.execute("INSERT INTO root_grants VALUES(1,'rollback-root')")
        conn.execute("INSERT INTO media VALUES('medium','Medium','identity')")
        conn.execute("INSERT INTO connections VALUES('connection','medium','port',1)")
        conn.execute("INSERT INTO source_grants VALUES(1,'connection')")
        conn.execute("INSERT INTO jobs VALUES('queued',1,'connection','rollback-root','[]','import','queued',1,'queued')")
        conn.execute("INSERT INTO job_controls(job_id,queue_order,settings) VALUES('queued',1,'{}')")
        conn.commit();conn.close();os.chmod(path,0o600)
        upgraded=Database(state)
        backup=state/"migration-backups"/f"state-v{len(MIGRATIONS)-1}.sqlite"
        self.assertTrue(backup.is_file());self.assertEqual(backup.stat().st_mode&0o077,0)
        check=sqlite3.connect(backup)
        self.assertEqual(check.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        self.assertEqual(check.execute("PRAGMA user_version").fetchone()[0],len(MIGRATIONS)-1)
        check.close()
        with upgraded.connect() as conn:self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],len(MIGRATIONS))
        restored_state=self.base/"restored";restored_state.mkdir(mode=0o700)
        restore_migration_backup(state,len(MIGRATIONS)-1,restored_state)
        restored=sqlite3.connect(restored_state/"state.sqlite")
        self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        self.assertEqual(restored.execute("PRAGMA user_version").fetchone()[0],len(MIGRATIONS)-1)
        self.assertEqual(restored.execute("SELECT count(*) FROM sessions").fetchone()[0],0)
        self.assertEqual(restored.execute("SELECT count(*) FROM source_grants").fetchone()[0],0)
        self.assertEqual(restored.execute("SELECT count(*) FROM root_review").fetchone()[0],1)
        self.assertEqual(restored.execute("SELECT state FROM jobs WHERE id='queued'").fetchone()[0],"interrupted");restored.close()

    def test_legacy_migration_restore_interrupts_pending_work(self):
        legacy=self.base/"legacy";backups=legacy/"migration-backups"
        backups.mkdir(mode=0o700,parents=True)
        os.chmod(legacy,0o700)
        backup=backups/"state-v5.sqlite"
        conn=sqlite3.connect(backup)
        for version,sql in enumerate(MIGRATIONS[:5],1):
            conn.executescript(sql);conn.execute(f"PRAGMA user_version={version}")
        conn.execute("INSERT INTO users VALUES(1,'legacy','x')")
        conn.execute("INSERT INTO roots VALUES('root','Archive',?,'demo',NULL,NULL,NULL)",(str(self.base),))
        for job,state in (("queued","queued"),("running","running")):
            conn.execute("INSERT INTO jobs VALUES(?,1,NULL,'root','[]','imaging',?,1,'pending')",(job,state))
            conn.execute("INSERT INTO images(id,user_id,job_id,root_id,parts,filename,label,size,sector,engine,status,created,root_identity) VALUES(?,1,?,'root','[]',?,'Legacy',1,512,'test',?,1,'legacy')",
                         ("image-"+job,job,job+".img",state))
        conn.commit();conn.close();os.chmod(backup,0o600)
        destination=self.base/"legacy-restored";destination.mkdir(mode=0o700)
        restore_migration_backup(legacy,5,destination)
        restored=sqlite3.connect(destination/"state.sqlite")
        self.assertEqual(restored.execute("SELECT count(*) FROM jobs WHERE state='interrupted'").fetchone()[0],2)
        self.assertEqual(restored.execute("SELECT count(*) FROM images WHERE status='interrupted'").fetchone()[0],2)
        restored.close()

    def test_large_catalog_and_history_remain_indexed_and_consistent(self):
        entries=[{"id":f"e-{i}","path":["Bulk",f"résumé-{i}.pdf" if i%7==0 else f"photo-{i}.jpg"],"kind":"file",
                  "bytes":i+1,"mtime_ns":1700000000000000000+i,"deleted":i%3==0,"reconstructed":False,"note":"measured catalog"}
                 for i in range(5000)]
        started=time.monotonic();recovery_catalog.replace(self.db,1,"image","e"*64,{"entries":entries})
        result=recovery_catalog.search(self.db,1,"image",query="resume",types=["pdf"],limit=100,offset=100)
        elapsed=time.monotonic()-started
        self.assertEqual(result["total"],715);self.assertEqual(len(result["entries"]),100);self.assertLess(elapsed,5)
        with self.db.connect() as conn:
            for i in range(250):conn.execute("INSERT INTO jobs VALUES(?,1,NULL,'root','[]','recovery','completed',?,?)",(f"job-{i}",i,f"result {i}"))
        history=recovery_catalog.history(self.db,1,query="result",limit=100,offset=200)
        self.assertEqual(history["total"],250);self.assertEqual(len(history["jobs"]),50)


if __name__=="__main__":unittest.main()
