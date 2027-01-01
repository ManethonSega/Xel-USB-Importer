"""Generated FAT16 image with a second, unlisted volume. Requires native tools."""
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from test_r5_recovery import prepare,register,client
from xel_importer import raw_fixture

def exercise(mode):
    with tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'):
        base=Path(work)
        if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        app=prepare(base,'C' if mode=='C' else 'D+')
        out=base/'output'
        fixture=raw_fixture.whole_disk('fixture-a')+bytes(512*16)+raw_fixture.whole_disk('fixture-b')[32*512:]
        (out/'sample.img').write_bytes(fixture)
        with client(app) as c:
            image=register(app)
            def post(action,**args):
                r=c.post('/api/recovery',json=dict(action=action,**args))
                assert r.status_code==200,r.text
                return r.json()
            for m in ['advanced','partition']:
                key=post('scan',image=image,mode=m)['session']
                def wait():
                    for _ in range(2400):
                        result=post('results',session=key)
                        if not result['busy']:return result
                        time.sleep(.025)
                    raise TimeoutError
                result=wait()
                selected=[e['id'] for e in result['entries'] if e['path'][0]=='lost-fat16-8256']
                assert len(selected)==1,result
                if m=='advanced':
                    assert any(e['path'][0]=='volume-01' for e in result['entries'])
                post('recover',session=key,selected=selected,root='archive',parts=[],folder=m)
                assert wait()['files']==1
                assert next((out/m).rglob('*.TXT')).read_bytes()==b'Deleted but still recoverable on fixture-b\n'
                assert (out/'sample.img').read_bytes()==fixture
                print('PASS',mode,m,'unlisted partition, original file bytes, unchanged source',flush=True)

            # Publish both MBR entries. Advanced must inspect both free maps.
            first=bytearray(raw_fixture.whole_disk('fixture-a'))
            second=raw_fixture.whole_disk('fixture-b')
            first[462:478]=second[446:462]
            first[470:474]=(len(first)//512+32).to_bytes(4,'little')
            fixture=bytes(first)+second
            (out/'second.img').write_bytes(fixture)
            reg=app.state.archives
            job,image=reg.queue_register(1,'archive',[],'second.img','Pair',[],512)
            reg.run_catalog(job)
            key=post('scan',image=image,mode='advanced')['session']
            result=wait()
            assert result['complete'],result['methods']
            for v in ['volume-01','volume-02']:
                assert result['methods']['FAT16 free space '+v]=='Finished',result['methods']
                assert any(e['path'][0]==v for e in result['entries'])
            assert (out/'second.img').read_bytes()==fixture
            print('PASS',mode,'two listed FAT16 partitions, both free maps',flush=True)

if __name__=='__main__':
    for mode in ('C','D+','Combined'):exercise(mode)
