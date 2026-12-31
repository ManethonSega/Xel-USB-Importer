"""One software migration workflow for managed database and archive state."""
from pathlib import Path
import tempfile
import hashlib
import time
import os
import json
from unittest.mock import patch

from fastapi.testclient import TestClient
from xel_importer.app import create_app
from xel_importer import raw_fixture, auth
from xel_importer import managed_usb as usb

origin='https://testserver'
for method in ('C','D+'):
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,XEL_MANAGED_USB='1',XEL_HOST_CAPACITY='[40,64,20]'),patch.object(usb,'inventory',return_value=[]):
        base=Path(tmp)
        output=base/'output'
        output.mkdir()
        state=base/'state'
        image=output/'existing.img'
        img=raw_fixture.whole_disk('fixture-b')
        image.write_bytes(img)
        st=output.stat()
        app=create_app(state,method,origin)
        with app.state.db.connect() as c:
            c.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash('fixture-login'),))
            c.execute("INSERT INTO user_roles VALUES (1,'admin')")
            c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",
                      (str(output),st.st_dev,st.st_ino))
            c.execute("INSERT INTO root_grants VALUES(1,'archive')")
            c.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        headers={'origin':origin,'x-xel-request':'1'}
        with TestClient(app,base_url=origin,headers=headers) as client:
            prefs=dict(profile='Custom',cpu=12,ram_gib=20,slots=6,priority='high',rate_mib=None)
            saved=client.post('/api/performance',json=prefs)
            assert saved.status_code==200,saved.text
            assert saved.json()['requested']['deep_slots']==6
            assert client.post('/api/usb',json=dict(action='mkdir',name='Receipts')).is_success
            assert client.post('/api/usb',json=dict(action='save-location',parts=['Receipts'])).is_success
            job,key=app.state.archives.queue_register(1,'archive',[],'existing.img','Previous image',[],512)
            with app.state.db.connect() as c:
                c.execute("UPDATE jobs SET state='interrupted' WHERE id=?",(job,))
                c.execute("UPDATE images SET status='index interrupted',device=99999 WHERE id=?",(key,))
        second=create_app(state,method,origin)
        with TestClient(second,base_url=origin,headers=headers) as client:
            assert client.get('/api/performance').json()['requested']['cpu']==12
            assert client.post('/api/usb',json={'action':'locations'}).json()['saved']==[['Receipts']]
            for _ in range(60):
                r=client.get('/api/images').json()['images']
                if len(r)==1 and r[0]['status']=='registered':break
                time.sleep(.15)
            assert len(r)==1 and r[0]['sha256']==hashlib.sha256(img).hexdigest(),r
            assert r[0]['id']==key and r[0]['availability']['eligible']
            result=client.get('/api/images/'+key+'/inspect')
            assert result.is_success and result.json()['supported'],result.text[:250]
            assert image.read_bytes()==img
            print('PASS',method,'retained 12/20 request, 6 jobs, location, reopened old interrupted image without USB.')
            class Damaged:
                def read(self,offset,n):
                    if offset<=8192<offset+n:raise usb.MediaReadError("EIO")
                    return img[offset:offset+n]
                def check(self):pass
                def close(self):return True

            item=dict(connection='f'*32,eligible=True,read_only=True,model='Damaged',sector=512,bytes=len(img),port='4',observation='e'*64,medium='stable')
            with patch.object(usb,'inventory',return_value=[item]), patch.object(usb,'channel',return_value=Damaged()):
                job=client.post('/api/usb',json=dict(action='image',connection=item['connection'],parts=[]))
                assert job.is_success,job.text
                for _ in range(120):
                    status=client.get('/api/usb').json()['jobs'][0]
                    if not status['running']:break
                    time.sleep(.05)
                assert status['stage'].startswith('Partial image'),status
                folder=output/status['folder']
                assert (folder/'disk.img').read_bytes()==img[:8192]+bytes(512)+img[8704:]
                assert '0x2000 0x200 -' in (folder/'disk.map').read_text()
                import shutil,subprocess
                if shutil.which('ddrescuelog'):
                    subprocess.run(['ddrescuelog','-t',str(folder/'disk.map')],check=True)
                entry=next(x for x in client.get('/api/images').json()['images'] if x['id']==status['image'])
                assert entry['coverage']['unreadable_bytes']==512,entry
                print('PASS',method,'kept later bytes, reported one missing sector in map, history and image library.')
            # Lose access after one full chunk. Another drive in the port
            # must not be used, then the original returns under a new key.
            arrived=[dict(item,medium='first',model='Reconnect',connection='1'*32)]
            class Returning(Damaged):
                def read(self,offset,n):
                    if offset==usb.CHUNK and n==usb.CHUNK and arrived[0]['connection']=='1'*32:
                        arrived[0]=dict(arrived[0],medium='other',connection='2'*32)
                        raise usb.SourceDenied('Disconnected')
                    return img[offset:offset+n]
            with patch.object(usb,'inventory',side_effect=lambda:list(arrived)),patch.object(usb,'channel',return_value=Returning()),patch.object(usb.c_authority,'admin_status',side_effect=lambda:{'sources':list(arrived)}):
                job=client.post('/api/usb',json=dict(action='image',connection=arrived[0]['connection'],parts=[]))
                assert job.is_success,job.text
                for _ in range(120):
                    status=client.get('/api/usb').json()['jobs'][0]
                    if status['stage']=='Waiting for the original drive':break
                    time.sleep(.05)
                assert status['resume'] and not status.get('image'),status
                arrived[0]=dict(arrived[0],medium='first',connection='3'*32)
                for _ in range(200):
                    status=client.get('/api/usb').json()['jobs'][0]
                    if not status['running'] and not status.get('resume'):break
                    time.sleep(.05)
                assert status['reused']==usb.CHUNK and status['stage'].startswith('Verified'),status
                assert (output/status['folder']/'disk.img').read_bytes()==img
                print('PASS',method,'automatic return with verified prefix and matching full output.')
