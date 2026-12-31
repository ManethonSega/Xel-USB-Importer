"""Private qualification-only guest client for future native source jobs.

No HTTP endpoint calls this reader. The independently owned authority still
requires its own current local disposable ticket. The application must prove
source and destination grants before and after each bounded operation.
"""
import base64
import json
import os
import select
import time
import socket
import struct
import threading

from .c_authority import SOCKET, record_token
from .devices import SourceDenied, MediaReadError
from .protected_worker import MAX_READ


def guest_released(key,epoch):
    """Only the live root-owned guest authority can attest this exact exit."""
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as peer:
        peer.settimeout(1)
        peer.connect(str(SOCKET))
        if struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=0:
            return False
        with peer.makefile('rwb') as stream:
            stream.write(json.dumps(dict(op='guest-released',key=key,epoch=epoch)).encode()+b'\n')
            stream.flush()
            reply=json.loads(stream.readline(1024))
    return (type(reply) is dict and reply.get('ok') is True and reply.get('released') is True
            and reply.get('key')==key and reply.get('epoch')==epoch)


from typing import NamedTuple

class ManagedObservation(NamedTuple):
    size: int
    sector: int
    observation: str


class ReaderUnavailable(SourceDenied):
    """Retry after the original reader becomes available."""

class AuthorityReleaseUnconfirmed(ReaderUnavailable):
    """An acquisition claim may still have an independently owned holder."""

