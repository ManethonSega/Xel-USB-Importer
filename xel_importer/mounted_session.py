"""One disposable, independently provisioned mounted import session.

The trusted launcher pins all source and destination identities. The only
application input is the digest of its already reserved queue row. The
broker sees no archive, the file consumer receives no block descriptor,
and neither descriptor is sent to the web peer.
"""
import array
import json
import os
import select
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

from .c_source import BlockIdentity, Partition, verify_fd
from .c_authority import record_token
from .filesystems import POLICIES
from .devices import SourceDenied
from .dplus_hotplug import current_boot_id
from .manifest_store import checked_digest
from .mount_view import mount_view, MountView, verify_mount_view
from .mount_worker import MountRequest, scoped_mount, detected_volumes
from .native_process import NativeReleaseUnconfirmed
from .native_reader import Slice
from .protected_worker import ProtectedWorker


def _await_release(channel):
    """The broker must keep its mount while a sent directory is in transit."""
    message=channel.recv(32)
    if message==b'cancel':
        # The supervisor stopped waiting before it received the descriptor.
        # Do not attempt unmount until the pending right has been closed.
        if not select.select([channel],[],[],10)[0] or channel.recv(32)!=b'drained':
            raise NativeReleaseUnconfirmed('Pending directory close unconfirmed')
    elif message!=b'release':
        raise SourceDenied('Mount supervisor disconnected')


def broker(fd,control,root):
    """Fixed inherited channel from the separate trusted root launcher."""
    import struct
    channel=socket.socket(fileno=control)
    pid,uid,_=struct.unpack('3i',channel.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
    if uid!=0 or pid!=os.getppid():raise SourceDenied('Untrusted mount supervisor')
    data=json.loads(channel.recv(65536))
    row=data['record']
    row['dev']=tuple(row['dev'])
    row['partitions']=tuple(Partition(**dict(p,dev=tuple(p['dev']))) for p in row['partitions'])
    record=BlockIdentity(**row)
    req=MountRequest(data['method'],data['generation'],data['boot'],Slice(**data['scope']),data['filesystem'])
    def current():return not select.select([channel],[],[],0)[0]
    proof=(req.generation,req.scope) if data.get('ntfs_checked') is True else None
    sent=False
    try:
        with scoped_mount(fd,record,req,current,root,probe_tool='/usr/sbin/blkid',live_ntfs_scope=proof) as (directory,mapping,check):
            check()
            channel.sendmsg([json.dumps(asdict(mount_view(directory))).encode()],
                            [(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[directory]))])
            sent=True
            _await_release(channel)
            check()
    except NativeReleaseUnconfirmed:
        raise
    except SourceDenied:
        # A stop during probing reaches here only after scoped_mount unwinds.
        # Never acknowledge ambiguous release or an unexpected disconnect.
        if sent or current() or channel.recv(32)!=b'cancel':
            raise
    os.close(fd)
    channel.send(b'released')


def wait_view(channel,authorized):
    # The supervisor's finally sends the cancel frame even before a view
    # exists. Its presence makes the broker's current() immediately false.
    deadline=time.monotonic()+35
    while authorized() is True and time.monotonic()<deadline:
        if select.select([channel],[],[],.05)[0]:
            if authorized() is True:
                return receive_view(channel)
            break
    raise SourceDenied('Mount preparation cancelled or timed out')


def receive_view(channel):
    item=array.array('i')
    data,anc,flags,_=channel.recvmsg(1024,socket.CMSG_SPACE(item.itemsize),socket.MSG_CMSG_CLOEXEC)
    try:
        for level,kind,payload in anc:
            if (level,kind)!=(socket.SOL_SOCKET,socket.SCM_RIGHTS):raise SourceDenied('Unknown control data')
            item.frombytes(payload)
        if flags&(socket.MSG_CTRUNC|socket.MSG_TRUNC) or len(item)!=1:
            raise SourceDenied('One complete private directory required')
        view=MountView(**json.loads(data))
        verify_mount_view(item[0],view)
        return item.pop(),view
    finally:
        for fd in item:os.close(fd)


