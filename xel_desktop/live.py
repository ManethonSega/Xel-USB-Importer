"""Local, capability-scoped transport for protected source bytes.

The privileged side NEVER parses a filesystem or accepts a path, device number,
command, write, or protection change from a desktop request. The operator's
separate device authority decides what may be published. JSON and bounded byte
frames only (no Connection.recv/pickle). The listener binds loopback only.
"""
import contextlib
import json
from multiprocessing.connection import Listener, Client
import threading
import secrets
import socket
import time
from pathlib import Path
from .paths import Denied, CHUNK

MAX_REQUEST = 4096

class SourceUnavailable(Denied):
    """The local authority or its protected source disappeared."""



def nodelay(conn):
    sock=socket.socket(fileno=conn.fileno())
    try:sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    finally:sock.detach()


def encode(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def decode(blob):
    return json.loads(blob.decode('ascii'))


class Source:
    def __init__(self, identity, label, block, closer=None):
        if not isinstance(identity, str) or not identity or len(identity)>256:
            raise Denied('Invalid source identity')
        self.key = identity
        self.label = str(label)[:240]
        self.block = block
        self.generation = secrets.token_hex(16)
        self.lock = threading.RLock()
        self.available = True
        self.closer=closer
        self.users=0
        self.since = time.time()

    def check(self):
        if not self.available:
            raise Denied('Source retired')
        self.block.check()

    def info(self):
        self.check()
        return {'key':self.key, 'generation':self.generation, 'label':self.label,
                'length':self.block.length, 'sector':self.block.sector, 'protected_since':self.since}

    def retire(self):
        with self.lock:
            self.available=False
            if self.closer:
                close,self.closer=self.closer,None
                close()


class Authority:
    """In-memory grant registry; grant only from trusted device monitoring code."""
    def __init__(self):
        self.sources={}
        self.released=set()
        self.lock=threading.RLock()

    def publish(self, source):
        source.check()
        with self.lock:
            if source.key in self.sources or source.key in self.released:
                raise Denied('Duplicate or released medium identity')
            self.sources[source.key]=source

    def withdraw(self, key):
        with self.lock:
            source=self.sources.pop(key,None)
        if source:source.retire()

    def release(self,key):
        with self.lock:
            source=self.sources.get(key)
            if not source:raise Denied('Source unavailable')
            with source.lock:
                if source.users:raise Denied('Source still in use')
                self.released.add(key);self.sources.pop(key)
                source.retire()

    def list(self):
        with self.lock: sources=list(self.sources.values())
        result=[]
        for source in sources:
            try:
                with source.lock:result.append(source.info())
            except (OSError,RuntimeError):continue
        return result

    def get(self,key):
        with self.lock: source=self.sources.get(key)
        if not source:raise Denied('Approved source unavailable')
        return source


class Broker:
    def __init__(self, authority, *, port=0, key=None):
        self.authority=authority
        self.secret=key if key is not None else secrets.token_bytes(32)
        if len(self.secret)!=32:raise Denied('Invalid authority secret')
        self.listener=Listener(('127.0.0.1',port), family='AF_INET', authkey=None)
        self.slots=threading.BoundedSemaphore(12)
        self.closed=False

    @property
    def receipt(self):
        return {'port':self.listener.address[1], 'key':self.secret.hex()}

    def serve(self):
        # Authenticate in bounded workers, not in the accept loop. A stalled
        # peer cannot hold up automatic discovery or other authorized reads.
        while not self.closed:
            try:conn=self.listener.accept()
            except OSError:return
            try:nodelay(conn)
            except OSError:conn.close();continue
            if not self.slots.acquire(False):conn.close();continue
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def start(self):
        threading.Thread(target=self.serve,daemon=True).start()
        return self

    def close(self):
        self.closed=True
        self.listener.close()

    def _serve(self, conn):
        bound=None;registered=False
        try:
            # Mutual challenge-response with the locally provisioned secret.
            # Use explicit bounded frames, so an unauthenticated peer cannot
            # cause pickle deserialization or an unbounded allocation.
            import hmac, hashlib
            challenge=secrets.token_bytes(32)
            conn.send_bytes(challenge)
            if not conn.poll(5):return
            answer=conn.recv_bytes(64)
            if len(answer)!=64 or not hmac.compare_digest(answer[:32], hmac.digest(self.secret,b'client'+challenge+answer[32:], 'sha256')):return
            conn.send_bytes(hmac.digest(self.secret,b'server'+challenge+answer[32:], 'sha256'))
            while conn.poll(30):
                request=decode(conn.recv_bytes(MAX_REQUEST))
                if not isinstance(request,dict):raise Denied('Invalid authority request')
                op=request.get('op')
                if op=='list' and set(request)=={'op'}:
                    conn.send_bytes(encode({'sources':self.authority.list()}))
                elif op=='open' and set(request)=={'op','key'} and bound is None and isinstance(request['key'],str):
                    bound=self.authority.get(request['key'])
                    with bound.lock:
                        info=bound.info();bound.users+=1;registered=True
                        conn.send_bytes(encode({'source':info}))
                elif op=='release' and set(request)=={'op','key'} and bound is None and isinstance(request['key'],str):
                    self.authority.release(request['key']);conn.send_bytes(b'ok')
                elif op=='check' and set(request)=={'op'} and bound:
                    with bound.lock:bound.check();conn.send_bytes(b'ok')
                elif op=='read' and set(request)=={'op','offset','size'} and bound:
                    off,n=request['offset'],request['size']
                    if type(off) is not int or type(n) is not int or n<1 or n>CHUNK or off<0 or off+n>bound.block.length:
                        raise Denied('Read range outside approved source')
                    with bound.lock:
                        bound.check()
                        data=bound.block.read_at(off,n)
                        bound.check()
                        if len(data)!=n:raise Denied('Short protected read')
                    conn.send_bytes(data)
                else:raise Denied('Unsupported authority request')
        except (OSError,EOFError,ValueError,TypeError,RuntimeError):
            pass  # fail closed: no partial bytes or authority changes on failure
        finally:
            if registered:
                with bound.lock:bound.users-=1
            conn.close();self.slots.release()


class ClientSession:
    def __init__(self, receipt):
        import hmac
        if not isinstance(receipt,dict) or set(receipt)!={'port','key'} or type(receipt['port']) is not int or not 1<=receipt['port']<=65535:
            raise Denied('Invalid local device authority connection')
        try:secret=bytes.fromhex(receipt['key'])
        except (TypeError,ValueError) as exc:raise Denied('Invalid local authority key') from exc
        if len(secret)!=32:raise Denied('Invalid local authority key')
        try:self.conn=Client(('127.0.0.1',receipt['port']),family='AF_INET',authkey=None)
        except OSError as exc:raise SourceUnavailable('Local device authority unavailable') from exc
        try:
            nodelay(self.conn)
            if not self.conn.poll(5):raise Denied('Device authority did not respond')
            challenge=self.conn.recv_bytes(32)
            if len(challenge)!=32:raise Denied('Invalid authority challenge')
            nonce=secrets.token_bytes(32)
            self.conn.send_bytes(hmac.digest(secret,b'client'+challenge+nonce,'sha256')+nonce)
            if not self.conn.poll(5) or not hmac.compare_digest(self.conn.recv_bytes(32),hmac.digest(secret,b'server'+challenge+nonce,'sha256')):
                raise Denied('Device authority authentication failed')
        except BaseException:self.conn.close();raise

    def request(self,req,limit=65536):
        try:
            self.conn.send_bytes(encode(req))
            if not self.conn.poll(60):raise SourceUnavailable('Protected source response timed out')
            return self.conn.recv_bytes(limit)
        except (OSError,EOFError) as exc:raise SourceUnavailable('Protected source unavailable or protection lost') from exc

    def close(self):self.conn.close()


def receipt(state):
    p=Path(state)/'device-authority.json'
    try:
        with open(p,'rb') as f:return decode(f.read(4096))
    except OSError as exc:raise SourceUnavailable('Local device authority is not configured') from exc


def list_sources(state):
    session=ClientSession(receipt(state))
    try:return decode(session.request({'op':'list'}))['sources']
    finally:session.close()


def release_source(state,key):
    session=ClientSession(receipt(state))
    try:
        if session.request({'op':'release','key':key},2)!=b'ok':raise Denied('Source release not confirmed')
    finally:session.close()


class LiveStream:
    protected_source=True
    def __init__(self,state,key):
        self.session=ClientSession(receipt(state))
        try:
            self.info=decode(self.session.request({'op':'open','key':key}))['source']
            if self.info['key']!=key or type(self.info['length']) is not int or self.info['length']<=0:raise Denied('Unexpected source identity')
            self.length=self.info['length'];self.pos=0
        except BaseException:self.session.close();raise

    def seek(self,offset):
        if type(offset) is not int or not 0<=offset<=self.length:raise Denied('Invalid protected offset')
        self.pos=offset

    def read(self,count):
        if type(count) is not int or count<0:raise Denied('Invalid protected read')
        size=min(count,self.length-self.pos)
        data=[]
        while size:
            n=min(CHUNK,size)
            part=self.session.request({'op':'read','offset':self.pos,'size':n},n)
            if len(part)!=n:raise Denied('Short protected source read')
            data.append(part);self.pos+=n;size-=n
        return b''.join(data)

    def check(self):
        if self.session.request({'op':'check'},2)!=b'ok':raise Denied('Protection unavailable')

    def close(self):self.session.close()


@contextlib.contextmanager
def opened(state,key):
    stream=LiveStream(state,key)
    try:yield stream
    finally:stream.close()
