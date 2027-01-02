"""Saved-image workspace. Use real tools with the separate lab launcher.
Verify each candidate against a full export. Score the independent originals separately.
"""
import json, base64, hashlib, os, selectors, shutil, subprocess, tempfile, time
from pathlib import Path
from unittest.mock import patch
from test_r5_recovery import prepare,register,client,usb
from lab_r6_formats import fixtures
from lab_r6_cli import generated
from xel_importer import native_recovery,unearth_recovery as ue


def launch(kind,data,mode,authorized,broker,**args):
    assert kind=='unearth' and mode in ('ue_scan','ue_lost','ue_free')
    channel,child,size=broker
    with tempfile.TemporaryDirectory() as work,selectors.DefaultSelector() as sel:
        argv=['unearth','scan','broker','--quiet','--dry-run','--report','report.json',
              '--output','named','--broker-size',str(size)]
        if mode=="ue_free":argv.append("--unallocated")
        if mode=="ue_lost":argv=["unearth","info","broker","--scan","--json","--broker-size",str(size)]
        sel.register(channel.socket,selectors.EVENT_READ)
        with tempfile.TemporaryFile() as output, subprocess.Popen(argv,cwd=work,stdin=child,stdout=output,stderr=subprocess.DEVNULL) as p:
            child.close()
            try:
                while sel.get_map():
                    assert authorized()
                    for _,events in sel.select(1):channel.ready(sel,events)
                assert p.wait(5)==0
            finally:
                if p.poll() is None:p.kill()
            if mode=='ue_lost':
                output.seek(0)
                return json.load(output)['scan']
        return ue.signatures(Path(work)/'report.json',size,channel.source.read,args['on_batch'])


def exercise(method,data,original):
    with (tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[]),
          patch.object(native_recovery,'execute',generated),
          patch.object(native_recovery,'available',return_value=True),
          patch.object(native_recovery,'_execute',launch),
          patch.object(ue,'available',return_value=True)):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        img.write_bytes(data)
        found=set()
        with client(app):
            key=register(app)
            dispatch=app.state.recovery.request
            def call(action,**args):
                return dispatch(dict(action=action,session=session,**args))
            def wait():
                while (r:=call('results'))['busy']:time.sleep(.03)
                return r
            for engine in (('advanced',) if os.getenv('R6_ADVANCED') else ('ue_scan','photorec')):
                session=dispatch(dict(action='scan',mode=engine,image=key))['session']
                r=wait()
                print(method,engine,r['methods'],r.get('error'),len(r['entries']),flush=True)
                assert (r['complete'] or engine=='advanced') and r['entries']
                ids=[e['id'] for e in r['entries']]
                call('save',selected=ids,name=engine)
                assert call('results')['selected']==ids
                last=[base64.b64decode(call('preview',entry=e['id'],offset=e['size']-1)['data'])
                      for e in r['entries']]
                call('recover',selected=ids,root='archive',parts=[],folder=engine)
                status=wait()
                blobs=[p.read_bytes() for p in (root/'output'/engine).rglob('*') if p.is_file()]
                if len(ids)!=len(blobs):
                    print('mismatch',len(ids),len(blobs),{k:str(v)[:320] for k,v in status.items() if k not in ('entries','methods','selected')},flush=True)
                    print([(e['id'][:7],e.get('name'),e.get('size'),e.get('method')) for e in r['entries']],flush=True)
                assert len(ids)==len(blobs),status.get('error')
                assert sorted(last)==sorted(b[-1:] for b in blobs)
                hashes={hashlib.sha256(b).hexdigest() for b in blobs}
                found.update(hashes)
                print(method,engine,len(hashes),'exported, different or absent originals',
                      sorted(set(original.values())-{original[k] for k in (hashes&original.keys())}),flush=True)
            assert img.read_bytes()==data
            assert not (original.keys()-found),set(original[k] for k in original.keys()-found)
            print('PASS',method,'all',len(original),'known payloads exported exactly', 'Advanced' if engine=='advanced' else 'two separate scans',flush=True)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as root:
        files=fixtures(Path(root))
        stride=(1+max(map(len,files.values()))//(1024**2))*1024**2
        data=bytes(1024**2)+b''.join(v.ljust(stride,b'\0') for v in files.values())+b'\xff\xd8\xff'+bytes(1024**2-3)
        expected={hashlib.sha256(v).hexdigest():k for k,v in files.items()}
        for method in ('C','D+','Combined'):exercise(method,data,expected)
