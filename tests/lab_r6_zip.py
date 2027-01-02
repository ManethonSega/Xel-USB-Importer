"""Independent, read-only installer check. No code from the archive runs.
Usage: python lab_r6_zip.py archive.zip sha256 commit fork-commit empty-directory
Use a checkout at the stated executable revision and a separate scratch directory.
"""
import hashlib,json,struct,sys,tarfile,zipfile,shutil
from pathlib import Path


def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def verify(archive,expected,commit,fork,work):
    root=Path(__file__).resolve().parents[1]
    work.mkdir(exist_ok=True)
    assert not list(work.iterdir())
    assert digest(archive)==expected
    print('PASS archive',expected,flush=True)
    with zipfile.ZipFile(archive) as outer:
        assert len(outer.infolist())==6
        version=outer.read('VERSION.txt').decode().splitlines()
        assert version==['Run 23H-R6',commit],version
        print('PASS version',*version)
        for name in ['TRUENAS.md','Open me first.html']:
            assert '23H-R6' in outer.read(name).decode()
        assert outer.read('Start-Xel.txt')
        setup=work/'setup.pyz'
        with outer.open('Xel-USB-Importer.pyz') as f,setup.open('xb') as w:shutil.copyfileobj(f,w)
        assert outer.read('SHA256SUMS').decode().split()==[digest(setup),'Xel-USB-Importer.pyz']
        print('PASS setup',digest(setup),flush=True)
    with zipfile.ZipFile(setup) as z:
        info=json.loads(z.read('images.json'))
        assert info.pop('revision')==commit
        assert set(info)=={'system.raw','state.raw','portal'}
        for name,meta in info.items():
            size=meta['size']
            with z.open(name+'.blocks') as src,(work/name).open('xb') as dest:
                h=hashlib.sha256()
                end=0
                while head:=src.read(12):
                    pos,n=struct.unpack('>QI',head)
                    assert end<=pos and 0<n<=1048576 and pos+n<=size
                    data=src.read(n)
                    assert len(data)==n
                    h.update(head+data)
                    dest.seek(pos)
                    dest.write(data)
                    end=pos+n
                dest.truncate(size)
                assert h.hexdigest()==meta['sha256']
                print('PASS sparse payload',name,size,h.hexdigest(),flush=True)
        with z.open('dplus.tar') as f,(work/'dplus.tar').open('xb') as w:shutil.copyfileobj(f,w)
    with tarfile.open(work/'dplus.tar') as t:
        app='opt/xel-importer/'
        provenance=json.load(t.extractfile(app+'unearth-provenance.json'))
        assert provenance['revision']==fork
        for path in ('usr/bin/unearth','usr/bin/photorec','usr/bin/ddrescue',app+'xel_importer/native/rescue_stream.so'):
            with t.extractfile(path) as f,(work/Path(path).name).open('xb') as w:shutil.copyfileobj(f,w)
            key=digest(work/Path(path).name)
            if path=='usr/bin/unearth':assert key==provenance['binary_sha256']
            print('PASS packaged binary present',path,key)
        for name in ('recovery_workspace.py','native_recovery.py','unearth_recovery.py','managed_usb.py','native_reader.py','recovery_scan.py','native/reader.c','static/recovery.js','static/usb.js'):
            path='xel_importer/'+name
            content=t.extractfile(app+path).read()
            assert content==(root/path).read_bytes(),path
            print('PASS D+ source',path,hashlib.sha256(content).hexdigest())


if __name__=='__main__':verify(Path(sys.argv[1]),*sys.argv[2:5],Path(sys.argv[5]))
