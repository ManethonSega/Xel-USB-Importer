"""Make a genuine interrupted R5 ddrescue map, check R6 refusals and resume."""
from pathlib import Path
import tempfile,hashlib,os,subprocess,sys,json
from unittest.mock import patch


def worker(root,phase,percent):
    sys.path.insert(0,str(Path.cwd()))
    from xel_importer import managed_usb as usb,managed_rescue as rescue
    from xel_importer.devices import SourceDenied
    total=100*1024**2
    unit=2**20
    job='f'*32
    part=root/usb.image_partial(job)
    receipt=root/('rescue-'+job+'.map')
    fd=os.open(root,os.O_DIRECTORY)
    def digest(p):
        with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    blocks={i:bytes([1+i])*unit for i in range(100)}
    class Device:
        def read(self,pos,n):
            if phase=='old' and pos>=percent*unit:raise SourceDenied('Simulated disconnect')
            assert n<=unit
            return blocks[pos//unit][pos%unit:pos%unit+n]
    device=Device()
    row=dict(job=job,action='image',engine='ddrescue',total=total,done=0,retries=1,resuming=phase!='old')
    def start():
        def acquire(out):
            return rescue.acquire(root,device,512,out,row,lambda:True,None,usb.meter)
        with patch.object(rescue,'ADAPTER',Path(os.environ['TEST_RESCUE_ADAPTER']).resolve()):
            return usb.verified_file(fd,'disk.img',total,device.read,row,lambda:True,rescue=acquire)
    try:
        if phase=='old':
            try:start()
            except SourceDenied as exc:assert 'disconnect' in str(exc)
            else:raise AssertionError()
            assert receipt.exists() and part.exists()
            (root/'index').write_text(json.dumps([part.stat().st_ino,digest(part),digest(receipt)]))
            return
        inode,blob,map_hash=json.loads((root/'index').read_text())
        assert digest(part)==blob and digest(receipt)==map_hash
        good=receipt.read_bytes()
        usb.checkpoint(root,fd,row)
        reused=row['done']
        assert 0<reused<=percent*unit
        for failure in ('missing','stale','modified'):
            if failure=='missing':receipt.unlink()
            if failure=='stale':receipt.write_bytes(good+b'0 512 +\n')
            if failure=='modified':
                with part.open('r+b') as f:f.write(b'*')
            before=digest(part)
            try:
                usb.checkpoint(root,fd,row)
                start()
            except SourceDenied as exc:
                print('PASS',percent,failure,exc,flush=True)
            else:raise AssertionError(failure)
            assert part.stat().st_ino==inode and digest(part)==before
            if failure=='modified':
                with part.open('r+b') as f:f.write(b'\x01')
            else:receipt.write_bytes(good)
        assert digest(part)==blob and digest(receipt)==map_hash
        usb.checkpoint(root,fd,row)
        start()
        final=root/'disk.img'
        assert final.stat().st_ino==inode and row['reused']==reused
        expected=hashlib.sha256()
        for v in blocks.values():expected.update(v)
        assert digest(final)==expected.hexdigest() and row['done']==total
        print('PASS R5 to R6',percent,'reused',reused,'same inode, 100 MiB verified',expected.hexdigest(),flush=True)
    finally:os.close(fd)


if __name__=='__main__':
    if len(sys.argv)>2:worker(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]))
    else:
        for point in (1,40,99):
            with tempfile.TemporaryDirectory() as work:
                for phase,cwd in [('old',sys.argv[1]),('new',Path.cwd())]:
                    subprocess.run([sys.executable,str(Path(__file__).resolve()),work,phase,str(point)],cwd=cwd,check=True)
