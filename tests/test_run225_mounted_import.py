"""Mounted import integration on disposable private directory fixtures."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_import import run_mounted_import,publish_page
from xel_importer.mounted_inventory import scan_manifest
from xel_importer.rsync_import import batch_list


class MountedImportTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.src=self.base/'src';self.stage=self.base/'stage';self.dest=self.base/'dest'
        self.fds=[]
        for path in (self.src,self.stage,self.dest):
            path.mkdir(mode=0o700)
            fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            self.addCleanup(os.close,fd);self.fds.append(fd)
        self.db=Database(self.base/'state')
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            conn.execute("INSERT INTO jobs VALUES('job',1,NULL,NULL,'[]','import','queued',1,'pending')")
        self.allowed=True;self.authorized=lambda:self.allowed
        self.store=ManifestStore(self.db,1,'job',1,'a'*64,'b'*64,self.authorized)
        (self.src/'d').mkdir();(self.src/'d'/'empty').mkdir();(self.src/'d'/'keep').write_bytes(b'known fixture')
        (self.src/'d'/'unselected').write_bytes(b'not selected')
        (self.src/'d'/'link').symlink_to('keep')
        self.selection=((b'd',b'keep'),(b'd',b'empty'))

    def run_import(self,reserve,selection=None):
        return run_mounted_import(self.store,*self.fds,'volume-01',selection,self.authorized,reserve,fixture=True)

    def prepare_stage(self):
        # Independent test fixture only, not a substitute for real rsync tests.
        scan_manifest(self.store,self.fds[0],'volume-01',self.selection,self.authorized,fixture=True)
        rows,_,_=batch_list(self.store.page()['entries'],'volume-01')
        for row in rows:
            import json
            path=self.stage.joinpath(*json.loads(row['dest_path'])[1:])
            if row['kind']=='dir':path.mkdir(mode=0o700)
            else:path.write_bytes(b'known fixture')
            st=path.stat();attempt=self.store.advance(row['ordinal'],'planned','transferring',0)
            self.store.advance(row['ordinal'],'transferring','staged',attempt,stage=(st.st_dev,st.st_ino))

    def test_capacity_denial_precedes_transfer_or_publication(self):
        with self.assertRaises(SourceDenied):self.run_import(lambda size,count:False,self.selection)
        self.assertFalse(any(self.stage.iterdir()));self.assertFalse(any(self.dest.iterdir()))
        self.assertTrue(all(r['status'] in ('planned','skipped') for r in self.store.page()['entries']))

    def test_overlapping_or_nonempty_roots_denied(self):
        with self.assertRaises(SourceDenied):
            run_mounted_import(self.store,self.fds[0],self.fds[1],self.fds[1],'volume-01',None,self.authorized,lambda *_:True,fixture=True)
        (self.dest/'retain').write_bytes(b'old')
        with self.assertRaises(SourceDenied):self.run_import(lambda *_:True)
        self.assertEqual((self.dest/'retain').read_bytes(),b'old')

    def test_live_counters_never_treat_staging_as_publication(self):
        from xel_importer.manifest_store import publication_progress
        self.prepare_stage()
        with self.db.connect() as conn:
            self.assertIsNone(publication_progress(conn,2,'job'))
            pending=publication_progress(conn,1,'job')
            self.assertEqual((pending['published'],pending['files'],pending['bytes']),(0,1,0))
        publish_page(self.store,*self.fds,'volume-01',0,self.authorized)
        with self.db.connect() as conn:
            done=publication_progress(conn,1,'job')
            self.assertEqual((done['published'],done['files'],done['bytes']),(1,1,len(b'known fixture')))

    def test_published_selection_hash_and_empty_directory(self):
        self.prepare_stage()
        result=publish_page(self.store,*self.fds,'volume-01',0,self.authorized)
        self.assertEqual(result['published'],3)
        self.assertEqual((self.dest/'d'/'keep').read_bytes(),b'known fixture')
        self.assertTrue((self.dest/'d'/'empty').is_dir())
        self.assertFalse((self.dest/'d'/'unselected').exists())
        digest=hashlib.sha256(b'known fixture').hexdigest()
        row=next(row for row in self.store.page()['entries'] if row['kind']=='file')
        self.assertEqual((row['status'],row['source_sha256'],row['staged_sha256']),('published',digest,digest))
        self.assertFalse((self.stage/'d'/'keep').exists())

    def test_directory_conflict_retains_original(self):
        self.prepare_stage();(self.dest/'d').mkdir();(self.dest/'d'/'old').write_bytes(b'old')
        with self.assertRaises(FileExistsError):publish_page(self.store,*self.fds,'volume-01',0,self.authorized)
        self.assertEqual((self.dest/'d'/'old').read_bytes(),b'old')
        self.assertEqual((self.stage/'d'/'keep').read_bytes(),b'known fixture')
        self.assertTrue(any(row['kind']=='dir' and row['status']=='publishing' for row in self.store.page()['entries']))

    def test_replaced_published_parent_cannot_receive_children(self):
        self.prepare_stage()
        advance=self.store.advance
        def replace_parent(ordinal,expected,next_state,attempt,**kwargs):
            result=advance(ordinal,expected,next_state,attempt,**kwargs)
            if next_state=='published' and (self.dest/'d').is_dir() and not (self.dest/'original-d').exists():
                (self.dest/'d').rename(self.dest/'original-d')
                (self.dest/'d').mkdir(mode=0o700)
                (self.dest/'d'/'sentinel').write_bytes(b'preserve this')
            return result
        with patch.object(self.store,'advance',side_effect=replace_parent):
            with self.assertRaises(SourceDenied):
                publish_page(self.store,*self.fds,'volume-01',0,self.authorized)
        self.assertEqual(list((self.dest/'d').iterdir()),[self.dest/'d'/'sentinel'])
        self.assertEqual((self.dest/'d'/'sentinel').read_bytes(),b'preserve this')
        self.assertFalse(any((self.dest/'original-d').iterdir()))
        self.assertEqual((self.stage/'d'/'keep').read_bytes(),b'known fixture')

    def test_revocation_retains_stage(self):
        self.prepare_stage();self.allowed=False
        with self.assertRaises(SourceDenied):publish_page(self.store,*self.fds,'volume-01',0,self.authorized)
        self.assertFalse(any(self.dest.iterdir()));self.assertTrue((self.stage/'d'/'keep').exists())

    @unittest.skipUnless(shutil.which('rsync'),'Actual rsync available on hosted lab')
    def test_actual_multi_page_and_directory_mtime(self):
        for i in range(270):(self.src/'d'/f'f{i:03}').write_bytes(str(i).encode())
        stamp=1700000000123456789
        os.utime(self.src/'d',ns=(stamp,stamp))
        os.utime(self.src/'d'/'keep',ns=(stamp,stamp))
        result=self.run_import(lambda size,count:size>0 and count>256)
        self.assertEqual(result['published'],274)
        self.assertEqual((self.dest/'d').stat().st_mtime_ns,stamp)
        self.assertEqual((self.dest/'d'/'keep').stat().st_mtime_ns,stamp)
        for i in range(270):self.assertEqual((self.dest/'d'/f'f{i:03}').read_bytes(),str(i).encode())
        self.assertFalse((self.dest/'d'/'link').exists())
        self.assertEqual(len(list(self.stage.iterdir())),2)

    @unittest.skipUnless(shutil.which('rsync'),'Actual rsync available on hosted lab')
    def test_real_rsync_revocation_reaps_process_and_fresh_plan_preserves_failed_stage(self):
        # A real Popen, not a simulated rsync: revoke only after process launch.
        original=subprocess.Popen;processes=[]
        def launch(*args,**kwargs):
            child=original(*args,**kwargs);processes.append(child);self.allowed=False
            return child
        with patch('xel_importer.rsync_import.subprocess.Popen',side_effect=launch):
            with self.assertRaises(SourceDenied):self.run_import(lambda *_:True,self.selection)
        self.assertEqual(len(processes),1)
        self.assertIsNotNone(processes[0].poll())
        with self.assertRaises(ProcessLookupError):os.killpg(processes[0].pid,0)
        self.assertFalse(any(self.dest.iterdir()))
        self.assertTrue((self.stage/'batch-0').is_dir())
        retained={p.relative_to(self.stage).as_posix():p.lstat().st_ino for p in self.stage.rglob('*')}
        # Fresh reviewed disposable restart uses a different revision and
        # disjoint new stage/archive; it never resets or deletes old evidence.
        self.allowed=True
        old=self.store.page()['entries']
        self.assertTrue(any(r['status']=='transferring' for r in old))
        stage=self.base/'fresh-stage';archive=self.base/'fresh-archive'
        stage.mkdir(mode=0o700);archive.mkdir(mode=0o700)
        stagefd=os.open(stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        destfd=os.open(archive,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            fresh=ManifestStore(self.db,1,'job',2,'a'*64,'b'*64,self.authorized)
            result=run_mounted_import(fresh,self.fds[0],stagefd,destfd,'volume-01',self.selection,
                self.authorized,lambda size,count:size==len(b'known fixture'),fixture=True)
            self.assertEqual(result['published'],3)
            self.assertEqual((archive/'d'/'keep').read_bytes(),b'known fixture')
            self.assertEqual(self.store.page()['entries'],old)
            self.assertEqual({p.relative_to(self.stage).as_posix():p.lstat().st_ino for p in self.stage.rglob('*')},retained)
        finally:os.close(stagefd);os.close(destfd)
