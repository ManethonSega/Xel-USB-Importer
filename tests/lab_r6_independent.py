"""Known-answer replay on DFTT 6, 7 and NIST DFR 01 exFAT. Generated destination only."""
import base64
import bz2
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

from deployment.standalone.qualify_dftt import load_case, CASES
from deployment.standalone.qualify_run20_nist import CASES as NIST
from test_r5_recovery import prepare,client,register,usb


def exercise(method,label,data,targets):
    with (tempfile.TemporaryDirectory() as work, patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[])):
        if method=='Combined':
            os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        img.write_bytes(data)
        with client(app):
            key=register(app)
            dispatch=app.state.recovery.request
            session=dispatch(dict(action='scan',mode='fast',image=key))['session']
            def call(action,**args):
                return dispatch(dict(action=action,session=session,**args))
            def wait():
                while (r:=call('results'))['busy']:
                    time.sleep(.025)
                return r
            r=wait()
            print(method,label,r['methods'],r.get('error'),flush=True)
            selected=[]
            expected=[]
            for name,size,digest,_,required in targets:
                items=[e for e in r['entries'] if e['size']==size]
                if len(items)>1:
                    print('alternatives',[(e['path'],e['note']) for e in items],flush=True)
                    items=[e for e in items if len(e['path'])==len(name.split('/'))+1 and all(a[1:].lower()==b[1:].lower() for a,b in zip(e['path'][1:],name.split('/')))]
                assert len(items)==1,(name,[(e['name'],e['size']) for e in r['entries']])
                e=items[0]
                value=base64.b64decode(call('preview',entry=e['id'])['data'])
                matched=hashlib.md5(value).hexdigest()==digest
                assert len(value)==size and (matched or not required),name
                assert matched or 'overwritten' in e['note']
                selected.append(e['id'])
                expected.append(value)
                print(method,name,'exact' if matched else 'DIFFERENT',e['path'],hashlib.sha256(value).hexdigest(),flush=True)
            call('recover',selected=selected,root='archive',parts=[],folder='Export')
            r=wait()
            actual=[p.read_bytes() for p in (root/'output/Export').rglob('*') if p.is_file()]
            assert sorted(actual)==sorted(expected),(len(actual),r.get('error'))
            assert img.read_bytes()==data
            print('PASS',method,label,len(expected),'preview to export comparisons, source unchanged',flush=True)
            return expected


if __name__=='__main__':
    dftt=Path(sys.argv[1])
    raw=bz2.decompress(Path(sys.argv[2]).read_bytes())
    assert hashlib.sha256(raw).hexdigest()==NIST['xfat'][3]
    _,name,sector,size=NIST['xfat'][4][0]
    xfat=[(name,size,hashlib.md5(raw[sector*512:sector*512+size]).hexdigest(),None,True)]
    fat,ntfs=[load_case(dftt,case) for case in CASES]
    for method in ('C','D+','Combined'):
        exercise(method,'exFAT',raw,xfat)
        exercise(method,'FAT',fat,CASES[0]['files'])
        files=exercise(method,'NTFS',ntfs,CASES[1]['files'])
        for info,value in zip(CASES[1]['files'],files):
            if 'frag' in info[0]:
                positions=[fat.find(value[i:i+512]) for i in range(0,len(value),512)]
                assert all(p>=0 for p in positions)
                assert fat.find(value)<0
                print(method,info[0],'matching pieces found in FAT at',positions,flush=True)
