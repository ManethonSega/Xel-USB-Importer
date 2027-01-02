"""Stop one real command at dispatch and trace everything repeated on retry."""
from lab_r6_direct import (patch,drive,sample,base64,lzma,EXT2_LAB,time,native_recovery,run,generated,ue)
from lab_r6_saved import saved
from xel_importer.devices import SourceDenied
import struct


def disk():
    first,want=sample(12)
    second=lzma.decompress(base64.b64decode(EXT2_LAB))
    mib=2**20
    data=bytearray(3*mib+len(second))
    data[510:512]=b'\x55\xaa'
    for i,(tag,pos,payload) in enumerate(((1,mib,first),(131,3*mib,second))):
        off=446+i*16
        data[off+4]=tag
        struct.pack_into('<II',data,off+8,pos//512,len(payload)//512)
        data[pos:pos+len(payload)]=payload
    return bytes(data),want+[bytes(range(256))*19,b'No extension\n'*100]


def exercise(client,output,mode,service):
    api=client.app.state.recovery.request
    src={'image':service['image']} if 'image' in service else {'connection':'a'*32}
    calls=[]
    def command(kind,data,verb,authorized,broker,**args):
        calls.append((verb,broker[2]))
        if verb=='ue_free' and broker[2]==32*2**20 and calls.count((verb,broker[2]))==1:
            raise SourceDenied('Injected interruption after metadata')
        return run(kind,data,verb,authorized,broker,**args)
    def photo(kind,data,verb,authorized,**args):
        calls.append((verb,len(data)))
        return generated(kind,data,verb,authorized,**args)
    def call(action,**kw):
        return api(dict(action=action,session=session,**kw))
    def wait():
        deadline=time.monotonic()+240
        while (r:=call('results'))['busy']:
            assert time.monotonic()<deadline
            time.sleep(.025)
        return r
    with (patch.object(native_recovery,'_execute',command),patch.object(native_recovery,'execute',photo),
          patch.object(native_recovery,'available',return_value=True),patch.object(ue,'available',return_value=True)):
        session=api(dict(action='scan',mode='advanced',**src))['session']
        first=wait()
        print(mode,service.get('live','image'),first['methods'],calls,flush=True)
        assert not first['complete'] and 'Injected interruption' in str(first['methods'])
        assert {k for k,_ in calls}=={'fat12','ext2','ue_free','ue_lost','ue_scan','whole'}
        keys=[e['id'] for e in first['entries'] if e['path'][:-1] in (['volume-01','DOCS'],['volume-02','nested'])]
        assert len(keys)==4,first.get('error')
        assert not (output/'Retry').exists()
        before=len(calls)
        call('resume')
        r=wait()
        print('replayed',calls[before:],r['methods'],flush=True)
        assert r['complete'] and calls[before:]==[('ue_free',32*2**20)],r.get('error')
        assert set(keys)<={e['id'] for e in r['entries']}
        assert not (output/'Retry').exists()
        call('recover',selected=keys,root='archive',parts=[],folder='Retry')
        final=wait()
        assert final['files']==4,final.get('error')
        files=[f.read_bytes() for f in (output/'Retry').rglob('*') if f.is_file()]
        assert sorted(files)==sorted(expected)
        print('PASS',mode,service.get('live','image'),'one retry only, four original keys exported once, exact bytes',flush=True)


if __name__=='__main__':
    data,expected=disk()
    with patch.object(drive,'whole_disk',return_value=data),patch.object(drive,'browser',exercise):
        for mode in ('C','D+','Combined'):saved(None,mode,'saved')
        for mode,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
            drive.DriveActions().exercise(mode,provider)
