"""Generate an ext4 filesystem without a journal. Check negative selection and explicit inspection."""
import os,subprocess,tempfile,sys
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from lab_r6_direct import exercise,drive
from lab_r6_saved import saved
from xel_importer import native_reader as nr,unearth_recovery as ue
from xel_importer.devices import SourceDenied


def main(tools):
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        img=root/'disk'
        def run(*args):
            p=subprocess.run(args,cwd=root,capture_output=True,check=True)
            assert len(p.stderr.splitlines())<=1,p.stderr
        with img.open('xb') as f:f.truncate(32*1024**2)
        run(tools/'mke2fs','-q','-t','ext4','-O','^has_journal','-b','1024','-F','disk')
        def command(op):run(tools/'debugfs','-w','-R',op,'disk')
        command('mkdir /nested')
        for name,value in [('known.bin',bytes(range(256))*19),('unnamed',b'No extension\n'*100),('live.txt',b'keep me')]:
            (root/name).write_bytes(value)
            command('write '+name+' /nested/'+name)
        command('rm /nested/known.bin')
        command('rm /nested/unnamed')
        data=img.read_bytes()
        assert not int.from_bytes(data[1116:1120],'little')&4
        with nr.ImageReader(data) as reader:
            v,=reader.inventory()
            assert v.filesystem=='ext4'
            for volumes in ([v,v],[SimpleNamespace(id=v.id,filesystem='ext4',status='readable',
                                                 slice=nr.Slice(512,len(data)))]):
                with patch.object(reader,'inventory',return_value=volumes):
                    try:ue.combined(reader)
                    except SourceDenied as exc:
                        assert 'extent outside' in str(exc) or 'one matching' in str(exc)
                        print('PASS',exc)
                    else:raise AssertionError('Geometry accepted')
        with patch.object(sys,'argv',[sys.argv[0],str(img)]):
            for method,provider in (('C','C'),('D+','D+'),('Combined','C'),('Combined','D+')):
                exercise('ext4',method,provider)
            with patch.object(drive.DriveActions,'exercise',saved):
                for method in ('C','D+','Combined'):exercise('ext4',method,'saved')
        assert img.read_bytes()==data


if __name__=='__main__':main(Path(sys.argv[1]).resolve())
