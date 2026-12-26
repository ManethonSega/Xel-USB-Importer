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

from .devices import SourceDenied
from .manifest_store import checked_digest
from .mounted_session import supervise
from .native_process import NativeReleaseUnconfirmed


def send_claim(channel,fd,generation,job,digest):
    packet=b''.join(bytes.fromhex(checked_digest(s)) for s in (generation,job,digest))
    if channel.sendmsg([packet],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[fd]))])!=len(packet):
        raise NativeReleaseUnconfirmed('Incomplete D+ transfer claim')


def receive_claim(channel,pid,uid,generation,job):
    fds=array.array('i')
    data,control,flags,_=channel.recvmsg(96,socket.CMSG_SPACE(12)+socket.CMSG_SPACE(fds.itemsize),
                                         socket.MSG_CMSG_CLOEXEC)
    try:
        credentials=[]
        for level,kind,payload in control:
            if (level,kind)==(socket.SOL_SOCKET,socket.SCM_RIGHTS):fds.frombytes(payload)
            elif (level,kind)==(socket.SOL_SOCKET,socket.SCM_CREDENTIALS):
                credentials.append(struct.unpack('3i',payload)[:2])
        if (flags&(socket.MSG_TRUNC|socket.MSG_CTRUNC) or len(fds)!=1 or credentials!=[(pid,uid)]
                or len(data)!=96 or data[:64].hex()!=checked_digest(generation)+checked_digest(job)):
            raise SourceDenied('Wrong D+ process, generation or job')
        return fds.pop(),data[64:].hex()
    finally:
        for fd in fds:os.close(fd)


def job_pin(config):
    import hashlib
    from .manifest_store import canonical
    return hashlib.sha256(canonical([config[k] for k in ('epoch','job','operator','root')]).encode()).hexdigest()


def delegate(channel,fd,request,config,authorized):
    if request.method!='D+' or not authorized():raise SourceDenied('D+ authority withdrawn')
    try:
        send_claim(channel,fd,request.generation,job_pin(config),config['digest'])
        deadline=time.monotonic()+1260
        cancelled=False
        while not select.select([channel],[],[],.05)[0]:
            if not cancelled and not authorized():
                channel.shutdown(socket.SHUT_WR)
                cancelled=True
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
    fd,digest=receive_claim(channel,pid,uid,request.generation,job_pin(config))
    def current():
        return not select.select([channel],[],[],0)[0] and authorized()
    try:
        try:
            supervise(fd,record,request,root,dict(config,digest=digest),*writer,current)
            result=b'published'
        except NativeReleaseUnconfirmed:raise
        except SourceDenied:result=b'stopped'
    finally:os.close(fd)
    channel.sendall(result)
