"""The guest and kernel must agree on user files, including reserved-looking names."""
from tempfile import TemporaryFile
import unittest

from xel_importer.native_reader import Slice, SourceDenied, parse_listing


class ExfatListing(unittest.TestCase):
    def listing(self,types,names,*,start=4096,sector=512,heap=2,inodes=None):
        data=bytearray(sector*8)
        data[3:11]=b'EXFAT   '
        data[88:92]=heap.to_bytes(4,'little')
        data[108]=sector.bit_length()-1
        rows=['XEL1\texfat']
        for i,(name,code) in enumerate(zip(names,types,strict=True)):
            data[sector*2+32*i]=code
            inode=inodes[i] if inodes else 3+i
            rows.append(f'{i+1}\t0\t{inode}\tfile\t0\t0\t0\t{name.encode().hex()}')
        rows.append(f'END\t{len(names)}\n')
        with TemporaryFile() as f:
            f.write(bytes(start)+data)
            f.flush()
            _,entries=parse_listing('\n'.join(rows).encode(),source=(f.fileno(),Slice(start,len(data),sector)))
        return [(e.path,e.inode) for e in entries]

    def test_skip_only_proven_metadata_and_keep_actual_namesakes(self):
        names=['$ALLOC_BITMAP','$UPCASE_TABLE','$VOLUME_GUID']
        for sector in (512,4096):
            with self.subTest(sector=sector):
                self.assertEqual(self.listing([0x81,0x82,0xa0]+[0x85]*3,names*2,sector=sector),
                                 [((s,),6+i) for i,s in enumerate(names)])

    def test_unused_guid_slot_and_volume_label_are_not_ordinary_files(self):
        names=['$VOLUME_GUID','ARCHIVE (Volume Label Entry)']
        self.assertEqual(self.listing([0x20,0x83,0x85,0x85],names*2),
                         [((names[0],),5),((names[1],),6)])

    def test_unknown_type_or_wrong_name_cannot_be_hidden(self):
        self.assertEqual(self.listing([0x82,0x81],['$ALLOC_BITMAP','normal']),[(('$ALLOC_BITMAP',),3),(('normal',),4)])

    def test_invalid_virtual_record_address_denied(self):
        for inode in [2,2**61]:
            with self.assertRaises(SourceDenied):
                self.listing([0x81],['$ALLOC_BITMAP'],inodes=[inode])
