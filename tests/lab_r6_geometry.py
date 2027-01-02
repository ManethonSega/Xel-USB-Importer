"""Deleted records at identical partition-relative locations, unrelated broken volume."""
import os
from pathlib import Path
import struct
import tempfile
import time
from unittest.mock import patch
from test_r5_recovery import prepare, client, usb
from xel_importer import raw_fixture


def source(width):
    sectors=2880
    data=bytearray(width*(3*sectors+8))
    data[510:512]=b'\x55\xaa'
    expected={}
    for i in range(3):
        start=i*sectors+8
        boot=start*width
        slot=446+i*16
        data[slot+4]=1
        struct.pack_into('<II',data,slot+8,start,sectors)
        if i==2:
            continue
        data[boot:boot+11]=b'\xeb\x3c\x90MSDOS5.0'
        struct.pack_into('<HBHBHHBHHHII',data,boot+11,width,1,1,2,256,2880,240,9,18,2,0,0)
        data[boot+38]=41
        data[boot+43:boot+62]=b'NO NAME    FAT12   '
        data[boot+510:boot+512]=b'\x55\xaa'
        for sector in (1,10):
            data[boot+sector*width:boot+sector*width+3]=b'\xf0\xff\xff'
        record=boot+19*width
        block=record+256*32
        payload=b'Volume '+bytes([65+i])+b' deleted'
        expected[block]=payload
        data[record:record+32]=raw_fixture.entry("LOST.TXT",32,2,len(payload),True)
        data[block:block+len(payload)]=payload
    return bytes(data),expected


def exercise(method,width):
    data,expected=source(width)
    with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[])):
        if method=='Combined':
            os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        img.write_bytes(data)
        with client(app):
            job,key=app.state.archives.queue_register(1,'archive',[],img.name,'Geometry',[],width)
            app.state.archives.run_catalog(job)
            dispatch=app.state.recovery.request
            session=dispatch(dict(action='scan',mode='fast',image=key))['session']
            def call(action,**args):
                return dispatch(dict(action=action,session=session,**args))
            def wait():
                while (r:=call('results'))['busy']:
                    time.sleep(.025)
                return r
            r=wait()
            print(method,width,r.get('methods'),r.get('error'),flush=True)
            assert len(r['entries'])==2, str(r)[:480]
            assert any('volume-03' in str(k) for k in r['methods'])
            for offset,payload in expected.items():
                answer=call('sector',offset=offset+3)
                assert answer['start']==offset and answer['sector']==width
                assert bytes.fromhex(answer['hex'])==data[offset:offset+width]
            chosen=[e['id'] for e in r['entries']]
            call('recover',selected=chosen,root='archive',parts=[],folder='Export')
            r=wait()
            found=[p.read_bytes() for p in (root/'output/Export').rglob('*') if p.is_file()]
            assert sorted(found)==sorted(expected.values()), (str(found)[:160],r.get('error'))
            assert img.read_bytes()==data
            print('PASS',method,width,'2 equal relative locations, 2 exact sectors, distinct verified exports, unreadable third volume',flush=True)


if __name__=='__main__':
    for width in (512,4096):
        for method in ('C','D+','Combined'):
            exercise(method,width)
