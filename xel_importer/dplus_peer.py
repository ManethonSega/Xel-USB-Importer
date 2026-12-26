"""Trusted D+ supervisor backend for independently admitted disposable slots.

The service owns the journal and host admission. The web app never receives
a block node, a raw descriptor, a mount, or access to the private channel.
"""
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import re
import select
import socket
import stat
import subprocess
import sys
import tempfile
import time

from .devices import SourceDenied
from .dplus_slot import guarded_node


def require(ok):
    if not ok:raise SourceDenied('D+ slot identity, authorization or release changed')


def validate_receipts(review,consumed):
    _,preview,job=review.import_review
    require(consumed in ([],[preview],sorted([preview,job])))


@contextmanager
def peer(binding,policy,uid,gid,review,owner):
    with ExitStack() as stack:
        from .dplus_authority import DplusPolicy
        from .dplus_generations import GenerationBinding
        require(os.geteuid()==0 and type(binding) is GenerationBinding and review.request==binding.request
                and uid>0 and gid>0 and uid!=binding.uid and gid!=binding.gid
                and DplusPolicy.parse(policy).matches(binding.request.record()))
        folder=binding.socket_path.parent
        parent_stat=folder.parent.lstat()
        require(stat.S_ISDIR(parent_stat.st_mode) and parent_stat.st_uid==0 and not parent_stat.st_mode&0o022)
        folder.mkdir(mode=0o755)
        stack.callback(folder.rmdir)
        os.chown(folder,binding.uid,binding.gid)
        alias=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='xel-disposable-slot-',dir='/tmp')))
        alias.chmod(0o711)
        node=alias/binding.node
        os.mknod(node,stat.S_IFBLK|0o440,os.makedev(*binding.request.dev))
        os.chown(node,0,binding.gid)
        channel,remote=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        stack.enter_context(channel);stack.enter_context(remote)
        channel.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
        channel.settimeout(140)
        read,write=os.pipe2(os.O_CLOEXEC)
        signal=stack.enter_context(os.fdopen(write,'wb',buffering=0))
        guard=stack.enter_context(os.fdopen(read,'rb',buffering=0))
        command=['/usr/bin/setpriv','--no-new-privs','--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all',
                 '--clear-groups',f'--reuid={binding.uid}',f'--regid={binding.gid}',sys.executable,'-B',
                 '-m','xel_importer.dplus_slot',str(remote.fileno()),str(node),json.dumps(policy),
                 str(uid),str(binding.slot),str(guard.fileno())]
        proc=subprocess.Popen(command,pass_fds=(remote.fileno(),guard.fileno()),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        guard.close()
        remote.close()
        stack.callback(binding.socket_path.unlink,missing_ok=True)
        try:
            channel.sendall(review.slot_pin(binding.slot))
            require(select.select([proc.stdout],[],[],20)[0] and proc.stdout.readline()=='ready\n')
            sock=binding.socket_path.lstat()
            require(stat.S_ISSOCK(sock.st_mode) and sock.st_uid==binding.uid)
            os.chown(binding.socket_path,binding.uid,gid,follow_symlinks=False)
            os.chmod(binding.socket_path,0o660,follow_symlinks=False)
            yield channel,proc,node,signal
            receipts,_=proc.communicate('stop\n',timeout=15)
            consumed=json.loads(receipts)
            require(proc.returncode==0)
            validate_receipts(review,consumed)
            owner.receipts=consumed
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)


def absent(path):
    try:path.lstat()
    except FileNotFoundError:return True
    return False


def departed(binding,*,stopped,confirmed):
    # A missing name is never a release acknowledgement. Require exit and
    # consumed-ticket evidence first, then reject any reused name or number.
    from .dplus_hotplug import current_boot_id
    r=binding.request
    if not stopped or not confirmed or r.boot_id!=current_boot_id():return False
    if not re.fullmatch('sd[a-z]+',r.host_name) or Path(r.sysfs_path).name!=r.host_name:return False
    sysblock=Path('/sys/class/block')
    devblock=Path('/sys/dev/block')
    if not all(p.is_dir() for p in (sysblock,devblock,Path('/sys/devices'),Path('/dev'))):return False
    paths=[Path('/dev')/r.host_name,sysblock/r.host_name,Path(r.sysfs_path)]
    paths.extend(devblock/f'{a}:{b}' for a,b in (r.dev,*(p.dev for p in r.partitions)))
    return all(absent(path) for path in paths)


