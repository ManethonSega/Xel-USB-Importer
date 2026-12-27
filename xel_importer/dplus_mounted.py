"""One fixed D+ transfer over a private inherited Linux packet socket.

Only the already authorized helper can supply its exclusive read-only FD.
The supervisor owns the reviewed target, scope, process identity and accounts.
No pathname, command, credential or mount flag is received from the helper.
"""
import array
import os
import select
import socket
import struct
import time
from .active_transfer import active as running_review

from .devices import SourceDenied
from .manifest_store import checked_digest
from .mounted_session import supervise
from .native_process import NativeReleaseUnconfirmed


def send_claim(channel,fd,generation,job,digest,mask=1):
    packet=b''.join(bytes.fromhex(checked_digest(s)) for s in (generation,job,digest))+mask.to_bytes(16,'big')
    if channel.sendmsg([packet],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[fd]))])!=len(packet):
        raise NativeReleaseUnconfirmed('Incomplete D+ transfer claim')


def receive_claim(channel,pid,uid,generation,job):
    fds=array.array('i')
    data,control,flags,_=channel.recvmsg(112,socket.CMSG_SPACE(12)+socket.CMSG_SPACE(fds.itemsize),
                                         socket.MSG_CMSG_CLOEXEC)
    try:
        credentials=[]
        for level,kind,payload in control:
            if (level,kind)==(socket.SOL_SOCKET,socket.SCM_RIGHTS):fds.frombytes(payload)
            elif (level,kind)==(socket.SOL_SOCKET,socket.SCM_CREDENTIALS):
                credentials.append(struct.unpack('3i',payload)[:2])
        if (flags&(socket.MSG_TRUNC|socket.MSG_CTRUNC) or len(fds)!=1 or credentials!=[(pid,uid)]
                or len(data)!=112 or not any(data[96:]) or data[:64].hex()!=checked_digest(generation)+checked_digest(job)):
            raise SourceDenied('Wrong D+ process, generation or job')
        return fds.pop(),data[64:96].hex(),int.from_bytes(data[96:],'big')
    finally:
        for fd in fds:os.close(fd)


def job_pin(config):
    import hashlib
    from .manifest_store import canonical
    return hashlib.sha256(canonical([config[k] for k in ('epoch','job','operator','root')]).encode()).hexdigest()


def delegate(channel,fd,request,config,authorized):
    if request.method!='D+' or not authorized():raise SourceDenied('D+ authority withdrawn')
    try:
        send_claim(channel,fd,request.generation,job_pin(config),config['digest'],config['mask'])
        deadline=time.monotonic()+1260
        cancelled=False
        while not select.select([channel],[],[],.05)[0]:
            if not cancelled:
                if not authorized():
                    channel.shutdown(socket.SHUT_WR)
                    cancelled=True
                    deadline=time.monotonic()+65
                else:deadline=time.monotonic()+1260
            if time.monotonic()>deadline:raise NativeReleaseUnconfirmed('D+ supervisor deadline')
        reply=channel.recv(128)
    except Exception as exc:
        raise NativeReleaseUnconfirmed('D+ mount release unknown') from exc
    if reply==b'stopped' or reply==b'published' and (cancelled or not authorized()):
        raise SourceDenied('D+ mounted transfer stopped')
    if reply!=b'published':raise NativeReleaseUnconfirmed('D+ supervisor did not confirm release')


def serve_once(channel,pid,uid,record,request,root,config,writer,authorized):
    if (os.geteuid()!=0 or uid<=0 or pid<=1 or request.method!='D+' or
            not channel.getsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED) or not authorized()):
        raise SourceDenied('Missing trusted D+ supervisor context')
    fd,digest,mask=receive_claim(channel,pid,uid,request.generation,job_pin(config))
    def current():
        return not select.select([channel],[],[],0)[0] and authorized()
    try:
        try:
            supervise(fd,record,request,root,dict(config,digest=digest,mask=mask),*writer,current)
            result=b'published'
        except NativeReleaseUnconfirmed:raise
        except SourceDenied:result=b'stopped'
    finally:os.close(fd)
    channel.sendall(result)
    return digest


