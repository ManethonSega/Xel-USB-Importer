"""Generated media, negative receipts and old-interface regressions for R6."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import native_reader as nr, native_recovery, unearth_recovery as ue
from xel_importer import raw_fixture, managed_usb as usb
from xel_importer.devices import SourceDenied


def fat12():
    image=bytearray(2880*512)
    image[:11]=b'\xeb\x3c\x90MSDOS5.0'
    struct.pack_into('<HBHBHHBHHHII',image,11,512,1,1,2,224,2880,240,9,18,2,0,0)
    image[38]=41
    image[43:62]=b'NO NAME    FAT12   '
    image[510:512]=b'\x55\xaa'
    for pos in (512,5120):
        image[pos:pos+3]=b'\xf0\xff\xff'
    expected=b'deleted but recoverable from a floppy'
    image[9728:9760]=raw_fixture.entry("LOST.TXT",32,2,len(expected),True)
    image[16896:16896+len(expected)]=expected
    return bytes(image),expected


class Paths(unittest.TestCase):
    @unittest.skipUnless(shutil.which("xel-fs-reader"),"Requires compiled TSK reader")
    def test_fat12_deleted_payload(self):
        image,expected=fat12()
        with nr.ImageReader(image) as reader:
            v,=reader.inventory()
            self.assertEqual(v.filesystem,'fat12',v)
            item,=reader.deleted_inventory()[v.id]
            self.assertTrue(item.path[-1].endswith("OST.TXT"))
            self.assertEqual(reader.read(v.id,item.path,0,len(expected),deleted=True),expected)

    def test_report_bounds_and_digest(self):
        data=b'1234'*512
        entry=dict(offset=512,size=1024,sha256=hashlib.sha256(data[512:1536]).hexdigest(),type='pdf')
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'hits.json'
            out=[]
            def run(record):
                f.write_text(json.dumps([record]))
                ue.signatures(f,len(data),lambda p,n:data[p:p+n],out.extend)
            run(entry)
            self.assertEqual(out,[(512,1024,'pdf',entry['sha256'])])
            for bad in (dict(offset=-1),dict(offset=True),dict(size=2049),dict(type='../bad'),dict(sha256='0'*64)):
                with self.assertRaises(SourceDenied):run(dict(entry,**bad))
            self.assertEqual(len(out),1)

    def test_qualified_media_error_and_disconnect(self):
        class Disk:
            def check(self):pass
            def read(self,p,n):
                if p==4096:raise usb.MediaReadError("media")
                return bytes([67])*n
        def image(read,size,mode,active,*,sector,retries):
            self.assertEqual((mode,sector,retries),("ue_image",4096,2))
            self.assertTrue(active())
            self.assertIsNone(read(4096,sector))
            return read(0,sector)+bytes(sector)
        row=dict(total=8192,retries=2)
        with patch.object(native_recovery,"supervised",image):
            fetch=usb.unearth_capture(Disk(),row,lambda:True,4096)
            self.assertEqual(fetch(0,8192),b'C'*4096+bytes(4096))
            self.assertEqual(row['unreadable'],[[4096,4096]])
            disk=Disk()
            with patch.object(disk,"read",side_effect=SourceDenied("drive lost")):
                with self.assertRaisesRegex(SourceDenied,"drive lost"):
                    usb.unearth_capture(disk,row,lambda:True,4096)(0,8192)
