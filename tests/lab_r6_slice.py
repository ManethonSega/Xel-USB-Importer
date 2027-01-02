"""ReadChannel contract with valid, out-of-slice and stale grants."""
import socket,selectors
from xel_importer import native_reader as nr
from xel_importer.devices import SourceDenied


def check(width,media):
    class Source:
        valid=True
        issued=0
        def read(self,offset,n):
            if not self.valid:raise SourceDenied('Expired generation')
            self.issued+=1
            return b'X'*n
    src=Source()
    for offset,n in [(width,1),(3*width,2*width),(0,width),(width-1,2),(4*width,1),(width,0),
                     (2**64-1,2),(width,2**64-1),(width,2**20+1),(width,width)]:
        server,peer=socket.socketpair()
        with server,peer,selectors.DefaultSelector() as selector:
            ch=nr.ReadChannel(server,src,nr.Slice(width,3*width,width))
            ch.media=media
            selector.register(server,selectors.EVENT_READ)
            peer.sendall(ch.REQUEST.pack(offset,n))
            if n==width and offset==width:src.valid=False
            try:
                ch.ready(selector,selectors.EVENT_READ)
            except SourceDenied as exc:
                if not src.valid:assert 'Expired' in str(exc)
                else:assert 'outside' in str(exc)
            else:
                assert offset==width and n==1
                ch.ready(selector,selectors.EVENT_WRITE)
                assert peer.recv(2)==(b'\0X' if media else b'X')
        assert src.issued==1
    print('PASS',width,'media' if media else 'parser','1 granted, 8 invalid ranges, 1 expired grant, exactly one source read')


if __name__=='__main__':
    for w in (512,4096):
        for flag in (False,True):check(w,flag)
