"""Run 17D crash-durability regression on disposable synthetic media."""
import errno
import os
import time
import unittest
from unittest.mock import patch

import test_importer
from xel_importer import importer


class ImportDurabilityTests(unittest.TestCase):
    def interrupted_publication(self, initial_fault):
        fixture=test_importer.ImportTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        job=fixture.prepare()
        actual_rename=importer.rename_exclusive
        actual_fsync=os.fsync
        targets={}
        syncs=[]

        def rename(sfd,src,dfd,dst):
            actual_rename(sfd,src,dfd,dst)
            st=os.stat(dst,dir_fd=dfd,follow_symlinks=False)
            targets.update(file=(st.st_dev,st.st_ino),stage=importer.identity(sfd),parent=importer.identity(dfd))

        def fsync(fd):
            kind=next((k for k,v in targets.items() if v==importer.identity(fd)),None)
            if kind:
                syncs.append(kind)
                if kind==initial_fault:
                    raise OSError(errno.EIO,"injected interrupted rename "+kind+" fsync")
            actual_fsync(fd)

        with patch.object(importer,"rename_exclusive",side_effect=rename),patch.object(os,"fsync",side_effect=fsync):
            fixture.engine.run(job)
        self.assertIn(initial_fault,syncs)
        report=fixture.engine.report(1,job)
        self.assertEqual(report["state"],"interrupted",report)
        entries=[e for e in report["entries"] if e["status"]=="publishing"]
        self.assertEqual(len(entries),1)
        entry=entries[0]
        self.assert_no_manifest(fixture,job,entry)
        final=fixture.root/"test"
        for component in entry["path"]:
            final=final/component
        st=final.stat()
        self.assertEqual((st.st_dev,st.st_ino),targets["file"])
        return fixture,job,entry,final,final.read_bytes(),targets

    def assert_no_manifest(self,fixture,job,entry):
        with fixture.db.connect() as conn:
            path=importer.encode(entry["path"])
            self.assertEqual(conn.execute("SELECT status FROM import_entries WHERE job_id=? AND path=?",(job,path)).fetchone()[0],"publishing")
            self.assertIsNone(conn.execute("SELECT 1 FROM manifests WHERE job_id=? AND relative_path=?",(job,path)).fetchone())

    def check_resume(self,initial_fault):
        fixture,job,entry,final,original,targets=self.interrupted_publication(initial_fault)
        real_fsync=os.fsync
        real_times=fixture.engine._times
        real_verified=fixture.engine._verified
        events=[]

        def times(row,current,fd):
            real_times(row,current,fd)
            if importer.identity(fd)==targets["file"]:
                events.append("timestamps")

        def verified(row,current,digest):
            if current["path"]==importer.encode(entry["path"]):
                events.append("verified")
            real_verified(row,current,digest)

        # Each required sync can fail independently. A subsequent retry must
        # start from the still-published inode, not re-copy or replace it.
        for fail in ("file","stage","parent",None):
            events.clear()
            fixture.approved()
            fixture.engine.resume(1,job,fixture.a.id)
            def fsync(fd):
                kind=next((k for k,v in targets.items() if v==importer.identity(fd)),None)
                if kind:
                    events.append(kind)
                    if kind==fail:
                        raise OSError(errno.EIO,"injected reconciliation "+kind+" fsync")
                real_fsync(fd)
            with patch.object(os,"fsync",side_effect=fsync),patch.object(fixture.engine,"_times",side_effect=times),patch.object(fixture.engine,"_verified",side_effect=verified):
                fixture.engine.run(job)
            report=fixture.engine.report(1,job)
            if fail:
                self.assertEqual(report["state"],"interrupted",report["detail"])
                self.assertIn(fail,events)
                self.assertNotIn("verified",events)
                self.assert_no_manifest(fixture,job,entry)
            else:
                self.assertEqual(report["state"],"completed",report["detail"])
                self.assertEqual(events[:5],["timestamps","file","stage","parent","verified"])
                committed=next(e for e in report["entries"] if e["path"]==entry["path"])
                self.assertEqual(committed["status"],"verified")
            st=final.stat()
            self.assertEqual((st.st_dev,st.st_ino),targets["file"])
            self.assertEqual(final.read_bytes(),original)

    def test_resume_after_stage_fsync_interruption(self):
        self.check_resume("stage")

    def test_resume_after_parent_fsync_interruption(self):
        self.check_resume("parent")

    def test_final_timestamp_write_cannot_hide_payload_change(self):
        fixture=test_importer.ImportTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        job=fixture.prepare()
        final=fixture.root/"test/volume-01/.hidden.txt"
        real_finish=fixture.engine._finish_inventory
        real_times=fixture.engine._times
        corrupted=[]
        def finish(row,lease):
            def times(r,entry,fd):
                real_times(r,entry,fd)
                if importer.decode(entry["path"])==("volume-01",".hidden.txt") and not corrupted:
                    final.write_bytes(b"corrupted after the verification read")
                    corrupted.append(True)
            with patch.object(fixture.engine,"_times",side_effect=times):
                real_finish(row,lease)
        with patch.object(fixture.engine,"_finish_inventory",side_effect=finish):
            fixture.engine.run(job)
        self.assertTrue(corrupted)
        self.assertEqual(fixture.engine.report(1,job)["state"],"interrupted")

    def test_final_timestamp_close_precedes_verified_hash(self):
        # Model a server that commits the client's timestamp update on close.
        # This is not a real CIFS reproduction. Payload change at the same
        # boundary must still be independently detected.
        for mutation in ("timestamp","payload","mode"):
            with self.subTest(mutation=mutation):
                fixture=test_importer.ImportTests()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                job=fixture.prepare()
                final=fixture.root/"test/volume-01/.hidden.txt"
                real_finish=fixture.engine._finish_inventory
                real_times=fixture.engine._times
                real_close=os.close
                pending=set()
                hit=[]
                def finish(row,lease):
                    def times(r,entry,fd):
                        real_times(r,entry,fd)
                        if importer.decode(entry["path"])==("volume-01",".hidden.txt"):
                            pending.add(fd)
                    def close(fd):
                        real_close(fd)
                        if fd in pending:
                            pending.remove(fd)
                            before=final.stat()
                            if mutation=="payload":
                                final.write_bytes(b"X"*before.st_size)
                            elif mutation=="mode":
                                final.chmod(before.st_mode ^ 0o020)
                            time.sleep(.002)
                            os.utime(final,ns=(before.st_atime_ns,before.st_mtime_ns))
                            hit.append(final.stat().st_ctime_ns!=before.st_ctime_ns)
                    with patch.object(fixture.engine,"_times",side_effect=times),patch.object(os,"close",side_effect=close):
                        real_finish(row,lease)
                with patch.object(fixture.engine,"_finish_inventory",side_effect=finish):
                    fixture.engine.run(job)
                self.assertEqual(hit,[True])
                report=fixture.engine.report(1,job)
                self.assertEqual(report["state"],"completed" if mutation=="timestamp" else "interrupted",report["detail"])
                if mutation=="payload":
                    self.assertIn("Final destination checksum or identity mismatch",report["detail"])
                elif mutation=="mode":
                    self.assertIn("attributes changed across metadata close",report["detail"])

    def test_terminal_cancel_and_pause_are_not_discarded(self):
        for request,state in (("cancel","cancelled"),("pause","interrupted")):
            with self.subTest(request=request):
                fixture=test_importer.ImportTests()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                job=fixture.prepare()
                real_finish=fixture.engine._finish_inventory
                def finish(row,lease):
                    real_finish(row,lease)
                    # This request lands after the final external checkpoint,
                    # but before the terminal state transaction.
                    with fixture.db.connect() as conn:
                        conn.execute("INSERT INTO job_controls(job_id,queue_order,request) VALUES(?,1,?)",(job,request))
                with patch.object(fixture.engine,"_finish_inventory",side_effect=finish):
                    fixture.engine.run(job)
                report=fixture.engine.report(1,job)
                self.assertEqual(report["state"],state,report["detail"])
                self.assertIn(request,report["detail"].lower())
                with fixture.db.connect() as conn:
                    control=conn.execute("SELECT stage,request FROM job_controls WHERE job_id=?",(job,)).fetchone()
                    self.assertEqual(tuple(control),(state,None))
                    self.assertIsNone(conn.execute("SELECT 1 FROM reservations WHERE job_id=?",(job,)).fetchone())

    def test_final_timestamp_sync_errors_do_not_complete(self):
        for target in ("file","directory"):
            with self.subTest(target=target):
                fixture=test_importer.ImportTests()
                fixture.setUp()
                self.addCleanup(fixture.doCleanups)
                job=fixture.prepare()
                real_finish=fixture.engine._finish_inventory
                real_fsync=os.fsync
                hit=[]
                def finish(row,lease):
                    path=fixture.root/"test/volume-01"
                    if target=="file":path=path/".hidden.txt"
                    st=path.stat()
                    def fsync(fd):
                        if importer.identity(fd)==(st.st_dev,st.st_ino):
                            hit.append(True)
                            raise OSError(errno.EIO,"injected final timestamp sync failure")
                        real_fsync(fd)
                    with patch.object(os,"fsync",side_effect=fsync):
                        real_finish(row,lease)
                with patch.object(fixture.engine,"_finish_inventory",side_effect=finish):
                    fixture.engine.run(job)
                self.assertTrue(hit)
                report=fixture.engine.report(1,job)
                self.assertEqual(report["state"],"interrupted",report["detail"])
                self.assertIn("EIO",report["detail"])
