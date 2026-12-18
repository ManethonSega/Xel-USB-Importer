"""Small deterministic whole-disk FAT16 test image.

Not a general filesystem driver. The recovery reader is allowed only for an
exact known fixture digest. The fixture has a genuine MBR, BPB, FATs, root,
subdirectory, deleted directory entry, unallocated signature and trailing space.
"""
import hashlib
import struct
import zlib
from functools import lru_cache

SECTOR = 512
START = 32
PART_SECTORS = 8192
FAT_SECTORS = 32
ROOT_SECTORS = 4
ROOT = (START + 1 + 2 * FAT_SECTORS) * SECTOR
DATA = ROOT + ROOT_SECTORS * SECTOR
SIZE = (START + PART_SECTORS + 16) * SECTOR
STAMP = 1_700_000_000_000_000_000
CHUNK = 64 * 1024
PDF = b"%PDF-1.4\n% synthetic signature sample\n%%EOF\n"

def png():
    def block(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return b"\x89PNG\r\n\x1a\n" + block(b"IHDR",struct.pack(">IIBBBBB",1,1,8,2,0,0,0)) + block(b"IDAT",zlib.compress(b"\0\xff\0\0")) + block(b"IEND",b"")

def cluster(n):
    return DATA + (n-2) * SECTOR

def entry(name, attr, number, length=0, deleted=False):
    base, _, suffix = name.partition(".") if name not in (".","..") else (name,"","")
    e = bytearray(32)
    e[:11] = (base.ljust(8)+suffix.ljust(3)).encode("ascii")
    if deleted:e[0]=0xe5
    e[11]=attr
    # FAT modification timestamp: 2023-11-14 22:13:20 (local time, timezone unknown).
    struct.pack_into("<HHH",e,22,(22<<11)|(13<<5)|10,((2023-1980)<<9)|(11<<5)|14,number)
    struct.pack_into("<I",e,28,length)
    return bytes(e)

@lru_cache(maxsize=2)
def whole_disk(medium):
    if medium not in ("fixture-a","fixture-b"):raise ValueError("No whole-disk fixture")
    disk=bytearray(SIZE)
    disk[440:444]=b"XELA" if medium=="fixture-a" else b"XELB"
    struct.pack_into("<B3sB3sII",disk,446,0,b"\0\x02\0",6,b"\xfe\xff\xff",START,PART_SECTORS)
    disk[510:512]=b"\x55\xaa"
    b=START*SECTOR
    disk[b:b+3]=b"\xeb\x3c\x90";disk[b+3:b+11]=b"XELTEST "
    struct.pack_into("<HBHBHHBHHHII",disk,b+11,512,1,1,2,64,PART_SECTORS,0xf8,FAT_SECTORS,32,64,START,0)
    disk[b+36]=0x80;disk[b+38]=0x29
    struct.pack_into("<I",disk,b+39,0x58454c31 if medium=="fixture-a" else 0x58454c32)
    disk[b+43:b+54]=b"XEL FIXTURE";disk[b+54:b+62]=b"FAT16   ";disk[b+510:b+512]=b"\x55\xaa"
    fat=bytearray(FAT_SECTORS*SECTOR)
    struct.pack_into("<HHHHH",fat,0,0xfff8,0xffff,0xffff,0xffff,0xffff)
    for i in range(2):
        pos=b+SECTOR+i*len(fat);disk[pos:pos+len(fat)]=fat
    hello=("Saved on "+medium+"\n").encode()
    lost=("Deleted but still recoverable on "+medium+"\n").encode()
    root=entry("DOCS",0x10,2)+entry("EMPTY",0x10,4)+entry("LOST.TXT",0x20,5,len(lost),True)
    disk[ROOT:ROOT+len(root)]=root
    docs=entry(".",0x10,2)+entry("..",0x10,0)+entry("HELLO.TXT",0x20,3,len(hello))
    disk[cluster(2):cluster(2)+len(docs)]=docs
    disk[cluster(3):cluster(3)+len(hello)]=hello
    empty=entry(".",0x10,4)+entry("..",0x10,0);disk[cluster(4):cluster(4)+len(empty)]=empty
    disk[cluster(5):cluster(5)+len(lost)]=lost
    disk[cluster(6):cluster(6)+len(PDF)]=PDF
    picture=png();disk[cluster(7):cluster(7)+len(picture)]=picture
    disk[-SECTOR:-SECTOR+16]=b"XEL-TAIL-ARCHIVE"
    return bytes(disk)

def sha(data):return hashlib.sha256(data).hexdigest()

def known_medium(digest):
    return next((m for m in ("fixture-a","fixture-b") if sha(whole_disk(m))==digest),None)

def partitions(data,size):
    """Bounded primary MBR inventory. No claim to GPT/extended parsing."""
    if len(data)<512 or data[510:512]!=b"\x55\xaa":return []
    result=[]
    for i in range(4):
        _,_,kind,_,start,count=struct.unpack_from("<B3sB3sII",data,446+16*i)
        if not kind or not count:continue
        valid=start>0 and (start+count)*SECTOR<=size
        result.append({"id":i+1,"type":f"0x{kind:02x}","start_sector":start,"sectors":count,
                       "bytes":count*SECTOR,"status":"MBR entry only; filesystem unqualified" if valid else "Invalid range"})
    return result

def fixture_entries(data):
    """Parse only fixture directory records and contiguous single-cluster files."""
    if known_medium(sha(data)) is None:raise ValueError("Unqualified image content")
    result=[]
    def visit(offset,prefix,depth):
        if depth>2:raise ValueError("Fixture directory nesting exceeds contract")
        for pos in range(offset,offset+SECTOR,32):
            e=data[pos:pos+32]
            if not e[0]:break
            deleted=e[0]==0xe5
            first=(b"_"+e[1:8] if deleted else e[:8]).decode("ascii").rstrip()
            ext=e[8:11].decode("ascii").rstrip()
            name=first+("."+ext if ext else "")
            if first.startswith(".") or not first:continue
            n=struct.unpack_from("<H",e,26)[0];length=struct.unpack_from("<I",e,28)[0]
            is_dir=bool(e[11]&0x10)
            path=(*prefix,name)
            result.append({"id":str(pos),"path":list(path),"kind":"dir" if is_dir else "file",
                           "deleted":deleted,"bytes":length,"offset":cluster(n),"mtime_ns":STAMP,
                           "note":"First character of deleted name missing; data verified against fixture only" if deleted else ""})
            if is_dir and not deleted:visit(cluster(n),path,depth+1)
    visit(ROOT,(),0)
    return result

def signatures(data,types,free_only):
    if known_medium(sha(data)) is None:raise ValueError("Unqualified image content")
    # Fixture FAT clusters 2-4 are allocated. All later clusters are unallocated.
    start=cluster(5) if free_only else 0
    end=(START+PART_SECTORS)*SECTOR if free_only else len(data)
    for extension,magic,terminator in [("pdf",b"%PDF-",b"%%EOF\n"),("png",b"\x89PNG\r\n\x1a\n",b"IEND\xaeB\x60\x82")]:
        if extension not in types:continue
        offset=start
        while (where:=data.find(magic,offset,end))!=-1:
            stop=data.find(terminator,where+len(magic),min(end,where+SECTOR))
            if stop!=-1:
                last=stop+len(terminator)
                yield {"id":f"{extension}-{where}","path":[f"recovered-{where:08x}.{extension}"],"kind":"file",
                       "deleted":True,"bytes":last-where,"offset":where,"mtime_ns":None,
                       "note":"Signature candidate; original name and path unknown, structural validity not guaranteed"}
                offset=last
            else:offset=where+len(magic)
