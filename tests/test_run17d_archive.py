"""Saved-image grant-lifetime and terminal transaction regressions, disposable only."""
import unittest
from unittest.mock import patch
import test_imaging
from xel_importer import destination_access

class SavedImageSafetyTests(unittest.TestCase):
    def setUp(self):
        self.x=test_imaging.ArchiveTests()
        self.x.setUp();self.addCleanup(self.x.doCleanups)
        self.out=self.x.state/"recovered";self.out.mkdir()
        st=self.out.stat()
        with self.x.db.connect() as c:
            c.execute("INSERT INTO roots VALUES('second','Recovery',?,'demo',NULL,?,?)",(str(self.out),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'second')")
            c.execute("INSERT INTO user_roles VALUES(2,'admin')")

    def renew(self,root="root"):
        x=self.x
        destination_access.revoke(x.db,2,1,root)
        with x.db.connect() as c:
            req=c.execute("INSERT INTO folder_requests(user_id,requested,created) VALUES(1,?,0)",(str(x.root if root=="root" else self.out),)).lastrowid
        destination_access.decide(x.db,2,req,"approve",root)

    def registered(self):
        x=self.x
        raw=x.root/"registered.img"
        raw.write_bytes(test_imaging.fixture.whole_disk(x.a.medium))
        return x.engine.register(1,"root",[],raw.name,"registered",[])

    def test_cross_root_queued_recovery_does_not_inherit_new_grant(self):
        x=self.x;image=self.registered()
        job=x.engine.prepare_recovery(1,image,"second",[],"output","extract")
        self.renew()
        x.engine.run_recovery(job)
        self.assertEqual(x.engine.report(1,job)["state"],"interrupted")
        self.assertFalse((self.out/"output").exists())
        fresh=x.engine.prepare_recovery(1,image,"second",[],"fresh","extract")
        x.engine.run_recovery(fresh)
        self.assertEqual(x.engine.report(1,fresh)["state"],"completed")

    def test_regrant_at_terminal_inventory_stops_active_recovery(self):
        x=self.x;image=self.registered()
        job=x.engine.prepare_recovery(1,image,"second",[],"output","extract")
        orig=x.engine._recovery_inventory
        def renewed(*args):
            orig(*args);self.renew()
        with patch.object(x.engine,"_recovery_inventory",side_effect=renewed):
            x.engine.run_recovery(job)
        self.assertTrue((self.out/"output").exists())
        self.assertEqual(x.engine.report(1,job)["state"],"interrupted")

    def test_grant_reauthorization_preserves_access_to_acquired_archive(self):
        x=self.x;image=x.complete()
        self.renew()
        self.assertTrue(x.engine.verify(1,image)["map_matches"])
        job=x.engine.queue_verify(1,image);x.engine.run_catalog(job)
        self.assertEqual(x.engine.report(1,job)["state"],"completed")
        job=x.engine.prepare_recovery(1,image,"second",[],"output","extract")
        x.engine.run_recovery(job)
        self.assertEqual(x.engine.report(1,job)["state"],"completed")

    def test_catalog_terminal_event_failure_does_not_commit_registration(self):
        x=self.x
        raw=x.root/"pending.img";raw.write_bytes(test_imaging.fixture.whole_disk(x.a.medium))
        job,image=x.engine.queue_register(1,"root",[],raw.name,"pending",[])
        orig=x.engine._event
        def crash(conn,j,kind,detail):
            if j==job and kind=="completed":raise RuntimeError("Injected catalog terminal failure")
            return orig(conn,j,kind,detail)
        with patch.object(x.engine,"_event",side_effect=crash):
            with self.assertRaisesRegex(RuntimeError,"Injected catalog"):
                x.engine.run_catalog(job)
        x.db.recover()
        self.assertEqual(x.engine.image(1,image)["status"],"index interrupted")
        self.assertIsNone(x.engine.image(1,image)["hash"])

    def test_catalog_grant_renewal_at_final_hash_refuses_registration(self):
        x=self.x;raw=x.root/"pending.img";raw.write_bytes(test_imaging.fixture.whole_disk(x.a.medium))
        job,image=x.engine.queue_register(1,"root",[],raw.name,"pending",[])
        orig=x.engine._catalog_hash
        def renewed(*args):
            result=orig(*args);self.renew();return result
        with patch.object(x.engine,"_catalog_hash",side_effect=renewed):
            x.engine.run_catalog(job)
        self.assertEqual(x.engine.report(1,job)["state"],"interrupted")
        self.assertEqual(x.engine.image(1,image)["status"],"index interrupted")

    def test_catalog_same_inode_corruption_after_hash_refused(self):
        x=self.x;raw=x.root/"pending.img";raw.write_bytes(test_imaging.fixture.whole_disk(x.a.medium))
        job,image=x.engine.queue_register(1,"root",[],raw.name,"pending",[])
        orig=x.engine._catalog_hash
        def tampered(*args):
            result=orig(*args)
            with raw.open("r+b") as output:output.write(b"BAD")
            return result
        with patch.object(x.engine,"_catalog_hash",side_effect=tampered):
            x.engine.run_catalog(job)
        self.assertEqual(x.engine.report(1,job)["state"],"interrupted")
        self.assertIsNone(x.engine.image(1,image)["hash"])

    def test_chain_state_reconciles_after_failed_terminal_commit(self):
        x=self.x;image=x.complete()
        with x.db.connect() as c:c.execute("UPDATE images SET chain='extract',chain_state='ready' WHERE id=?",(image,))
        job=x.engine.prepare_recovery(1,image,"second",[],"output","extract",parent=image)
        orig=x.engine._event
        def crash(conn,j,kind,detail):
            if j==job and kind=="completed":raise RuntimeError("Injected recovery terminal failure")
            return orig(conn,j,kind,detail)
        with patch.object(x.engine,"_event",side_effect=crash):
            with self.assertRaisesRegex(RuntimeError,"Injected recovery"):
                x.engine.run_recovery(job)
        x.db.recover()
        self.assertEqual(x.engine.report(1,job)["state"],"interrupted")
        self.assertEqual(x.engine.image(1,image)["chain_state"],"recovery interrupted")
