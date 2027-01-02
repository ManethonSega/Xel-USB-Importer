"""Generate disposable ext2, ext3 and ext4 filesystems and compare evidence."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
from lab_r6_socket import command
from xel_importer import native_reader as nr


def exercise(tool,sbin,fs):
    with tempfile.TemporaryDirectory() as work:
        base=Path(work)
        image=base/'source.img'
        img=Path('source.img')
        with image.open('xb') as f:f.truncate(32*1024**2)
        def run(*args):
            return subprocess.run(args,cwd=base,capture_output=True,check=True)
        run(sbin/'mke2fs','-q','-t',fs,'-F','-b','1024',img)
        for name,value in [('known.bin',bytes(range(256))*19),('unnamed',b'No extension\n'*100),('live.txt',b'keep me')]:
            (base/name).write_bytes(value)
        def write(text):
            r=run(sbin/'debugfs','-w','-R',text,img)
            assert len(r.stderr.splitlines())==1,r.stderr
        write('mkdir /nested')
        for name in ('known.bin','unnamed','live.txt'):
            write(f'write {name} /nested/{name}')
        for name in ('known.bin','unnamed'):
            write(f'rm /nested/{name}')
        data=image.read_bytes()
        with nr.ImageReader(data) as reader:
            v,=reader.inventory()
            assert v.filesystem==fs and v.status=='readable',v
            assert reader.read(v.id,('nested','live.txt'),0,7)==b'keep me'
        for inspection in ((False,True) if fs=='ext4' else (False,)):
            rows=command(tool,'undelete',data,fs=fs,inspection=inspection)
            assert not any(name[-1]=='live.txt' for name,_,_,_ in rows)
            matching=[]
            for name in ('known.bin','unnamed'):
                digest=hashlib.sha256((base/name).read_bytes()).hexdigest()
                if any(r[2]==digest for r in rows):matching.append(name)
            assert sorted(matching)==([] if fs=='ext4' and not inspection else ['known.bin','unnamed'])
            print('RESULT',fs,inspection,len(rows),'exported, exact matches',matching,flush=True)
        assert image.read_bytes()==data


if __name__=='__main__':
    for fs in ('ext2','ext3','ext4'):
        exercise(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),fs)
