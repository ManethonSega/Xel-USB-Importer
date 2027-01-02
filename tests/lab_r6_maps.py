"""Insert the same image in one allocated block and one free block before reading via the broker."""
import os,hashlib,sys,subprocess
from pathlib import Path
from lab_r6_fats import sample
from lab_r6_hfs_volume import volume
from lab_r6_socket import command
from xel_importer.raw_fixture import png


def check(fs,data,live,free):
    candidate=png()
    assert len(candidate)<512 and live!=free and max(live,free)+512<len(data)
    both=bytearray(data)
    for address in (live,free):both[address:address+len(candidate)]=candidate
    sha=hashlib.sha256(candidate).hexdigest()
    for verb,want in [('scan',sorted([live,free])),('free',[free])]:
        results=command(os.environ['UE6'],verb,bytes(both),nested=True)
        actual=sorted(row[0] for row in results if row[3]==sha)
        print(fs,verb,'expected',want,'got',actual,flush=True)
        assert actual==want
    print('PASS',fs,'only the free range survived the scope change',flush=True)


if __name__=='__main__':
    for bits in (12,16,32):
        data,_=sample(bits)
        check('fat'+str(bits),data,data.index(b'visible'),data.index(b'Recover nested example'))
    for case in (False,True):
        data=bytearray(volume(case)[0])
        data[6*4096+1]|=0x40
        check('hfsx' if case else 'hfs+',data,9*4096,10*4096)
    for fs in ('ext2','ext3','ext4'):
        path=Path(sys.argv[1])/fs
        def fsread(text):
            return subprocess.check_output([sys.argv[2],'-R',text,str(path)],stderr=subprocess.DEVNULL).decode().strip()
        live=int(fsread('blocks /nested/live.txt'))
        assert 'marked in use' in fsread('testb '+str(live))
        free=next(block for block in (7000,6000,24000,30000) if 'not in use' in fsread('testb '+str(block)))
        check(fs,path.read_bytes(),live*1024,free*1024)
    # Known fixture geometries only. Inject into copies, leaving original media untouched.
    import bz2
    from deployment.standalone.qualify_dftt import load_case,CASES
    data=load_case(Path(os.environ['NTX']),CASES[1])
    assert data[3:11]==b'NTFS    ' and data[11:14]==bytes([0,2,2])
    record=2011*1024
    assert data[record:record+4]==b'FILE'
    assert data[record+320:record+325]==bytes.fromhex('2101161000')
    bitmap=data[4118*1024:4119*1024]
    assert bitmap[4993//8]&2 and not bitmap[1000//8]&1
    check('ntfs',data,4993*1024,1000*1024)
    data=bz2.decompress(Path(os.environ['FATX']).read_bytes())[1048576:]
    assert data[3:11]==b'EXFAT   ' and data[108:110]==bytes([9,3])
    base=256*512
    assert int.from_bytes(data[88:92],'little')*512==base
    root=base+3*4096
    assert data[root+32]==129 and int.from_bytes(data[root+52:root+56],'little')==2
    assert data[base+1]&4 and not data[base+1]&8
    check('exfat',data,base+10*4096,base+11*4096)
