"""Generate three FAT variants with known deleted files in a live child folder."""
import base64,struct
from lab_r6_missing import run,prepare,register,client,usb,ue,native_recovery,patch,os,Path,tempfile,time
from xel_importer.raw_fixture import entry


def sample(bits):
    sectors={12:2880,16:16384,32:73728}[bits]
    fats={12:9,16:64,32:576}[bits]
    reserved=32 if bits==32 else 1
    disk=bytearray(sectors*512)
    disk[:11]=b'\xeb\x58\x90MSDOS5.0'
    struct.pack_into('<HBHBHHBHHHII',disk,11,512,1,reserved,2,0 if bits==32 else 256,
                     0 if bits==32 else sectors,248,0 if bits==32 else fats,32,64,0,sectors if bits==32 else 0)
    if bits==32:
        struct.pack_into('<IHHIHH',disk,36,fats,0,0,2,1,6)
        struct.pack_into('<I',disk,512,0x41615252)
        struct.pack_into('<IIII',disk,512+484,0x61417272,0xffffffff,0xffffffff,0)
        disk[1022:1024]=b'\x55\xaa'
    off=64 if bits==32 else 36
    struct.pack_into('<BBBI11s8s',disk,off,128,0,41,1234,b'XEL TEST   ',f'FAT{bits}   '.encode())
    disk[510:512]=b'\x55\xaa'
    if bits==32:disk[3072:4096]=disk[:1024]
    for i in range(2):
        pos=(reserved+i*fats)*512
        if bits==12:disk[pos:pos+8]=bytes.fromhex('f8ffff ffffff ff0f')
        if bits==16:struct.pack_into('<5H',disk,pos,65528,*([65535]*4))
        if bits==32:struct.pack_into('<5I',disk,pos,0x0ffffff8,*([0x0fffffff]*4))
    root=(reserved+2*fats)*512
    data=root+(0 if bits==32 else 8192)
    disk[root:root+32]=entry('DOCS',16,3)
    known=b'Recover nested example'
    plain=b'extensionless example'
    folder=entry('.',16,3)+entry('..',16,0)+entry('LIVE.TXT',32,4,7)+entry('LOST.BIN',32,5,len(known),True)+entry('GONE',32,6,len(plain),True)
    for i,buf in enumerate((folder,b'visible',known,plain),1):
        start=data+i*512
        disk[start:start+len(buf)]=buf
    return bytes(disk),[known,plain]


def exercise(method,bits):
    data,want=sample(bits)
    with (tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[]),
          patch.object(native_recovery,'_execute',run),patch.object(ue,'available',return_value=True)):
        if method=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if method=='C' else 'D+')
        img=root/'output/sample.img'
        img.write_bytes(data)
        with client(app):
            key=register(app)
            dispatch=app.state.recovery.request
            for mode in ('fast','unearth'):
                session=dispatch(dict(action='scan',mode=mode,image=key))['session']
                def call(action,**args):
                    return dispatch(dict(action=action,session=session,**args))
                def wait():
                    limit=time.monotonic()+120
                    while (r:=call('results'))['busy']:
                        assert time.monotonic()<limit
                        time.sleep(.025)
                    return r
                r=wait()
                print(method,bits,mode,r['methods'],r.get('error'),[e['path'] for e in r['entries']],flush=True)
                assert 'No readable' not in str(r['methods'])
                assert len(r['entries'])==2 and all(e['path'][-2]=='DOCS' for e in r['entries'])
                ids=[e['id'] for e in r['entries']]
                assert sorted(base64.b64decode(call('preview',entry=i)['data']) for i in ids)==sorted(want)
                call('recover',selected=ids,root='archive',parts=[],folder=mode)
                r=wait()
                found=[p.read_bytes() for p in (root/'output'/mode).rglob('*') if p.is_file()]
                assert sorted(want)==sorted(found) and img.read_bytes()==data
                print('PASS',method,bits,mode,'2 nested exact exports incl extensionless, live control excluded',flush=True)


if __name__=='__main__':
    for bits in (32,12,16):
        for method in ('C','D+','Combined'):exercise(method,bits)
