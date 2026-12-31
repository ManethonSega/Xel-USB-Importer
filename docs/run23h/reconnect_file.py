"""Reproduce loss of a source between two 1 MiB reads. Real FAT reader and files."""
from pathlib import Path
import tempfile, time, struct, os, hashlib
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
from xel_importer.app import create_app
from xel_importer import managed_usb as usb, raw_fixture as fat, auth
from workflow import disk
from xel_importer.c_client import QualificationReader
from xel_importer.native_reader import SourceDenied

payload=b'Test of Xel USB.'*131072
raw=bytearray(disk('b'))
cluster=20
count=len(payload)//512
for i in range(2):
    for k in range(cluster,cluster+count):
        struct.pack_into('<H',raw,(fat.START+1+i*fat.FAT_SECTORS)*512+k*2,k+1 if k<cluster+count-1 else 0xffff)
raw[fat.ROOT+96:fat.ROOT+128]=fat.entry('LARGE.BIN',0x20,cluster,len(payload))
raw[fat.cluster(cluster):fat.cluster(cluster)+len(payload)]=payload
origin='https://testserver'
for method in ('C','D+'):
    item=dict(connection='f'*32,eligible=True,read_only=True,model='FAT',sector=512,bytes=len(raw),port='4',observation='e'*64,medium='first')
    ext=[item]
    def source(row,active):
        obj=object.__new__(QualificationReader)
        obj.record=SimpleNamespace(size=len(raw),sector=512)
        def read(start,n):
            if row['connection']==item['connection'] and any(p.stat().st_size>=1048576 for p in output.rglob('*.partial')):
                ext.clear()
                raise SourceDenied('Disconnected')
            return bytes(raw[start:start+n])
        obj.read=read
        obj.close=lambda:True
        obj.check=lambda:None
        return obj
    with tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'), patch.object(usb,'inventory',side_effect=lambda:list(ext)),patch.object(usb.c_authority,'admin_status',side_effect=lambda:{'sources':list(ext)}),patch.object(usb,'channel',side_effect=source):
        output=Path(work)/'output'
        output.mkdir()
        st=output.stat()
        app=create_app(Path(work)/'state',method,origin)
        with app.state.db.connect() as c:
            c.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash('fixture-login'),))
            c.execute("INSERT INTO user_roles VALUES (1,'admin')")
            c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",(str(output),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'archive')")
            c.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        with TestClient(app,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}) as t:
            created=t.post('/api/usb',json=dict(action='copy',connection=item['connection']))
            assert created.is_success,created.text
            def until(cond):
                for _ in range(130):
                    status=t.get('/api/usb').json()['jobs'][0]
                    if cond(status) and not status['running']:return status
                    time.sleep(.075)
                raise AssertionError(status)
            first=until(lambda r:r.get('resume') or r.get('retry'))
            assert first['resume'] and first['done']>=1048576,first
            ext.append(dict(item,connection='a'*32))
            result=until(lambda r:not r.get('resume'))
            assert result['reused']>=1048576 and result['stage']=='Verified',result
            assert next(output.rglob('LARGE.BIN')).read_bytes()==payload
            assert next(output.rglob('HELLO.TXT')).read_bytes()==b'Saved on fixture-b\n'
            report=t.get('/api/usb/report/'+result['job'])
            assert hashlib.sha256(payload).hexdigest() in report.text
            print('PASS',method,'copied interrupted FAT folder, verified prefix used',result['reused'],'bytes, native data and exported checksum match')
