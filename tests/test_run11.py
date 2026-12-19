"""Run 11 stopped-service complete-tree portability and fail-closed regression."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import archive_portability, maintenance, storage
from xel_importer.db import Database
from xel_importer.devices import SyntheticAdapter
from xel_importer.importer import ImportEngine
from xel_importer.imaging import ArchiveEngine

class CompleteTreePortability(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.base=Path(temp.name);self.state=self.base/"state"
        self.db=Database(self.state);self.db.bind_mode("demo")
        self.root=self.base/"archive";self.root.mkdir()
        st=self.root.stat()
        with self.db.connect() as c:
            c.execute("INSERT INTO users VALUES(1,'xel','placeholder')")
            c.execute("INSERT INTO roots VALUES('root','Demo archive',?,'demo',NULL,?,?)",(str(self.root),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'root')")
            c.execute("UPDATE import_settings SET min_free_bytes=0")
        self.adapter=SyntheticAdapter(self.db)
        self.engine=ImportEngine(self.db,self.adapter)
        self.addCleanup(self.engine.shutdown)
        self.archive=ArchiveEngine(self.db,self.adapter,self.engine)
        self.a=self.adapter.discover()[0]
        self.adapter.approve(self.a.id,1)
        self.job=self.engine.prepare(1,self.a.id,"root",[],"import",None)
        self.engine.run(self.job)
        self.assertEqual(self.engine.report(1,self.job)["state"],"completed")
        self.manifest=self.base/"manifest.json"

    def test_completed_tree_exact_copy_empty_dirs_and_restore(self):
        # Actual import engine produced the tree, not hand-written metadata.
        data=archive_portability.write(self.db,"root",self.manifest,True)
        self.assertEqual(data["format"],2)
        self.assertEqual(len(data["trees"]),1)
        tree=data["trees"][0]
        self.assertEqual(tree["job"],self.job)
        self.assertTrue(any(e["kind"]=="dir" and "Empty album" in e["path"] for e in tree["entries"]))
        copy=self.base/"copy";shutil.copytree(self.root,copy)
        self.assertEqual(archive_portability.verify_copy(self.manifest,copy),len(tree["entries"]))
        empty=copy/"import/volume-02/Empty album";empty.rmdir()
        with self.assertRaisesRegex(RuntimeError,"inventory differs"):archive_portability.verify_copy(self.manifest,copy)
        empty.mkdir()
        file=copy/"import/volume-01/.hidden.txt";before=file.read_bytes()
        file.write_bytes(b"X"*len(before))
        with self.assertRaisesRegex(RuntimeError,"digest differs"):archive_portability.verify_copy(self.manifest,copy)
        self.assertEqual((self.root/"import/volume-01/.hidden.txt").read_bytes(),before)
        file.write_bytes(before)
        extra=copy/"import"/"unexpected";extra.write_bytes(b"must remain")
        with self.assertRaisesRegex(RuntimeError,"inventory differs"):archive_portability.verify_copy(self.manifest,copy)
        self.assertEqual(extra.read_bytes(),b"must remain")
        backup=self.base/"backup";maintenance.backup(self.state,backup)
        new=self.base/"restored";maintenance.restore(new,backup)
        restored=Database(new)
        with self.assertRaises(storage.StorageDenied):archive_portability.build(restored,"root",True)
        maintenance.review_root(restored,"root")
        self.assertEqual(archive_portability.build(restored,"root",True),data)

    def test_symlink_or_replaced_tree_denied_and_incomplete_listed(self):
        self.adapter.approve(self.a.id,1)
        queued=self.engine.prepare(1,self.a.id,"root",[],"pending",None)
        data=archive_portability.build(self.db,"root",True)
        self.assertIn(queued,[j["job"] for j in data["excluded_jobs"]])
        file=self.root/"import/volume-01/.hidden.txt";saved=self.base/"saved"
        file.rename(saved);file.symlink_to(saved)
        with self.assertRaises((OSError,RuntimeError,storage.StorageDenied)):archive_portability.build(self.db,"root",True)
        file.unlink();shutil.copyfile(saved,file)
        with self.assertRaises((RuntimeError,storage.StorageDenied)):archive_portability.build(self.db,"root",True)
        self.assertTrue(saved.exists())

    def test_between_entry_mutation_detected(self):
        # The second file hash mutates a previously read file, without altering
        # directory entries. The final identity sweep must detect that change.
        data=archive_portability.write(self.db,"root",self.manifest,True)
        copy=self.base/"copy";shutil.copytree(self.root,copy)
        first=copy/"import/volume-01/.hidden.txt"
        original=archive_portability.fingerprint
        calls=[0]
        def mutate(*args,**kwargs):
            calls[0]+=1
            if calls[0]==2:
                old=first.read_bytes();first.write_bytes(b"X"+old[1:])
            return original(*args,**kwargs)
        with patch.object(archive_portability,"fingerprint",side_effect=mutate):
            with self.assertRaisesRegex(RuntimeError,"changed during validation"):
                archive_portability.verify_copy(self.manifest,copy)
        self.assertEqual(len(data["trees"]),1)

    def test_actual_recovery_tree_and_copy_manifest_downgrade(self):
        self.adapter.approve(self.a.id,1)
        image=self.archive.prepare(1,self.a.id,"root",[],"image")
        self.archive.run_image(image)
        self.assertEqual(self.archive.report(1,image)["state"],"completed")
        job=self.archive.prepare_recovery(1,image,"root",[],"recovered","extract")
        self.archive.run_recovery(job)
        self.assertEqual(self.archive.report(1,job)["state"],"completed")
        data=archive_portability.write(self.db,"root",self.manifest,True)
        self.assertEqual({t["operation"] for t in data["trees"]},{"import","recovery"})
        copy=self.base/"copy";shutil.copytree(self.root,copy)
        expected=len(data["entries"])+sum(len(t["entries"]) for t in data["trees"])
        self.assertEqual(archive_portability.verify_copy(self.manifest,copy),expected)
        del data["trees"];self.manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(RuntimeError,"Missing tree manifest"):archive_portability.verify_copy(self.manifest,copy)

class CorpusTests(unittest.TestCase):
    def test_create_verify_no_overwrite_and_independent_expected_bytes(self):
        from xel_importer import acceptance_corpus
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"corpus"
            manifest=acceptance_corpus.create(path,1)
            self.assertEqual(len(manifest["sources"]),2)
            for src in acceptance_corpus.SOURCES:
                self.assertEqual(acceptance_corpus.verify(path/src,src,1),len(manifest["sources"][src]))
            with self.assertRaises(FileExistsError):acceptance_corpus.create(path,1)
            with self.assertRaises(RuntimeError):acceptance_corpus.verify(path/"USB-A","USB-B",1)
            f=path/"USB-A"/"Payload"/"known.bin"
            before=f.read_bytes();f.write_bytes(b"X"+before[1:])
            with self.assertRaises(RuntimeError):acceptance_corpus.verify(path/"USB-A","USB-A",1)
            self.assertEqual(f.read_bytes()[0],ord("X"))
            self.assertTrue((path/"USB-B"/"Payload"/"known.bin").is_file())

class QualificationTests(unittest.TestCase):
    def test_hardware_report_never_confuses_lab_or_manual_intent_with_pass(self):
        from xel_importer.diagnostics import target_qualification
        report=target_qualification()
        self.assertEqual(report["decision"],"NO-GO")
        self.assertFalse(report["source_authorized"])
        self.assertEqual([x["id"] for x in report["checks"]],[f"H{i:02d}" for i in range(1,13)])
        self.assertTrue(all(x["status"]=="Not performed" for x in report["checks"]))
