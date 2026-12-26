"""Run 22.5 disposable scoped mount broker.

Invoked only by a trusted laboratory launcher in a separate process with
CAP_SYS_ADMIN. No listener, HTTP protocol, path supplied by application,
raw source acquisition, device protection mutation or production install.
The caller already owns an exact read-only exclusive lease, and retains
independent revocation and release supervision.
"""
import contextlib
import ctypes
from dataclasses import dataclass
import errno
import fcntl
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

from . import storage
from .c_authority import record_token
from .c_source import BlockIdentity, verify_fd
from .devices import SourceDenied
from .dplus_hotplug import current_boot_id
from .filesystems import POLICIES, probe_access_decision
from .native_reader import Slice, partition_layout
from .native_process import NativeReleaseUnconfirmed
from .mount_cleanliness import clean_marker,ntfs_lab_clean_marker
from .volume_probe import acquire_header_evidence, classify_probe, ProbeDecision

LOOP_GET_STATUS64=0x4C05
LOOP_CONFIGURE=0x4C0A
LOOP_CTL_GET_FREE=0x4C82
LO_FLAGS_READ_ONLY=1
LO_FLAGS_AUTOCLEAR=4
MS_RDONLY=1
MS_NOSUID=2
MS_NODEV=4
MS_NOEXEC=8
MS_REC=16384
MS_PRIVATE=1<<18
CAP_SYS_ADMIN=1<<21


@dataclass(frozen=True)
class MountRequest:
    method: str
    generation: str
    boot_id: str
    scope: Slice
    filesystem: str


def kernel_partitions(record,numbered):
    # A generated raw-only loop has no published partition nodes. Its table
    # must still pass both bounded parses, but is not a kernel corroboration.
    if not record.partitions:
        return
    if tuple((p.number,p.size) for p in record.partitions)!=tuple((i,s.length) for i,s in numbered):
        raise SourceDenied('Partition number or length changed')
    expected={p.number:(p.dev,s.start,s.length) for p,(_,s) in zip(record.partitions,numbered)}
    try:
        for path in Path(record.path).iterdir():
            if not (path/'partition').exists():continue
            i=_number(path/'partition')
            dev=tuple(map(int,(path/'dev').read_text(encoding='ascii').strip().split(':')))
            geometry=dev,_number(path/'start')*512,_number(path/'size')*512
            if _number(path/'ro')!=1 or expected.pop(i,None)!=geometry:
                raise SourceDenied('Kernel partition geometry changed')
    except (OSError,ValueError) as exc:
        raise SourceDenied('Partition inventory unavailable') from exc
    if expected:raise SourceDenied('Missing kernel partition')


def detected_volumes(fd,record,authorized):
    """Bounded routing hints only. The broker still requires independent blkid and clean markers."""
    if (type(record) is not BlockIdentity or record.read_only is not True or record.eligible is not True
            or any(p.read_only is not True for p in record.partitions)):
        raise SourceDenied('Unprotected volume inventory')

    def check():
        if authorized() is not True:
            raise SourceDenied('Volume inventory withdrawn')
        verify_fd(fd,record)

    def read(offset,length):
        check()
        if offset<0 or not 0<length<=1024*1024 or offset+length>record.size:
            raise SourceDenied('Invalid routing metadata range')
        data=os.pread(fd,length,offset)
        check()
        if len(data)!=length:
            raise SourceDenied('Short routing metadata read')
        return data

    numbered=partition_layout(lambda n,o:read(o,n),record.size,record.sector,numbered=True)
    kernel_partitions(record,numbered)
    results=[]
    for _,scope in numbered:
        header=acquire_header_evidence(read,start=scope.start,length=scope.length,source_size=record.size,
                                       sector=record.sector,authorized=authorized)
        family='ext4' if header.family=='ext' else header.family
        if header.geometry=='ambiguous':status='ambiguous'
        elif family=='locked':status='locked'
        elif header.geometry=='invalid':status='invalid'
        elif header.geometry!='consistent' or family not in POLICIES:status='unsupported'
        elif header.cleanliness=='dirty':status='dirty'
        else:status=family
        results.append((scope,status))
    check()
    return tuple(results)


