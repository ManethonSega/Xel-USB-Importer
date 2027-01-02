"""Generated devices and injected read loss. No physical USB or controller reset."""
import threading,time,json,os
from xel_importer import performance
from unittest.mock import patch
import lab_r5_drive_actions as drive
from xel_importer.devices import SourceDenied
from xel_importer.importer import ImportDenied


def interleave(client,output,mode,service):
    usb=drive.usb
    original=usb.channel
    first=usb.inventory()[0]
    second=dict(first,port='7',observation='d'*64,medium='two',connection='b'*32)
    present=[first]
    reached=[threading.Event() for i in range(2)]
    release=[threading.Event() for i in range(2)]
    ws=client.app.state.recovery
    dispatch=ws.request
    state=client.app.state
    vm=None if mode=='D+' else dict(vcpus=1,cores=8,threads=2,memory=16384)
    state.vm_state=dict(vm=None if vm is None else vm.copy())
    def change(cpu,ram,slots):
        req=client.post('/api/performance',json=dict(profile='Custom',cpu=cpu,ram_gib=ram,slots=slots))
        assert req.status_code==200,req.text
        assert req.json()['vm']==vm and state.vm_request is None
        assert json.loads((state.db.state/'resources.json').read_text())==[cpu,ram]
        with state.db.connect() as db:
            assert tuple(db.execute('SELECT slots,deep_slots FROM performance').fetchone())==(slots,slots)
    change(4,4,4)
    def acquire(item,active):
        handle=original(item,active)
        read=handle.read
        idx=int(item['connection']==second['connection'])
        def barrier(p,n):
            reached[idx].set()
            if not release[idx].wait(25):raise AssertionError('other reader stalled')
            if item not in present:raise SourceDenied('Unplugged virtual drive')
            return read(p,n)
        handle.read=barrier
        return handle
    def start(d):return dispatch(dict(action='scan',mode='fast',connection=d['connection']))['session']
    def call(s,action,**kw):return dispatch(dict(action=action,session=s,**kw))
    def wait(s):
        limit=time.monotonic()+45
        while s in ws.active:
            assert time.monotonic()<limit
            time.sleep(.025)
    def export(s,name):
        r=call(s,'results')
        ids=[e['id'] for e in r['entries'] if e['name'].endswith('OST.TXT')]
        assert len(ids)==1,(r.get('error'),r.get('methods'))
        call(s,'recover',selected=ids,root='archive',parts=[],folder=name)
        wait(s)
        assert [f.read_bytes() for f in (output/name).rglob('*') if f.is_file()]==[b'Deleted but still recoverable on fixture-a\n']
    with patch.object(usb,'inventory',side_effect=lambda:list(present)),patch.object(usb,'channel',side_effect=acquire):
        try:
            a=start(first)
            assert reached[0].wait(10)
            present.append(second)
            b=start(second)
            assert reached[1].wait(10)
            change(2,5,1)
            assert a in ws.active and b in ws.active
            print(mode,service['live'],'slots 4 to 1, two active jobs retained, simulated VM unchanged',vm,flush=True)
            present.remove(second)
            release[1].set()
            wait(b)
            assert a in ws.active
            release[0].set()
            wait(a)
            export(a,'Uninterrupted')
            replacement=dict(second,observation='f'*64,medium='replacement')
            present.append(replacement)
            try:call(b,'resume')
            except (SourceDenied,ImportDenied) as exc:assert 'changed' in str(exc).lower(),exc
            else:raise AssertionError('replacement accepted')
            present.remove(replacement)
            present.append(second)
            state=call(b,'results')
            assert not state['complete'],state.get('stage')
            call(b,'resume')
            wait(b)
            export(b,'Reattached')
            assert not list(output.rglob('*.img'))
            print('PASS',mode,service['live'],'parallel readers, other device removed, first exact, same port replacement refused, original restored and exported',flush=True)
        finally:
            for gate in release:gate.set()


if __name__=='__main__':
    kernel=dict(performance.limits(),cpu=4,memory_bytes=4*2**30,affinity=40,memory_used=2**24)
    with (patch.object(drive,'browser',interleave),patch.dict(os.environ,XEL_HOST_CAPACITY='[40,62,20]'),
          patch.object(performance,'limits',return_value=kernel)):
        for mode,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
            drive.DriveActions().exercise(mode,provider)
