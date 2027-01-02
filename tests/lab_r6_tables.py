"""Deleted GPT entries, overlapping provisional slices and a large lost volume."""
import struct,zlib,hashlib
from lab_r6_missing import (fat12,run,prepare,register,client,usb,ue,native_recovery,patch,os,Path,tempfile,time)
from xel_importer.raw_fixture import entry


def large():
    total=160*2048
    disk=bytearray(total*512)
    disk[:11]=b'\xeb\x3c\x90MSDOS5.0'
    struct.pack_into('<HBHBHHBHHHII',disk,11,512,8,1,2,512,0,248,160,63,255,2048,total)
    disk[38]=41
    disk[43:62]=b'NO NAME    FAT16   '
    disk[510:512]=b'\x55\xaa'
    for pos in (512,161*512):disk[pos:pos+4]=b'\xf8\xff\xff\xff'
    expected=b'large volume marker near end'
    root=321*512
    disk[root:root+32]=entry('LOST.TXT',32,40900,len(expected),True)
    p=353*512+(40900-2)*4096
    disk[p:p+len(expected)]=expected
    return disk,expected


def empty_gpt(data):
    last=len(data)//512-1
    data[450]=238
    struct.pack_into('<II',data,454,1,last)
    data[510:512]=b'\x55\xaa'
    for here,other,entries in ((1,last,2),(last,1,last-32)):
        head=bytearray(struct.pack('<8s4I4Q16sQ3I',b'EFI PART',65536,92,0,0,here,other,34,last-33,
                                   bytes(range(16)),entries,128,128,zlib.crc32(bytes(16384))))
        struct.pack_into('<I',head,16,zlib.crc32(head))
        data[here*512:here*512+92]=head


def exercise(mode,case):
    part,expected=large() if case=='large' else fat12()
    data=bytearray(2**20)+part+bytearray(2**20)
    if case=='gpt':empty_gpt(data)
    if case in ('overlap','unaligned'):
        pos=2**20+(2**20 if case=='overlap' else 2**19)
        data[pos:pos+len(part)]=part
    if case=='false':data[2**20+11:2**20+13]=bytes(2)
    digest=hashlib.sha256(data).digest()
    with (tempfile.TemporaryDirectory() as work,patch.dict(os.environ,XEL_MANAGED_USB='1'),
          patch.object(usb,'inventory',return_value=[]),patch.object(native_recovery,'_execute',run),
          patch.object(ue,'available',return_value=True)):
        if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
        root=Path(work)
        app=prepare(root,'C' if mode=='C' else 'D+')
        img=root/'output/sample.img'
        img.write_bytes(data)
        del data,part
        with client(app):
            key=register(app)
            dispatch=app.state.recovery.request
            session=dispatch(dict(action='scan',mode='ue_lost',image=key))['session']
            def call(action,**args):
                return dispatch(dict(action=action,session=session,**args))
            def wait():
                limit=time.monotonic()+240
                while (r:=call('results'))['busy']:
                    assert time.monotonic()<limit
                    time.sleep(.025)
                return r
            r=wait()
            print(mode,case,r['methods'],r.get('error'),flush=True)
            if case=='unaligned':
                print('Probe alignment diagnostic, recovered paths',len(r['entries']),flush=True)
                return
            if case in ('overlap','false'):
                assert not r['entries'] and not (root/'output/Export').exists()
            else:
                item,=r['entries']
                call('recover',selected=[item['id']],root='archive',parts=[],folder='Export')
                assert wait()['files']==1
                f,=[p for p in (root/'output/Export').rglob('*') if p.is_file()]
                assert f.read_bytes()==expected
            with img.open('rb') as f:assert hashlib.file_digest(f,'sha256').digest()==digest
            print('PASS',mode,case,'source unchanged',digest.hex(),flush=True)


if __name__=='__main__':
    for case in ('gpt','overlap','unaligned','false','large'):
        for method in ('C','D+','Combined'):exercise(method,case)
