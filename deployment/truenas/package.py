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
