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
        for bad in (data[:-1],data.replace(b'END\t100001',b'END\t100000'),
                    data.replace(b'file-100001'.hex().encode(),b'file-000001'.hex().encode())):
            with self.assertRaises(SourceDenied):parse_listing(bad)