def validate_scope(fd,record,request,authorized):
    """Independently reparse partition boundaries via the already-held FD."""
    if (type(record) is not BlockIdentity or type(request) is not MountRequest
            or request.method not in ('C','D+') or request.generation!=record_token(record)
            or request.boot_id!=current_boot_id() or type(request.scope) is not Slice
            or request.filesystem not in POLICIES or request.scope.sector!=record.sector
            or record.eligible is not True or record.read_only is not True):
        raise SourceDenied('Unqualified or stale mount request')

    def check():
        if authorized() is not True:raise SourceDenied('Mount lease revoked')
        verify_fd(fd,record)

    def read(length,offset):
        check()
        if length>1024*1024 or offset<0 or offset+length>record.size:
            raise SourceDenied('Invalid partition metadata request')
        data=os.pread(fd,length,offset)
        check()
        return data

    check()
    numbered=partition_layout(read,record.size,record.sector,numbered=True)
    kernel_partitions(record,numbered)
    if not any(request.scope==s for _,s in numbered):
        raise SourceDenied('Mount scope is not an exact independently parsed partition')
    check()
    return request.scope


def parse_low_level_probe(code,output,*,expected_dev=None):
    if type(output) is not bytes or len(output)>4096:
        return ProbeDecision('error')
    try:
        fields={}
        for line in output.decode('ascii','strict').splitlines():
            key,sep,value=line.partition('=')
            if (not sep or key not in ('TYPE','VERSION','DEVNAME') or key in fields or
                    (key=='DEVNAME' and (value!=expected_dev or not re.fullmatch(r'/proc/self/fd/[0-9]+',value))) or
                    (key!='DEVNAME' and not re.fullmatch(r'[A-Za-z0-9_+.-]{1,64}',value))):
                return ProbeDecision('error')
            fields[key]=value
        if code!=0 and fields:return ProbeDecision('error')
        if code==0 and expected_dev is not None and fields.get('DEVNAME')!=expected_dev:
            return ProbeDecision('error')
        return classify_probe(code,fields.get('TYPE'),fields.get('VERSION'))
    except UnicodeError:return ProbeDecision('error')


def automounter_safe(output):
    try:
        lines=output.splitlines()
        fields=dict(line.split('=',1) for line in lines)
        return (len(lines)==2 and set(fields)=={'LoadState','ActiveState'}
                and fields['LoadState'] in ('masked','not-found') and fields['ActiveState']=='inactive')
    except (ValueError,AttributeError):return False


