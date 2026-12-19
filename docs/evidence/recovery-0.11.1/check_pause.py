from test_recovery_scan import RecoveryScan
from xel_importer import recovery_scan as scan
from xel_importer.importer import ImportDenied
from xel_importer.raw_fixture import png
from unittest.mock import patch
from threading import Event
import time,os
t=RecoveryScan()
t.setUp()
try:
    e=Event();release=Event()
    advance=scan.advance
    def hold(reader,state,size):
        advance(reader,state,size)
        if not e.is_set():
            e.set()
            assert release.wait(5)
    with patch.object(scan,'STEP',scan.BLOCK+7),patch.object(scan,'advance',hold):
        assert t.service.request(1,t.key,'start')['running']
        assert e.wait(5)
        assert t.service.request(1,t.key,'pause')['running']
        release.set()
        t.service.thread.join(5)
        assert not t.service.thread.is_alive()
        old=t.service.request(1,t.key,'status')
        assert old['offset']==scan.BLOCK+7
    end=t.finish()
    assert len(end['entries'])==7
    print('PASS: actual pause and continue through the server worker at a split PNG signature')
    (t.root/'more.raw').write_bytes(t.data)
    key=t.engine.register(1,'root',[],'more.raw','Queued image',[])
    with patch.object(scan,'STEP',scan.BLOCK+512),patch.object(scan,'advance',hold):
        e.clear();release.clear()
        assert t.service.request(1,key,'start')['running']
        assert e.wait(5)
        with t.db.connect() as c:c.execute('DELETE FROM root_grants')
        release.set()
        t.service.thread.join(5)
        assert not t.service.thread.is_alive()
        assert scan.load(t.engine,t.engine.image(1,key))['offset']==0
    print('PASS: revoking authorization before checkpoint publication prevented any new saved results')
finally:t.doCleanups()
