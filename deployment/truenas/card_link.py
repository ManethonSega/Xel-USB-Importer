"""Private, read-only transport between the Combined scheduler and card VM."""
import json
import os
from pathlib import Path
import socket
import socketserver
import ssl
import struct
import time

HOST='10.231.79.1'
GUEST='10.231.79.2'
PORT=18766


def context(keys,server=False):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_cert_chain(keys/'server.pem',keys/'server.key')
    ctx.load_verify_locations(cafile=str(keys/'server.pem'))
    ctx.verify_mode=ssl.CERT_REQUIRED
    ctx.pin=ssl.PEM_cert_to_DER_cert((keys/'server.pem').read_text())
    return ctx


def tune(peer,ctx):
    peer.settimeout(180)
    peer.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    if peer.getpeercert(binary_form=True)!=ctx.pin:raise OSError('Different Xel installation')


def relay(client,upstream):
    # One request at a time. Never forward commands for other authority modes.
    with client.makefile('rb') as requests,upstream.makefile('rb') as replies:
        while line:=requests.readline(4097):
            if len(line)>4096 or not line.endswith(b'\n'):return
            request=json.loads(line)
            op=request['op']
            if op not in ('status','check','acquire','read-v1','release','released-v1'):return
            if op=='acquire' and request.get('destination')!='managed-read':return
            upstream.sendall(line)
            header=replies.readline(2**21)
            if not header.endswith(b'\n'):return
            response=json.loads(header)
            client.sendall(header)
            if op=='read-v1' and response.get('ok') and not response.get('media_error'):
                count=response['length']
                if type(count)!=int or not 0<count<=1048576 or count!=request['length']:return
                block=replies.read(count)
                if len(block)!=count:return
                client.sendall(block)
            if op in ('release','released-v1'):return


class Guest(socketserver.BaseRequestHandler):
    def handle(self):
        if self.client_address[0]!=HOST:return
        try:
            self.request.settimeout(5)
            with self.server.ctx.wrap_socket(self.request,server_side=True) as peer:
                tune(peer,self.server.ctx)
                with socket.socket(socket.AF_UNIX) as upstream:
                    upstream.settimeout(180)
                    upstream.connect('/run/xel-importer-authority/control.sock')
                    relay(peer,upstream)
        except (ValueError,TypeError,KeyError,OSError):return


class Local(socketserver.BaseRequestHandler):
    def handle(self):
        if struct.unpack('3i',self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=self.server.uid:return
        try:
            with connect(self.server.ctx,self.server.host) as peer:
                relay(self.request,peer)
        except (ValueError,TypeError,KeyError,OSError):return


def connect(ctx,host):
    with socket.create_connection((GUEST,PORT),timeout=2,source_address=(HOST,0)) as raw:
        peer=ctx.wrap_socket(raw,server_hostname=host)
    try:tune(peer,ctx)
    except BaseException:
        peer.close()
        raise
    return peer


def ready(keys,host,seconds=210):
    ctx=context(keys)
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            with connect(ctx,host) as peer,peer.makefile('rb') as stream:
                peer.settimeout(4)
                peer.sendall(b'{"op":"status"}\n')
                answer=json.loads(stream.readline(2**21))
                if answer.get('state')=='disposable-qualification' and answer.get('binary')==1:return True
        except (OSError,ValueError):pass
        time.sleep(2)
    return False


def serve_local(folder,keys,host,uid):
    path=folder/'card.sock'
    path.unlink(missing_ok=True)
    with socketserver.ThreadingUnixStreamServer(str(path),Local) as server:
        server.daemon_threads=True
        server.ctx=context(keys)
        server.host,server.uid=host,uid
        os.chown(path,0,10001)
        path.chmod(0o660)
        server.serve_forever()


def serve_guest():
    ctx=context(Path('/run/xel-tls'),True)
    os.setgroups([])
    os.setgid(10001)
    os.setuid(10001)
    class Listener(socketserver.ThreadingTCPServer):
        allow_reuse_address=True
        daemon_threads=True
    with Listener((GUEST,PORT),Guest) as server:
        server.ctx=ctx
        print('XEL_CARD_READY',flush=True)
        server.serve_forever()
