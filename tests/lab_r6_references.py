"""Use an independent raw image, binary evidence and a streamed reference list."""
import hashlib
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch
from test_r5_recovery import prepare, client, register, usb


def exercise(method):
    with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[])):
        if method=='Combined':
            os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        file=root/'output/sample.img'
        data=b'%PDF-1.6\n'+bytes(range(256))*513+b'\n%%EOF'
        digest=hashlib.sha256(data).hexdigest()
        with file.open('wb') as f:
            for i in range(513):
                f.write(data.ljust(1024**2,b'\0') if i in (0,512) else bytes(1024**2))
            f.seek(16*1024**2-512)
            f.write(data)
        with client(app):
            key=register(app)
            dispatch=app.state.recovery.request
            session=dispatch(dict(action='scan',mode='signature',image=key))['session']
            def call(action,**args):
                return dispatch(dict(action=action,session=session,**args))
            while (result:=call('results'))['busy']:
                time.sleep(.025)
            assert result['complete'] and len(result['entries'])==1,(result.get('error'),len(result['entries']))
            names=['Original/光','Alternate/Årchive.bin']
            rows=['wrong'+str(i)+':'+str(len(data))+':'+'f'*64 for i in range(131)]
            rows[5]=names[0]+':'+str(len(data))+':'+digest.upper()
            rows[129]=names[1]+':'+str(len(data))+':'+digest
            assert call('compare',lines=rows[:64])['changed']==1
            assert call('compare',lines=rows[64:128])['changed']==0
            assert call('compare',lines=rows[128:])['changed']==1
            assert call('compare',lines=rows)['changed']==0
            note=call('results')['entries'][0]['note']
            assert 'Multiple matching names' in note and all(n in note for n in names)
            assert 'wrong' not in note
            chosen=[result['entries'][0]['id']]
            call('recover',selected=chosen,root='archive',parts=[],folder='Export')
            while (result:=call('results'))['busy']:
                time.sleep(.025)
            files=list((root/'output/Export').rglob('*.pdf'))
            assert len(files)==1 and files[0].read_bytes()==data,result.get('error')
            print('PASS',method,'513 MiB, 3 copies including a split file, 1 exact export, 131 references, 2 possible names',len(data),digest)


if __name__=='__main__':
    for mode in ('C','D+','Combined'):
        exercise(mode)
