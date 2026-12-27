"""Hosted lab direct read of a disposable generated block device. Not an operator CLI."""
import ctypes
import hashlib
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import json
import pytsk3 as tsk
from xel_desktop.block_reader import ProtectedBlock
from xel_desktop.native_authority import linux_geometry, linux_set_readonly, windows_geometry, windows_set_readonly, windows_handle
from xel_desktop.live import Authority, Broker, Source
from xel_desktop.reader import volumes, walk, content


class LabImage(tsk.Img_Info):
    def __init__(self, source):
        self.source = source
        self.length = source.length
        super().__init__(url='', type=tsk.TSK_IMG_TYPE_EXTERNAL)
    def get_size(self):return self.length
    def read(self, offset, size):return self.source.read_at(offset, size)
    def close(self):pass


def marker(source, name, data, deleted=False):
    img = LabImage(source)
    found = False
    for number, offset, length, fs in volumes(img):
        if fs is None:continue
        for path, kind, size, inode, gone, problem in walk(fs, ()):
            if path[-1].casefold() == name.casefold() and gone == deleted and kind == 'file' and not problem:
                assert b''.join(content(fs, inode, size)) == data
                found = True
    assert found, (name, deleted)
    source.check()


def job_journey(source,expected_sha):
    authority=Authority();authority.publish(Source('hosted-generated','Hosted disposable disk',source))
    broker=Broker(authority).start()
    try:
        with tempfile.TemporaryDirectory(prefix='xel-ordinary-',dir=os.environ['RUNNER_TEMP']) as tmp:
            opts={}
            if os.name!='nt' and os.geteuid()==0:
                import pwd
                account=pwd.getpwnam(os.environ['SUDO_USER'])
                os.chown(tmp,account.pw_uid,account.pw_gid)
                opts.update(user=account.pw_uid,group=account.pw_gid,extra_groups=[])
            result=subprocess.run([sys.executable,'-m','deployment.desktop.lab_live_job',tmp,expected_sha],input=json.dumps(broker.receipt)+'\n',text=True,check=True,timeout=300,**opts)
    finally:broker.close()


def digest(source):
    h=hashlib.sha256()
    for pos in range(0,source.length,1024*1024):h.update(source.read_at(pos,min(1024*1024,source.length-pos)))
    return h.hexdigest()


def linux(device, backing, protect=False):
    p = Path(device)
    b = Path(backing).resolve(strict=True)
    root = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    assert p.parent == Path('/dev') and p.name.startswith('loop') and p.name[4:].isdigit()
    assert b.is_relative_to(root) and b.parent.name.startswith('xel-loop-')
    st = b.stat()
    fd = os.open(p, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        d = os.fstat(fd)
        link = Path('/sys/dev/block') / f'{os.major(d.st_rdev)}:{os.minor(d.st_rdev)}' / 'loop/backing_file'
        def identity():
            assert Path(link.read_text().strip()) == b
            now = b.stat()
            assert (now.st_dev, now.st_ino, now.st_size) == (st.st_dev, st.st_ino, st.st_size)
        if protect:
            linux_set_readonly(fd,linux_geometry(fd),identity);print("PASS native Linux automatic read-only mutation on generated loop");return
        source = ProtectedBlock(fd, identity)
        marker(source, 'HELLO.TXT', b'Saved on fixture-a\n')
        # The FAT fixture's deleted name loses its leading character. Match
        # recovered bytes rather than claiming that original name is known.
        from xel_importer.raw_fixture import whole_disk
        img = LabImage(source)
        candidates = []
        for _, _, _, fs in volumes(img):
            if fs is None:continue
            for path, kind, size, inode, gone, problem in walk(fs, ()):
                if gone and kind == 'file' and not problem:
                    candidates.append(b''.join(content(fs, inode, size)))
        assert b'Deleted but still recoverable on fixture-a\n' in candidates
        assert hashlib.sha256(source.read_at(0,source.length)).hexdigest() == hashlib.sha256(whole_disk('fixture-a')).hexdigest()
        print('PASS direct protected Linux block read, allocated-file extraction, deleted-candidate extraction and unchanged sector digest')
        expected=digest(source);job_journey(source,expected);assert digest(source)==expected
    finally:os.close(fd)


def windows(number, length, protect=False):
    # The parent script creates a unique VHD and verifies exact association,
    # geometry, non-system status and read-only state before and after this.
    from ctypes import wintypes as w
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateFileW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,ctypes.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE];k.CloseHandle.restype = w.BOOL
    if protect:
        handle,close=windows_handle(r'\\.\PhysicalDrive'+str(number),True)
        try:
            geom=windows_geometry(handle)
            assert geom[:3]==(number,length,15),geom
            windows_set_readonly(handle,geom,lambda:None)
            print('PASS native Windows automatic read-only mutation on generated VHD')
        finally:close()
        return
    handle = k.CreateFileW(r'\\.\PhysicalDrive' + str(number), 0x80000000, 3, None, 3, 0, None)
    if handle == ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    try:
        source = ProtectedBlock(handle, lambda: None)
        assert source.identity[1] == number and source.length == length
        marker(source, 'known.txt', b'Xel disposable marker')
        # NTFS can discard the original name even while an unallocated MFT
        # record and its resident content remain. Assert exact candidate bytes,
        # not a filename that the filesystem may no longer establish.
        expected = b'Xel deleted candidate on generated Windows disk'
        recovered = False
        for _, _, _, fs in volumes(LabImage(source)):
            if fs is None:continue
            for path, kind, size, inode, gone, problem in walk(fs, ()):
                if gone and kind == 'file' and not problem and size == len(expected):
                    if b''.join(content(fs, inode, size)) == expected:
                        recovered = True
        if not recovered:
            # Diagnostic details concern only the newly generated 128 MiB lab.
            for _, _, _, fs in volumes(LabImage(source)):
                if fs is None:continue
                print('NTFS metadata range', fs.info.first_inum, fs.info.last_inum, flush=True)
                for node in fs.open_dir(inode=fs.info.root_inum):
                    if node.info.name and node.info.meta:
                        print('root record',node.info.name.name,node.info.meta.addr,node.info.meta.flags,node.info.meta.size,node.info.meta.type,flush=True)
                for ino in range(int(fs.info.first_inum),int(fs.info.last_inum)+1):
                    try:
                        f=fs.open_meta(inode=ino)
                        m=f.info.meta
                        if m and m.type==tsk.TSK_FS_META_TYPE_REG and m.flags & tsk.TSK_FS_META_FLAG_UNALLOC and m.size>0:
                            print('unallocated file metadata',ino,m.flags,m.size,flush=True)
                            if m.size==len(expected):
                                print('exact bytes retained',f.read_random(0,int(m.size))==expected,flush=True)
                    except (RuntimeError,OSError):pass
        assert recovered, 'Known deleted NTFS candidate bytes not recovered' 
        print('PASS direct protected Windows VHD block read, allocated-file and deleted-candidate extraction through TSK')
        expected=digest(source);job_journey(source,expected);assert digest(source)==expected
    finally:k.CloseHandle(handle)


if __name__ == '__main__':
    assert os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    if os.name == 'nt':windows(int(sys.argv[1]), int(sys.argv[2]), '--protect' in sys.argv)
    else:linux(sys.argv[1], sys.argv[2], '--protect' in sys.argv)
