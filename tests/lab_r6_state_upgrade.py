"""Populate a disposable R5 database, reopen twice on R6, roll back a clone.
Invoke with the path to the original R5 checkout. No TrueNAS API calls.
"""
from pathlib import Path
import tempfile,hashlib,time,os,base64,json,sys,subprocess,shutil
from unittest.mock import patch


def worker(method,step,base):
    sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'tests')]
    from test_r5_recovery import prepare,register,client,usb,DATA
    from xel_importer import native_recovery,recovery_scan
    if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
    os.environ['XEL_MANAGED_USB']='1'
    output=base/'output'
    expected=base/'expected.json'
    with patch.object(usb,'inventory',return_value=[]):
        app=prepare(base,'C' if method=='C' else 'D+')
        with client(app) as c:
            def call(action,**args):
                res=c.post('/api/recovery',json=dict(action=action,**args))
                assert res.status_code==200,res.text[:215]
                return res.json()
            def wait(key):
                while (r:=call('results',session=key))['busy']:time.sleep(.03)
                return r
            if step=='create':
                key=register(app)
                run=call('scan',image=key,mode='signature')['session']
                found=wait(run)
                entry=next(e['id'] for e in found['entries'] if e['name'].endswith('.pdf'))
                call('save-filter',session=run,name='R5 PDFs',query='.pdf')
                call('save',session=run,name='Old results',selected=[entry],query='.pdf')
                call('recover',session=run,selected=[entry],root='archive',parts=[],folder='Selected')
                assert wait(run)['files']==1
                assert next((output/'Selected').rglob('*.pdf')).read_bytes()==DATA
                with (patch.object(native_recovery,'available',return_value=True),
                      patch.object(native_recovery,'execute',side_effect=native_recovery.SourceDenied('Unsafe or excessive native candidate output'))):
                    failed=call('scan',mode='photorec',image=key)['session']
                    status=wait(failed)
                    assert status.get('error') or not status.get('complete'),status
                partial=output/usb.image_partial('a'*32)
                partial.write_bytes((b'abcd'*262144)*3)
                (output/'disk.img.map').write_text('0 + 1\n0 0x300000 +\n')
                expected.write_text(json.dumps([key,run,entry,failed,partial.stat().st_ino]))
            key,run,entry,failed,inode=json.loads(expected.read_text())
            with patch.object(recovery_scan,'advance',side_effect=AssertionError('unexpected rescan')):
                assert any(x['session']==run for x in call('saved',image=key)['sessions'])
                state=wait(run)
                assert entry in state['selected'] and 'R5 PDFs' in json.dumps(state)
                assert base64.b64decode(call('preview',session=run,entry=entry)['data'])==DATA
                status=wait(failed)
                assert status.get('error') or not status.get('complete')
                assert (output/usb.image_partial('a'*32)).stat().st_ino==inode
            with app.state.db.connect() as db:
                assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
                assert db.execute('select min_free_bytes from import_settings where id=1').fetchone()[0]==0
            print('PASS',method,step,'image, saved list, selected ID, filter, preview, error record, settings and sentinel partial',flush=True)


def exercise(method,old,new):
    with tempfile.TemporaryDirectory() as work:
        base=Path(work)
        def run(step,checkout):
            subprocess.run([sys.executable,str(Path(__file__).resolve()),method,step,str(base)],
                cwd=checkout,env=dict(os.environ,PYTHONPATH=str(checkout)+os.pathsep+str(checkout/'tests'),
                                      PYTHONDONTWRITEBYTECODE='1'),check=True)
        def hashes():
            return {str(f.relative_to(base)):hashlib.sha256(f.read_bytes()).hexdigest()
                    for f in (base/'output').rglob('*') if f.is_file()}
        run('create',old)
        evidence=hashes()
        assert len(evidence)>=4
        shutil.copytree(base/'state',base/'prior')
        for action in ('update','repeat'):
            run(action,new)
            assert hashes()==evidence
        (base/'state').rename(base/'candidate')
        (base/'prior').rename(base/'state')
        run('rollback',old)
        assert hashes()==evidence
        print('PASS',method,'stopped state rollback and output hashes',evidence,flush=True)


if __name__=='__main__':
    if len(sys.argv)==4:
        worker(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
    else:
        for method in ('C','D+','Combined'):
            exercise(method,Path(sys.argv[1]).resolve(),Path.cwd().resolve())
