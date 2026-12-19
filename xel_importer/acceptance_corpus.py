"""Generate and independently verify expendable, deterministic test trees.

No device nodes, mounting, raw access, existing-directory writes or deletion.
The corpus is not target qualification or a test of original media.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from . import storage
from .archive_portability import _validate_tree
from .importer import descend

SOURCES=("USB-A","USB-B")
MAX_MIB=64

def _payloads(source,mib):
    if source not in SOURCES or type(mib) is not int or not 1<=mib<=MAX_MIB:
        raise ValueError("Choose USB-A or USB-B and 1 to 64 MiB")
    prefix=("Xel acceptance corpus v1 "+source+"\n").encode()
    return {
        (".hidden.txt",):prefix+b"Hidden file\n",
        ("Documents","Résumé_日本語.txt"):prefix+"Unicode names: café, 日本語, مرحبا\n".encode(),
        ("Documents","Nested","01","02","03","04","05","06","07","08","sample.txt"):prefix+b"Deep directory tree\n",
        ("Photos","same-name.txt"):prefix+b"Distinct file A\n",
        ("Documents","same-name.txt"):prefix+b"Distinct file B\n",
        ("Documents","zero-length.bin"):b"",
        ("Payload","known.bin"):hashlib.shake_256(prefix+b"payload").digest(mib*1024**2),
    }

def inventory(source,mib):
    data=_payloads(source,mib)
    entries={("Empty folder",):{"kind":"dir","path":["Empty folder"]},
             ("Documents","Empty nested"):{"kind":"dir","path":["Documents","Empty nested"]}}
    for path,content in data.items():
        for n in range(1,len(path)):
            p=path[:n];entries[p]={"kind":"dir","path":list(p)}
        entries[path]={"kind":"file","path":list(path),"bytes":len(content),"sha256":hashlib.sha256(content).hexdigest()}
    return entries,data

def create(destination,mib=8):
    # Exclusive publication root. No user-supplied path is ever overwritten.
    destination=Path(destination).absolute()
    if type(mib) is not int or not 1<=mib<=MAX_MIB:raise ValueError("Choose 1 to 64 MiB")
    parent=storage.absolute_directory(destination.parent)
    manifest={"format":1,"scope":"disposable acceptance corpus, not target qualification","payload_mib_per_source":mib,"sources":{}}
    try:
        name=storage.component(destination.name)
        os.mkdir(name,0o700,dir_fd=parent)
        with descend(parent,(name,)) as target:
            for source in SOURCES:
                os.mkdir(source,0o700,dir_fd=target)
                with descend(target,(source,)) as root:
                    entries,data=inventory(source,mib)
                    for path,record in sorted(entries.items(),key=lambda x:(len(x[0]),x[0])):
                        with descend(root,path[:-1]) as folder:
                            if record["kind"]=="dir":os.mkdir(path[-1],0o700,dir_fd=folder)
                            else:
                                fd=os.open(path[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=folder)
                                with os.fdopen(fd,"wb") as f:f.write(data[path]);f.flush();os.fsync(f.fileno())
                            os.fsync(folder)
                    manifest["sources"][source]=[entries[p] for p in sorted(entries)]
                    _validate_tree(root,entries)
            fd=os.open("manifest.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=target)
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump(manifest,f,indent=2,ensure_ascii=False);f.write("\n");f.flush();os.fsync(f.fileno())
            os.fsync(target)
        os.fsync(parent)
    finally:os.close(parent)
    return manifest

def verify(folder,source,mib=8):
    expected,_=inventory(source,mib)
    fd=storage.absolute_directory(Path(folder).absolute())
    try:_validate_tree(fd,expected)
    finally:os.close(fd)
    return len(expected)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    make=sub.add_parser("create");make.add_argument("--output",type=Path,required=True)
    check=sub.add_parser("verify");check.add_argument("--folder",type=Path,required=True);check.add_argument("--source",choices=SOURCES,required=True)
    for p in (make,check):p.add_argument("--payload-mib",type=int,default=8)
    args=parser.parse_args()
    os.umask(0o077)
    if args.action=="create":
        create(args.output,args.payload_mib);print("Created and verified two disposable directory trees; no physical access authorized")
    else:print(f"Verified {verify(args.folder,args.source,args.payload_mib)} deterministic entries; no physical qualification")

if __name__=="__main__":main()
