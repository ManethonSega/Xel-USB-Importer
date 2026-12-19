"""Fault injection on disposable fixtures; no physical access."""
import os
import unittest
from unittest.mock import patch
import test_imaging
from xel_importer import imaging


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.x = test_imaging.ArchiveTests()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)

    def test_recovery_rejects_post_rename_corruption(self):
        x = self.x
        j = x.complete()
        k = x.engine.prepare_recovery(1, j, 'root', [], 'recover', 'extract')
        original = imaging.rename_exclusive
        def tamper(srcdir, source, dstdir, dest):
            original(srcdir, source, dstdir, dest)
            if dest == 'HELLO.TXT':
                fd = os.open(dest, os.O_WRONLY | os.O_TRUNC, dir_fd=dstdir)
                try: os.write(fd, b'wrong')
                finally: os.close(fd)
        with patch.object(imaging, 'rename_exclusive', side_effect=tamper):
            x.engine.run_recovery(k)
        self.assertNotEqual(x.engine.report(1, k)['state'], 'completed')

    def test_recovery_rejects_moved_parent(self):
        x = self.x
        j = x.complete()
        k = x.engine.prepare_recovery(1, j, 'root', [], 'recover', 'extract')
        original = imaging.rename_exclusive
        def move(srcdir, source, dstdir, dest):
            if dest == 'HELLO.TXT':
                (x.root / 'recover' / 'DOCS').rename(x.state / 'escaped')
                (x.root / 'recover' / 'DOCS').mkdir()
            original(srcdir, source, dstdir, dest)
        with patch.object(imaging, 'rename_exclusive', side_effect=move):
            x.engine.run_recovery(k)
        self.assertNotEqual(x.engine.report(1, k)['state'], 'completed')

    def test_recovery_rechecks_earlier_file_after_source_verification(self):
        x = self.x
        j = x.complete()
        k = x.engine.prepare_recovery(1, j, 'root', [], 'recover', 'extract')
        original = x.engine.verify
        def tamper(*args, **kwargs):
            result = original(*args, **kwargs)
            target = x.root / 'recover' / 'DOCS' / 'HELLO.TXT'
            if target.exists():
                target.write_bytes(b'changed later')
            return result
        with patch.object(x.engine, 'verify', side_effect=tamper):
            x.engine.run_recovery(k)
        self.assertNotEqual(x.engine.report(1, k)['state'], 'completed')

    def test_run17a_import_rechecks_after_confirmed_source_release(self):
        x=self.x
        x.approve()
        j=x.imports.prepare(1,x.a.id,"root",[],"import",None)
        close=x.adapter.close
        changed=[]
        def release(*args):
            close(*args)
            files=[p for p in (x.root/"import").rglob("*") if p.is_file()]
            self.assertTrue(files)
            files[0].write_bytes(b"changed after source release")
            changed.append(files[0])
        with patch.object(x.adapter,"close",side_effect=release):
            x.imports.run(j)
        self.assertTrue(changed)
        self.assertNotEqual(x.imports.report(1,j)["state"],"completed")

    def test_run17a_map_changed_during_final_image_read(self):
        x=self.x
        j=x.prepare()
        close=x.adapter.close
        digest=imaging.digest_fd
        released=False
        injected=False
        def release(*args):
            nonlocal released
            close(*args)
            released=True
        def tamper(fd,*args,**kwargs):
            nonlocal injected
            result=digest(fd,*args,**kwargs)
            if released and not injected:
                target=x.root/"image"/"disk.map"
                target.chmod(0o600)
                target.write_bytes(b"map changed after its check")
                injected=True
            return result
        with patch.object(x.adapter,"close",side_effect=release),patch.object(imaging,"digest_fd",side_effect=tamper):
            x.engine.run_image(j)
        self.assertTrue(injected)
        self.assertNotEqual(x.engine.report(1,j)["state"],"completed")

    def test_image_metadata_change_still_fails_with_field_diagnostic(self):
        x=self.x
        j=x.prepare()
        stamp=imaging.publication_stamp
        count=0
        def changing(fd):
            nonlocal count
            count+=1
            result=list(stamp(fd))
            if count==3:result[4]+=1
            return tuple(result)
        with patch.object(imaging,"publication_stamp",side_effect=changing):
            x.engine.run_image(j)
        report=x.engine.report(1,j)
        self.assertEqual(report["state"],"interrupted")
        self.assertIn("image.ctime",report["detail"])

    def test_unconfirmed_image_release_quarantines_even_after_restart(self):
        x=self.x
        j=x.prepare()
        close=x.adapter.close
        def unconfirmed(*args):
            close(*args)
            raise OSError("injected unconfirmed release")
        with patch.object(x.adapter,'close',side_effect=unconfirmed):
            x.engine.run_image(j)
        self.assertNotEqual(x.engine.report(1,j)['state'],'completed')
        with x.db.connect() as conn:
            self.assertIsNotNone(conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(x.a.device,)).fetchone())
        x.approve()
        with self.assertRaises(imaging.ImportDenied):
            x.engine.prepare(1,x.a.id,'root',[],'next-image')
        x.db.recover()
        with x.db.connect() as conn:
            self.assertIsNotNone(conn.execute("SELECT 1 FROM source_quarantine WHERE device_id=?",(x.a.device,)).fetchone())

    def test_image_and_map_replacement_during_read_rejected(self):
        x = self.x
        for filename in ('disk.img', 'disk.map'):
            with self.subTest(filename=filename):
                j = x.prepare(name=filename + '-capture')
                injected = False
                def move_target():
                    nonlocal injected
                    if injected:return
                    target = x.root / (filename + '-capture') / filename
                    target.rename(x.state / ('escaped-' + filename))
                    target.write_bytes(b'wrong')
                    injected=True
                if imaging.native_acquisition.enabled():
                    original = imaging.native_acquisition.capture
                    def move_native(*args, **kwargs):
                        # Native ddrescue has returned a real reconciled extent;
                        # move the named destination before Xel commits it.
                        for result in original(*args, **kwargs):
                            move_target()
                            yield result
                    fault = patch.object(imaging.native_acquisition, 'capture', side_effect=move_native)
                else:
                    original = x.adapter.read_raw
                    def move(c, lease, offset, length):
                        if offset == 0:move_target()
                        return original(c, lease, offset, length)
                    fault = patch.object(x.adapter, 'read_raw', side_effect=move)
                with fault:
                    x.engine.run_image(j)
                self.assertTrue(injected,"Fault must execute on the selected acquisition engine")
                report = x.engine.report(1, j)
                self.assertNotEqual(report['state'], 'completed')
                self.assertNotEqual(report['image']['status'], 'complete')


if __name__ == '__main__':
    unittest.main()
