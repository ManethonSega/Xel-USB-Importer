"""Small HFS+ test volume with catalog, bitmap, extents and two deleted records."""
from struct import pack_into,pack
from lab_r6_hfs import sample


def volume(case):
    data,want=sample(case)
    disk=bytearray(data)
    block=4096
    v=1024
    pack_into('>I4s',disk,v+4,0x100,b'10.0')
    pack_into('>IIII',disk,v+32,0,1,block,64)
    pack_into('>IIIIII',disk,v+48,55,7,block,block,300,1)
    pack_into('>QIIII',disk,v+192,block,block,1,3,1)
    disk[-1024:-512]=disk[v:v+512]
    disk[6*block]=0x9e
    disk[6*block+7]=1
    def tree(start,depth,total,key):
        page=bytearray(block)
        pack_into('>BBH',page,8,1,0,3)
        pack_into('>HIIIIHHII',page,14,depth,depth,total,depth,depth,block,key,depth+1,0)
        pack_into('>IBBI',page,46,block,0,0xbc if case else 0xcf,6 if depth else 2)
        pack_into('>4H',page,block-8,block-8,248,120,14)
        page[248]=0xc0 if depth else 0x80
        disk[start*block:(start+1)*block]=page
    tree(3,0,0,10)
    tree(4,1,4,516)
    leaf=bytearray(block)
    pack_into('>BBH',leaf,8,255,1,4)
    def key(parent,text):
        s=text.encode('utf-16be')
        return pack('>HIH',6+len(s),parent,len(s)//2)+s
    def folder(ident,count):
        b=bytearray(88)
        pack_into('>HHII',b,0,1,2,count,ident)
        pack_into('>H',b,42,0o40755)
        return b
    def thread(parent,name):
        return pack('>HHIH',3,0,parent,len(name))+name.encode('utf-16be')
    records=[key(1,'Xel')+folder(2,1),key(2,'')+thread(1,'Xel'),
             key(2,'Bücher')+folder(100,0),key(100,'')+thread(2,'Bücher')]
    off=14
    for i,rec in enumerate(records):
        pack_into('>H',leaf,block-2*i-2,off)
        leaf[off:off+len(rec)]=rec
        off+=len(rec)
    pack_into('>H',leaf,block-10,off)
    leaf[off:off+640]=disk[5*block+160:5*block+800]
    disk[5*block:6*block]=leaf
    return bytes(disk),want


if __name__=='__main__':
    import subprocess,tempfile,os
    from lab_r6_socket import command
    from xel_importer.native_reader import ImageReader
    for flag in (False,True):
        data,expected=volume(flag)
        with tempfile.NamedTemporaryFile() as f:
            f.write(data)
            f.flush()
            subprocess.run(['fls','-r',f.name])
        with ImageReader(data) as reader:
            print([(v.filesystem,v.status,v.reason) for v in reader.inventory()])
        rows=command(os.environ['UE6'],'undelete',data,fs='hfsx' if flag else 'hfs+')
        assert {k:h for k,n,h,m in rows}==expected
