"""Alternate application snapshots with identical registered images, parser and verified outputs."""
import hashlib,sys,resource,statistics,base64,json,time,subprocess,tempfile,os
from pathlib import Path
from unittest.mock import patch


def worker(method):
    sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'tests')]
    from test_r5_recovery import prepare,register,client,usb
    from xel_importer import raw_fixture,explorer,verified_image
    if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
    os.environ['XEL_MANAGED_USB']='1'
    stats={}
    ranges=[]
    read=verified_image.VerifiedImage.read
    def observed(self,offset,n):
        ranges.append((offset,offset+n))
        return read(self,offset,n)
    def mark(name,t):
        stats[name]=round((time.monotonic()-t)*1000,3)
    with tempfile.TemporaryDirectory() as work, patch.object(usb,'inventory',return_value=[]),patch.object(verified_image.VerifiedImage,'read',observed):
        root=Path(work)
        path=root/'output/sample.img'
        path.parent.mkdir()
        path.write_bytes(raw_fixture.whole_disk('fixture-a'))
        stats['input']=hashlib.sha256(path.read_bytes()).hexdigest()
        start=time.monotonic()
        app=prepare(root,'C' if method=='C' else 'D+')
        with client(app):
            mark('ready',start)
            t=time.monotonic()
            key=register(app)
            mark('register',t)
            t=time.monotonic()
            with explorer.view(app,key) as rdr:
                rdr.inventory(['volume-01','DOCS'])
                assert any(e.path[-1]=='HELLO.TXT' for v,e in usb.entries(rdr,False) if e.path)
            mark('folder',t)
            api=app.state.recovery.request
            def call(action,**args):
                return api(dict(action=action,session=session,**args))
            def wait():
                t0=time.monotonic()
                while True:
                    r=call('results')
                    if r['entries'] and 'first' not in stats:mark('first',t)
                    if not r['busy']:return r
                    assert time.monotonic()-t0<60
                    time.sleep(.005)
            t=time.monotonic()
            session=api(dict(action='scan',mode='fast',image=key))['session']
            r=wait()
            mark('scan',t)
            hit=next(e for e in r['entries'] if e['name'].endswith('OST.TXT'))
            t=time.monotonic()
            actual=base64.b64decode(call('preview',entry=hit['id'])['data'])
            mark('preview',t)
            assert actual==b'Deleted but still recoverable on fixture-a\n'
            t=time.monotonic()
            call('recover',selected=[hit['id']],root='archive',parts=[],folder='Export')
            assert wait()['files']==1
            mark('export',t)
            f,=[p for p in (path.parent/'Export').rglob('*') if p.is_file()]
            assert f.read_bytes()==actual
            stats['sha']=hashlib.sha256(actual).hexdigest()
            stats['storage']=sum(p.stat().st_blocks*512 for p in root.rglob('*') if p.is_file())
            t=time.monotonic()
            session=api(dict(action='scan',mode='signature',image=key))['session']
            t=time.monotonic()
            call('stop')
            stopped=wait()
            assert not stopped['complete'],str(stopped.get('methods'))
            mark('cancel',t)
        stats['read_bytes']=sum(b-a for a,b in ranges)
        last=unique=0
        for a,b in sorted(ranges):
            unique+=max(0,b-max(a,last))
            last=max(last,b)
        stats['repeated']=stats['read_bytes']-unique
        stats['cpu']=round(time.process_time(),4)
        stats['rss']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        print(json.dumps(stats),flush=True)


def run(old):
    for method in ('C','D+','Combined'):
        allrows={'R5':[],'R6':[]}
        for attempt in range(6):
            order=list(allrows)
            if attempt%2:order.reverse()
            for name in order:
                data=subprocess.check_output([sys.executable,str(Path(__file__).resolve()),'worker',method],
                                             cwd=old if name=='R5' else Path.cwd())
                row=json.loads(data)
                allrows[name].append(row)
                print(method,attempt,name,json.dumps(row),flush=True)
        for k in ('input','sha'):
            assert len({r[k] for rows in allrows.values() for r in rows})==1
        for name,rows in allrows.items():
            for k in rows[0]:
                if isinstance(rows[0][k],str):continue
                values=[r[k] for r in rows]
                print('min median max',method,name,k,min(values),statistics.median(values),max(values),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='worker':worker(sys.argv[2])
    else:run(sys.argv[1])
