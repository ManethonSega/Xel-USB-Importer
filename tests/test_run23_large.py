"""One walkthrough for a large native tree, tail selection and damaged metadata."""
import unittest
from xel_importer.native_reader import parse_listing,SourceDenied

class LargeInventory(unittest.TestCase):
    def test_inventory(self):
        n=100_001
        rows=b''.join(b'%d\t0\t%d\tfile\t1\t1\t1\t%s\n'%(i,i,('file-%06d'%i).encode().hex().encode()) for i in range(1,n+1))
        data=b'XEL1\text4\n'+rows+b'END\t100001\n'
        fs,entries=parse_listing(data)
        self.assertEqual(len(entries),n)
        self.assertEqual(entries[100000].path,('file-100001',))
        self.assertEqual(entries[-1].inode,100001)
        self.assertEqual(len(entries[99999:100003]),2)
        from types import SimpleNamespace
        from xel_importer.inventory_pages import browse
        volume=SimpleNamespace(id='volume-01',entries=entries)
        query=SimpleNamespace(offset=99840,folder=['volume-01'],term='',sort='path',recursive=True,revision='r')
        page=browse([volume],query)
        self.assertEqual((page['total'],page['entries'][-1]['path']),(n,['volume-01','file-100001']))
        query.offset=0
        query.term='FILE-100001'
        self.assertEqual(browse([volume],query)['total'],1)
        self.assertIsNone(entries.find(('file-100001'+chr(0),),None))
        for bad in (data[:-1],data.replace(b'END\t100001',b'END\t100000'),
                    data.replace(b'file-100001'.hex().encode(),b'file-000001'.hex().encode())):
            with self.assertRaises(SourceDenied):parse_listing(bad)

    def test_deep_tree(self):
        n=1200
        data=b'XEL1\text4\n'+b''.join(
            b'%d\t%d\t%d\tdir\t0\t1\t1\t64\n'%(i,i-1,i+1) for i in range(1,n+1)
        )+b'END\t1200\n'
        self.assertEqual(parse_listing(data)[1][-1].path,('d',)*n)

    def test_confined_worker_verification(self):
        # The device-only client has a read-only root and a 64 MiB private tmpfs.
        from xel_importer import inventory_pages as pages
        from contextlib import closing
        from types import SimpleNamespace
        from unittest.mock import patch
        stats=SimpleNamespace(f_frsize=4096,f_blocks=16384,f_bavail=16000)
        with patch.object(pages,'private_storage',return_value=None),patch.object(pages.os,'statvfs',return_value=stats):
            with closing(pages.scratch()) as index:
                self.assertGreater(index.execute('PRAGMA max_page_count').fetchone()[0],0)
            stats.f_bavail=100
            with self.assertRaises(SourceDenied):pages.scratch()
