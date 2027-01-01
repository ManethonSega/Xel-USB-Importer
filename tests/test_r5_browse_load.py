"""One private metadata stream per directory. The source stays on the broker thread."""
from io import BytesIO
from threading import get_ident
from unittest import TestCase

from xel_importer import inventory_pages as pages


class DirectoryLoad(TestCase):
    def test_slowdown_pressure_and_order(self):
        main = get_ident()
        clock = [0.]
        writes = []
        class Output(BytesIO):
            def write(self, data):
                writes.append((data[0], get_ident()!=main))
                return super().write(data)
        out = Output()
        states = iter([True, True, True, True, False, True])
        with pages.browse_budget(lambda:next(states)), pages.ListingSink(out,clock=lambda:clock[0]) as sink:
            for n,elapsed in enumerate((1,1,3,3,1,1)):
                clock[0]+=elapsed
                sink.write(bytes([n])*pages.MEMORY_BYTES)
        self.assertEqual(out.getvalue(),b''.join(bytes([n])*pages.MEMORY_BYTES for n in range(6)))
        self.assertEqual(writes,[(0,True),(1,True),(2,False),(3,True),(4,False),(5,True)])

    def test_write_failure_is_not_published(self):
        class Broken(BytesIO):
            def write(self,data):
                raise OSError('no space')
        with self.assertRaisesRegex(OSError,'no space'):
            with pages.browse_budget(lambda:True), pages.ListingSink(Broken()) as sink:
                sink.write(b'a'*pages.MEMORY_BYTES)
        with pages.ListingSink(BytesIO()) as next_sink:
            next_sink.write(b'b'*pages.MEMORY_BYTES)
            self.assertIsNone(next_sink.pending)

    def test_small_metadata_does_not_start_worker(self):
        with pages.browse_budget(lambda:self.fail('small listing scheduled a worker')):
            out=BytesIO()
            with pages.ListingSink(out) as sink:
                sink.write(b'abc')
                self.assertIsNone(sink.pending)
            self.assertEqual(out.getvalue(),b'abc')


class VerificationLoad(TestCase):
    def test_normal_verification_overlaps_second_read_with_first_digest(self):
        import hashlib
        import os
        from threading import Event
        from unittest.mock import patch
        from xel_importer import managed_usb as usb
        digest = hashlib.sha256
        step = usb.verified_image.CHUNK
        data = b'a'*step+b'b'*step+b'c'
        for action in ('copy', 'recover'):
            with self.subTest(action=action):
                reading = Event()
                original = digest()
                class Ordered:
                    def update(self, block):
                        if not reading.wait(3):
                            raise AssertionError('digest blocked the second read')
                        original.update(block)
                def read(fd, n, pos):
                    if pos == step:
                        reading.set()
                    return data[pos:pos+n]
                with patch.object(usb, '_pipeline_width', return_value=3), \
                     patch.object(os, 'pread', read), patch.object(hashlib, 'sha256', Ordered):
                    usb._readback(-1, len(data), lambda:None, dict(action=action), None,
                                  lambda key, fn, *args:fn(*args), None)
                self.assertEqual(original.digest(),digest(data).digest())


class ExplorerStream(TestCase):
    def test_fragmented_native_output_and_grant_loss(self):
        """Use a generated native protocol producer with the actual pipe and index."""
        import os
        import sys
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from test_r5_recovery import client, prepare, register, usb
        from xel_importer import native_reader, raw_fixture
        for mode in ('C','D+','Combined'):
            with (self.subTest(mode=mode), tempfile.TemporaryDirectory() as work,
                  patch.dict(os.environ,XEL_MANAGED_USB='1'),
                  patch.object(usb,'inventory',return_value=[])):
                if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
                base=Path(work)
                app=prepare(base,'C' if mode=='C' else 'D+')
                (base/'output/sample.img').write_bytes(raw_fixture.whole_disk('fixture-a'))
                producer=base/'records'
                producer.write_text('#!'+sys.executable+'\n'+r"""
import sys
assert sys.argv[5:]==['directory','root']
print('XEL1\tfat16')
for i in range(1,3701):
    name=('a'*190+str(i)).encode().hex()
    print(f'{i}\t0\t{i}\tfile\t0\t0\t0\t{name}')
print('END\t3700')
""")
                producer.chmod(0o700)
                with client(app) as c:
                    image=register(app)
                    def browse():
                        return c.post('/api/usb',json=dict(action='browse',image=image,
                                      openFirst=True,root='archive',parts=[]))
                    flags=[]
                    def budget(db):
                        flags.append(len(flags)%2==0)
                        return flags[-1]
                    with (patch.object(native_reader,'checked_tool',return_value=str(producer)),
                          patch.object(usb.performance,'overlap_available',budget)):
                        res=browse()
                        self.assertEqual(res.status_code,200,res.text[:250])
                        self.assertIn('a'*190+'1',[r['path'][-1] for r in res.json()['rows']])
                        self.assertEqual(flags[:3],[True,False,True])
                        def withdraw(db):
                            with db.connect() as conn:conn.execute('DELETE FROM root_grants')
                            return True
                        with patch.object(usb.performance,'overlap_available',withdraw):
                            refused=browse()
                            self.assertGreaterEqual(refused.status_code,400,refused.text[:180])
                            self.assertNotIn('rows',refused.json())
