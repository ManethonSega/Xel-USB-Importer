"""Trace Fast and handoff with the optional native engines offline."""
import time
from unittest.mock import patch
from contextlib import ExitStack
from lab_r6_saved import saved
from lab_r6_direct import sample,drive,ue,native_recovery
from xel_importer.recovery_workspace import Task


def trace(client,output,mode,service):
    api=client.app.state.recovery.request
    src={'image':service['image']} if 'image' in service else {'connection':'a'*32}
    calls=[]
    def wrapper(key,fn):
        def logged(*args,**kwargs):
            calls.append(key)
            return fn(*args,**kwargs)
        return logged
    def wait(k):
        limit=time.monotonic()+35
        while (r:=api(dict(action='results',session=k)))['busy']:
            assert time.monotonic()<limit
            time.sleep(.025)
        return r
    with ExitStack() as stack:
        for key in ('advanced','records','carve_ue','lost_ue'):
            stack.enter_context(patch.object(Task,key,wrapper(key,getattr(Task,key))))
        old=api(dict(action='scan',mode='fast',**src))['session']
        first=wait(old)
        assert calls==['records'],calls
        folder=['volume-01','DOCS']
        ids=api(dict(action='select',folder=folder,session=old))['ids']
        assert len(ids)==2,first['entries']
        new=api(dict(action='scan',mode='advanced',extend=old,selected=ids,**src))['session']
        r=wait(new)
        assert 'Reused' in r['methods']['Deleted records'] and calls.count('records')==1,r['methods']
        assert new!=old and r['selected']==ids and set(ids)<={e['id'] for e in r['entries']},r
        api(dict(action='recover',selected=ids,session=new,folder='Selected',root='archive',parts=[]))
        final=wait(new)
        files=output/'Selected'/'volume-01'/'DOCS'
        assert sorted(p.read_bytes() for p in files.iterdir())==sorted(sample(12)[1]),final
        print('PASS',mode,service.get('live','image'),'Fast records once, selection retained, two exact exports',calls,flush=True)


if __name__=='__main__':
    with (patch.object(drive,'whole_disk',return_value=sample(12)[0]),patch.object(drive,'browser',trace),
          patch.object(native_recovery,'available',return_value=False),patch.object(ue,'available',return_value=False)):
        for mode,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
            drive.DriveActions().exercise(mode,provider)
        for mode in ('C','D+','Combined'):saved(None,mode,'saved')
