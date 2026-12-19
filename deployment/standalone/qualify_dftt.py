"""Independent Digital Forensics Tool Testing (DFTT) read-only qualification.

Uses preserved upstream ZIPs and published expected file MD5/length (not
calculated from the recovery engine). ZIP and image SHA-256 also pinned.
No physical devices, mount, repair, browsing or automatic recovery publication.
Partial/incorrect results are reported as such, never silently accepted.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import zipfile

from xel_importer.tool_engines import tsk_argv
from xel_importer.devices import SourceDenied
from xel_importer.native_process import run
from xel_importer.native_reader import seal_image

# https://dftt.sourceforge.net/test6/index.html and /test7/index.html
# Source author Brian Carrier, February 2004. Unmodified GPL archives.
CASES=(
    dict(id='DFTT-6-FAT',archive='6-undel-fat.zip',sha256='75886edee473a9e4a6e9bc2386ec9ba3f3fa926b9b29d57ff78204e3d33709e5',member='6-undel-fat/6-fat-undel.dd',image_sha256='e6f1f3bc53d426ae6f81b2d7b75598bc95f7447853e38b8f9ca1d1b65f7b3512',image_md5='4aeb06ecd361777242ab78735d51ace6',files=(
        ('sing.dat',780,'59b20779f69ff9f0ac5fcd2c38835a79',None,True),
        ('mult1.dat',3801,'ffd27bd782bdce67750b6b9ee069d2ef',None,True),
        ('frag1.dat',1584,'7a3bc5b763bef201202108f4ba128149',None,False),
        ('frag2.dat',3873,'0e80ab84ef0087e60dfc67b88a1cf13e',None,False),
        ('dir1/mult2.dat',1715,'59cf0e9cd107bc1e75afb7374f6e05bb',None,True),
        ('dir1/dir2/frag3.dat',2027,'21121699487f3fbbdb9a4b3391b6d3e0',None,False))),
    dict(id='DFTT-7-NTFS',archive='7-undel-ntfs.zip',sha256='be2a85eb4e4e210d0c974254483d5ecacd4ea23f1e19f2110249ba306f72b5b7',member='7-undel-ntfs/7-ntfs-undel.dd',image_sha256='4138cc42148e3381e3c66eb50090f4a30416ae8c20247c2b9bad27cf8c764d88',image_md5='e7dbb96759d9cd62b729463ebfe61dab',files=(
        ('res1.dat',101,'9036637712b491904cd0bfbdbe648453','37',True),
        ('sing1.dat',780,'59b20779f69ff9f0ac5fcd2c38835a79','31',True),
        ('mult1.dat',3801,'ffd27bd782bdce67750b6b9ee069d2ef','32-128-3',True),
        ('mult1.dat:ADS',1234,'ba1b9eedb1c091ddca253d35dde8f616','32-128-6',True),
        ('frag1.dat',1584,'7a3bc5b763bef201202108f4ba128149','29',True),
        ('frag2.dat',3873,'0e80ab84ef0087e60dfc67b88a1cf13e','30',True),
        ('dir1/mult2.dat',1715,'59cf0e9cd107bc1e75afb7374f6e05bb','36',True),
        ('dir1/dir2/frag3.dat',2027,'21121699487f3fbbdb9a4b3391b6d3e0','35',True)))
)


def load_case(root,case):
    path=root/case['archive']
    if path.stat().st_size>1024*1024:raise ValueError('External archive size exceeds bound')
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=case['sha256']:raise ValueError('External archive checksum mismatch')
        f.seek(0)
        with zipfile.ZipFile(f) as z:
            member=z.getinfo(case['member'])
            if member.file_size!=6160384:raise ValueError('Unexpected independent image size')
            data=z.read(member) # exact fixed member, no extraction of paths or executables
    if hashlib.sha256(data).hexdigest()!=case['image_sha256'] or hashlib.md5(data).hexdigest()!=case['image_md5']:
        raise ValueError('Independent image hash mismatch')
    return data


def assess(data,length,digest):
    if data is None:return {'status':'unavailable'}
    md5=hashlib.md5(data).hexdigest()
    return {'status':'exact' if len(data)==length and md5==digest else 'different',
            'bytes':len(data),'md5':md5,'sha256':hashlib.sha256(data).hexdigest()}


def fat_address(listing,expected):
    # FAT deleted entries may lose first filename character; qualify only
    # unambiguous candidates at the expected relative depth.
    def matches(actual,wanted):
        a,w=actual.lower().split('/'),wanted.lower().split('/')
        return len(a)==len(w) and all(x==y or len(x)==len(y) and x[0] in '_?' and x[1:]==y[1:] for x,y in zip(a,w))
    ids=[]
    for line in listing.splitlines():
        m=re.search(r'([0-9]+(?:-[0-9]+){0,2}):\s+(.+)$',line)
        if m and matches(m[2],expected):ids.append(m[1])
    return ids[0] if len(ids)==1 else None


def qualify(root):
    results=[]
    for case in CASES:
        data=load_case(root,case)
        fd=seal_image(data)
        try:
            with tempfile.TemporaryDirectory(prefix='xel-dftt-') as tmp:
                work=Path(tmp);authorized=lambda:True
                listing=run(tsk_argv('fls',fd,deleted=True),[fd],work,authorized,timeout=45,limit=2**20).decode('utf-8',errors='replace')
                rows=[]
                for name,length,expected,inode,required in case['files']:
                    address=inode or fat_address(listing,name)
                    recovered=None
                    error=None
                    if address:
                        try:recovered=run(tsk_argv('icat',fd,inode=address,deleted=True),[fd],work,authorized,timeout=30,limit=2**20)
                        except SourceDenied:error="native extraction refused or interrupted"
                    row={'file':name,'expected_bytes':length,'expected_md5':expected,'required_baseline':required,
                         'metadata_address':address,'address_source':'published MFT' if inode else 'unique deleted listing',
                         **assess(recovered,length,expected)}
                    if error:row['error']=error
                    rows.append(row)
                unchanged=hashlib.sha256(os.pread(fd,len(data),0)).hexdigest()==case['image_sha256']
                results.append({'id':case['id'],'image_sha256':case['image_sha256'],'source_unchanged':unchanged,'results':rows})
        finally:os.close(fd)
    print(json.dumps(results,indent=2))
    return 0 if all(case['source_unchanged'] and all(row['status']=='exact' for row in case['results'] if row['required_baseline']) for case in results) else 2


if __name__=='__main__':raise SystemExit(qualify(Path(sys.argv[1])))