class QualificationReader:
    binary=False  # Legacy readers have no negotiated binary channel.

    def __init__(self, record, job, operator, destination, authorized, *, path=SOCKET, expected_uid=0, capture=False, expected_connection=None, scan=False):
        self.capture=capture is True
        self.binary=False
        self.record=record
        self.authorized=authorized
        self.lock=threading.RLock()
        self.sock=None
        self.stream=None
        self.released=False
        self._release_only=False
        acquire_attempted=False
        try:
            self._check()
            self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            self.sock.settimeout(30)
            self.sock.connect(str(path))
            _,uid,_=struct.unpack("3i",self.sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            if uid!=expected_uid:raise SourceDenied("Authority server credentials mismatch")
            self.stream=self.sock.makefile("rwb")
            status=self._request({"op":"status"})
            if status.get("state") not in ("disposable-qualification","docker-hotplug") or status.get("qualified") is not False:
                raise SourceDenied("Authority unavailable for disposable qualification")
            observation=record.observation if isinstance(record,ManagedObservation) else record_token(record)
            matches=[r for r in status["sources"] if r.get("observation")==observation and r.get("read_only") is True]
            if (len(matches)!=1 or expected_connection is not None
                    and matches[0].get("connection")!=expected_connection):
                raise SourceDenied("No unique independently reviewed source epoch")
            self._check()
            self.binary=isinstance(record,ManagedObservation) and status.get("binary")==1
            self.path,self.uid,self.job,self.connection=path,expected_uid,job,matches[0]["connection"]
            acquire_attempted=True
            grant=self._request({"op":"acquire-capture" if self.capture else "acquire-scan" if scan else "acquire","connection":matches[0]["connection"],"job":job,
                           "operator":operator,"destination":destination})
            self.mounted=grant.get("mounted") is True and not self.capture
            self._check()
        except (OSError,ValueError,TypeError,KeyError,AttributeError,SourceDenied) as exc:
            if isinstance(exc,ReaderUnavailable):
                self._disconnect()
                raise
            # After sending an acquisition claim, a lost response or revocation
            # cannot establish that the authority never opened a holder.
            if acquire_attempted and not self.close():
                raise AuthorityReleaseUnconfirmed("Authority acquisition release unconfirmed") from exc
            self._disconnect()
            raise SourceDenied("Disposable acquisition denied; check independent grants") from exc

    def _check(self):
        try:allowed=self.authorized(self.record) is True
        except Exception:allowed=False
        if not allowed:raise SourceDenied("Application authorization changed")

    def _request(self, row):
        if self.stream is None:raise SourceDenied("Authority connection closed")
        self.stream.write(json.dumps(row,separators=(",",":")).encode()+b"\n")
        self.stream.flush()
        data=self.stream.readline(MAX_READ*2+65537)
        if not data.endswith(b"\n"):raise SourceDenied("Authority response incomplete or oversized")
        result=json.loads(data)
        if (row.get("op")=="acquire" and isinstance(self.record,ManagedObservation)
                and result==dict(ok=False,not_acquired=True,job=self.job,connection=self.connection)):
            raise ReaderUnavailable("The USB reader is busy or the drive connection changed. Retrying.")
        if not isinstance(result,dict) or result.get("ok") is not True:raise SourceDenied("Authority denied or interrupted")
        return result

    def _check_between_requests(self):
        # Local denial leaves a synchronized channel. Stop all further use,
        # but let the owner stop the child and close its FD before release.
        try:
            self._check()
        except SourceDenied:
            self._release_only=True
            raise

    def check(self):
        with self.lock:
            if self._release_only:raise SourceDenied("Source awaiting release")
            self._check_between_requests()
            try:
                self._request({"op":"check"})
            except (OSError,ValueError,TypeError,KeyError,SourceDenied) as exc:
                # A late reply must never be treated as a release receipt.
                self._disconnect()
                raise ReaderUnavailable("The USB reader stopped responding.") from exc
            self._check_between_requests()

    def _authorize_read(self):
        try:self._check_between_requests()
        except SourceDenied:
            # Synchronized, so ask the authority to close now, even when
            # cancellation means the caller makes no further read requests.
            self.close()
            raise

    def read(self,offset,length):
        if type(offset) is not int or type(length) is not int or offset<0 or not 0<length<=MAX_READ or offset+length>self.record.size:
            raise SourceDenied("Invalid source range")
        with self.lock:
            if self._release_only:raise SourceDenied("Source awaiting release")
            self._authorize_read()
            try:
                result=self._request({"op":"read-v1" if self.binary else "read","offset":offset,"length":length})
                if self.binary:
                    if (result.get('job'),result.get('connection'),result.get('offset'),result.get('length'))!=(
                            self.job,self.connection,offset,length):
                        raise SourceDenied('Unexpected source or block')
                if result.get("media_error") and isinstance(self.record,ManagedObservation):
                    raise MediaReadError("Drive reported a read error.")
                if self.binary:
                    payload=self.stream.read(length)
                else:
                    payload=base64.b64decode(result["data"],validate=True)
                if len(payload)!=length:raise SourceDenied("Unexpected response length")
            except MediaReadError:raise
            except (OSError,ValueError,TypeError,KeyError,SourceDenied) as exc:
                self._disconnect()
                raise ReaderUnavailable("Source interrupted. Preserve partial output.") from exc
            self._authorize_read()
            return payload

    def mounted_import(self,digest,mask=1,*,renew=None):
        with self.lock:
            if not self.mounted or self._release_only:raise SourceDenied("No reviewed mounted job")
            self.mounted=False
            self._check_between_requests()
            try:
                self.sock.sendall(json.dumps({"op":"mounted-import","digest":digest,"mask":mask}).encode()+b"\n")
                deadline=time.monotonic()+1260
                stopping=False
                while not select.select([self.sock],[],[],.1)[0]:
                    try:
                        self._check()
                        if renew is not None:
                            renew()
                            deadline=time.monotonic()+1260
                    except SourceDenied:
                        # Keep the read side alive. The pending release frame and
                        # EOF signal cancellation even if the server buffered it.
                        self._release_only=stopping=True
                        self.sock.sendall(b'{"op":"release"}\n')
                        self.sock.shutdown(socket.SHUT_WR)
                        break
                    if time.monotonic()>deadline:raise SourceDenied("Mounted import deadline expired")
                raw=self.stream.readline(1025)
                if not raw.endswith(b"\n"):raise SourceDenied("Incomplete transfer receipt")
                result=json.loads(raw)
                if stopping:
                    if not (type(result) is dict and (set(result)=={'ok'} and result['ok'] is False
                            or set(result)=={'ok','published'} and result['ok'] is True and result['published'] is True)):
                        raise SourceDenied("Missing mounted terminal frame")
                    receipt=self.stream.readline(1025)
                    ack=json.loads(receipt)
                    if (not receipt.endswith(b"\n") or type(ack) is not dict or set(ack)!={'ok','released'}
                            or ack['ok'] is not True or ack['released'] is not True):
                        raise SourceDenied("Missing mounted release frame")
                    self.released=True
                    self._disconnect()
            except (OSError,ValueError,TypeError,SourceDenied) as exc:
                self._disconnect()
                raise AuthorityReleaseUnconfirmed("Mounted transfer release unconfirmed") from exc
            if (stopping or type(result) is not dict or set(result)!={'ok','published'}
                    or result['ok'] is not True or result['published'] is not True):
                self._release_only=True
                raise SourceDenied("Mounted transfer interrupted")
            self._check_between_requests()

    def capture_pass(self,output,mapping,offset,length,retry,authorized):
        from .dplus_capture import send_fds, WINDOW
        with self.lock:
            if not self.capture or self._release_only:
                raise SourceDenied("No active native capture lease")
            self._check_between_requests()
            writefd=None
            try:
                reply=self._request({"op":"capture-pass","offset":offset,"length":length,"retry":retry})
                if reply.get("ready") is not True:raise SourceDenied("Native transfer not ready")
                readfd,writefd=os.pipe2(os.O_CLOEXEC)
                try:send_fds(self.sock,(output,mapping,readfd))
                finally:os.close(readfd)
                deadline=time.monotonic()+120+((length+WINDOW-1)//WINDOW)*100
                denied=False
                while not select.select([self.sock],[],[],.1)[0]:
                    try:
                        if authorized() is not True:raise SourceDenied("Capture revoked")
                        self._check()
                    except Exception:
                        denied=True
                        if writefd is not None:
                            os.close(writefd);writefd=None
                    if time.monotonic()>deadline:raise SourceDenied("Native transfer deadline exceeded")
                raw=self.stream.readline(65537)
                if not raw.endswith(b"\n"):raise SourceDenied("Native response incomplete")
                result=json.loads(raw)
                if not isinstance(result,dict) or type(result.get("ok")) is not bool:
                    raise SourceDenied("Invalid native response")
            except (OSError,ValueError,TypeError,SourceDenied) as exc:
                self._disconnect()
                raise AuthorityReleaseUnconfirmed("Native transfer release unconfirmed") from exc
            finally:
                if writefd is not None:os.close(writefd)
            if denied or result["ok"] is not True:
                self._release_only=True
                raise SourceDenied("Native acquisition interrupted; retain verified checkpoint")
            self._check_between_requests()
            version=result.get("version")
            if not isinstance(version,str) or not version.startswith("GNU ddrescue "):
                self._release_only=True
                raise SourceDenied("Unexpected helper engine")
            return version

    def _disconnect(self):
        if self.stream is not None:
            try:self.stream.close()
            except OSError:pass
            finally:self.stream=None
        if self.sock is not None:
            try:self.sock.close()
            except OSError:pass
            finally:self.sock=None

    def close(self):
        with self.lock:
            try:
                if self.stream is not None:
                    self.released=self._request({"op":"release"}).get("released") is True
            except (OSError,ValueError,SourceDenied):
                self.released=False
            finally:
                self._disconnect()
            if self.binary and not self.released:
                self.released=release_receipt(self.path,self.uid,self.job,self.connection)
            return self.released


def release_receipt(path,uid,job,connection):
    try:
        with socket.socket(socket.AF_UNIX) as peer:
            peer.settimeout(2)
            peer.connect(str(path))
            if struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=uid:return False
            with peer.makefile('rwb') as stream:
                stream.write(json.dumps(dict(op='released-v1',job=job,connection=connection)).encode()+b'\n')
                stream.flush()
                reply=json.loads(stream.readline(1024))
                return reply.get('ok') is True and reply.get('released') is True
    except (OSError,ValueError,AttributeError):return False
