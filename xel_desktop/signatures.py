"""Portable adaptation of Xel Run 23 recovery_scan.advance.

Contiguous magic/terminator matches only. Original names, deletion,
fragmentation and completeness are unknown. No recovered content is written here.
"""
import re

BLOCK=1024**2
STEP=16*BLOCK
PAIRS={"png":(b"\x89PNG\r\n\x1a\n",b"IEND\xaeB\x60\x82"),
       "jpg":(b"\xff\xd8\xff",b"\xff\xd9"),
       "pdf":(b"%PDF-",b"%%EOF"),
       "gif":(b"GIF89a",b"\x00\x3b")}
TOKENS=re.compile(b"|".join(re.escape(x) for pair in PAIRS.values() for x in pair)
                 + rb"|GIF87a|RIFF....(?:WAVE|AVI |WEBP)",re.S)

def advance(image,state):
    from .paths import Denied
    pos=state["offset"]
    target=min(image.length,pos+STEP)
    pending=state["pending"]
    found=[]
    while pos<target:
        start=max(0,pos-12);stop=min(target,start+BLOCK)
        buf=image.read(start,stop-start)
        if len(buf)!=stop-start:raise Denied("Signature scan interrupted")
        for count,token in enumerate(TOKENS.finditer(buf)):
            if count>32768:raise Denied("Excessive signatures in one block")
            left,right=start+token.start(),start+token.end()
            if right<=pos:continue
            raw=token.group()
            if raw.startswith(b"RIFF"):
                end=left+int.from_bytes(raw[4:8],"little")+8
                if right<end<=image.length:
                    found.append(({b"WAVE":"wav",b"AVI ":"avi",b"WEBP":"webp"}[raw[8:]],left,end))
            else:
                for kind,(head,tail) in PAIRS.items():
                    if raw==head or (kind=="gif" and raw==b"GIF87a"):pending[kind]=left
                    elif raw==tail and kind in pending:
                        offset=pending.pop(kind)
                        if len(head)+len(tail)<right-offset:
                            found.append((kind,offset,right))
            if len(found)>=4096:
                state["offset"]=right
                return found
        pos=stop
    state["offset"]=target
    return found
