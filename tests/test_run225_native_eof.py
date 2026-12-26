"""Fresh metadata checks against a real generated filesystem and sandboxed parser."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from xel_importer.devices import SourceDenied
from xel_importer.native_reader import AuthorityStream, Slice, _run, parse_listing


@unittest.skipUnless(os.geteuid() and shutil.which('mkfs.ext4') and shutil.which('xel-fs-reader'),
                     'Requires native parser and disposable unprivileged Linux lab')
class FreshEOF(unittest.TestCase):
    def test_exact_fresh_size_only(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/'tree'
            folder.mkdir()
            (folder/'sample').write_bytes(b'payload')
            path=Path(work)/'test.img'
            with path.open('xb') as fd:fd.truncate(16*1024*1024)
            subprocess.run(['mkfs.ext4','-q','-F','-d',str(folder),str(path)],check=True,timeout=30)
            source=object.__new__(AuthorityStream)
            source.size=path.stat().st_size
            with path.open('rb') as fd:
                source.check=lambda:None
                source.read=lambda offset,n:os.pread(fd.fileno(),n,offset)
                scope=Slice(0,source.size)
                family,entries=parse_listing(_run(source,scope,['list'],lambda:True,1024*1024))
                self.assertEqual(family,'ext4')
                item,=[e for e in entries if e.path==('sample',)]
                for expected in (6,8):
                    with self.assertRaises(SourceDenied):
                        _run(source,scope,['eof-ext4',item.inode,expected,1],lambda:True,0)
                self.assertEqual(_run(source,scope,['eof-ext4',item.inode,7,1],lambda:True,0),b'')
