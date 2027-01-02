"""Private, content-addressed recovery bytes. A chunk is an I/O unit, never a file limit."""
from contextlib import contextmanager
from contextvars import ContextVar
import base64
import hashlib
import mmap

from .devices import SourceDenied

UNIT=1024**2
_context=ContextVar("recovery_storage",default=None)

@contextmanager
def storage(db,check):
    token=_context.set((db,check))
    try:yield
    finally:_context.reset(token)

def private_root():
    context=_context.get()
    return context[0].state if context else None

def binary(data):
    return isinstance(data,(bytes,mmap.mmap))

def nonzero(data):
    return any(any(data[i:i+UNIT]) for i in range(0,len(data),UNIT))

def encode(data,digest):
    """Keep old inline payloads readable. New large results share verified blocks across saved lists."""
    context=_context.get()
    if not context or len(data)<=UNIT:
        return base64.b64encode(data).decode('ascii')
    db,check=context
    with db.connect() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS recovery_data_r5(
            digest TEXT NOT NULL, position INTEGER NOT NULL, checksum TEXT NOT NULL,
            data BLOB NOT NULL, PRIMARY KEY(digest,position)) WITHOUT ROWID''')
        # Separate short transactions keep scan status and cancellation responsive.
        whole=hashlib.sha256()
        for i in range(0,len(data),UNIT):
            check()
            block=data[i:i+UNIT]
            whole.update(block)
            checksum=hashlib.sha256(block).hexdigest()
            c.execute('INSERT OR REPLACE INTO recovery_data_r5 VALUES(?,?,?,?)',(digest,i,checksum,block))
            c.commit()
        if whole.hexdigest()!=digest:raise SourceDenied("Recovery bytes changed during staging")
    return {"chunks":digest}

class Blocks:
    def __init__(self,db,entry):
        self.db=db
        self.key=entry['sha256']
        self.size=entry['bytes']

    def __len__(self):return self.size

    def __getitem__(self,region):
        start,stop,step=region.indices(self.size)
        if step!=1:raise ValueError('Invalid recovery range')
        result=bytearray()
        with self.db.connect() as c:
            for i in range(start-start%UNIT,stop,UNIT):
                row=c.execute('SELECT checksum,data FROM recovery_data_r5 WHERE digest=? AND position=?',
                              (self.key,i)).fetchone()
                if (not row or len(row[1])!=min(UNIT,self.size-i) or
                        hashlib.sha256(row[1]).hexdigest()!=row[0]):
                    raise SourceDenied('Saved recovery data is missing or changed.')
                result.extend(row[1][max(0,start-i):stop-i])
        return bytes(result)

    def verify(self,check):
        h=hashlib.sha256()
        for i in range(0,self.size,UNIT):
            check()
            h.update(self[i:i+UNIT])
        if h.hexdigest()!=self.key:raise SourceDenied("Saved candidate checksum changed.")
