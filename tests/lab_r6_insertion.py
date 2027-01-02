"""Insert another drive after the first one has written bytes, then remove only that drive."""
import threading,time
from unittest.mock import patch
import lab_r5_drive_actions as fixture
from xel_importer import managed_usb as usb


def exercise(client,output,mode,service):
    def until(check):
        deadline=time.monotonic()+35
        while not check():
            assert time.monotonic()<deadline,repr(state.history)[:800]
            time.sleep(.025)
    state=client.app.state.usb
    original,meter=usb.channel,usb.meter
    a=usb.inventory()[0]
    b=dict(a,connection='b'*32,port='9',medium='two',observation='f'*64)
    if mode=='Combined' and cross:
        b['provider']='D+' if a['provider']=='C' else 'C'
    present=[a]
    reached={d['medium']:threading.Event() for d in (a,b)}
    release={k:threading.Event() for k in reached}
    def channel(item,active):
        s=original(item,active)
        read=s.read
        def read_present(p,n):
            if item not in present:raise usb.SourceDenied('USB drive disconnected')
            return read(p,n)
        s.read=read_present
        return s
    def measure(row,phase,count,total):
        meter(row,phase,count,total)
        key=row['medium']
        if phase=='Creating disk image' and count and not reached[key].is_set():
            reached[key].set()
            assert release[key].wait(55)
    def start(d):
        payload=dict(action='image',connection=d['connection'],parts=[],root='archive',
                     folder=d['medium'],requestId=d['connection'])
        res=client.post('/api/usb',json=payload)
        assert res.status_code==200,res.text
        assert client.post('/api/usb',json=payload).json()==res.json()
        assert reached[d['medium']].wait(15),str(state.history)[:800]
        return next(r for r in state.history if r['job']==res.json()['job'])
    with (patch.object(usb,'inventory',side_effect=lambda:list(present)),patch.object(usb,'channel',side_effect=channel),
          patch.object(usb,'meter',measure)):
        try:
            first=start(a)
            initial=first['done']
            assert 0<initial<first['total']
            present.append(b)
            second=start(b)
            present.remove(b)
            release['two'].set()
            until(lambda:second['job'] not in state.active)
            assert not second.get('image') and len(state.active)==1
            release['one'].set()
            until(lambda:first.get('image') and not state.active)
            assert first['done']==first['total']>initial and len(state.history)==2
            assert (output/'one/disk.img').read_bytes()==fixture.whole_disk('fixture-a')
            assert not (output/'two/disk.img').exists()
            print('PASS',mode,first['provider'],second['provider'],initial,first['done'],
                  'first exact, second',second['stage'],'two unique jobs',flush=True)
        finally:
            for gate in release.values():gate.set()


if __name__=='__main__':
    with patch.object(fixture,'browser',exercise):
        for mode,provider,cross in [('C','C',False),('D+','D+',False)]+[
                ('Combined',p,c) for p in ('C','D+') for c in (False,True)]:
            fixture.DriveActions().exercise(mode,provider)
