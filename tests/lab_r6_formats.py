"""Generate an independent corpus and compare complete payload hashes.
Requires Pillow, numpy, ffmpeg and the packaged Linux binaries on PATH.
This diagnostic records differences including trailing bytes.
"""
import contextlib,hashlib,io,os,shutil,sqlite3,subprocess,tarfile,tempfile,zipfile
from pathlib import Path
from PIL import Image
import numpy as np
from test_r6_photorec import samples
from lab_r6_socket import command
from xel_importer import native_recovery as native,recovery_scan


def fixtures(root):
    data={k[1:]:v for k,v in samples().items()}
    im=Image.frombytes('RGB',(128,128),hashlib.shake_256(b'pattern').digest(128*128*3))
    for ext in 'jpg png gif tif webp ico pdf icns jp2'.split():
        name=root/('sample.'+ext)
        im.save(name)
        data[ext]=name.read_bytes()
    with contextlib.closing(sqlite3.connect(root/'test.sqlite')) as db:
        db.execute('create table greeting(message text)')
        db.execute("insert into greeting values('hello')")
        db.commit()
    data['sqlite']=(root/'test.sqlite').read_bytes()
    data['rtf']=b'{\\rtf1\\ansi '+b'A text fixture for the recovery test. '*120+b'}'
    buf=io.BytesIO()
    np.save(buf,np.arange(3000,dtype=np.int32))
    data['npy']=buf.getvalue()
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w') as archive:
        content=b'testing the restored file\n'*330
        info=tarfile.TarInfo('plain.txt')
        info.size=len(content)
        archive.addfile(info,io.BytesIO(content))
    data['tar']=buf.getvalue()
    for ext in ('avi','mov','mp4','mkv','ts','flv','ivf','y4m'):
        name=root/('clip.'+ext)
        subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','testsrc2=size=128x96:rate=8',
                        '-t','2','-threads','1',str(name)],check=True)
        data[ext]=name.read_bytes()
    for ext in ('aiff','au','ogg'):
        name=root/('blank.'+ext)
        subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','anullsrc=r=8000:cl=mono','-t','1',str(name)],check=True)
        data[ext]=name.read_bytes()
    return data


def main():
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        files=fixtures(root)
        stride=(1+max(map(len,files.values()))//(1024**2))*1024**2
        data=bytes(1024**2)+b''.join(v.ljust(stride,b'\0') for v in files.values())+b'\xff\xd8\xff'+bytes(1024**2-3)
        hits=command(shutil.which('unearth'),'scan',data)
        known={h[3] for h in hits}
        print('Unearth offsets',[(p,n,k) for p,n,k,_ in hits])
        exe=shutil.which('photorec')
        src=root/'source.dd'
        src.write_bytes(data)
        src.chmod(0o400)
        stage=root/'stage'
        stage.mkdir()
        opts='partition_none,options,keep_corrupted_file_no,fileopt,everything,enable'
        if native.supports_mail(exe):opts+=',dovecot,disable'
        subprocess.run([exe,'/log','/d',str(stage/'carved'),'/cmd',str(src),opts+',wholespace,search'],
            cwd=stage,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,check=True)
        direct={hashlib.sha256(p.read_bytes()).hexdigest() for p in stage.glob('carved.*/*') if p.name!='report.xml'}
        outputs=native._outputs(stage,'whole')
        catalog=recovery_scan.native_scan_state(outputs,'whole',0,len(data))
        indexed={e['sha256'] for e in catalog['entries']}
        print('PhotoRec direct / catalog',len(direct),len(indexed),'unindexed',direct-indexed)
        print('type','bytes','Unearth','PhotoRec','catalog','sha256',sep='\t')
        for ext,raw in files.items():
            checksum=hashlib.sha256(raw).hexdigest()
            print(ext,len(raw),*(int(checksum in col) for col in (known,direct,indexed)),checksum,sep='\t')
        print('TOTAL',len(files),*(sum(hashlib.sha256(v).hexdigest() in col for v in files.values())
                                 for col in (known,direct,indexed)))
        assert data==src.read_bytes()
        assert indexed==direct
        assert not any(h[0]>=(len(data)-1024**2) for h in hits)


if __name__=='__main__':main()
