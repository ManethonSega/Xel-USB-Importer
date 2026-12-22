"""Create a tiny, synthetic DNG-like CFA fixture with no third-party pixels."""
import struct
import sys
from pathlib import Path

SHORT=3;LONG=4;RATIONAL=5;ASCII=2;BYTE=1;SRATIONAL=10
WIDTH=64;HEIGHT=64
pixels=b"".join(struct.pack("<H",(x+y*WIDTH)*15) for y in range(HEIGHT) for x in range(WIDTH))
matrix=b"".join(struct.pack("<ii",n,10000) for n in (10000,0,0,0,10000,0,0,0,10000))
neutral=b"".join(struct.pack("<II",n,1) for n in (1,1,1))
items=[
 (256,LONG,1,WIDTH),(257,LONG,1,HEIGHT),(258,SHORT,1,16),(259,SHORT,1,1),(262,SHORT,1,32803),
 (271,ASCII,9,b"Xel Test\0"),(272,ASCII,18,b"Synthetic CFA DNG\0"),(273,LONG,1,None),
 (277,SHORT,1,1),(278,LONG,1,HEIGHT),(279,LONG,1,len(pixels)),(284,SHORT,1,1),
 (33421,SHORT,2,struct.pack("<HH",2,2)),(33422,BYTE,4,bytes((0,1,1,2))),
 (50706,BYTE,4,bytes((1,4,0,0))),(50707,BYTE,4,bytes((1,1,0,0))),
 (50708,ASCII,18,b"Xel Synthetic CFA\0"),(50710,BYTE,3,bytes((0,1,2))),(50711,SHORT,1,1),
 (50713,SHORT,2,struct.pack("<HH",1,1)),(50714,SHORT,1,0),(50717,LONG,1,65535),
 (50718,RATIONAL,2,struct.pack("<IIII",1,1,1,1)),
 (50719,LONG,2,struct.pack("<II",0,0)),(50720,LONG,2,struct.pack("<II",WIDTH,HEIGHT)),
 (50721,SRATIONAL,9,matrix),(50728,RATIONAL,3,neutral),(50778,SHORT,1,21),
 (50829,LONG,4,struct.pack("<IIII",0,0,HEIGHT,WIDTH)),
]
def make(path):
    ordered=sorted(items);ifd_size=2+12*len(ordered)+4;base=8+ifd_size;extra=bytearray();encoded=[]
    for tag,kind,count,value in ordered:
        if value is None:encoded.append([tag,kind,count,None]);continue
        if isinstance(value,int):raw=struct.pack("<H" if kind==SHORT else "<I",value)
        else:raw=value
        if len(raw)<=4:field=raw.ljust(4,b"\0")
        else:
            field=struct.pack("<I",base+len(extra));extra.extend(raw)
            if len(extra)%2:extra.append(0)
        encoded.append([tag,kind,count,field])
    pixel_offset=base+len(extra)
    for entry in encoded:
        if entry[0]==273:entry[3]=struct.pack("<I",pixel_offset)
    body=bytearray(b"II"+struct.pack("<HIH",42,8,len(encoded)))
    for tag,kind,count,field in encoded:body.extend(struct.pack("<HHI",tag,kind,count)+field)
    body.extend(struct.pack("<I",0));body.extend(extra);body.extend(pixels)
    Path(path).write_bytes(body)

if __name__=="__main__":make(sys.argv[1])
