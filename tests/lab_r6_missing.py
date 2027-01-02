"""Save and export deleted data after finding a FAT slice without a table.
Exercise real tools and a separate local launcher on generated, disposable images.
"""
import os,time,subprocess,tempfile,selectors
from pathlib import Path
from unittest.mock import patch
from lab_r6_format_exports import launch,prepare,register,client,usb,native_recovery,ue
from test_r6_paths import fat12


def run(kind,data,mode,authorized,broker,**args):
    if mode in ('ue_lost','ue_scan','ue_free'):return launch(kind,data,mode,authorized,broker,**args)
    assert mode in ('fat12','fat16','fat32','ntfs','exfat','ext2','ext3','ext4','hfs+','hfsx')
    channel,child,size=broker
    with tempfile.TemporaryDirectory() as work,selectors.DefaultSelector() as sel:
        argv=['unearth','undelete','broker','--offset','0','--output','named','--report','report.json','--broker-size',str(size)]
        if args.get('inspection'):argv.append('--export-unverified-ext4')
        sel.register(channel.socket,selectors.EVENT_READ)
        with subprocess.Popen(argv,cwd=work,stdin=child,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as p:
            child.close()
            try:
                while sel.get_map():
                    assert authorized()
                    for _,events in sel.select(1):channel.ready(sel,events)
                assert p.wait(5)==0
            finally:
                if p.poll() is None:p.kill()
        return ue.outputs(work,filesystem=mode,inspection=args.get("inspection",False))


def exercise(method,header):
    part,expected=fat12()
    data=header.ljust(1024**2,b'\0')+part+bytes(1024**2)
    with (tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[]),
          patch.object(native_recovery,'_execute',run),
          patch.object(ue,'available',return_value=True)):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        img.write_bytes(data)
        with client(app):
            key=register(app)
            dispatch=app.state.recovery.request
            session=dispatch(dict(action='scan',mode='ue_lost',image=key))['session']
            def call(action,**args):
                return dispatch(dict(action=action,session=session,**args))
            def wait():
                limit=time.monotonic()+120
                while (r:=call('results'))['busy']:
                    assert time.monotonic()<limit
                    time.sleep(.025)
                return r
            r=wait()
            print(method,len(header),r.get('methods'),r.get('error'),flush=True)
            assert r['entries']
            assert len(r['entries'])==1 and {'Deleted record','Unearth'}<=set(r['entries'][0]['methods']),r['entries']
            ids=[e['id'] for e in r['entries']]
            call('save',selected=ids,name='Lost')
            call('recover',selected=ids,root='archive',parts=[],folder='Export')
            r=wait()
            found=[p.read_bytes() for p in (root/'output/Export').rglob('*') if p.is_file()]
            assert found and all(v==expected for v in found),r.get('error')
            assert img.read_bytes()==data
            print('PASS',method,'table bytes',len(header),'listed',len(ids),'exact exports',len(found),'source unchanged')


if __name__=='__main__':
    for h in (b'',bytes(510)+b'\x55\xaa',bytes(510)+b'\x55\xaaEFI PART'):
        for method in ('C','D+','Combined'):exercise(method,h)
