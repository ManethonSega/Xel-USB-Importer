"""Actual offline locked-tool smoke on disposable regular files only."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile

from verify_run225_tools import verify, digest

EXPECTED = '4138cc42148e3381e3c66eb50090f4a30416ae8c20247c2b9bad27cf8c764d88'


def main(reference):
    root=Path('/opt/xel-run225-tools')
    lock=root/'run225-tool-lock.json'
    verify(lock,root)
    binaries=json.loads(lock.read_text())['executables']
    # Package full gate requires its independent executable manifest too.
    if os.environ.get('XEL_REQUIRE_TOOL_MANIFEST')=='1':
        from xel_importer.engine_identity import checked_tool
        from xel_importer.mount_worker import verified_probe_tool
        verified_probe_tool('/usr/sbin/blkid')
        for path in binaries:
            if checked_tool(Path(path).name)!=path: raise RuntimeError('Packaged tool path mismatch')
    with tempfile.TemporaryDirectory(prefix='xel-run225-tool-') as temp:
        base=Path(temp)
        image=base/'reference.img'
        with zipfile.ZipFile(reference) as archive:
            image.write_bytes(archive.read('7-undel-ntfs/7-ntfs-undel.dd'))
        image.chmod(0o400)
        if digest(image)!=EXPECTED: raise RuntimeError('Independent reference hash differs')
        fd=os.open(image,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            result=subprocess.run(['/usr/sbin/blkid','--probe','--offset','0','--size',str(image.stat().st_size),
                '--output','value','--match-tag','TYPE',f'/proc/self/fd/{fd}'],
                pass_fds=(fd,),capture_output=True,check=True,timeout=10,env={'LC_ALL':'C'})
            if result.stdout.strip()!=b'ntfs': raise RuntimeError('Independent NTFS type differs')
        finally: os.close(fd)
        src=base/'source';src.mkdir();(src/'a.txt').write_bytes(b'known fixture bytes')
        (src/'unselected.txt').write_bytes(b'not selected')
        (src/'empty').mkdir();(src/'link').symlink_to('unselected.txt')
        stage=base/'stage';stage.mkdir()
        subprocess.run(['/usr/bin/rsync','--dirs','--relative','--times','--no-links','--no-devices',
                        '--no-specials','--no-owner','--no-group','--no-perms','--from0','--files-from=-',
                        '--',str(src)+'/',str(stage)+'/'],input=b'a.txt\0empty\0',check=True,capture_output=True,
                       timeout=10,env={'LC_ALL':'C'})
        if set(p.name for p in stage.iterdir())!={'a.txt','empty'} or not (stage/'empty').is_dir():
            raise RuntimeError('Unexpected staged tree')
        if digest(stage/'a.txt')!=hashlib.sha256(b'known fixture bytes').hexdigest() or digest(image)!=EXPECTED:
            raise RuntimeError('Staged byte or reference hash differs')
    print('PASS: actual offline locked blkid reference and selected rsync staging')


if __name__=='__main__': main(sys.argv[1])