def release_receipt(channel,allow_pending):
    # Cancellation can race with the single view sent by this broker. Discard
    # its descriptor first, then require a separate release acknowledgement.
    for _ in range(2 if allow_pending else 1):
        data,control,flags,_=channel.recvmsg(1024,socket.CMSG_SPACE(4),socket.MSG_CMSG_CLOEXEC)
        fds=array.array('i')
        try:
            for level,kind,payload in control:
                if (level,kind)!=(socket.SOL_SOCKET,socket.SCM_RIGHTS):return False
                fds.frombytes(payload)
            if flags&(socket.MSG_CTRUNC|socket.MSG_TRUNC):return False
            if not fds:return data==b'released'
            if not allow_pending or len(fds)!=1 or not data.startswith(b'{'):return False
            allow_pending=False
        finally:
            for fd in fds:os.close(fd)
        # Only the single validated late view reaches this point.
        if channel.send(b'drained')!=7:return False
    return False


def confirm_consumer(code):
    # 20 means a handled denial after unwinding the rsync process group.
    # A signal, unexpected exit or unconfirmed child exit cannot prove release.
    if code not in (0,20):
        raise NativeReleaseUnconfirmed('Mounted consumer cleanup unconfirmed')


def start_consumer(args,env,uid,gid,directory,read,payload,authorized):
    # Fixed local launcher. Independent of web requests and helper messages.
    if authorized() is not True:raise SourceDenied("Source withdrawn before consumer launch")
    return subprocess.Popen([*args,'--bounding-set=-all','--clear-groups',f'--reuid={uid}',f'--regid={gid}',
                sys.executable,'-B','-m','xel_importer.queue_mount',str(directory),str(read),json.dumps(payload)],
                pass_fds=(directory,read),stdin=subprocess.DEVNULL,env=env)


def supervise(fd,record,request,root,config,uid,gid,authorized):
    """Run only in the trusted disposable host supervisor, never a web worker."""
    if (os.geteuid()!=0 or min(uid,gid)<=0 or not authorized()
            or request.method not in ('C','D+') or request.filesystem not in ('ext4','auto')
            or request.generation!=record_token(record)
            or request.boot_id!=current_boot_id() or request.scope!=Slice(0,record.size,record.sector)):
        raise SourceDenied('Unqualified supervisor or mounted scope')
    verify_fd(fd,record)
    from .queue_mount import selected_routes
    volumes=(detected_volumes(fd,record,authorized) if request.filesystem=='auto'
             else [(request.scope,request.filesystem)])
    routes=selected_routes(volumes,config.get('mask',1))
    # Prove the entire selection before permitting any multi-volume writes.
    passes=(True,False) if len(routes)>1 else (False,)
    for proof_only,route in ((mode,item) for mode in passes for item in routes):
        index,family,start,length,sector=route
        if not authorized():raise SourceDenied('Volume authority withdrawn')
        verify_fd(fd,record)
        part=MountRequest(request.method,request.generation,request.boot_id,Slice(start,length,sector),family)
        # Each broker must confirm release before another partition starts.
        _one_volume(fd,record,part,root,dict(config,routes=routes,index=index,proof_only=proof_only),uid,gid,authorized)


