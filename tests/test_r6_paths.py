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

    @unittest.skipUnless(shutil.which("xel-fs-reader"),"Needs built reader")
    def test_extend_fast(self):
        import time,os
        from test_r5_recovery import prepare,register,client
        from xel_importer.recovery_workspace import Task
        for method in ('C','D+','Combined'):
            with self.subTest(method=method), tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XEL_MANAGED_USB='1'), patch.object(usb,'inventory',return_value=[]):
                if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
                root=Path(tmp)
                app=prepare(root,'C' if method=='C' else 'D+')
                (root/'output/sample.img').write_bytes(raw_fixture.whole_disk('fixture-a'))
                with client(app):
                    image=register(app)
                    dispatch=app.state.recovery.request
                    def get(key):
                        for _ in range(500):
                            r=dispatch(dict(action='results',session=key))
                            if not r['busy']:
                                self.assertTrue(r['complete'],r.get('error'))
                                return r
                            time.sleep(.02)
                        self.fail('Missing terminal state')
                    with patch.object(Task,'advanced',side_effect=AssertionError('Fast launched a carve')):
                        first=dispatch(dict(action='scan',mode='fast',image=image))['session']
                        data=get(first)
                    chosen=[next(e['id'] for e in data['entries'] if e['name'].endswith('OST.TXT'))]
                    with patch.object(Task,'volume_records',side_effect=AssertionError('Repeated record scan')):
                        key=dispatch(dict(action='scan',mode='advanced',image=image,extend=first,selected=chosen))['session']
                        final=get(key)
                    self.assertNotEqual(first,key)
                    self.assertEqual(final['selected'],chosen)
                    self.assertEqual(get(first)['entries'],data['entries'])
                    self.assertIn(chosen[0],[r['id'] for r in final['entries']])
                    with self.assertRaises((ValueError,RuntimeError)):
                        dispatch(dict(action='scan',mode='advanced',image=image,extend=key,selected=chosen))

    @unittest.skipUnless(__import__('sys').platform=="linux","Linux worker filter")
    def test_only_imager_can_nonblock_lock(self):
        import ctypes,fcntl,errno,os
        lib=ctypes.CDLL("libseccomp.so.2")
        with tempfile.TemporaryFile() as output:
            for imager in (False,True):
                child=os.fork()
                if child==0:
                    try:
                        native_recovery._seccomp(lib,imager)
                        for flags in (fcntl.LOCK_SH|fcntl.LOCK_NB,fcntl.LOCK_EX,fcntl.LOCK_EX|fcntl.LOCK_NB):
                            try:
                                fcntl.flock(output.fileno(),flags)
                                allowed=True
                            except OSError as exc:
                                if exc.errno!=errno.EPERM:os._exit(3)
                                allowed=False
                            if allowed!=(imager and flags==fcntl.LOCK_EX|fcntl.LOCK_NB):os._exit(4)
                        os._exit(0)
                    except BaseException:os._exit(5)
                self.assertEqual(os.waitpid(child,0)[1],0)


class NamedExt(unittest.TestCase):
    def test_ext2_and_ext3_recovered_rows_keep_ext4_inspection_separate(self):
        data=bytes(range(256))*19
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/'named'/'nested'
            folder.mkdir(parents=True)
            (folder/'known.bin').write_bytes(data)
            row=dict(filesystem='ext2/3/4',volume_offset=0,path='nested/known.bin',
                     size=len(data),recovered=True,sha256=hashlib.sha256(data).hexdigest(),
                     status='recovered',method='metadata')
            report=Path(work)/'report.json'
            report.write_text(json.dumps([row]))
            for fs in ('ext2','ext3'):
                self.assertEqual(ue.outputs(work,filesystem=fs),[(('nested','known.bin'),data,'metadata')])
            with self.assertRaises(SourceDenied):
                ue.outputs(work,filesystem='ext4')
            row.update(status='unverified',recovered=False)
            report.write_text(json.dumps([row]))
            for fs in ('ext2','ext3','ext4'):
                with self.assertRaises(SourceDenied):
                    ue.outputs(work,filesystem=fs)
            self.assertEqual(ue.outputs(work,filesystem='ext4',inspection=True)[0][1],data)

    def test_source_name_comparison_respects_hfsx(self):
        from types import SimpleNamespace
        with nr.ImageReader(bytes(2048)) as reader:
            for fs in ('hfsx','hfs+'):
                volume=SimpleNamespace(filesystem=fs,status='readable',id='volume-01',
                                       slice=nr.Slice(0,2048),
                                       entries=[SimpleNamespace(path=('Photo',),kind='file')])
                rows=[(('photo',),b'DATA','metadata')]
                with patch.object(nr.ImageReader,'inventory',return_value=[volume]), patch.object(
                        native_recovery,'execute',return_value=rows):
                    if fs=='hfsx':
                        self.assertEqual(ue.combined(reader,filesystem=fs)[0][1],('photo',))
                    else:
                        with self.assertRaises(SourceDenied):
                            ue.combined(reader,filesystem=fs)
