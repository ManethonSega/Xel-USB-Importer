"""Remove a real disposable destination grant after one file, restore, retry and check collisions."""
import json,os,time
from unittest.mock import patch
from lab_r6_saved import saved
from lab_r6_direct import sample,drive,ue,native_recovery
from xel_importer import managed_usb as usb


@patch.dict(os.environ,XEL_EXTRA=json.dumps([dict(id='second',location='Other')]))
def exercise(client,output,mode,service):
    api=client.app.state.recovery.request
    db=client.app.state.db
    dest=output.parent/'second'
    dest.mkdir()
    stat=dest.stat()
    with db.connect() as c:
        c.execute("INSERT INTO roots VALUES('second','Second',?,'demo',NULL,?,?)",
                  (str(dest),stat.st_dev,stat.st_ino))
        c.execute("INSERT INTO root_grants VALUES(1,'second')")
    src={'image':service['image']} if 'image' in service else {'connection':'a'*32}
    session=api(dict(action='scan',mode='fast',**src))['session']
    def call(action,**kw):
        return api(dict(action=action,session=session,**kw))
    def wait():
        deadline=time.monotonic()+35
        while (r:=call('results'))['busy']:
            assert time.monotonic()<deadline
            time.sleep(.025)
        return r
    rows=wait()
    ids=[e['id'] for e in rows['entries']]
    assert len(ids)==2
    if 'image' in src:
        call('save',selected=ids,name='Keep this result')
        assert api(dict(action='saved',**src))['sessions'][0]['session']==session
    path=dest/'volume-01'/'DOCS'
    raw=usb.verified_file
    def remove(*args,**kw):
        proof=raw(*args,**kw)
        with db.connect() as c:
            c.execute("DELETE FROM root_grants WHERE root_id='second'")
        return proof
    def recover(keys,folder=''):
        call('recover',selected=keys,root='second',parts=[],folder=folder)
        return wait()
    with patch.object(usb,'verified_file',side_effect=remove):
        r=recover(ids)
    assert r.get('error') and r['export']['processed']==1,(r.get('error'),r.get('export'))
    first,=list(path.iterdir())
    before=first.stat()
    with db.connect() as c:c.execute("INSERT INTO root_grants VALUES(1,'second')")
    retry=r['export']['selected'][1:]
    r=recover(retry)
    assert r['files']==1 and r['complete'],r.get('error')
    expected=sorted(sample(12)[1])
    assert sorted(p.read_bytes() for p in path.iterdir())==expected
    r=recover(ids)
    assert len(r['skipped'])==2 and not r['files']
    assert first.stat().st_ino==before.st_ino and before.st_mtime_ns==first.stat().st_mtime_ns
    assert recover(ids,'Additional')['files']==2
    assert sorted(p.read_bytes() for p in (dest/'Additional').rglob('*') if p.is_file())==expected
    print('PASS',mode,service.get('live','image'),'grant revoked after one, retry second only, two collisions, new folder exact',flush=True)


if __name__=='__main__':
    with (patch.object(drive,'whole_disk',return_value=sample(12)[0]),patch.object(drive,'browser',exercise),
          patch.object(native_recovery,'available',return_value=False),patch.object(ue,'available',return_value=False)):
        for mode,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
            drive.DriveActions().exercise(mode,provider)
        for mode in ('C','D+','Combined'):saved(None,mode,'saved')
