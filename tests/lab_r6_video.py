"""Generate silent test frames, split RIFF and EOF tokens and interrupt after checkpoint."""
import tempfile,time,hashlib,subprocess,shutil,os
from pathlib import Path
from unittest.mock import patch
from test_r5_recovery import prepare,register,client,usb
from xel_importer import recovery_scan as scan
from xel_importer.devices import SourceDenied


def exercise(method,clip):
    with (tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[])):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        width=128*1024**2
        pdf=b'%PDF-1.6'+bytes(1600)+b'%%EOF'
        start=width-3
        trailer=3*width-len(pdf)+2
        with img.open('wb') as f,clip.open('rb') as src:
            f.seek(start)
            shutil.copyfileobj(src,f)
            assert f.tell()>2*width and f.tell()<trailer
            f.seek(trailer)
            f.write(pdf)
            f.truncate(3*width+512)
        with clip.open('rb') as src:
            expected=hashlib.file_digest(src,'sha256').hexdigest()
        with client(app):
            key=register(app)
            api=app.state.recovery.request
            def call(action,**args):
                return api(dict(action=action,session=session,**args))
            def wait():
                limit=time.monotonic()+240
                while (r:=call('results'))['busy']:
                    assert time.monotonic()<limit
                    time.sleep(.025)
                return r
            original=scan.advance
            calls=[]
            def interrupt(reader,state,*args,**kw):
                calls.append(state['offset'])
                if state['offset']>=width+32*1024**2:raise SourceDenied('Simulated read loss')
                return original(reader,state,*args,**kw)
            with patch.object(scan,'advance',interrupt):
                session=api(dict(action='scan',mode='signature',image=key))['session']
                r=wait()
                print(method,calls[-2:],r['methods'],r.get('error'),flush=True)
                assert not r['complete'] and calls
            call('resume')
            r=wait()
            assert r['complete'],r.get('error')
            entries=r['entries']
            print(method,[(e['name'],e['size']) for e in entries][:5],flush=True)
            selected=[e for e in entries if e['name'].endswith(('.avi','.pdf'))]
            assert sorted((e['name'],e['size']) for e in selected)==sorted([
                (f'found-{start:012x}.avi',clip.stat().st_size),(f'found-{trailer:012x}.pdf',len(pdf))])
            call('recover',selected=[e['id'] for e in selected],root='archive',parts=[],folder='Export')
            assert wait()['files']==2
            files=[p for p in (root/'output/Export').rglob('*') if p.is_file()]
            assert len(files)==2
            for path in files:
                with path.open('rb') as f:
                    if path.suffix=='.avi':assert hashlib.file_digest(f,'sha256').hexdigest()==expected
                    else:assert f.read()==pdf
            print('PASS',method,'video and PDF at',start,trailer,expected,flush=True)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as work:
        clip=Path(work)/'silent.avi'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=512x384:rate=8',
                        '-frames:v','500','-threads','1','-vcodec','rawvideo',str(clip)],check=True)
        for method in ('C','D+','Combined'):exercise(method,clip)