def require_automounters_excluded():
    """Require the independently configured disposable host/guest exclusion."""
    for unit in ('udisks2.service','autofs.service'):
        result=subprocess.run(['/usr/bin/systemctl','show','--property=LoadState',
                               '--property=ActiveState','--',unit],capture_output=True,
                              text=True,timeout=5,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
        # systemctl may return nonzero for a genuinely absent unit; ONLY
        # exact explicit not-found/inactive evidence can establish absence.
        if not automounter_safe(result.stdout) or (result.returncode and 'LoadState=not-found' not in result.stdout.splitlines()):
            raise SourceDenied('Automounter exclusion unproved: '+unit)


class LoopInfo64(ctypes.Structure):
    _fields_=[(name,ctypes.c_uint64) for name in ('device','inode','rdevice','offset','sizelimit')]+[
        (name,ctypes.c_uint32) for name in ('number','encrypt_type','encrypt_key_size','flags')]+[
        ('file_name',ctypes.c_uint8*64),('crypt_name',ctypes.c_uint8*64),
        ('encrypt_key',ctypes.c_uint8*32),('init',ctypes.c_uint64*2)]


class LoopConfig(ctypes.Structure):
    _fields_=[('fd',ctypes.c_uint32),('block_size',ctypes.c_uint32),
              ('info',LoopInfo64),('reserved',ctypes.c_uint64*8)]


def _loop_status(fd):
    buffer=bytearray(ctypes.sizeof(LoopInfo64))
    fcntl.ioctl(fd,LOOP_GET_STATUS64,buffer,True)
    return LoopInfo64.from_buffer_copy(buffer)


def _require_broker_process():
    if os.getuid()!=0 or os.geteuid()!=0:
        raise SourceDenied('Trusted root-owned laboratory broker required')
    fields=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    if (any(int(fields[key].strip(),16)!=CAP_SYS_ADMIN for key in ('CapEff','CapPrm','CapBnd'))
            or any(int(fields[key].strip(),16)!=0 for key in ('CapAmb','CapInh'))
            or fields['NoNewPrivs'].strip()!='1'):
        raise SourceDenied('Dedicated CAP_SYS_ADMIN-only broker boundary required')


def _mount_call(source,target,driver,flags,data):
    libc=ctypes.CDLL(None,use_errno=True)
    fn=libc.mount
    fn.argtypes=(ctypes.c_char_p,ctypes.c_char_p,ctypes.c_char_p,ctypes.c_ulong,ctypes.c_char_p)
    fn.restype=ctypes.c_int
    if fn(source,target,driver,flags,data):
        n=ctypes.get_errno();raise OSError(n,os.strerror(n))


def _unmount(target):
    libc=ctypes.CDLL(None,use_errno=True)
    fn=libc.umount2
    fn.argtypes=(ctypes.c_char_p,ctypes.c_int);fn.restype=ctypes.c_int
    if fn(os.fsencode(target),0):
        n=ctypes.get_errno();raise OSError(n,os.strerror(n))


def _private_namespace():
    prior=os.readlink('/proc/self/ns/mnt')
    os.unshare(os.CLONE_NEWNS)
    if os.readlink('/proc/self/ns/mnt')==prior:
        raise SourceDenied('Private broker mount namespace absent')
    _mount_call(None,b'/',None,MS_REC|MS_PRIVATE,None)
    # The independent privileged laboratory observer checks against PID 1;
    # the broker does not receive CAP_SYS_PTRACE to inspect another process.


def _number(path):
    value=path.read_text(encoding='ascii').strip()
    if not value.isdecimal() or len(value)>20:raise SourceDenied('Invalid loop geometry')
    return int(value)


def _free_loop_number():
    control=os.open('/dev/loop-control',os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        if not stat.S_ISCHR(os.fstat(control).st_mode):raise SourceDenied('Invalid loop control')
        number=fcntl.ioctl(control,LOOP_CTL_GET_FREE,0)
    finally:os.close(control)
    if not 0<=number<65536:raise SourceDenied('Invalid scoped loop allocation')
    return number


def _open_loop_candidate(number,source_fd):
    name=f'loop{number}'
    fd=os.open(Path('/dev')/name,os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        info=os.fstat(fd)
        dev=(Path('/sys/class/block')/name/'dev').read_text(encoding='ascii').strip()
        if (not stat.S_ISBLK(info.st_mode) or os.major(info.st_rdev)!=7
                or dev!=f'7:{os.minor(info.st_rdev)}' or info.st_rdev==os.fstat(source_fd).st_rdev):
            raise SourceDenied('Invalid loop allocation device')
        return fd
    except BaseException:
        os.close(fd)
        raise


def _claim_loop(source_fd,scope,check_source):
    """GET_FREE is a hint. Only successful atomic configuration owns a mapping."""
    config=LoopConfig()
    config.fd=source_fd
    config.block_size=scope.sector
    config.info.offset=scope.start
    config.info.sizelimit=scope.length
    config.info.flags=LO_FLAGS_READ_ONLY|LO_FLAGS_AUTOCLEAR
    for _ in range(8):
        check_source()
        number=_free_loop_number()
        node=Path('/dev')/f'loop{number}'
        fd=_open_loop_candidate(number,source_fd)
        claimed=False
        try:
            try:_loop_status(fd)
            except OSError as exc:
                if exc.errno!=errno.ENXIO:raise
            else:
                # A peer already owns this number. Never clear or alter it.
                continue
            check_source()
            try:fcntl.ioctl(fd,LOOP_CONFIGURE,bytes(config))
            except OSError as exc:
                if exc.errno==errno.EBUSY:continue
                raise
            claimed=True
            return number,node,fd
        finally:
            if not claimed:os.close(fd)
    raise SourceDenied('Loop allocation remains occupied')


def _loop_identity(node):
    sys=Path('/sys/class/block')/node.name
    st=node.lstat()
    dev=tuple(map(int,(sys/'dev').read_text().strip().split(':')))
    if (not stat.S_ISBLK(st.st_mode) or dev!=(os.major(st.st_rdev),os.minor(st.st_rdev))
            or _number(sys/'ro')!=1):
        raise SourceDenied('Invalid read-only loop identity')
    return BlockIdentity(node.name,str(sys.resolve(strict=True)),dev,_number(sys/'diskseq'),
                         _number(sys/'size')*512,_number(sys/'queue/logical_block_size'),
                         'lab-only','Scoped read-only loop','lab-only',(),True,True,'LAB_ONLY')


def _mount_row(target):
    rows=[]
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        left,right=line.split(' - ',1);fields=left.split();fs=right.split()
        if storage.unescape_mount(fields[4])==str(target):
            rows.append((int(fields[0]),fields[2],fields[3],frozenset(fields[5].split(',')),fs[0],frozenset(fs[2].split(','))))
    if len(rows)>1:raise SourceDenied('Stacked mount at broker target')
    return rows[0] if rows else None



def verified_probe_tool(path):
    """Use the fixed launcher path and enforce the archive identity policy."""
    from .engine_identity import status
    if type(path) is not str or path not in ('/usr/sbin/blkid','/usr/bin/blkid'):
        raise SourceDenied('Fixed blkid executable required')
    result=status('blkid',path)
    if result!='matches' and not (result=='not recorded' and os.environ.get('XEL_REQUIRE_TOOL_MANIFEST')!='1'):
        raise SourceDenied('Missing or mismatched blkid identity')
    if not os.access(path,os.X_OK) or not stat.S_ISREG(os.stat(path).st_mode):
        raise SourceDenied('Missing blkid executable')
    return path


@contextlib.contextmanager
def scoped_mount(source_fd,record,request,authorized,root,*,probe_tool,ntfs_lab_evidence=None,live_ntfs_scope=None):
    """Private, lab-only scoped mount, exposing only a directory descriptor.

    `root` and `probe_tool` are trusted launcher configuration, not request
    information. A caller must reap every directory reader before closing this
    context. Unknown cleanup raises NativeReleaseUnconfirmed and forbids a
    release receipt. No caller path is ever passed as the mount source.
    """
    _require_broker_process()
    verified_probe_tool(probe_tool)
    scope=validate_scope(source_fd,record,request,authorized)
    require_automounters_excluded()
    _private_namespace()
    if ctypes.sizeof(LoopInfo64)!=232 or ctypes.sizeof(LoopConfig)!=304:
        raise SourceDenied('Unexpected loop ABI')
    root=Path(root)
    if not root.is_absolute() or any(p.lstat().st_uid!=0 or not stat.S_ISDIR(p.lstat().st_mode)
                                    or p.lstat().st_mode&0o022 for p in (root,*root.parents)):
        raise SourceDenied('Untrusted private broker root')
    if root.stat().st_mode&0o077:
        raise SourceDenied('Broker root not private')
    target=Path(tempfile.mkdtemp(prefix='view-',dir=root))
    fd=read_fd=directory=None;mapping=None;mounted=None;configured=False
    def check_source():
        if authorized() is not True:raise SourceDenied('Mount authorization revoked')
        verify_fd(source_fd,record)
    try:
        number,node,fd=_claim_loop(source_fd,scope,check_source)
        configured=True
        mapping=_loop_identity(node);original=os.fstat(source_fd)
        def check_mapping():
            check_source()
            seen=_loop_status(fd)
            if ((seen.device,seen.inode,seen.rdevice)!=(original.st_dev,original.st_ino,original.st_rdev)
                    or (seen.offset,seen.sizelimit,seen.number,seen.flags)!=(scope.start,scope.length,number,LO_FLAGS_READ_ONLY|LO_FLAGS_AUTOCLEAR)
                    or mapping.size!=scope.length or mapping.sector!=scope.sector):
                raise SourceDenied('Scoped backing identity changed')
            verify_fd(read_fd,mapping)
        read_fd=os.open(node,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        check_mapping()
        require_automounters_excluded()
        result=subprocess.run([verified_probe_tool(probe_tool),'--probe','--offset','0','--size',str(scope.length),
                               '--output','export','--match-tag','TYPE','--match-tag','VERSION',
                               f'/proc/self/fd/{read_fd}'],pass_fds=(read_fd,),capture_output=True,
                              timeout=10,env={'LC_ALL':'C','PATH':'/usr/bin:/bin'})
        probe=parse_low_level_probe(result.returncode,result.stdout,expected_dev=f'/proc/self/fd/{read_fd}')
        def read(offset,length):
            check_mapping()
            if offset<0 or length<0 or offset+length>scope.length:
                raise SourceDenied('Read beyond scoped mapping')
            value=os.pread(read_fd,length,offset)
            check_mapping()
            if len(value)!=length:raise SourceDenied('Short scoped read')
            return value
        header=acquire_header_evidence(read,start=0,length=scope.length,source_size=scope.length,
                                       sector=scope.sector,authorized=authorized)
        cleanliness=clean_marker(read,scope,request.filesystem,authorized)
        if request.filesystem=='ntfs' and header.geometry=='consistent' and header.family=='ntfs':
            # The independent launcher alone can supply this proof over its
            # inherited root channel, tied to the same still-held descriptor.
            if live_ntfs_scope==(request.generation,scope) and ntfs_lab_evidence is None:
                cleanliness='clean'
            else:
                cleanliness=ntfs_lab_clean_marker(read,scope,request.generation,ntfs_lab_evidence,authorized)
        status,_=probe_access_decision(probe,header,authorized=authorized(),block_read_only=True,
            cleanliness=cleanliness,drive_health='unknown',
            readable=True,driver_qualified=True)
        if status!='readable' or probe.filesystem!=request.filesystem:
            raise SourceDenied('Scoped filesystem not independently eligible')
        check_mapping()
        policy=POLICIES[request.filesystem]
        options=','.join(x for x in policy.options if x not in ('ro','nodev','nosuid','noexec'))
        if _mount_row(target) is not None:raise SourceDenied('Broker target occupied')
        check_mapping()
        _mount_call(os.fsencode(f'/proc/self/fd/{read_fd}'),os.fsencode(target),policy.driver.encode(),
                    MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,options.encode() or None)
        mounted=_mount_row(target)
        if (mounted is None or mounted[1]!=':'.join(map(str,mapping.dev)) or mounted[2]!='/'
                or not {'ro','nodev','nosuid','noexec'}<=mounted[3]
                or mounted[4]!=policy.driver or 'ro' not in mounted[5]):
            raise NativeReleaseUnconfirmed('Unexpected private mount identity')
        directory=os.open(target,storage.DIR_FLAGS)
        if storage.mount_id(directory)!=mounted[0]:
            raise NativeReleaseUnconfirmed('Mounted directory identity changed')
        check_mapping()
        require_automounters_excluded()
        def revalidate():
            check_mapping()
            if _mount_row(target)!=mounted or storage.mount_id(directory)!=mounted[0]:
                raise SourceDenied('Scoped mount identity changed')
        yield directory,mapping,revalidate
        revalidate()
    finally:
        if directory is not None:os.close(directory)
        try:
            if mounted is not None:
                if _mount_row(target)!=mounted:
                    raise NativeReleaseUnconfirmed('Refusing to unmount a changed mapping')
                _unmount(target)
                if _mount_row(target) is not None:
                    raise NativeReleaseUnconfirmed('Private unmount unconfirmed')
            elif _mount_row(target) is not None:
                raise NativeReleaseUnconfirmed('Unexpected mount cannot be attributed')
        finally:
            if read_fd is not None:os.close(read_fd)
            if fd is not None:os.close(fd)
            if configured:
                sys=Path('/sys/class/block')/node.name/'loop'/'backing_file'
                deadline=time.monotonic()+5
                while sys.exists() and time.monotonic()<deadline:time.sleep(.05)
                if sys.exists():raise NativeReleaseUnconfirmed('Exact loop release unconfirmed')
            if _mount_row(target) is None:target.rmdir()
