"""Create the self-contained TrueNAS application installer in a fresh path."""
from pathlib import Path
import hashlib
import json
import os
import zipfile
from payload import LIMITS,pack_file

src=Path(__file__).parent
out=Path('out')
path=Path('package/Xel-USB-Importer.pyz')
path.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(path,'x',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
    for name in ('__main__.py','payload.py','manager.py','dplus.py','usb_service.py','card_link.py','control.py','transition.py','reinstall.py'):
        z.write(src/name,name)
    z.write(out/'dplus.tar','dplus.tar')
    meta={}
    for name in LIMITS:
        with z.open(name+'.blocks','w',force_zip64=True) as f:
            meta[name]=pack_file(f,out/name)
    meta['revision']=os.environ.get('GITHUB_SHA','local')
    z.writestr('images.json',json.dumps(meta))
    z.write(out/'guest-packages.txt','guest-packages.txt')
with path.open('rb') as f:
    digest=hashlib.file_digest(f,'sha256').hexdigest()
(path.parent/'VERSION.txt').write_text('Run 23H-R6\n'+meta['revision']+'\n')
print('Installer SHA256',digest)
(path.parent/'SHA256SUMS').write_text(digest+'  '+path.name+'\n')

# The operator can paste this single command from the trusted build record.
# Copy into anonymous RAM before hashing. Never execute a mutable share path.
import shlex
program=f'''import glob,hashlib,os,runpy,stat,sys
size={path.stat().st_size}
f=os.fdopen(os.memfd_create("Xel"),"w+b")
def matches(path):
    if not stat.S_ISREG(os.lstat(path).st_mode) or os.lstat(path).st_size!=size:
        return False
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as s:
        if not stat.S_ISREG(os.fstat(s.fileno()).st_mode):return False
        f.seek(0)
        f.truncate()
        f.write(s.read(size+1))
        f.seek(0)
        return hashlib.file_digest(f,"sha256").hexdigest()=="{digest}"
for pattern in ("/mnt/*/*/Xel-USB-Importer*.pyz","/mnt/*/*/*/Xel-USB-Importer*.pyz"):
    for path in glob.iglob(pattern):
        try:
            if matches(path):break
        except OSError:continue
    else:continue
    break
else:sys.exit("Copy the new Xel-USB-Importer.pyz to your shared folder and use Start-Xel.txt from the same ZIP.")
f.seek(0)
runpy.run_path("/proc/self/fd/"+str(f.fileno()),run_name="__main__")
'''
launcher='sudo /usr/bin/python3 -I -c '+shlex.quote('exec('+json.dumps(program)+')')
(path.parent/'Start-Xel.txt').write_text(launcher+'\n')
import html
(path.parent/'Open me first.html').write_text((src/'guide.html').read_text().replace('COMMAND_PLACEHOLDER',html.escape(launcher)))
print('Launch verified installer on TrueNAS')
print(launcher)
