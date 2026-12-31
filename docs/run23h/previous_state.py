"""Create a prior app database or reopen it with the updated runtime, using a local test destination."""
import os,sys,time,json,hashlib
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from xel_importer.app import create_app
from xel_importer import auth,raw_fixture
from xel_importer import managed_usb as usb
os.environ.update(XEL_MANAGED_USB='1',XEL_HOST_CAPACITY='[40,64,20]')
origin='https://testserver'
base=Path(sys.argv[1])
state=base/'state'
destination=base/'dest'
image=destination/'old'/'disk.img'
stage=sys.argv[2]
if stage=='before':
    image.parent.mkdir(parents=True)
    from workflow import disk
    image.write_bytes(disk('a'))
    app=create_app(state,sys.argv[3],origin)
    st=destination.stat()
    with app.state.db.connect() as c:
        c.execute("INSERT INTO users VALUES (1,'xel',?)",(auth.password_hash('fixture-login'),))
        c.execute("INSERT INTO user_roles VALUES (1,'admin')")
        c.execute("INSERT INTO roots VALUES('archive','Archive',?,'demo',NULL,?,?)",(str(destination),st.st_dev,st.st_ino))
        c.execute("INSERT INTO root_grants VALUES(1,'archive')")
        c.execute("UPDATE import_settings SET min_free_bytes=0 WHERE id=1")
        c.execute("UPDATE performance SET slots=3,priority='high' WHERE id=1")
    with TestClient(app,base_url=origin):
        j,key=app.state.archives.queue_register(1,'archive',['old'],'disk.img','Sega old',['keep'],512)
        with app.state.db.connect() as c:
            c.execute("UPDATE jobs SET state='running' WHERE id=?",(j,))
            c.execute("UPDATE images SET status='indexing' WHERE id=?",(key,))
        p=dict(job='a'*32,connection='b'*32,action='image',model='Ultra',stage='Verified',priority='high',running=False,done=image.stat().st_size,total=image.stat().st_size,files=1,skipped=0,folder='old',started=int(time.time()))
        (state/'usb-jobs.json').write_text(json.dumps([p]))
        (base/'id').write_text(key)
        (base/'hash').write_text(hashlib.sha256(image.read_bytes()).hexdigest())
        print('Prepared previous version',key)
else:
    key=(base/'id').read_text()
    with patch.object(usb,'inventory',return_value=[]):
        app=create_app(state,stage,origin)
        with TestClient(app,base_url=origin,headers={'origin':origin,'x-xel-request':'1'}) as t:
            assert t.get('/api/performance').json()['requested']['slots']==3
            assert t.get('/api/usb').json()['jobs'][0]['folder']=='old'
            for _ in range(80):
                items=t.get('/api/images').json()['images']
                if len(items)==1 and items[0]['status']=='registered':break
                time.sleep(.15)
            assert items[0]['id']==key and items[0]['status']=='registered',str(items)[:300]
            data=t.get('/api/images/'+key+'/inspect')
            assert data.is_success and data.json()['supported'],data.text[:200]
            assert (base/'hash').read_text()==hashlib.sha256(image.read_bytes()).hexdigest()==items[0]['sha256']
            print('PASS',stage,'previous version image, preferences, history, automatic index, layout read and hash')
