"""Fresh and disconnected managed USB workflows, no physical disks required."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from xel_importer import managed_usb as usb
from xel_importer.devices import SourceDenied


class Channel:
    def __init__(self,data):
        self.data=data
        self.record=SimpleNamespace(size=len(data),sector=512)
    def read(self,offset,length):
        return self.data[offset:offset+length]
    def check(self):pass
    def close(self):return True


class Workflow(unittest.TestCase):
    def test_verified_image_no_replacement_and_disconnect(self):
        data=os.urandom(3*1024**2)
        with tempfile.TemporaryDirectory() as root:
            with usb.directory_fd(root) as folder:
                row=dict(done=0)
                usb.verified_file(folder,'disk.img',len(data),Channel(data).read,row,lambda:None)
                self.assertEqual((Path(root)/'disk.img').read_bytes(),data)
                self.assertEqual(row['digest'],hashlib.sha256(data).hexdigest())
                with self.assertRaises(FileExistsError):
                    usb.verified_file(folder,'disk.img',512,Channel(data).read,row,lambda:None)
                self.assertEqual(os.listdir(root),['disk.img'])
                (Path(root)/'link').symlink_to('disk.img')
                with self.assertRaises(FileExistsError):
                    usb.verified_file(folder,'link',512,lambda *_:self.fail('collision read source'),row,lambda:None)
                with self.assertRaises(SourceDenied):
                    usb.verified_file(folder,'interrupted.img',len(data),Channel(data[:512]).read,row,lambda:None)
                self.assertEqual((Path(root)/'disk.img').read_bytes(),data)
                self.assertFalse((Path(root)/'interrupted.img').exists())

    def test_over_8_tib_and_changed_connection(self):
        size=12*1024**4
        item=dict(connection='a'*32,model='test',bytes=size,sector=4096,eligible=True,
                  read_only=True,observation='e'*64,port='usb1/1')
        with patch.object(usb,'inventory',return_value=[item]):
            self.assertEqual(usb.device(item['connection'])['bytes'],size)
            with self.assertRaises(SourceDenied):usb.device('b'*32)
            item['read_only']=False
            with self.assertRaises(SourceDenied):usb.device(item['connection'])

    def test_direct_access_through_managed_socket_and_archive(self):
        from fastapi.testclient import TestClient
        from xel_importer import auth, raw_fixture
        from xel_importer.app import create_app
        from xel_importer.c_client import QualificationReader
        from xel_importer.c_authority import Authority,AuthorityConfig,Server
        from test_c_authority import FixtureWorker,record
        from unittest.mock import Mock
        import threading, time, shutil
        from contextlib import ExitStack
        raw=raw_fixture.whole_disk('fixture-a')
        class Worker(FixtureWorker):
            def read(self,offset,length):
                super().read(offset,length)
                return raw[offset:offset+length]
        inv=Mock()
        inv.scan.return_value=[record(size=len(raw))]
        monitor=Mock()
        monitor.changed.return_value=False
        config=AuthorityConfig(os.getuid(),os.getgid(),20002,20002,())
        authority=Authority(config,inv,monitor,guard=lambda:True,policy_current=lambda:True,
                            ticket=lambda:None,destination=lambda:False,worker_factory=Worker)
        authority.managed=True
        with tempfile.TemporaryDirectory() as root,ExitStack() as stack:
            root=Path(root)
            output=root/'output'
            output.mkdir()
            path=root/'control'
            try:s=Server(path,authority)
            except PermissionError:
                if os.environ.get('CI'):raise
                # Some development sandboxes allow unnamed socket pairs only.
                import socket
                from xel_importer.c_authority import Handler
                class Endpoint:
                    def __init__(self,*args):
                        self.client,self.server=socket.socketpair()
                    def connect(self,path):
                        def handle():
                            with self.server:
                                Handler(self.server,None,SimpleNamespace(authority=authority))
                        threading.Thread(target=handle,daemon=True).start()
                    def __getattr__(self,key):return getattr(self.client,key)
                import xel_importer.c_client as module
                shim=Mock(wraps=socket)
                shim.socket=Endpoint
                shim.SOL_SOCKET=socket.SOL_SOCKET
                shim.SO_PEERCRED=socket.SO_PEERCRED
                stack.enter_context(patch.object(module,'socket',shim))
            else:
                thread=threading.Thread(target=s.serve_forever,daemon=True)
                thread.start()
                stack.callback(s.server_close)
                stack.callback(s.shutdown)
            stack.callback(authority.stop)
            stack.enter_context(patch.dict(os.environ,XEL_MANAGED_USB='1',XEL_ADMIN_CPU_MAX='3',XEL_ADMIN_RAM_MAX_GIB='5'))
            stack.enter_context(patch.object(usb.c_authority,'admin_status',authority.status))
            def peer(*args,**kwargs):
                return QualificationReader(*args,**kwargs,path=path,expected_uid=os.getuid())
            stack.enter_context(patch.object(usb,'QualificationReader',peer))
            origin='https://testserver'
            app=create_app(root/'state','C',origin)
            st=output.stat()
            key='k'*43
            with app.state.db.connect() as c:
                c.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash('fixture-login'),))
                c.execute("INSERT INTO user_roles VALUES (1,'admin')")
                c.execute("INSERT INTO sessions VALUES (?,1,?)",(auth.token_hash('pair:'+key),time.time()+300))
                c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",
                          (str(output),st.st_dev,st.st_ino))
                c.execute("INSERT INTO root_grants VALUES(1,'archive')")
                c.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
            client=stack.enter_context(TestClient(app,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}))
            self.assertEqual(client.get('/api/usb').status_code,200)
            self.assertIn('usb.js',client.get('/').text)
            self.assertEqual(client.post('/api/pair',json={'key':key}).status_code,404)
            self.assertEqual(client.post('/api/usb',json={},headers={'origin':'https://elsewhere.test'}).status_code,403)
            result=client.post('/api/performance',json=dict(profile='Custom',cpu=.5,
                ram_gib=4,slots=2,priority='high',rate_mib=500))
            self.assertEqual(result.status_code,200,result.text)
            self.assertEqual(json.loads((root/'state'/'resources.json').read_text()),[.5,4])
            self.assertEqual(client.get('/api/performance').json()['requested']['priority'],'high')
            def post(action,**opts):
                res=client.post('/api/usb',json=dict(action=action,**opts))
                self.assertEqual(res.status_code,200,res.text)
                return res.json()
            def run(action):
                post(action,connection=cid,parts=['Folder'])
                for _ in range(250):
                    item=client.get('/api/usb').json()['jobs'][0]
                    if not item['running']:break
                    time.sleep(.04)
                self.assertIn('Verified',item['stage'],item)
                return output/item['folder']
            cid=client.get('/api/usb').json()['devices'][0]['connection']
            post('mkdir',name='Folder')
            self.assertIn('Folder',post('folders')['names'])
            image=run('image')
            self.assertEqual((image/'disk.img').read_bytes(),raw)
            if shutil.which('xel-fs-reader'):
                self.assertTrue(post('browse',connection=cid)['rows'])
                target=run('copy')
                self.assertEqual(next(target.rglob('HELLO.TXT')).read_bytes(),b'Saved on fixture-a\n')
                self.assertTrue(post('deleted',connection=cid)['rows'])
                target=run('recover')
                self.assertIn(b'Deleted but still recoverable on fixture-a\n',
                              [p.read_bytes() for p in target.rglob('*') if p.is_file()])
            inv.scan.return_value=[]
            self.assertEqual(client.get('/api/usb').json()['devices'],[])
            self.assertEqual(client.post('/api/usb',json=dict(action='image',connection=cid)).status_code,403)
            self.assertFalse(authority.leases)
            self.assertEqual(client.post('/api/logout').status_code,200)
            self.assertEqual(client.get('/api/usb').status_code,200)
