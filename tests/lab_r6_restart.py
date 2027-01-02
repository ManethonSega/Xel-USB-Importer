"""Generated disk. Exercise the shared writer with real imager outputs and private maps."""
from lab_r6_engines import native_recovery,managed_rescue,standalone,patch,Path,os,tempfile
from xel_importer import managed_usb as usb
from xel_importer.devices import SourceDenied,MediaReadError
import hashlib,time


UNIT=2**20
SIZE=100*UNIT
DATA=bytes(range(256))*4096
def known(pos,n):
    return (DATA*((n+pos%256)//UNIT+1))[pos%256:pos%256+n]


class Drive:
    def __init__(self,point=None,replaced=False,damage=False):
        self.point,self.replaced,self.damage=point,replaced,damage
        self.faults=0
    def check(self):return True
    def read(self,pos,n):
        if self.point and pos>=self.point:raise SourceDenied('Injected removal')
        if self.replaced:return b'X'*n
        if self.damage:
            if pos<=3*UNIT+512<pos+n:
                self.faults+=1
                raise MediaReadError('Injected persistent fault')
            if pos<=7*UNIT<pos+n:time.sleep(.02)
        return known(pos,n)


def exercise(engine,percent):
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)
        fd=os.open(target,os.O_RDONLY|os.O_DIRECTORY)
        part=target/usb.image_partial("6"*32)
        row=dict(job="6"*32,action="image",engine=engine,done=0,total=SIZE,retries=2)
        def write(source,kill=None):
            cap=usb.unearth_capture if engine=='unearth' else usb.capture_read
            reader=cap(source,row,source.check,512)
            def read(pos,n):
                if kill and pos==kill:
                    while part.stat().st_size<pos:time.sleep(.005)
                    with part.open('rb') as f:os.fsync(f.fileno())
                    os._exit(47)
                return reader(pos,n)
            def rescue(out):
                return managed_rescue.acquire(target,source,512,out,row,source.check,None,usb.meter)
            return usb.verified_file(fd,'disk.img',SIZE,read,row,source.check,
                                     rescue=rescue if engine=='ddrescue' else None)
        try:
            if percent:
                if engine=='ddrescue':
                    try:write(Drive(percent*UNIT))
                    except SourceDenied as exc:assert 'Injected removal' in str(exc),exc
                    else:raise AssertionError('drive removal ignored')
                else:
                    child=os.fork()
                    if not child:
                        try:write(Drive(),percent*UNIT)
                        finally:os._exit(2)
                    assert os.waitpid(child,0)[1]==47<<8
                st=part.stat()
                row.update(resuming=True,reused=0)
                usb.checkpoint(target,fd,row)
                reused=row['done']
                assert 0<reused<=percent*UNIT,(st.st_size,reused)
                try:write(Drive(replaced=True))
                except SourceDenied as exc:assert 'differ' in str(exc),exc
                else:raise AssertionError('replacement accepted')
                assert part.stat().st_ino==st.st_ino and part.stat().st_size==st.st_size
            source=Drive(damage=not percent)
            digest,*_=write(source)
            final=target/'disk.img'
            if percent:
                assert final.stat().st_ino==st.st_ino and row['reused']==reused
            else:
                assert row['missing_bytes']==512 and row['unreadable']==[[3*UNIT+512,512]],row
                assert source.faults>1
            assert row['done']==SIZE
            h=hashlib.sha256()
            with final.open('rb') as f:
                for i in range(100):
                    buf=f.read(UNIT)
                    want=DATA if percent or i!=3 else DATA[:512]+bytes(512)+DATA[1024:]
                    assert buf==want,(engine,i)
                    h.update(buf)
            assert h.hexdigest()==digest
            print('PASS',engine,percent or 'damage','reused',row.get('reused',0),'done',row['done'],
                  'missing',row['unreadable'],'read faults',source.faults,'digest',digest,flush=True)
        finally:os.close(fd)


if __name__=='__main__':
    with (patch.object(native_recovery,'_execute',standalone),
          patch.object(managed_rescue,'ADAPTER',Path(os.environ['TEST_RESCUE_ADAPTER']).resolve())):
        for engine in ('xel','unearth','ddrescue'):
            for percent in (1,40,99,0):exercise(engine,percent)
