"""Reopen the whole catalog and filtered results after replacing the app instance."""
from lab_r6_format_exports import (fixtures,Path,hashlib,time,prepare,tempfile,os,patch,usb,
                                   native_recovery,client,register,generated)
from xel_importer import raw_fixture


def exercise(method,data,original):
    with (tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[]),
          patch.object(native_recovery,'available',return_value=True)):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        provider='C' if method=='C' else 'D+'
        app=prepare(root,provider)
        img=root/'output/sample.img'
        img.write_bytes(data)
        def wait():
            limit=time.monotonic()+180
            while (r:=api(dict(action='results',session=session)))['busy']:
                assert time.monotonic()<limit
                time.sleep(.025)
            return r
        before={}
        with client(app),patch.object(native_recovery,'execute',generated):
            api=app.state.recovery.request
            image=register(app)
            for name,types in [('full',''),('chosen','bmp,wav,zip')]:
                session=api(dict(action='scan',mode='photorec',image=image,types=types))['session']
                r=wait()
                assert r['complete'] and r['entries'],str(r)[:300]
                ids=[e['id'] for e in r['entries']]
                api(dict(action='save',selected=ids,name=name,session=session))
                before[name]=session,ids
        app=prepare(root,provider)
        with client(app),patch.object(native_recovery,'execute',side_effect=AssertionError('unexpected rescan')):
            api=app.state.recovery.request
            saved=api(dict(action='saved',image=image))['sessions']
            assert {k['name']:k['session'] for k in saved}=={name:v[0] for name,v in before.items()}
            for name,(session,ids) in before.items():
                status=wait()
                assert status['selected']==ids
                api(dict(action='recover',session=session,selected=ids,root='archive',parts=[],folder=name))
                assert wait()['files']==len(ids)
                out=[p for p in (root/'output'/name).rglob('*') if p.is_file()]
                assert len(out)==len(ids)
                hashes={hashlib.sha256(p.read_bytes()).hexdigest() for p in out}
                matched=sorted(original[h] for h in hashes if h in original)
                print(method,name,'all exported',len(out),'exact types',matched,flush=True)
                if name=='chosen':assert len(out)==3 and matched==['bmp','wav','zip']
                else:assert len(out)==24 and len(matched)==21
            assert img.read_bytes()==data
            print('PASS',method,'saved sessions, selected IDs, exact outputs, no rescan',flush=True)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as root:
        files=fixtures(Path(root))
        stride=(1+max(map(len,files.values()))//(1024**2))*1024**2
        data=bytes(1024**2)+b''.join(v.ljust(stride,b'\0') for v in files.values())+b'\xff\xd8\xff'+bytes(1024**2-3)
        expected={hashlib.sha256(v).hexdigest():k for k,v in files.items()}
        for method in ('C','D+','Combined'):exercise(method,data,expected)