def _one_volume(fd,record,request,root,config,uid,gid,authorized):
    ntfs_checked=False
    if request.filesystem=='ntfs':
        from .ntfs_probe import live_marker
        if live_marker(fd,record,request.scope,authorized)!='clean':
            raise SourceDenied('NTFS state unproved')
        ntfs_checked=True
    env={'LC_ALL':'C','PATH':'/usr/sbin:/usr/bin:/bin','PYTHONDONTWRITEBYTECODE':'1'}
    if os.environ.get('XEL_REQUIRE_TOOL_MANIFEST')=='1':env['XEL_REQUIRE_TOOL_MANIFEST']='1'
    channel,remote=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
    args=['/usr/bin/setpriv','--no-new-privs','--inh-caps=-all','--ambient-caps=-all','--pdeathsig','KILL']
    with channel,remote:
        service=subprocess.Popen([*args,'--bounding-set=-all,+sys_admin',sys.executable,'-B','-m',
            'xel_importer.mounted_session',str(fd),str(remote.fileno()),str(root)],env=env,
            stdin=subprocess.DEVNULL,pass_fds=(fd,remote.fileno()))
        remote.close()
        directory=consumer=read=write=None
        confirmed=False
        try:
            channel.settimeout(35)
            channel.send(json.dumps(dict(record=asdict(record),method=request.method,generation=request.generation,
                boot=request.boot_id,scope=asdict(request.scope),filesystem=request.filesystem,
                ntfs_checked=ntfs_checked)).encode())
            directory,view=wait_view(channel,authorized)
            if not authorized():raise SourceDenied('Source withdrawn before mounted transfer')
            a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
            read,write=a.detach(),b.detach()
            route=[request.filesystem,request.scope.start,request.scope.length,request.scope.sector]
            payload=dict(config,generation=request.generation,view=asdict(view),filesystem=request.filesystem,route=route)
            consumer=start_consumer(args,env,uid,gid,directory,read,payload,authorized)
            os.close(read);read=None
            deadline=time.monotonic()+1200
            while consumer.poll() is None:
                if service.poll() is not None or not authorized() or time.monotonic()>deadline:
                    raise SourceDenied('Mounted import lease or deadline lost')
                if select.select([write],[],[],.05)[0]:
                    signal=os.read(write,1)
                    if signal==b'.':deadline=time.monotonic()+1200
                    elif signal:raise SourceDenied('Unrecognized consumer heartbeat')
                    else:
                        try:consumer.wait(timeout=10)
                        except subprocess.TimeoutExpired as exc:
                            raise SourceDenied('Consumer closed without exit') from exc
            if consumer.returncode!=0 or not authorized():raise SourceDenied('Mounted consumer stopped')
        finally:
            if write is not None:os.close(write)
            if read is not None:os.close(read)
            if directory is not None:os.close(directory)
            try:
                if consumer is not None:
                    try:consumer.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        consumer.kill();consumer.wait(timeout=10)
                        raise NativeReleaseUnconfirmed('Mounted worker required forced termination')
                channel.send(b'cancel' if directory is None else b'release')
                confirmed=release_receipt(channel,directory is None) and service.wait(timeout=10)==0
                if consumer is not None:confirm_consumer(consumer.returncode)
            finally:
                if service.poll() is None:
                    service.kill();service.wait(timeout=10)
                if not confirmed:raise NativeReleaseUnconfirmed('Independent mount release unconfirmed')


class MountedProtectedWorker(ProtectedWorker):
    """Keep the original exclusive descriptor through confirmed broker exit."""
    def __init__(self,fd,record,authorized,*,request,config,root,writer,supervisor=None,review=None,**kwargs):
        self._renewal=ExitStack()
        self._review=review
        self._mounted_fd=os.dup(fd)
        self._uncertain=False
        self._used=False
        self._request=request
        self._config=dict(config)
        self._root=root
        self._writer=writer
        self._supervisor=supervisor
        try:super().__init__(fd,record,authorized,**kwargs)
        except BaseException:
            if self._mounted_fd is not None:os.close(self._mounted_fd);self._mounted_fd=None
            raise

    def accepts(self,cid,job,operator,destination):
        c=self._config
        return (cid,job,operator,destination)==(c['epoch'],c['job'],c['operator'],c['root'])

    def transfer(self,digest,mask,connected):
        with self.lock:
            if self._used or not self._active():raise SourceDenied('Mounted receipt already used or expired')
            self._used=True
            try:
                if type(mask) is not int or not 0<mask<2**128:raise SourceDenied('Invalid partition mask')
                config=dict(self._config,digest=checked_digest(digest),mask=mask)
                from .active_transfer import transfer_scope,pulse
                def live():
                    if not self._active() or not connected():return False
                    pulse(self._review)
                    return True
                self._renewal.enter_context(transfer_scope(self._review))
                if self._request.method=='D+':
                    from .dplus_mounted import delegate
                    delegate(self._supervisor,self._mounted_fd,self._request,config,live)
                else:
                    supervise(self._mounted_fd,self.record,self._request,self._root,config,*self._writer,live)
            except NativeReleaseUnconfirmed:
                self._uncertain=True
                raise

    def close(self):
        self.stop.set()
        with self.lock,self._renewal:
            if self._uncertain:raise NativeReleaseUnconfirmed('Mounted holder requires independent reconciliation')
            super().close()
            if self._mounted_fd is not None:
                fd,self._mounted_fd=self._mounted_fd,None
                try:os.close(fd)
                except OSError as exc:
                    self._uncertain=True
                    raise NativeReleaseUnconfirmed('Mounted lease close unconfirmed') from exc

    @property
    def released(self):
        return not self._uncertain and self._mounted_fd is None and super().released


if __name__=='__main__':
    broker(int(sys.argv[1]),int(sys.argv[2]),Path(sys.argv[3]))
