"""Independent workflow review failure injection. All fixtures created in /tmp, no real devices."""
import os
import pathlib
import sys
from unittest.mock import patch
repo=pathlib.Path(__file__).resolve().parents[3]
sys.path[:0]=[str(repo),str(repo/'tests')]
from test_imaging import ArchiveTests
from xel_importer import imaging


def recovery_output_mismatch(x):
    j=x.complete(); k=x.engine.prepare_recovery(1,j,'root',[],'recover','extract')
    orig=imaging.rename_exclusive
    def tamper(srcdir,source,dstdir,dest):
        orig(srcdir,source,dstdir,dest)
        if dest=='HELLO.TXT':
            fd=os.open(dest,os.O_WRONLY|os.O_TRUNC,dir_fd=dstdir)
            os.write(fd,b'wrong');os.close(fd)
    with patch.object(imaging,'rename_exclusive',side_effect=tamper):x.engine.run_recovery(k)
    result=x.engine.report(1,k)
    print('state=',result['state'],'detail=',result['detail'])
    print('actual=',(x.root/'recover'/'DOCS'/'HELLO.TXT').read_bytes())
    e=next(e for e in result['entries'] if e['path'][-1]=='HELLO.TXT')
    print('reported bytes=',e['bytes'],'reported SHA256=',e['sha256'])


def recovery_directory_escape(x):
    j=x.complete(); k=x.engine.prepare_recovery(1,j,'root',[],'recover','extract')
    orig=imaging.rename_exclusive
    def movedir(srcdir,source,dstdir,dest):
        if dest=='HELLO.TXT':
            (x.root/'recover'/'DOCS').rename(x.state/'escaped')
            (x.root/'recover'/'DOCS').mkdir()
        orig(srcdir,source,dstdir,dest)
    with patch.object(imaging,'rename_exclusive',side_effect=movedir):x.engine.run_recovery(k)
    print('state=',x.engine.report(1,k)['state'],'detail=',x.engine.report(1,k)['detail'])
    print('expected file exists=',(x.root/'recover'/'DOCS'/'HELLO.TXT').exists())
    print('outside authorized archive root=',(x.state/'escaped'/'HELLO.TXT').read_bytes())


def image_file_escape(x):
    j=x.prepare(); orig=x.adapter.read_raw
    def moveimage(c,lease,offset,length):
        if offset==0:
            (x.root/'image'/'disk.img').rename(x.state/'escaped.img')
            (x.root/'image'/'disk.img').write_bytes(b'wrong')
        return orig(c,lease,offset,length)
    with patch.object(x.adapter,'read_raw',side_effect=moveimage):x.engine.run_image(j)
    result=x.engine.report(1,j)
    print('state=',result['state'],'image status=',result['image']['status'],'detail=',result['detail'])
    print('expected image contents=',(x.root/'image'/'disk.img').read_bytes())
    print('outside authorized archive root bytes=',(x.state/'escaped.img').stat().st_size)
    try:print('verify=',x.engine.verify(1,j))
    except Exception as e:print('verify refused=',type(e).__name__,str(e))


def map_checkpoint_interruption(x):
    j=x.prepare(); original=x.engine._sync_map; calls=0
    def stopped(fd,i):
        nonlocal calls
        calls+=1
        if calls==2:raise OSError('injected map write interruption')
        original(fd,i)
    with patch.object(x.engine,'_sync_map',side_effect=stopped):x.engine.run_image(j)
    print('state=',x.engine.report(1,j)['state'],'coverage=',x.engine.report(1,j)['image']['coverage'],'map_matches=',x.engine.verify(1,j)['map_matches'])
    x.approve()
    try:x.engine.resume(1,j,x.a.id,0)
    except Exception as e:print('resume refused=',type(e).__name__,str(e))


def chain_restart(x):
    j=x.prepare(chain='metadata')
    with patch.object(x.engine,'submit',return_value=None):x.engine.run_image(j)
    i=x.engine.image(1,j)
    print('before:',i['chain_state'],x.engine._task(i['chain_job'])['state'])
    x.db.recover(); i=x.engine.image(1,j)
    print('after:',i['chain_state'],x.engine._task(i['chain_job'])['state'])
    try:x.engine.continue_chain(1,j)
    except Exception as e:print('continue refused=',type(e).__name__,str(e))

if __name__ == '__main__':
  for test in (recovery_output_mismatch,recovery_directory_escape,image_file_escape,map_checkpoint_interruption,chain_restart):
    print('\n==',test.__name__,'==')
    x=ArchiveTests(); x.setUp()
    try:test(x)
    finally:x.doCleanups()
