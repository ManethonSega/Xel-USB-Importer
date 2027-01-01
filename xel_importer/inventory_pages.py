"""Private temporary indexes for large native listings. No application DB migration."""
import contextlib
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
import time
from . import performance
import io
import hashlib
import json
import unicodedata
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
    if (stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid() and not st.st_mode & 0o077
            and os.access(path,os.W_OK|os.X_OK) and not os.statvfs(path).f_flag & os.ST_RDONLY):
        return str(path)
    return None


def space(directory):
    st = os.statvfs(directory or tempfile.gettempdir())
    # Keep the full safety margin on the persistent state volume. A
    # confined worker may have only a 16 or 64 MiB disposable tmpfs.
    # Reserve at least 4 MiB there, and at least a quarter up to 64 MiB.
    capacity = st.f_blocks * st.f_frsize
    reserve = RESERVE if directory else min(RESERVE, max(4 * 1024**2, capacity // 4))
    return st.f_bavail * st.f_frsize - reserve


# Scoped to one synchronous Explorer request. A second drive has independent
# timing history. Only already returned metadata can enter the background task.
_budget = ContextVar('directory_budget', default=None)


@contextlib.contextmanager
def browse_budget(available):
    token = _budget.set(available)
    try:
        yield
    finally:
        _budget.reset(token)


class ListingSink:
    """Overlap an ordered private spool write with parsing the next batch.

    Never prefetch from the original medium. Keep the existing source broker
    and its permission checks on the caller. Drain on error before closing.
    """
    def __init__(self, stream, clock=time.monotonic):
        self.stream = stream
        self.available = _budget.get()
        self.pending = self.pool = None
        self.clock = clock
        self.start = clock()
        self.total = self.sample = 0
        self.buffer = bytearray()
        self.feedback = performance.Overlap()

    def __enter__(self):
        return self

    def _emit(self, data):
        if self.stream.write(data) != len(data):
            raise OSError('Incomplete temporary directory record')

    def _drain(self):
        if self.pending is not None:
            current, self.pending = self.pending, None
            current.result()

    def write(self, data):
        self.total += len(data)
        if self.available is None or self.total < MEMORY_BYTES:
            self._emit(data)
            return
        self.buffer.extend(data)
        if len(self.buffer) < 256*1024 and self.sample:
            return
        self._drain()
        now = self.clock()
        self.feedback.record(self.total-self.sample,now-self.start)
        self.sample, self.start = self.total, now
        batch, self.buffer = self.buffer, bytearray()
        if self.available() and self.feedback.parallel:
            if self.pool is None:
                self.pool = ThreadPoolExecutor(max_workers=1,thread_name_prefix='xel-listing')
            self.pending = self.pool.submit(self._emit,batch)
        else:
            self._emit(batch)

    def __exit__(self, kind, value, tb):
        try:
            self._drain()
            if kind is None and self.buffer:
                self._emit(self.buffer)
        finally:
            if self.pool is not None:
                self.pool.shutdown(wait=True)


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
        self.db.create_function('fold_path',2,lambda p,n:'/'.join(p.decode().split('\0')[n:]).casefold())
        self.db.create_function('leaf',1,lambda p:p.decode().split('\0')[-1].casefold())
        self.note=note
        self.ntfs=ntfs
        self.db.execute('''CREATE TABLE items(
            n INTEGER PRIMARY KEY, source_id INTEGER, path BLOB, kind TEXT, bytes INTEGER,
            mtime INTEGER, atime INTEGER, inode INTEGER, attr INTEGER, seq INTEGER,
            stream TEXT, uncertain INTEGER, folded BLOB, depth INTEGER, UNIQUE(path,stream))''')
        if ntfs:
            self.db.execute('CREATE UNIQUE INDEX attr_key ON items(inode,seq,attr)')
        else:
            self.db.execute("CREATE INDEX sibling_names ON items(folded)")
            self.db.execute("CREATE UNIQUE INDEX directories ON items(source_id) WHERE kind='dir'")
        self.digest=hashlib.sha256()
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
        # The tuple comparison at dispatch must not leave the reader idle
        # for another full walk. Hash every field in parser order.
        self.digest.update(json.dumps([e.path,e.kind,e.size,e.mtime_ns,e.atime_ns,e.inode,
                                      e.note,e.attribute_id,e.sequence,e.stream_name,e.path_uncertain],
                                     ensure_ascii=False,separators=(',',':')).encode('utf-8'))
        folded=key((*e.path[:-1],unicodedata.normalize("NFC",e.path[-1]).casefold()))
        self.db.execute('INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (self.count,ident,path,e.kind,e.size,e.mtime_ns,e.atime_ns,e.inode,
             e.attribute_id,e.sequence,e.stream_name or '',e.path_uncertain,folded,len(e.path)))
        if self.count%8192==0 and space(private_storage())<=0:
            raise SourceDenied('Insufficient private space for inventory')

    def seal(self):
        self.db.commit()
        self.db.execute('PRAGMA query_only=ON')
        return self

    def __len__(self):return self.count

    def entry(self,row):
        from .native_reader import NativeEntry
        _,_,path,kind,size,m,a,inode,attr,seq,stream,uncertain,_,_=row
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
        if not path or any(type(c) is not str or chr(0) in c for c in path):return None
        row=self.db.execute('SELECT * FROM items WHERE path=? AND attr IS ?',
                            (key(path),attribute)).fetchone()
        return self.entry(row) if row else None

    def planned(self,chosen):
        """Emit selected paths with ancestors, checking even unselected siblings."""
        clauses=[]
        params=[]
        if chosen and () not in chosen and len(chosen)<=64:
            exact=set()
            for parts in chosen:
                exact.update(key(parts[:i]) for i in range(1,len(parts)+1))
                prefix=key(parts)
                clauses.append('(a.path>=? AND a.path<?)')
                params.extend((prefix+b'\0',prefix+b'\1'))
            clauses.append('a.path IN ('+','.join('?'*len(exact))+')')
            params.extend(exact)
        query="""SELECT a.*,EXISTS(SELECT 1 FROM items b WHERE b.folded=a.folded AND b.n!=a.n)
                 FROM items a"""
        if clauses:query+=' WHERE '+' OR '.join(clauses)
        for row in self.db.execute(query+' ORDER BY a.path',params):
            yield self.entry(row[:-1]),bool(row[-1])

    def __eq__(self,other):
        if self is other:return True
        if not isinstance(other,Sequence) or len(self)!=len(other):return False
        if isinstance(other,Pages):return self.digest.digest()==other.digest.digest()
        return all(a==b for a,b in zip(self,other,strict=True))


def browse(volumes,window):
    """Page within each volume. Keep volume boundaries and stable tie breakers."""
    folder=window.folder
    if any(not c or '\0' in c for c in folder):raise SourceDenied('Invalid folder')
    term=window.term.casefold()
    skip=window.offset
    result=[]
    total=0
    for v in volumes:
        if folder and folder[0]!=v.id:continue
        if not folder and term in v.id.casefold():
            total+=1
            if skip:skip-=1
            elif len(result)<256:result.append(dict(path=[v.id],kind='volume',bytes=v.size))
        if not folder and not window.recursive:continue
        prefix=tuple(folder[1:])
        limit=256-len(result)
        if isinstance(v.entries,Pages):
            db=v.entries.db
            clauses=[]
            params=[]
            if prefix:
                start=key(prefix)
                clauses.append('path>=? AND path<?')
                params.extend((start+b'\0',start+b'\1'))
            if not window.recursive:
                clauses.append('depth=?')
                params.append(len(prefix)+1)
            if term:
                clauses.append('instr(fold_path(path,?),?)>0')
                params.extend((len(prefix),term))
            where=' WHERE '+' AND '.join(clauses) if clauses else ''
            count=db.execute('SELECT count(*) FROM items'+where,params).fetchone()[0]
            order={'name':'leaf(path),path','size':'bytes DESC,path','path':'path'}[window.sort]
            page=() if not limit or skip>=count else (
                v.entries.entry(row) for row in db.execute(
                    'SELECT * FROM items'+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',(*params,limit,skip)))
        else:
            local=[e for e in v.entries if len(e.path)>len(prefix) and e.path[:len(prefix)]==prefix
                and (window.recursive or len(e.path)==len(prefix)+1)
                and term in '/'.join(e.path[len(prefix):]).casefold()]
            local.sort(key=lambda e: (e.path[-1].casefold() if window.sort=='name'
                       else -e.size if window.sort=='size' else 0,e.path))
            count=len(local)
            page=local[skip:skip+limit]
        for e in page:
            result.append(dict(path=[v.id,*e.path],kind=e.kind,bytes=e.size,mtime_ns=e.mtime_ns))
        total+=count
        skip=max(0,skip-count)
    return dict(entries=result,total=total,offset=window.offset,inventory_revision=window.revision)


def stage_queue(conn,entries,issues):
    """Prepare a private table before taking the shared writer lock."""
    with tempfile.TemporaryDirectory(dir=private_storage()) as tmp:
        name=os.path.join(tmp,'admission')
        conn.execute("ATTACH DATABASE ? AS admission",(name,))
        conn.execute("PRAGMA admission.journal_mode=OFF")
        conn.execute("PRAGMA admission.synchronous=OFF")
        conn.execute("CREATE TABLE admission.queue(path TEXT PRIMARY KEY,kind,bytes,mtime,atime,status,detail) WITHOUT ROWID")
        conn.execute("CREATE TABLE admission.issues(path,severity,detail)")
        os.unlink(name)
    from .importer import encode
    conn.executemany("INSERT INTO admission.queue VALUES(?,?,?,?,?,?,?)",(
        (encode(e["path"]),e["kind"],e["bytes"],e["mtime_ns"],e["atime_ns"],e["status"],e["detail"]) for e in entries))
    conn.executemany("INSERT INTO admission.issues VALUES(?,?,?)",(
        (encode(e["path"]),e["severity"],e["detail"]) for e in issues))
    conn.commit()


class PlanRows:
    """Replay a preview for estimation and transactional queue admission."""
    def __init__(self):
        self.db=scratch()
        self.db.execute('CREATE TABLE plan(n INTEGER PRIMARY KEY,payload TEXT NOT NULL)')
        self.count=0

    def append(self,row):
        self.db.execute('INSERT INTO plan(payload) VALUES(?)',
                        (json.dumps(row,ensure_ascii=False,separators=(',',':')),))
        self.count+=1
        if self.count%8192==0 and space(private_storage())<=0:
            raise SourceDenied('Insufficient private space for import plan')

    def seal(self):
        self.db.commit()
        self.db.execute('PRAGMA query_only=ON')

    def __iter__(self):
        for row, in self.db.execute('SELECT payload FROM plan ORDER BY n'):
            yield json.loads(row)

    def first_page(self):
        import itertools
        rows=list(itertools.islice(self,256))
        if self.count>len(rows):
            rows.append(dict(path=[],severity='warning',detail=f'{self.count-len(rows)} additional issues. The full import record keeps each path.'))
        return rows

    def __len__(self):return self.count

    def __del__(self):
        if hasattr(self,'db'):self.db.close()
