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
    for name in ('__main__.py','payload.py','manager.py'):
        z.write(src/name,name)
    meta={}
    for name in LIMITS:
        with z.open(name+'.blocks','w',force_zip64=True) as f:
            meta[name]=pack_file(f,out/name)
    meta['revision']=os.environ.get('GITHUB_SHA','local')
    z.writestr('images.json',json.dumps(meta))
    z.write(out/'guest-packages.txt','guest-packages.txt')
with path.open('rb') as f:
    digest=hashlib.file_digest(f,'sha256').hexdigest()
print('Installer SHA256',digest)
(path.parent/'SHA256SUMS').write_text(digest+'  '+path.name+'\n')

# The operator can paste this single command from the trusted build record.
# Copy into anonymous RAM before hashing. Never execute a mutable share path.
launcher=(
    'sudo /usr/bin/python3 -I -c \'import glob,hashlib,os,runpy,stat,sys; '
    'p=glob.glob("/mnt/*/*/Xel-USB-Importer.pyz"); '
    'len(p)==1 or sys.exit("Place one copy directly in a private shared folder on TrueNAS"); '
    's=os.fdopen(os.open(p[0],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb"); '
    'stat.S_ISREG(os.fstat(s.fileno()).st_mode) or sys.exit("Expected a file"); '
    'f=os.fdopen(os.memfd_create("Xel"),"w+b"); '
    f'f.write(s.read({path.stat().st_size+1})); '
    'f.seek(0); '
    f'hashlib.file_digest(f,"sha256").hexdigest()=="{digest}" or sys.exit("Wrong installer. Stopped"); '
    'f.seek(0); runpy.run_path("/proc/self/fd/"+str(f.fileno()),run_name="__main__")\''
)
(path.parent/'Start-Xel.txt').write_text(launcher+'\n')
print('Launch verified installer on TrueNAS')
print(launcher)
