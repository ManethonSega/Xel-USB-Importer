"""Stop a disposable worker exactly as it enters the final image fsync.
By this point the ddrescue child has exited, so its map is available.
"""
from lab_r6_restart import (Drive,SIZE,UNIT,DATA,usb,managed_rescue,native_recovery,patch,
                           Path,os,tempfile,hashlib,standalone,SourceDenied)


def run(engine):
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        row=dict(job='f'*32,action='image',engine=engine,done=0,total=SIZE,retries=1)
        part=root/usb.image_partial(row['job'])
        folder=os.open(root,os.O_DIRECTORY)
        def write(device):
            reader=usb.unearth_capture if engine=='unearth' else usb.capture_read
            def rescue(out):return managed_rescue.acquire(root,device,512,out,row,device.check,None,usb.meter)
            return usb.verified_file(folder,'disk.img',SIZE,reader(device,row,device.check,512),
                                     row,device.check,rescue=rescue if engine=='ddrescue' else None)
        sync=os.fsync
        def stop(fd):
            if part.exists() and os.path.samestat(part.stat(),os.fstat(fd)):
                assert part.stat().st_size==SIZE
                os._exit(51)
            return sync(fd)
        try:
            child=os.fork()
            if not child:
                try:
                    with patch.object(os,'fsync',stop):write(Drive())
                finally:os._exit(2)
            assert os.waitpid(child,0)[1]==51<<8
            st=part.stat()
            assert not (root/'disk.img').exists()
            row.update(resuming=True)
            usb.checkpoint(root,folder,row)
            assert row['done']==SIZE
            try:write(Drive(replaced=True))
            except SourceDenied as exc:assert 'differ' in str(exc)
            else:raise AssertionError('replacement accepted')
            assert part.stat().st_ino==st.st_ino
            digest,*_=write(Drive())
            final=root/'disk.img'
            assert final.stat().st_ino==st.st_ino
            assert row['reused']==SIZE and row['done']==SIZE
            known=hashlib.sha256()
            for i in range(100):known.update(DATA)
            with final.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==digest==known.hexdigest()
            print('PASS',engine,'before final fsync, no premature publication, replacement refused, full prefix reverified',digest,flush=True)
        finally:os.close(folder)


if __name__=='__main__':
    with (patch.object(native_recovery,'_execute',standalone),
          patch.object(managed_rescue,'ADAPTER',Path(os.environ['TEST_RESCUE_ADAPTER']).resolve())):
        for engine in ('xel','unearth','ddrescue'):run(engine)
