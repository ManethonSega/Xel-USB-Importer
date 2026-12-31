import os
from pathlib import Path
import tempfile
import unittest
import shutil
from xel_importer import managed_rescue as g, managed_usb as usb
from xel_importer.devices import MediaReadError, SourceDenied


@unittest.skipUnless(g.ADAPTER.exists() and shutil.which("ddrescue"),"bundled GNU reader")
class Rescue(unittest.TestCase):
    def test_map_retry_disconnect(self):
        data=os.urandom(6*g.BLOCK)
        bad=g.BLOCK+512
        class Drive:
            retries=0
            offline=True
            def check(self):pass
            def read(self,offset,n):
                if offset>=3*g.BLOCK and self.offline:
                    raise SourceDenied('Unplugged')
                if offset<=bad<offset+n:
                    self.retries+=1
                    raise MediaReadError('EIO')
                return data[offset:offset+n]
        source=Drive()
        row={'action':'image','job':'a'*32,'total':len(data),'retries':2,'done':0}
        with tempfile.TemporaryDirectory() as work:
            folder=os.open(work,os.O_DIRECTORY)
            self.addCleanup(os.close,folder)
            def capture():
                def rescue(fd):
                    return g.acquire(work,source,512,fd,row,source.check,None,usb.meter)
                return usb.verified_file(folder,'disk.img',len(data),None,row,source.check,rescue=rescue)
            with self.assertRaisesRegex(SourceDenied,'Unplugged'):capture()
            row.update(resuming=True)
            source.offline=False
            capture()
            self.assertGreater(row['reused'],0)
            self.assertGreaterEqual(source.retries,3)
            self.assertEqual(row['unreadable'],[[bad,512]])
            self.assertEqual((Path(work)/'disk.img').read_bytes(),data[:bad]+bytes(512)+data[bad+512:])