def scan_notice(channel,pid,binding,review,phase):
    # This pre-existing private SOCK_SEQPACKET pair accepts notices only
    # from the pinned unprivileged peer. No descriptor is expected.
    packet,control,flags,_=channel.recvmsg(37,socket.CMSG_SPACE(12),socket.MSG_CMSG_CLOEXEC)
    credentials=[]
    for level,kind,data in control:
        if (level,kind)==(socket.SOL_SOCKET,socket.SCM_RIGHTS):
            fds=array.array('i')
            fds.frombytes(data)
            for fd in fds:os.close(fd)
            raise SourceDenied('Unexpected scan descriptor')
        if (level,kind)==(socket.SOL_SOCKET,socket.SCM_CREDENTIALS):
            credentials.append(struct.unpack('3i',data)[:2])
    if (flags&(socket.MSG_TRUNC|socket.MSG_CTRUNC) or credentials!=[(pid,binding.uid)]
            or packet!=phase+review.slot_pin(binding.slot)):
        raise SourceDenied('Invalid scan notice')


class ReviewedSlot:
    """One generation's independent lifetime during supervised D+ transfers."""
    def __init__(self,journal,binding,review,observed):
        from threading import Event,Lock
        from .generation_journal import JournalStore
        from .dplus_generations import GenerationBinding
        from .dplus_profile import DeploymentReview
        if (type(journal) is not JournalStore or type(binding) is not GenerationBinding
                or type(review) is not DeploymentReview or review.request!=binding.request
                or review.request.action!='add' or review.image_review or not review.import_review):
            raise SourceDenied('Independent D+ import binding required')
        self.journal=journal
        self.binding=binding
        self.review=review
        self.observed=observed
        self.withdrawn=Event()
        self._claim=Lock()
        if not self.current():raise SourceDenied('D+ review not current before helper launch')
        self.journal.issue_review(binding,review)
        if not self.current():raise SourceDenied('D+ review withdrawn during receipt issuance')

    def revoke(self):
        self.withdrawn.set()

    def current(self):
        from .dplus_profile import DeploymentReview
        from .dplus_multi import MultiReview
        if self.withdrawn.is_set():return False
        try:
            profile=DeploymentReview.load()
            if (type(profile) is MultiReview and (self.binding,self.review) in profile.entries
                    and self.observed() is True and self.binding in self.journal.load().entries
                    and (time.time()<self.review.expires or running_review(self.review)) and not self.withdrawn.is_set()):
                return True
        except Exception:
            pass
        self.revoke()
        return False

    def serve(self,channel,pid,request,private_root,config,writer):
        from .c_authority import record_token
        record=self.binding.request.record()
        r=self.review
        if (request.generation!=record_token(record) or request.boot_id!=r.request.boot_id
                or (config['epoch'],config['job'],config['operator'],config['root'],
                    tuple(config['parts']),tuple(config['parent']),config['name'])!=
                   (r.epoch,r.import_review[2],r.operator,r.root,r.parts,r.parent,r.import_review[0])):
            raise SourceDenied('Unrelated mounted D+ job')
        if not self._claim.acquire(blocking=False):
            raise SourceDenied('D+ slot transfer already claimed')
        try:
            # The operator may leave a device idle before selecting files.
            # Only a complete, queued claim starts the transfer deadline.
            while self.current():
                try:ready=select.select([channel],[],[],.25)[0]
                except (ValueError,OSError):
                    if self.withdrawn.is_set():return
                    raise
                if self.withdrawn.is_set():return
                if ready:
                    from .active_transfer import transfer_scope,pulse
                    if r.recovery_folder and len(channel.recv(38,socket.MSG_PEEK))==37:
                        scan_notice(channel,pid,self.binding,r,b'start')
                        with transfer_scope(r,scan=True):
                            while self.current():
                                if select.select([channel],[],[],.5)[0]:
                                    scan_notice(channel,pid,self.binding,r,b'close')
                                    return
                                pulse(r)
                        return
                    def live():
                        if not self.current():return False
                        pulse(self.review)
                        return True
                    with transfer_scope(self.review):
                        self.closed_digest=serve_once(channel,pid,self.binding.uid,record,request,private_root,config,writer,live)
                    return
        finally:
            self.revoke()
