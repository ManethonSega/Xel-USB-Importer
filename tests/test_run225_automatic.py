"""Automatic successor admission and per-volume publication on generated media."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xel_importer.db import Database
from xel_importer.devices import SourceDenied
from xel_importer.manifest_store import ManifestStore
from xel_importer.mounted_import import run_mounted_import


class VolumeRecovery(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base=Path(work.name)
        self.db=Database(self.base/'state')
        with self.db.connect() as conn:
            conn.execute("INSERT INTO users VALUES(1,'owner','x')")
            for job in ['one','two','three']:
                conn.execute("INSERT INTO jobs VALUES(?,1,NULL,NULL,'[]','import','running',1,'pending')",(job,))
        for i in (1,2,3):
            src=self.base/f'source{i}'
            src.mkdir()
            for name in ('a','b'):
                (src/name).write_bytes((name+str(i)).encode())
            (self.base/f'out{i}').mkdir(mode=0o700)

    def transfer(self,job,i,prior=None,cut=False):
        stage=self.base/f'{job}-{i}'
        stage.mkdir(mode=0o700)
        fds=[]
        for path in (self.base/f'source{i}',stage,self.base/f'out{i}'):
            fd=os.open(path,os.O_DIRECTORY|os.O_RDONLY)
            self.addCleanup(os.close,fd)
            fds.append(fd)
        store=ManifestStore(self.db,1,job,i,'a'*64,'b'*64,lambda:True)
        from xel_importer.verified_publish import publish_staged_file
        from xel_importer.mounted_continuation import bind_volume
        bind_volume(store,fds[0],[i,'ext4',i*8192,8192,512],f'volume-{i:02}',None,'ext4',None,prior,fixture=True)
        def publish(*args,**kwargs):
            publish_staged_file(*args,**kwargs)
            if cut:raise SourceDenied('simulated disconnect')
        def copy(src,dest,listing,*args):
            import shutil
            for name in listing.split(b'\0'):
                if name:shutil.copy2(f'/proc/self/fd/{src}/'+name.decode(),f'/proc/self/fd/{dest}/'+name.decode())
        with patch('xel_importer.rsync_import._run_rsync',copy),patch('xel_importer.mounted_import.publish_staged_file',publish):
            return run_mounted_import(store,*fds,f'volume-{i:02}',None,lambda:True,lambda *_:True,
                fixture=True,route=[i,'ext4',i*8192,8192,512],prior=prior,multiple=True)

    def interrupt(self,job,successor):
        with self.db.connect() as conn:
            conn.execute("UPDATE jobs SET state='interrupted' WHERE id=?",(job,))
            for j,kind,detail in [(job,'mounted-released',''),(successor,'continued-from',job)]:
                conn.execute("INSERT INTO events(job_id,kind,detail,created) VALUES(?,?,?,1)",(j,kind,detail))

    def test_completed_partial_and_new_volume_across_two_reconnects(self):
        from xel_importer.mounted_continuation import bind_volume
        source=os.open(self.base/'source3',os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,source)
        store=ManifestStore(self.db,1,'one',3,'a'*64,'b'*64,lambda:True)
        bind_volume(store,source,[3,'ext4',24576,8192,512],'volume-03',None,'ext4',None,None,fixture=True)
        self.transfer('one',1)
        with self.assertRaisesRegex(SourceDenied,'simulated disconnect'):self.transfer('one',2,cut=True)
        kept={path:path.stat().st_ino for path in self.base.glob('out*/*')}
        self.assertEqual(len(kept),3)
        self.interrupt('one','two')
        self.transfer('two',1,'one')
        self.interrupt('two','three')
        for i in (1,2,3):
            self.transfer('three',i,'two')
            for name in ('a','b'):
                path=self.base/f'out{i}'/name
                self.assertEqual(path.read_bytes(),(name+str(i)).encode())
                if path in kept:self.assertEqual(path.stat().st_ino,kept[path])

    def test_changed_prior_volume_or_output_stops(self):
        for i in (1,2):self.transfer('one',i)
        self.interrupt('one','two')
        for i,where in [(1,'source'),(2,'out')]:
            path=self.base/f'{where}{i}'/'a'
            stamp=path.stat()
            path.write_bytes(b'xx')
            os.utime(path,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
            with self.assertRaises(SourceDenied):self.transfer('two',i,'one')
            self.assertEqual(path.read_bytes(),b'xx')

    def test_unreached_partition_content_change_is_refused(self):
        from xel_importer.mounted_continuation import bind_volume
        source=os.open(self.base/'source3',os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,source)
        store=ManifestStore(self.db,1,'one',3,'a'*64,'b'*64,lambda:True)
        bind_volume(store,source,[3,'ext4',24576,8192,512],'volume-03',None,'ext4',None,None,fixture=True)
        self.transfer('one',1)
        self.interrupt('one','two')
        path=self.base/'source3'/'b'
        before=path.stat()
        path.write_bytes(b'zz')
        os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
        with self.assertRaisesRegex(SourceDenied,'content changed'):self.transfer('two',3,'one')
        self.assertEqual(list((self.base/'out3').iterdir()),[])
