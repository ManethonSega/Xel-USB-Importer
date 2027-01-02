"""Small synthetic HFS catalog, not a mountable filesystem.
Cross-check fork discovery, broker reads, two extents and report validation.
"""
import os
import hashlib
from struct import pack_into
from lab_r6_socket import command


def sample(case):
    data=bytearray(4096*64)
    pack_into('>2sH',data,1024,b'HX' if case else b'H+',5 if case else 4)
    pack_into('>II',data,1024+40,4096,64)
    pack_into('>QIIII',data,1024+272,8192,0,2,4,2)
    pack_into('>QIIII',data,1024+112,4096,0,1,6,1)
    data[6*4096]=0xfe
    pack_into('>H',data,4*4096+32,4096)
    node=5*4096
    pack_into('>BBH',data,node+8,255,1,1)
    pack_into('>HH',data,node+4092,160,14)
    def key(pos,parent,name,kind,ident):
        v=name.encode('utf-16be')
        pack_into('>HIH',data,node+pos,6+len(v),parent,len(v)//2)
        start=node+pos+8
        data[start:start+len(v)]=v
        rec=start+len(v)
        pack_into('>H',data,rec,kind)
        pack_into('>I',data,rec+8,ident)
        return rec
    folder='Bücher'
    key(14,2,folder,1,100)
    expected={}
    for i,name in enumerate(('Test.bin','test.bin' if case else 'März')):
        body=bytes([65+i])*4096+bytes([50+i])*852
        first=9+i
        second=30+i
        rec=key(160+i*320,100,name,2,200+i)
        pack_into('>QIIIIII',data,rec+88,len(body),0,2,first,1,second,1)
        data[first*4096:(first+1)*4096]=body[:4096]
        data[second*4096:second*4096+852]=body[4096:]
        expected[(folder,name)]=hashlib.sha256(body).hexdigest()
    return bytes(data),expected


if __name__=='__main__':
    for fs in ('hfs+','hfsx'):
        data,expected=sample(fs=='hfsx')
        rows=command(os.environ['UE6'],'undelete',data,fs=fs)
        assert {k:h for k,n,h,m in rows}==expected,rows
        print('PASS',fs,rows)
