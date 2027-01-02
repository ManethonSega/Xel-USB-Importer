"""Generated device channel through the production recovery workspace.
Invoke the compiled reader and the supervised Unearth binary without a physical drive.
"""
from unittest.mock import patch
import os
from lab_r6_cli import generated
import base64,lzma,time,bz2,sys,hashlib
from pathlib import Path
import lab_r5_drive_actions as drive
from lab_r5_packaged import EXT2_LAB,EXT3_LAB
from lab_r6_fats import sample
from lab_r6_missing import run,ue,native_recovery


def exercise(fs,method,provider):
    if fs.startswith('hfs'):
        from lab_r6_hfs_volume import volume
        data,pairs=volume(fs=='hfsx')
        expected={k[-1]:v for k,v in pairs.items()}
    elif fs=='exfat':
        from deployment.standalone.qualify_run20_nist import CASES
        data=bz2.decompress(Path(sys.argv[2]).read_bytes())
        assert hashlib.sha256(data).hexdigest()==CASES['xfat'][3]
        _,name,sector,size=CASES['xfat'][4][0]
        expected={name:hashlib.sha256(data[sector*512:sector*512+size]).hexdigest()}
    elif fs=='ntfs':
        from deployment.standalone.qualify_dftt import load_case,CASES
        data=load_case(Path(sys.argv[1]),CASES[1])
        expected={'frag1.dat':'bd859916c83cdc3b1c17eee34f7f88270f5ad763a44f79997a6fda68b85e7760',
                  'frag2.dat':'f9196f6c1deb7c9272526b3d308a993e903df7ae39973864af9558db9f1471df',
                  'frag3.dat':'01331adeaac1d7e93b138e28ed69fd1063319f32d79ed9958303de496ec08fe8'}
    elif fs.startswith('fat'):
        data,want=sample(int(fs[3:]))
    else:
        data=Path(sys.argv[1]).read_bytes() if fs=="ext4" else lzma.decompress(base64.b64decode(EXT2_LAB if fs=='ext2' else EXT3_LAB))
        want=[bytes(range(256))*19,b'No extension\n'*100]
    def check(client,output,name,service):
        dispatch=client.app.state.recovery.request
        for mode in (('advanced',) if os.getenv('R6_ADVANCED') else ('fast','unearth')):
            options={'inspection':True} if fs=='ext4' and mode=='unearth' else {}
            source={'image':service['image']} if 'image' in service else {'connection':'a'*32}
            session=dispatch(dict(action='scan',mode=mode,**source,**options))['session']
            def call(action,**args):
                return dispatch(dict(action=action,session=session,**args))
            def wait():
                limit=time.monotonic()+120
                while (r:=call('results'))['busy']:
                    assert time.monotonic()<limit
                    time.sleep(.025)
                return r
            r=wait()
            print(name,provider,fs,mode,r.get('methods'),r.get('error'),flush=True)
            if fs=='ext4' and mode in ('fast','advanced'):
                assert not any('nested' in e['path'] for e in r['entries']) and 'without exportable data' in str(r['methods'])
                print('PASS',name,provider,fs,mode,'uncertain records disclosed, no default export',flush=True)
                continue
            external=fs in ('ntfs','exfat','hfs+','hfsx')
            chosen=[e for e in r['entries'] if not external or e['name'] in expected]
            if mode=='advanced' and not external:
                chosen=[e for e in chosen if e['path'][:-1] in (['volume-01','DOCS'],['volume-01','nested'])]
            assert len(chosen)==(len(expected) if external else 2),str(r)[:480]
            ids=[e['id'] for e in chosen]
            actual=[base64.b64decode(call('preview',entry=i)['data']) for i in ids]
            if external:
                assert {e['name']:hashlib.sha256(buf).hexdigest() for e,buf in zip(chosen,actual)}==expected
            else:
                assert sorted(actual)==sorted(want)
            call('recover',selected=ids,root='archive',parts=[],folder=mode)
            r=wait()
            found=[p.read_bytes() for p in (output/mode).rglob('*') if p.is_file()]
            if fs.startswith('hfs'):
                for filename,digest in expected.items():
                    path=output/mode/'volume-01'/'Bücher'/filename
                    assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
            assert sorted(actual)==sorted(found) and len(list(output.rglob('*.img')))==int('image' in source),r.get('error')
            print('PASS',name,provider,fs,mode,len(found),'exact previews and exports',flush=True)
    with (patch.object(drive,'whole_disk',return_value=data),patch.object(drive,'browser',check),
          patch.object(native_recovery,'_execute',run),patch.object(native_recovery,'execute',generated),
          patch.object(native_recovery,'available',return_value=True),patch.object(ue,'available',return_value=True)):
        drive.DriveActions().exercise(method,provider)


if __name__=='__main__':
    for fs in (('hfs+','hfsx') if sys.argv[1:]==['hfs'] else ('ext4',) if len(sys.argv)==2 else ('ntfs','exfat') if len(sys.argv)>1 else ('fat12','ext2','ext3','fat16','fat32')):
        for method,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
            exercise(fs,method,provider)
