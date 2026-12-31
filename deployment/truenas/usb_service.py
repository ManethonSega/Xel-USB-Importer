"""Xel D+ read-only USB service. Only a fixed protocol reaches the web worker."""
import base64
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import socket
import socketserver
import stat
import struct
import threading
import time
import uuid

BLOCK = Path('/sys/class/block')


def digest(parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def read_only(fd):
    answer = bytearray(4)
    fcntl.ioctl(fd, 0x125e, answer, True)
    return struct.unpack('i', answer)[0] == 1


def value(path, default=''):
    try:
        return path.read_text().strip()
    except OSError:
        return default


def inactive(node):
    members = [node, *(x.parent for x in node.glob('*/partition'))]
    used = {line.split()[2] for line in Path('/proc/self/mountinfo').read_text().splitlines()}
    swaps = {os.path.realpath(line.split()[0]) for line in Path('/proc/swaps').read_text().splitlines()[1:]}
    for part in members:
        if (part.joinpath('dev').read_text().strip() in used or
            any((part/'holders').iterdir()) or '/dev/'+part.name in swaps):
            return False
    return True


def inspect(node, allow):
    if node.name not in allow or (node/'partition').exists():
        return
    usb = next((p for p in node.resolve().parents if (p/'idVendor').exists() and
                (p/'idProduct').exists() and (p/'busnum').exists()), None)
    if not usb or not inactive(node):
        return
    size = int((node/'size').read_text())*512
    sector = int((node/'queue/logical_block_size').read_text())
    if not size or sector <= 0:
        return
    seq = int((node/'diskseq').read_text())
    model = value(node/'device/model') or value(usb/'product') or 'USB drive'
    medium = digest([value(usb/'serial'),value(node/'device/wwid'),model,size,sector])
    dev = (node/'dev').read_text().strip()
    generation = digest([value(Path('/proc/sys/kernel/random/boot_id')),dev,seq,medium])
    return dict(model=model,port=usb.name,link_mbps=value(usb/"speed"),driver=next((p.joinpath("driver").resolve().name for p in node.resolve().parents if p.joinpath("driver").resolve().name in ("uas","usb-storage")),None),sector=sector,bytes=size,medium=medium,
                observation=generation,connection=generation[:32],read_only=True,eligible=True)


def check(fd,node):
    dev = os.fstat(fd)
    if not stat.S_ISBLK(dev.st_mode) or f'{os.major(dev.st_rdev)}:{os.minor(dev.st_rdev)}' != value(node/'dev'):
        raise OSError('Device changed')
    seq = bytearray(8)
    fcntl.ioctl(fd, 0x80081280, seq, True)  # BLKGETDISKSEQ
    if struct.unpack('Q',seq)[0] != int((node/'diskseq').read_text()):
        raise OSError('Drive changed')


def protected(node):
    fd = os.open('/dev/'+node.name, os.O_RDONLY|os.O_NOFOLLOW|os.O_EXCL|os.O_NONBLOCK)
    try:
        check(fd,node)
        if not inactive(node):
            raise OSError('Busy')
        if not read_only(fd):
            fcntl.ioctl(fd,0x125d,struct.pack("i",1))
        if not read_only(fd):
            raise OSError('Write protection failed')
        return fd
    except BaseException:
        os.close(fd)
        raise


class Inventory:
    def __init__(self, path, unused):
        self.flag = path/'disabled'
        self.unused = unused
        self.lock = threading.RLock()
        self.rows = {}
        self.busy = set()
        self.receipts = {}
        self.detail = ""
        self.failed = False
        self.errors = []

    def refresh(self):
        with self.lock:
            self.rows = {}
            self.errors = []
            if self.flag.exists():
                return
            allowed = self.unused()
            for node in BLOCK.glob('sd*'):
                try:
                    row = inspect(node,allowed)
                    if not row:
                        continue
                    key = row['connection']
                    if key not in self.busy:
                        os.close(protected(node))
                    self.rows[key] = (node,row)
                except (OSError,ValueError):
                    self.errors.append(node.name+' cannot be protected or is busy')

    def monitor(self,stop):
        while not stop.is_set():
            try:
                self.refresh()
                self.failed = False
            except Exception as exc:
                self.detail = "Standard USB discovery failed ("+type(exc).__name__+")"
                self.failed = True
            stop.wait(2)

    def toggle(self, enabled):
        with self.lock:
            if type(enabled) is not bool or self.busy:
                raise ValueError('Finish active reads first')
            if enabled:
                self.flag.unlink(missing_ok=True)
            else:
                self.flag.touch(mode=0o600)
            self.refresh()

    def status(self):
        with self.lock:
            return dict(ok=not self.failed,detail=self.detail if self.failed else '',state='docker-hotplug',qualified=False,
                        enabled=not self.flag.exists(),busy=len(self.busy),errors=self.errors,
                        sources=[row for _,row in self.rows.values()])

    def acquire(self,key):
        with self.lock:
            node,row = self.rows[key]
            if key in self.busy or self.flag.exists() or self.failed or inspect(node,self.unused())!=row:
                raise OSError('Unavailable')
            fd = protected(node)
            try:
                if inspect(node,{node.name})!=row:
                    raise OSError('Changed')
                self.busy.add(key)
                return fd,node,row
            except BaseException:
                os.close(fd)
                raise


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        _,uid,_ = struct.unpack('3i',self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if uid!=getattr(self.server,'web_uid',10001):
            return
        pool = self.server.pool
        fd = None
        def close():
            nonlocal fd
            if fd is not None:
                os.close(fd)
                fd = None
                with pool.lock:
                    pool.busy.discard(key)
                    pool.receipts[key,job] = True
        try:
            while data:=self.rfile.readline(4096):
                if not data.endswith(b'\n'):
                    return
                q = json.loads(data)
                op = q['op']
                reply = dict(ok=True)
                if op=='release':
                    close()
                    reply.update(released=True)
                elif op=='status':
                    reply = dict(pool.status(),binary=1)
                elif op=='released-v1':
                    reply.update(released=bool(q.get('job')) and (q['connection'],q['job']) in pool.receipts)
                elif op=='helper' and fd is None:
                    pool.toggle(q['enabled'])
                elif op=='acquire' and fd is None and q['operator']==1 and q['destination']=='managed-read':
                    job=q['job']
                    uuid.UUID(hex=job)
                    key = q['connection']
                    try:fd,node,row = pool.acquire(key)
                    except (KeyError,ValueError,OSError):
                        self.wfile.write(json.dumps(dict(ok=False,not_acquired=True,job=job,connection=key)).encode()+b'\n')
                        return
                elif op in ('read','read-v1','check') and fd is not None:
                    check(fd,node)
                    if not read_only(fd) or pool.flag.exists():
                        raise OSError('Protection changed')
                    if op!='check':
                        n,pos = q['length'],q['offset']
                        if not (type(n) is int and type(pos) is int and 0<n<=1048576 and 0<=pos<=row['bytes']-n):
                            raise ValueError('Range')
                        try:block=os.pread(fd,n,pos)
                        except OSError as exc:
                            if exc.errno!=errno.EIO:raise
                            check(fd,node)
                            if not read_only(fd) or self.server.pool.flag.exists():raise
                            self.wfile.write(json.dumps(dict(ok=True,media_error=True,job=job,
                                connection=key,offset=pos,length=n)).encode()+b'\n')
                            continue
                        if len(block)!=n:
                            raise OSError('Short read')
                        check(fd,node)
                        if op=='read-v1':
                            reply.update(connection=key,job=job,offset=pos,length=n)
                            self.wfile.write(json.dumps(reply).encode()+b'\n')
                            self.wfile.write(block)
                            continue
                        reply.update(data=base64.b64encode(block).decode('ascii'))
                else:
                    return
                self.wfile.write(json.dumps(reply).encode()+b'\n')
        except (ValueError,TypeError,OSError,KeyError,AttributeError):
            return
        finally:
            close()


def serve(path, unused, web_uid=10001):
    server = socketserver.ThreadingUnixStreamServer
    sock = path/'control.sock'
    sock.unlink(missing_ok=True)
    with server(str(sock),Handler) as listener:
        listener.web_uid = web_uid
        listener.pool = Inventory(path,unused)
        os.chown(sock,0,10001)
        os.chmod(sock,0o660)
        stop=threading.Event()
        threading.Thread(target=listener.pool.monitor,args=(stop,),daemon=True).start()
        listener.timeout=2
        try:
            while sock.is_socket() or listener.pool.busy:
                listener.handle_request()
        finally:stop.set()