class PeerBackend:
    def __init__(self,slot,policy,uid,gid,cleanup):
        self.slot=slot
        self.policy=policy
        self.uid=uid;self.gid=gid
        self.receipts=None
        self.resources=cleanup.enter_context(ExitStack())
        self.stopped=False

    def validate(self,binding):
        require(self.slot.binding==binding and self.slot.current() is True)

    def create(self,binding):
        self.validate(binding)
        self.channel,self.process,self.node,self.signal=self.resources.enter_context(peer(binding,self.policy,self.uid,self.gid,self.slot.review,self))
        require(guarded_node(self.node,binding))

    def serve(self,state,private,target):
        from .c_authority import record_token
        from .dplus_hotplug import current_boot_id
        from .mount_worker import MountRequest
        from .native_reader import Slice
        from .review_session import destination_pin
        self.validate(self.slot.binding)
        review=self.slot.review
        record=self.slot.binding.request.record()
        parent=destination_pin(target,review.operator)
        require(target.id==review.root and tuple(parent)==review.parent and not review.parts
                and self.process.poll() is None and guarded_node(self.node,self.slot.binding))
        request=MountRequest('D+',record_token(record),current_boot_id(),Slice(0,record.size,record.sector),'auto')
        name,_,job=review.import_review
        settings=dict(state=str(state),epoch=review.epoch,job=job,root=target.id,operator=review.operator,parts=[],
                      name=name,root_path=target.path,parent=parent,share=target.source)
        self.slot.serve(self.channel,self.process.pid,request,private,settings,(self.uid,self.gid))

        # A broker result reaches the helper before the web queue checks
        # and closes its lease. Do not retire a still-busy generation.
        if getattr(self.slot,'closed_digest',None):self.drain()

    def drain(self):
        from .c_authority import probe
        binding=self.slot.binding
        deadline=time.monotonic()+30
        while not self.signal.closed and self.process.poll() is None:
            status=probe(binding.socket_path,expected_uid=binding.uid)
            if status['state']=='docker-hotplug' and status['protected']==1 and status['busy']==0:
                return
            if status['state']=='blocked' or time.monotonic()>=deadline:
                break
            time.sleep(.05)
        # Withdrawal is never itself a release receipt. stop() still needs
        # the blocked idle status, helper exit and matching consumed claims.
        self.revoke()

    def start(self,binding):
        self.validate(binding)
        require(self.process.poll() is None)

    def revoke(self):
        self.slot.revoke()
        if hasattr(self,'signal'):self.signal.close()

    def stop(self,binding):
        require(self.slot.binding==binding and not self.slot.current())
        if self.stopped:
            require(self.process.returncode==0)
            return
        from xel_importer.c_authority import probe
        # The process and its socket are deliberately still present. The
        # native authority must deny observation before shutdown can succeed.
        deadline=time.monotonic()+10
        while True:
            status=probe(binding.socket_path,expected_uid=binding.uid)
            require(status['state']=='blocked' and status['protected']==0)
            if status['busy']==0:break
            require(time.monotonic()<deadline)
            time.sleep(.05)
        self.resources.close()
        require(self.process.returncode==0)
        self.stopped=True

    def remove(self,binding):
        from xel_importer.c_source import verify_fd
        require(self.slot.binding==binding and not self.node.exists() and not binding.socket_path.exists())
        record=binding.request.record()
        node=Path(record.path).name
        require(re.fullmatch('loop[0-9]+',node) or (node==binding.request.host_name and re.fullmatch('sd[a-z]+',node)))
        try:fd=os.open('/dev/'+node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        except FileNotFoundError:
            _,preview,job=self.slot.review.import_review
            confirmed=(self.receipts in ([],[preview]) or
                self.receipts==sorted([preview,job]) and getattr(self.slot,'closed_digest',None) is not None)
            require(departed(binding,stopped=self.stopped and self.process.returncode==0,confirmed=confirmed))
            return
        try:verify_fd(fd,record)
        finally:os.close(fd)

    def confirm_release(self):
        from .generation_journal import release_key
        digest=getattr(self.slot,'closed_digest',None)
        if digest is None:return
        review=self.slot.review
        require(self.stopped and self.receipts==sorted(review.import_review[1:]))
        self.slot.journal.record_release(release_key(review.import_review[2],review.operator,digest))
