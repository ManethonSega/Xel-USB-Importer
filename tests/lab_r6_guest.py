"""Read the second GPT partition of the verified guest and compare key C and D+ files.
Run after lab_r6_zip.py with the same scratch folder and an absolute debugfs path.
Uses read-only debugfs and reads selected members only. No guest code runs.
"""
import json,tarfile
from pathlib import Path
import struct,os,sys,subprocess,hashlib
work=Path(sys.argv[1])
debugfs=Path(sys.argv[2]).resolve()
with (work/'system.raw').open('rb') as f, (work/'root.ext').open('xb') as dest:
    f.seek(512)
    assert f.read(8)==b'EFI PART'
    f.seek(1024+128+32)
    a,b=struct.unpack('<QQ',f.read(16))
    print('system partition',a,b)
    start=a*512
    end=(b+1)*512
    pos=start
    while pos<end:
        try:p=os.lseek(f.fileno(),pos,os.SEEK_DATA)
        except OSError:break
        if p>=end:break
        stop=min(os.lseek(f.fileno(),p,os.SEEK_HOLE),end)
        dest.seek(p-start)
        while p<stop:
            data=os.pread(f.fileno(),min(stop-p,1024**2),p)
            assert data
            dest.write(data)
            p+=len(data)
        pos=stop
    dest.truncate(end-start)
def debug(cmd):
    r=subprocess.run([debugfs,'-R',cmd,str(work/'root.ext')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    return r.stdout

base='/opt/xel-importer/xel-dev-linux-amd64.tar'
expected=debug('cat '+base+'.sha256').decode().split()[0]
with (work/'c.tar').open('xb') as f:
    subprocess.run([debugfs,'-R','cat '+base,str(work/'root.ext')],stdout=f,check=True)
with (work/'c.tar').open('rb') as f:
    assert hashlib.file_digest(f,'sha256').hexdigest()==expected
    print('PASS C runtime archive',expected,flush=True)
prefix='opt/xel-importer/xel_importer/'
paths=['usr/bin/'+name for name in ('unearth','photorec','ddrescue','testdisk')]
paths.extend(prefix+name for name in ('native/rescue_stream.so','native/reader.c','recovery_workspace.py',
    'native_recovery.py','unearth_recovery.py','managed_usb.py','native_reader.py','recovery_scan.py',
    'static/recovery.js','static/usb.js'))
found={}
with tarfile.open(work/'c.tar') as bundle,tarfile.open(work/'dplus.tar') as other:
    manifest,=json.load(bundle.extractfile('manifest.json'))
    print('C image',manifest['RepoTags'])
    for layer in manifest['Layers']:
        with bundle.extractfile(layer) as raw:
            assert hashlib.file_digest(raw,'sha256').hexdigest()==layer.split('/')[-1]
        with tarfile.open(fileobj=bundle.extractfile(layer),mode='r|*') as t:
            for m in t:
                path=m.name.removeprefix('./')
                if path in paths:
                    assert m.isfile()
                    found[path]=hashlib.sha256(t.extractfile(m).read()).hexdigest()
    for path in paths:
        h=hashlib.sha256(other.extractfile(path).read()).hexdigest()
        assert found.get(path)==h,(path,h,found.get(path))
        print('PASS C and D+ match',path,h)
