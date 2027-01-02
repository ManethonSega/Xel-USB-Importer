"""Recovery regressions. Use generated files and the normal R5 result store."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import native_recovery as native, unearth_recovery as earth
from xel_importer.devices import SourceDenied
from test_r5_recovery import prepare, register, client, usb
from test_r5_audit import Audit as _Audit


class Batches(unittest.TestCase):
    call = _Audit.call
    wait = _Audit.wait

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.stage = self.work/'stage'
        self.folder = self.stage/'carved.1'
        self.folder.mkdir(parents=True)
        self.files = [b'%PDF-1.6\n'+bytes([65+i])*600+b'%%EOF' for i in range(3)]
        for i, data in enumerate(self.files):
            (self.folder/f'f{i}.pdf').write_bytes(data)

    def test_preview_ranges(self):
        import base64
        from xel_importer import recovery_scan as scan
        picture=b'\xff\xd8\xff'+b'A'*(scan.PREVIEW+77)+b'\xff\xd9'
        with patch.dict(os.environ,XEL_MANAGED_USB='1'), patch.object(usb,'inventory',return_value=[]):
            app=prepare(self.work,'C')
            (self.work/'output/sample.img').write_bytes(picture.ljust(2**21,b'\0'))
            with client(app) as self.c:
                image=register(app)
                run=self.call('scan',image=image,mode='signature')['session']
                row=self.wait(run)['entries'][0]
                args=dict(session=run,entry=row['id'])
                first=self.call('preview',**args)
                self.assertEqual(first['size'],len(picture))
                second=self.call('preview',offset=scan.PREVIEW,**args)
                self.assertEqual(base64.b64decode(first['data'])+base64.b64decode(second['data']),picture)
                for pos in (-1,True,1.5,len(picture),len(picture)+100):
                    res=self.c.post('/api/recovery',json=dict(action='preview',offset=pos,**args))
                    self.assertGreaterEqual(res.status_code,400)

    def test_across_windows_and_chunk_tamper(self):
        import base64
        from xel_importer import recovery_data as rd
        payload=b'%PDF-1.6'+b'z'*(2*rd.UNIT)+b'%%EOF'
        def detached(kind, data, mode, authorized, **kwargs):
            return []
        for method in ('C','D+','Combined'):
            with (self.subTest(method=method),tempfile.TemporaryDirectory() as work,
                  patch.dict(os.environ,XEL_MANAGED_USB='1'),patch.object(usb,'inventory',return_value=[]),
                  patch.object(usb,'locations',return_value={'archive':'Archive'}),
                  patch.object(native,'available',return_value=True),patch.object(native,'MAX_INPUT',rd.UNIT),
                  patch.object(native,'MAX_OUTPUT',512),patch.object(native,'execute',detached)):
                if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
                root=Path(work)/'output'
                root.mkdir()
                (root/'sample.img').write_bytes(payload.ljust(3*rd.UNIT,b'\0'))
                app=prepare(Path(work),'C' if method=='C' else 'D+')
                with client(app) as self.c:
                    image=register(app)
                    session=self.call('scan',image=image,mode='photorec')['session']
                    rows=self.wait(session)
                    self.assertTrue(rows['complete'],rows)
                    entry,=rows['entries']
                    self.assertEqual(entry['size'],len(payload))
                    self.assertEqual(entry['methods'],['File signature'])
                    self.call('recover',session=session,selected=[entry['id']],root='archive',parts=[],folder='Across')
                    self.assertEqual(self.wait(session)['files'],1)
                    self.assertEqual(next((root/'Across').glob('*.pdf')).read_bytes(),payload)
                    with rd.storage(app.state.db,lambda:True):
                        digest=hashlib.sha256(payload).hexdigest()
                        rd.encode(payload,digest)
                        chunks=rd.Blocks(app.state.db,dict(bytes=len(payload),sha256=digest))
                        self.assertEqual(chunks[rd.UNIT-1:rd.UNIT+10],payload[rd.UNIT-1:rd.UNIT+10])
                        chunks.verify(lambda:True)
                        with app.state.db.connect() as c:
                            c.execute("UPDATE recovery_data_r5 SET data=zeroblob(length(data)) WHERE position=0")
                        with self.assertRaises(SourceDenied):chunks.verify(lambda:True)

    def test_many_files(self):
        batches = []
        with patch.object(native, 'MAX_OUTPUT', 1024):
            batches.append(native._outputs(self.stage,'whole',on_batch=batches.append))
        self.assertEqual([len(b) for b in batches],[1,1,1])
        self.assertCountEqual([d for b in batches for _,d in b],self.files)

    def test_different_errors_and_no_unsafe_publication(self):
        p = self.folder/'foreign.pdf'
        p.symlink_to(self.folder/'f0.pdf')
        seen = []
        with self.assertRaisesRegex(SourceDenied,'Unsafe'):
            native._outputs(self.stage,'whole',on_batch=seen.append)
        self.assertFalse(seen)
        p.unlink()
        with self.assertRaisesRegex(SourceDenied,'size'):
            native._read_regular(self.folder/'f0.pdf',100)

    def test_store_reopen_export(self):
        first = True
        def detached(kind, data, mode, authorized, **kwargs):
            nonlocal first
            self.assertEqual((kind,mode),('photorec','whole'))
            if first:
                first = False
                kwargs['on_batch']([('.pdf',self.files[0])])
                raise SourceDenied('Injected interruption')
            return native._outputs(self.stage,mode,**kwargs)
        for method in ('C','D+','Combined'):
            first=True
            with self.subTest(method=method), tempfile.TemporaryDirectory() as work, \
                 patch.dict(os.environ,XEL_MANAGED_USB='1'),patch.object(usb,'inventory',return_value=[]),patch.object(usb,'locations',return_value={'archive':'Archive'}):
                if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
                app=prepare(Path(work),'C' if method=='C' else 'D+')
                with client(app) as self.c, patch.object(native,'available',return_value=True), \
                     patch.object(native,'MAX_OUTPUT',1024),patch.object(native,'execute',detached):
                    image=register(app)
                    session=self.call('scan',image=image,mode='photorec')['session']
                    rows=self.wait(session)
                    self.assertEqual(len(rows['entries']),1,rows)
                    self.call('resume',session=session)
                    rows=self.wait(session)
                    self.assertEqual(len(rows['entries']),3,rows)
                    keys=[e['id'] for e in rows['entries']]
                    self.call('save',session=session,name='Checks',selected=keys,query='')
                    saved=self.call('saved',image=image)['sessions'][0]['session']
                    self.assertEqual(len(self.wait(saved)['entries']),3)
                    self.call('recover',session=saved,selected=keys,parts=[],root='archive',folder='Rescued')
                    self.assertEqual(self.wait(saved)['files'],3)
                    self.assertCountEqual([p.read_bytes() for p in (Path(work)/'output'/'Rescued').rglob('*.pdf')],self.files)
del _Audit


class Named(unittest.TestCase):
    def test_unearth_size_and_types(self):
        from xel_importer import recovery_scan as scan
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            (root/'named').mkdir()
            rows=[]
            for name,size in [('large.raw',17*1024**2),('two.docx',1024),('no_extension',4096)]:
                data=bytes(size)
                (root/'named'/name).write_bytes(data)
                rows.append(dict(filesystem='NTFS',volume_offset=0,path=name,size=size,
                         method='metadata',status='recovered',recovered=True,sha256=hashlib.sha256(data).hexdigest()))
            (root/'report.json').write_text(json.dumps(rows))
            found=earth.outputs(root,filesystem='ntfs')
            self.assertEqual(sum(len(d) for _,d,_ in found),sum(r['size'] for r in rows))
            for r in rows:r.update(filesystem='ext2/3/4',recovered=False,status='unverified')
            (root/'report.json').write_text(json.dumps(rows))
            state=scan.unearth_scan_state([('vol',*x) for x in earth.outputs(root)],0,64*1024**2)
            self.assertCountEqual([e['path'][-1] for e in state['entries']],[r['path'] for r in rows])
            (root/'named/large.raw').write_bytes(b'changed')
            with self.assertRaises(SourceDenied):earth.outputs(root)

    def test_pinned_report_schema(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            (root/'named'/'docs').mkdir(parents=True)
            data=b'known bytes'
            (root/'named'/'docs'/'example.txt').write_bytes(data)
            for fs,label in [('ntfs','NTFS'),('exfat','exFAT'),('fat12','Fat12'),('fat16','Fat16'),('fat32','Fat32')]:
                row=dict(filesystem=label,volume_offset=0,path='docs/example.txt',size=len(data),
                         method='metadata',status='recovered',recovered=True,sha256=hashlib.sha256(data).hexdigest())
                report=root/'report.json'
                report.write_text(json.dumps([row]))
                self.assertEqual(earth.outputs(root,filesystem=fs),[(('docs','example.txt'),data,'metadata')])
                with self.assertRaises(SourceDenied):
                    earth.outputs(root)  # Existing ext4 path must never accept these rows.
                for change in (dict(filesystem='ext2/3/4'),dict(volume_offset=512),dict(recovered=False),
                               dict(status='unverified'),dict(sha256='a'*64),dict(path='../x'),dict(method='other')):
                    report.write_text(json.dumps([dict(row,**change)]))
                    with self.assertRaises(SourceDenied):
                        earth.outputs(root,filesystem=fs)

    def test_workspace_named_export(self):
        from xel_importer import native_reader as nr
        from test_r5_audit import Audit
        payload=b'known deleted data'
        # Model only the external parser boundary. Exercise actual scan,
        # merge, SQLite persistence, verified image and export paths.
        def inventory(reader,folder=None):
            reader.volumes=tuple(nr.NativeVolume('volume-%02d'%i,fs,fs,(),
                nr.Slice(512*i,512),512) for i,fs in enumerate(
                    ('fat12','fat16','fat32','ntfs','exfat'),1))
            return reader.volumes
        def deleted(reader):
            v=reader.volumes[0]
            reader.deleted_volumes[v.id]=v
            return {v.id:(nr.NativeEntry(('docs','old.txt'),'deleted',len(payload),None,None,5),)}
        def stream(source,part,authorized,*,filesystem,**opts):
            self.assertTrue(authorized())
            calls.append(filesystem)
            return [(('docs','old.txt'),payload,'metadata')]
        for method in ('C','D+','Combined'):
            with (self.subTest(method=method),tempfile.TemporaryDirectory() as work,
                  patch.dict(os.environ,XEL_MANAGED_USB='1'),
                  patch.object(usb,'inventory',return_value=[]),
                  patch.object(usb,'locations',return_value={'archive':'Archive'}),
                  patch.object(nr.ImageReader,'inventory',inventory),
                  patch.object(nr.ImageReader,'deleted_inventory',deleted),
                  patch.object(nr.ImageReader,'read',return_value=payload),
                  patch.object(earth,'available',return_value=True),
                  patch.object(native,'available',return_value=False),
                  patch.object(native,'execute_unearth_stream',stream)):
                if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
                app=prepare(Path(work),'C' if method=='C' else 'D+')
                with client(app) as c:
                    test=Audit()
                    test.c=c
                    image=register(app)
                    for mode in ('fast','unearth','advanced'):
                        calls=[]
                        session=test.call('scan',image=image,mode=mode)['session']
                        rows=test.wait(session)
                        self.assertTrue(rows['complete'],rows)
                        self.assertEqual(calls,[] if mode=='fast' else ['fat12','fat16','fat32','ntfs','exfat'])
                        matches=[e for e in rows['entries'] if e['name']=='old.txt']
                        self.assertEqual(len(matches),5,rows)
                        if mode=='fast':continue
                        for row in matches:
                            self.assertIn('Unearth',row['methods'])
                            self.assertEqual('Deleted record' in row['methods'],mode=='advanced')
                        test.call('recover',session=session,selected=[e['id'] for e in matches],parts=[],root='archive',folder=mode)
                        result=test.wait(session)
                        self.assertEqual(result['files'],5,result)
                        for i in range(1,6):
                            path=Path(work)/'output'/mode/('volume-%02d'%i)/'docs'/'old.txt'
                            self.assertEqual(path.read_bytes(),payload)
