"""Private temporary indexes for large native listings. No application DB migration."""
import contextlib
import io
import os
import sqlite3
import tempfile
from collections.abc import Sequence
from pathlib import Path
from .devices import SourceDenied

# A deleted NTFS record can contain 64 hex-encoded components plus a stream.
LINE_BYTES = (64 + 1) * (4096 * 2 + 1) + 1024
MEMORY_BYTES = 512 * 1024
RESERVE = 64 * 1024**2


def private_storage():
    # The installed image's /tmp is a small RAM filesystem. Use the already
    # confined state volume for anonymous work files when available.
    path = Path('/var/lib/xel-importer')
    try:
        st = path.lstat()
    except (FileNotFoundError, PermissionError):
        return None
    import stat
    if stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid() and not st.st_mode & 0o077:
        return str(path)
    return None


def space(directory):
    st = os.statvfs(directory or tempfile.gettempdir())
    return st.f_bavail * st.f_frsize - RESERVE


def spool():
    return tempfile.SpooledTemporaryFile(max_size=MEMORY_BYTES,dir=private_storage())


def scratch():
    # No externally visible database, journal or index remains after a crash.
    directory=private_storage()
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        name=os.path.join(tmp,'index')
        db=sqlite3.connect(name,check_same_thread=False,cached_statements=12)
        try:
            db.execute('PRAGMA journal_mode=OFF')
            db.execute('PRAGMA synchronous=OFF')
            db.execute('PRAGMA cache_size=-4096')
            db.execute('PRAGMA temp_store=FILE')
            free=space(directory)
            if free<=0:raise SourceDenied('Insufficient private space for inventory')
            page=db.execute('PRAGMA page_size').fetchone()[0]
            db.execute('PRAGMA max_page_count='+str(max(1,free//page)))
            db.execute('CREATE TABLE scratch_init(x)')
            os.unlink(name)
            return db
        except BaseException:
            db.close()
            raise


@contextlib.contextmanager
def protocol(data):
    """Own the output stream, enforce complete, bounded frames and exact EOF."""
    stream=io.BytesIO(data) if isinstance(data,bytes) else data
    with stream:
        stream.seek(0,2)
        large=stream.tell()>MEMORY_BYTES
        stream.seek(0)
        def line():
            row=stream.readline(LINE_BYTES+1)
            if not row.endswith(b'\n') or len(row)>LINE_BYTES:
                raise SourceDenied('Truncated or oversized native metadata record')
            return row[:-1]
        def records():
            count=0
            while True:
                row=line()
                if row.startswith(b'END\t'):
                    if row!=b'END\t%d'%count or stream.read(1):
                        raise SourceDenied('Native inventory completion marker mismatch')
                    return
                count+=1
                yield count,row
        yield line(),records(),large


def key(parts):
    return '\0'.join(parts).encode('utf-8')


class Pages(Sequence):
    """Ordered immutable entries after seal. Maintain indexed lookup across pages."""
    def __init__(self,note,ntfs=False):
        self.db=scratch()
        self.note=note
        self.ntfs=ntfs
        self.db.execute('''CREATE TABLE items(
            n INTEGER PRIMARY KEY, source_id INTEGER, path BLOB, kind TEXT, bytes INTEGER,
            mtime INTEGER, atime INTEGER, inode INTEGER, attr INTEGER, seq INTEGER,
            stream TEXT, uncertain INTEGER, UNIQUE(path,stream))''')
        if ntfs:
            self.db.execute('CREATE UNIQUE INDEX attr_key ON items(inode,seq,attr)')
        else:
            self.db.execute("CREATE UNIQUE INDEX directories ON items(source_id) WHERE kind='dir'")
        self.count=0
        self.last=(0,())

    def close(self):
        self.db.close()

    def __del__(self):
        if hasattr(self,'db'):self.close()

    def parent(self,ident):
        if not ident:return ()
        if self.last[0]==ident:return self.last[1]
        row=self.db.execute("SELECT path FROM items WHERE source_id=? AND kind='dir'",(ident,)).fetchone()
        if not row:raise ValueError('Missing parent')
        self.last=(ident,tuple(row[0].decode().split('\0')))
        return self.last[1]

    def append(self,ident,e):
        path=key(e.path)
        if self.ntfs:
            prior=self.db.execute('SELECT inode,seq FROM items WHERE path=? LIMIT 1',(path,)).fetchone()
            if prior and prior!=(e.inode,e.sequence):raise ValueError('Ambiguous NTFS path')
        self.count+=1
        self.db.execute('INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
            (self.count,ident,path,e.kind,e.size,e.mtime_ns,e.atime_ns,e.inode,
             e.attribute_id,e.sequence,e.stream_name or '',e.path_uncertain))
        if self.count%8192==0 and space(private_storage())<=0:
            raise SourceDenied('Insufficient private space for inventory')

    def seal(self):
        self.db.commit()
        self.db.execute('PRAGMA query_only=ON')
        return self

    def __len__(self):return self.count

    def entry(self,row):
        from .native_reader import NativeEntry
        _,_,path,kind,size,m,a,inode,attr,seq,stream,uncertain=row
        return NativeEntry(tuple(path.decode().split('\0')),kind,size,m,a,inode,
                           self.note,attr,seq,stream or None,bool(uncertain))

    def __iter__(self):
        for row in self.db.execute('SELECT * FROM items ORDER BY n'):
            yield self.entry(row)

    def __getitem__(self,index):
        if isinstance(index,slice):
            start,end,step=index.indices(self.count)
            if step!=1:return tuple(self[i] for i in range(start,end,step))
            return tuple(self.entry(row) for row in self.db.execute(
                'SELECT * FROM items WHERE n>? AND n<=? ORDER BY n',(start,end)))
        if index<0:index+=self.count
        if not 0<=index<self.count:raise IndexError(index)
        return self.entry(self.db.execute('SELECT * FROM items WHERE n=?',(index+1,)).fetchone())

    def find(self,path,attribute):
        row=self.db.execute('SELECT * FROM items WHERE path=? AND attr IS ?',
                            (key(path),attribute)).fetchone()
        return self.entry(row) if row else None

    def __eq__(self,other):
        if self is other:return True
        if not isinstance(other,Sequence) or len(self)!=len(other):return False
        return all(a==b for a,b in zip(self,other,strict=True))
