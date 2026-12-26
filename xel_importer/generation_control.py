"""Existing D+ preference socket for the candidate multi-device supervisor.

Only the trusted local supervisor can create this endpoint. The web service
can request status and a global preference, never a device, worker or grant.
"""
import contextlib
import json
import os
import socket
import socketserver
import stat
import struct
import threading
import time

from .devices import SourceDenied
from .dplus_hotplug import MANAGER_SOCKET
from .generation_controller import GenerationController
from .generation_journal import unique_pairs


def _read_request(peer):
    # A synchronous administrative listener needs a deadline for the
    # whole request. Fragmented messages share the same three seconds.
    deadline=time.monotonic()+3
    data=bytearray()
    while len(data)<4096:
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError('Incomplete manager request')
        peer.settimeout(remaining)
        chunk=peer.recv(4096-len(data))
        if not chunk:break
        data.extend(chunk)
        if b'\n' in chunk:
            if time.monotonic()>=deadline:raise TimeoutError('Late manager request')
            return bytes(data)
    raise ValueError('Incomplete or oversized manager request')


def _dispatch(manager,uid,credentials,raw):
    pid,peer,_=credentials
    if peer!=uid or pid<=1 or uid<=0:
        raise SourceDenied('Unrecognized D+ manager peer')
    if not raw.endswith(b'\n') or len(raw)>4096 or raw.count(b'\n')!=1:
        raise ValueError('Invalid manager request')
    row=json.loads(raw.decode('utf-8'),object_pairs_hook=unique_pairs)
    return dict(ok=True,**manager.control(row))


def _retire(path,pin):
    if not os.path.samestat(path.lstat(),pin):
        raise SourceDenied('Supervisor endpoint identity changed')
    if stat.S_ISSOCK(pin.st_mode):path.unlink()
    elif stat.S_ISDIR(pin.st_mode):path.rmdir()
    else:raise SourceDenied('Unexpected supervisor endpoint')


@contextlib.contextmanager
def control_socket(controller,uid,gid):
    if (type(controller) is not GenerationController or not controller.ownership
            or os.geteuid()!=0 or type(uid) is not int or type(gid) is not int
            or min(uid,gid)<=0 or max(uid,gid)>=2**32-1):
        raise SourceDenied('Trusted supervisor and unprivileged peer required')
    controller.ownership.require_open()
    folder=MANAGER_SOCKET.parent
    for parent in folder.parents:
        st=parent.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
            raise SourceDenied('Untrusted D+ supervisor parent')

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.request.settimeout(3)
            try:
                credentials=struct.unpack('3i',self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if credentials[1]!=uid or credentials[0]<=1:return
                result=_dispatch(controller,uid,credentials,_read_request(self.request))
            except (SourceDenied,OSError,RuntimeError,ValueError,TypeError):
                result=dict(ok=False)
            try:
                self.request.settimeout(3)
                self.wfile.write(json.dumps(result).encode()+b'\n')
            except OSError:pass

    with contextlib.ExitStack() as stack:
        # Never delete a pre-existing endpoint, even if it appears stale.
        folder.mkdir(mode=0o700)
        stack.callback(_retire,folder,folder.lstat())
        server=socketserver.UnixStreamServer(str(MANAGER_SOCKET),Handler)
        stack.callback(_retire,MANAGER_SOCKET,MANAGER_SOCKET.lstat())
        stack.enter_context(server)
        os.chown(MANAGER_SOCKET,0,gid)
        MANAGER_SOCKET.chmod(0o660)
        os.chown(folder,0,gid)
        folder.chmod(0o750)
        thread=threading.Thread(target=server.serve_forever,args=(.05,),daemon=True)
        thread.start()
        try:yield
        finally:
            server.shutdown()
            thread.join(5)
            if thread.is_alive():raise SourceDenied('Supervisor endpoint shutdown unconfirmed')
