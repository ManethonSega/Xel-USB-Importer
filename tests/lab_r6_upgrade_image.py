"""Start the old application in a different process and cut power to its writer.
Use only generated data and an isolated temporary state directory.
"""
import sys,time,tempfile,hashlib,os,subprocess
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace


UNIT=1024**2
def block(i):
    return hashlib.shake_256(('block '+str(i)).encode()).digest(UNIT)


def worker(step,mode,provider,point,root):
    from test_r5_recovery import prepare,client,usb
    total=100*UNIT
    item=dict(connection='a'*32,eligible=True,read_only=True,model='R5 fixture',sector=512,bytes=total,
              port='4',observation='e'*64,medium='old-identity',provider=provider)
    def channel(rec,active):
        stream=object.__new__(usb.QualificationReader)
        stream.record=SimpleNamespace(size=total,sector=512)
        def read(p,n):
            i,off=divmod(p,UNIT)
            return (block(i)+(block(i+1) if n+off>UNIT else b''))[off:off+n]
        stream.read=read
        stream.check=lambda:active()
        stream.close=lambda:True
        return stream
    meter=usb.meter
    def measure(row,phase,done,size):
        meter(row,phase,done,size)
        if step=='old' and phase=='Creating disk image' and done>=point*UNIT:
            path=root/'output'/row['folder']/usb.image_partial(row['job'])
            with path.open('rb') as f:os.fsync(f.fileno())
            (root/'receipt').write_text(' '.join(map(str,(row['job'],path.stat().st_ino,path.stat().st_size))))
            os._exit(47)
    os.environ['XEL_MANAGED_USB']='1'
    if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
    with (patch.object(usb,'inventory',return_value=[item]),patch.object(usb,'channel',side_effect=channel),
          patch.object(usb,'meter',measure)):
        app=prepare(root,'C' if mode=='C' else 'D+')
        with client(app):
            state=app.state.usb
            if step=='old':state.start(item,'image',[])
            else:
                job,inode,offset=(root/'receipt').read_text().split()
                print('After restart',job,inode,offset,flush=True)
                assert len(state.history)==1 and state.history[0]['job']==job
            deadline=time.monotonic()+70
            while time.monotonic()<deadline:
                if state.history and (state.history[0].get('image') or state.history[0].get('retry')) and not state.active:break
                time.sleep(.05)
            row,=state.history
            assert row.get('image'),str(row)[:980]
            final=root/'output'/row['folder']/'disk.img'
            assert row['done']==total and row['reused']==int(offset)>=point*UNIT,(row['done'],row['reused'],offset,point)
            assert final.stat().st_ino==int(inode)
            with final.open('rb') as f:
                for i in range(100):assert f.read(UNIT)==block(i)
                assert not f.read(1)
            print('PASS R5 to R6',mode,provider,'interrupted at',point,'percent, reused',row['reused'],
                  'same job and inode, automatic resume, final verified',total,flush=True)


if __name__=='__main__':
    if len(sys.argv)>2:
        _,step,mode,provider,point,root=sys.argv
        worker(step,mode,provider,int(point),Path(root))
    else:
        for mode,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
            for point in (40,1,99):
                with tempfile.TemporaryDirectory() as work:
                    for step,base,code in [('old',Path(sys.argv[1]).resolve(),47),('new',Path.cwd(),0)]:
                        env=dict(os.environ,PYTHONPATH=str(base)+os.pathsep+str(base/'tests'))
                        r=subprocess.run([sys.executable,str(Path(__file__).resolve()),step,mode,provider,str(point),work],
                                         env=env,cwd=base)
                        assert r.returncode==code,(step,r.returncode)
                        if step=='old':
                            receipt=Path(work)/'receipt'
                            job,inode,offset=receipt.read_text().split()
                            part,=list((Path(work)/'output').rglob('*.partial'))
                            st=part.stat()
                            assert st.st_ino==int(inode) and st.st_size>=int(offset)>=point*UNIT
                            receipt.write_text(f'{job} {inode} {st.st_size}')
