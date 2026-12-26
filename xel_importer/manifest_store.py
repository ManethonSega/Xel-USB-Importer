"""Approved bounded Run 22.5 plan storage, not a source or destination grant.

Only trusted application code may supply live authorization and independently
verified identity/hash evidence. No filesystem operations, subprocesses or
HTTP endpoint are implemented here. A stored transition is not a copy result.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import sqlite3
import time

from .devices import SourceDenied
from .importer import portable_name, path_key
from .storage import StorageDenied

MAX_PAGE = 256
DIGEST = re.compile(r'[a-f0-9]{64}')
VOLUME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}')


def canonical(value):
    return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)


def checked_digest(value):
    if type(value) is not str or not DIGEST.fullmatch(value):
        raise SourceDenied('Invalid evidence digest')
    return value


def metadata(value):
    if value is None: return None
    if type(value) is not dict: raise SourceDenied('Expected structured metadata evidence')
    encoded=canonical(value)
    if len(encoded)>65536: raise SourceDenied('Metadata evidence exceeds bound')
    return encoded


def checked_identity(value):
    if (type(value) is not tuple or len(value)!=2 or
            any(type(n) is not int or not 0<=n<2**63 for n in value) or value[1]==0):
        raise SourceDenied('Exact stage/output identity required')
    return value


@dataclass(frozen=True)
class PlanEntry:
    volume: str
    raw_parts: tuple[bytes,...]
    destination: tuple[str,...] | None
    kind: str
    bytes: int
    mtime_ns: int | None = None
    atime_ns: int | None = None
    name_evidence: dict | None = None
    time_evidence: dict | None = None
    detail: str = ''
    source_stamp: tuple[int,...] | None = None

    def row(self):
        if (type(self.volume) is not str or not VOLUME.fullmatch(self.volume) or
                type(self.raw_parts) is not tuple or not 1<=len(self.raw_parts)<=512 or
                any(type(p) is not bytes or not 1<=len(p)<=255 or p in (b'.',b'..') or b'/' in p or b'\0' in p
                    for p in self.raw_parts) or
                self.kind not in ('file','dir','excluded') or
                type(self.bytes) is not int or not 0<=self.bytes<2**63 or
                (self.kind=='dir' and self.bytes!=0) or
                (self.kind=='excluded')!=(self.destination is None) or
                type(self.detail) is not str or len(self.detail)>1024 or
                any(t is not None and (type(t) is not int or not -2**63<=t<2**63) for t in (self.mtime_ns,self.atime_ns))):
            raise SourceDenied('Invalid plan entry')
        if self.destination is None: dest=key=None
        else:
            if type(self.destination) is not tuple or not 1<=len(self.destination)<=512:
                raise SourceDenied('Invalid destination components')
            try:
                for part in self.destination: portable_name(part,255)
            except (StorageDenied,UnicodeError,TypeError) as exc:raise SourceDenied('Unqualified destination name') from exc
            dest=canonical(self.destination);key=canonical(tuple(path_key(p) for p in self.destination))
        raw=canonical(tuple(p.hex() for p in self.raw_parts))
        try:
            # Also normalize names of excluded/unselected siblings. Trailing
            # spaces/dots can alias a portable Windows name.
            source_key=canonical(tuple(path_key(p.decode('utf-8','strict').rstrip(' .')) for p in self.raw_parts))
        except UnicodeError:source_key=None
        stamp=self.source_stamp
        if stamp is not None and (type(stamp) is not tuple or len(stamp)!=7
                or any(type(n) is not int or not -(2**63)<=n<2**64 for n in stamp)
                or min(stamp[0],stamp[1],stamp[2],stamp[5],stamp[6])<0 or stamp[1]==0):
            raise SourceDenied('Invalid observed source file identity')
        if any(len(p)>262144 for p in (raw,dest or '',key or '',source_key or '')):raise SourceDenied('Manifest path exceeds bound')
        return dict(volume=self.volume,raw_path=raw,dest_path=dest,dest_key=key,source_key=source_key,
                    source_stamp=canonical(stamp) if stamp is not None else None,kind=self.kind,
                    bytes=self.bytes,mtime_ns=self.mtime_ns,atime_ns=self.atime_ns,
                    name_evidence=metadata(self.name_evidence),time_evidence=metadata(self.time_evidence),
                    detail=self.detail,status='skipped' if self.kind=='excluded' else 'planned')


class ManifestStore:
    def __init__(self,db,user,job,revision,generation,scope,authorized):
        if (type(user) is not int or user<=0 or type(job) is not str or not 1<=len(job)<=128
                or type(revision) is not int or not 1<=revision<2**63 or not callable(authorized)):
            raise SourceDenied('Invalid manifest scope')
        self.db=db;self.user=user;self.job=job;self.rev=revision
        self.generation=checked_digest(generation);self.scope=checked_digest(scope)
        self.authorized=authorized

    def _authorize(self):
        if self.authorized() is not True:raise SourceDenied('Current manifest authorization required')

    def _job(self,conn):
        self._authorize()
        job=conn.execute("SELECT id FROM jobs WHERE id=? AND user_id=? AND operation='import'",
                         (self.job,self.user)).fetchone()
        if job is None:raise SourceDenied('Unknown or unauthorized import job')

    def _plan(self,conn,state=None):
        self._job(conn)
        row=conn.execute("SELECT * FROM import_plans WHERE job_id=? AND revision=? AND source_generation=? AND scope_digest=?",
                         (self.job,self.rev,self.generation,self.scope)).fetchone()
        if row is None or state is not None and row['state']!=state:
            raise SourceDenied('Stale manifest revision or state')
        return row

    def begin(self):
        with self.db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE');self._job(conn)
            seed=hashlib.sha256(canonical([self.job,self.rev,self.user,self.generation,self.scope]).encode()).hexdigest()
            try:conn.execute("INSERT INTO import_plans(job_id,revision,source_generation,scope_digest,state,created,rolling_digest) VALUES(?,?,?,?,'scanning',?,?)",
                             (self.job,self.rev,self.generation,self.scope,time.time(),seed))
            except sqlite3.IntegrityError as exc:raise SourceDenied('Manifest revision already exists') from exc
            self._authorize()

    def append(self,entries):
        if type(entries) not in (list,tuple) or not 1<=len(entries)<=MAX_PAGE or any(type(e) is not PlanEntry for e in entries):
            raise SourceDenied('Invalid or oversized inventory page')
        prepared=[entry.row() for entry in entries]
        with self.db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE');plan=self._plan(conn,'scanning')
            ordinal=plan['entry_count'];total=plan['logical_bytes'];rolling=checked_digest(plan['rolling_digest'])
            for row in prepared:
                ordinal+=1
                if row['kind']=='file':total+=row['bytes']
                if total>=2**63:raise SourceDenied('Manifest logical size exceeds supported range')
                values=dict(job_id=self.job,revision=self.rev,ordinal=ordinal,attempt=0,**row)
                try:conn.execute('INSERT INTO import_plan_entries('+','.join(values)+') VALUES('+','.join('?'*len(values))+')',tuple(values.values()))
                except sqlite3.IntegrityError as exc:raise SourceDenied('Duplicate, colliding or invalid manifest entry') from exc
                rolling=hashlib.sha256(bytes.fromhex(rolling)+canonical([ordinal,row]).encode()).hexdigest()
            self._authorize()
            conn.execute('UPDATE import_plans SET entry_count=?,logical_bytes=?,rolling_digest=? WHERE job_id=? AND revision=?',
                         (ordinal,total,rolling,self.job,self.rev))

    def page(self,after=0,limit=MAX_PAGE):
        if type(after) is not int or not 0<=after<2**63 or type(limit) is not int or not 1<=limit<=MAX_PAGE:
            raise SourceDenied('Invalid manifest cursor')
        with self.db.connect() as conn:
            conn.execute('BEGIN');plan=self._plan(conn)
            rows=conn.execute('SELECT * FROM import_plan_entries WHERE job_id=? AND revision=? AND ordinal>? ORDER BY ordinal LIMIT ?',
                              (self.job,self.rev,after,limit+1)).fetchall()
            self._authorize()
            return dict(count=plan['entry_count'],logical_bytes=plan['logical_bytes'],state=plan['state'],
                        entries=[dict(row) for row in rows[:limit]],next=rows[limit-1]['ordinal'] if len(rows)>limit else None)

    def published_parents(self,volume,parts):
        """Return exact acknowledged directory identities for a path chain.

        A portable name or matching contents alone cannot prove a previously
        published parent is still the same directory. Lookup is exact and
        uses the indexed sealed destination path, under current authorization.
        """
        if (type(volume) is not str or not VOLUME.fullmatch(volume)
                or type(parts) is not tuple or len(parts)>511):
            raise SourceDenied('Invalid published parent path')
        for part in parts:portable_name(part,255)
        with self.db.connect() as conn:
            conn.execute('BEGIN');self._plan(conn,'sealed')
            result=[]
            for depth in range(1,len(parts)+1):
                row=conn.execute("""SELECT volume,kind,status,output_dev,output_ino
                    FROM import_plan_entries WHERE job_id=? AND revision=? AND dest_path=?""",
                    (self.job,self.rev,canonical((volume,*parts[:depth])))).fetchone()
                if row is None or (row['volume'],row['kind'],row['status'])!=(volume,'dir','published'):
                    raise SourceDenied('Published parent acknowledgement missing')
                result.append(checked_identity((row['output_dev'],row['output_ino'])))
            self._authorize()
            return tuple(result)

    def seal(self,expected_count,expected_bytes):
        if type(expected_count) is not int or type(expected_bytes) is not int or expected_count<0 or expected_bytes<0:
            raise SourceDenied('Explicit inventory totals required')
        with self.db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE');plan=self._plan(conn,'scanning')
            if (plan['entry_count'],plan['logical_bytes'])!=(expected_count,expected_bytes):
                raise SourceDenied('Manifest totals differ; inventory incomplete')
            # A selected entry may collide with an excluded/unselected
            # sibling on the destination. Do not lose that evidence by
            # checking only destination keys of the selected rows.
            collision=conn.execute("""SELECT 1 FROM import_plan_entries a
                JOIN import_plan_entries b ON a.job_id=b.job_id AND a.revision=b.revision
                    AND a.volume=b.volume AND a.source_key=b.source_key AND a.ordinal!=b.ordinal
                WHERE a.job_id=? AND a.revision=? AND a.kind!='excluded' LIMIT 1""",
                (self.job,self.rev)).fetchone()
            if collision:raise SourceDenied('Selected source name conflicts with another observed source entry')
            digest=checked_digest(plan['rolling_digest'])
            self._authorize()
            conn.execute("UPDATE import_plans SET state='sealed',manifest_digest=? WHERE job_id=? AND revision=?",
                         (digest,self.job,self.rev))
            return digest

    def stage_batch(self,items,*,complete):
        """One atomic staging checkpoint per bounded private rsync batch.

        Each tuple is (ordinal, expected attempt, observed stage identity).
        Authorization rechecks the live filesystem. No staged file writes,
        payload hashing or publication occur in this transaction.
        The claim commits before launch. The receipt commits only after the
        independent stage walk. Any mismatch rolls the whole checkpoint back.
        """
        if (type(complete) is not bool or type(items) is not tuple
                or not 1<=len(items)<=MAX_PAGE):
            raise SourceDenied('Invalid staging checkpoint')
        previous=0
        updates=[]
        for item in items:
            if type(item) is not tuple or len(item)!=3:
                raise SourceDenied('Invalid staging entry')
            ordinal,attempt,observed=item
            if (type(ordinal) is not int or not previous<ordinal<2**63
                    or type(attempt) is not int or not 0<=attempt<2**63
                    or (not complete and (observed is not None or attempt==2**63-1))
                    or (complete and not attempt)):
                raise SourceDenied('Invalid staging ordinal, attempt or evidence')
            previous=ordinal
            key=(self.job,self.rev,ordinal,attempt)
            updates.append((*checked_identity(observed),*key) if complete else key)
        assignment=("status='staged',stage_dev=?,stage_ino=?" if complete
                    else "status='transferring',attempt=attempt+1")
        prior="transferring" if complete else "planned"
        with self.db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            self._plan(conn,'sealed')
            try:
                changed=conn.executemany("UPDATE import_plan_entries SET "+assignment+
                    " WHERE job_id=? AND revision=? AND ordinal=? AND attempt=? AND status=?"
                    " AND kind IN ('file','dir') AND stage_dev IS NULL AND stage_ino IS NULL",
                    [(*update,prior) for update in updates])
            except sqlite3.IntegrityError as exc:
                raise SourceDenied('Invalid staging evidence') from exc
            if changed.rowcount!=len(items):
                raise SourceDenied('Stale staging checkpoint')
            self._authorize()

    def advance(self,ordinal,expected,next_state,attempt,*,stage=None,hashes=None,output=None):
        transitions={'planned':'transferring','transferring':'staged','staged':'verified','verified':'publishing','publishing':'published'}
        if (type(ordinal) is not int or ordinal<=0 or type(attempt) is not int or attempt<0 or
                transitions.get(expected)!=next_state or
                (stage is not None)!=(next_state=='staged') or
                hashes is not None and next_state!='verified' or
                (output is not None)!=(next_state=='published')):
            raise SourceDenied('Invalid manifest state transition')
        with self.db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE');self._plan(conn,'sealed')
            row=conn.execute('SELECT kind,status,attempt,stage_dev,stage_ino FROM import_plan_entries WHERE job_id=? AND revision=? AND ordinal=?',
                             (self.job,self.rev,ordinal)).fetchone()
            if row is None or row['status']!=expected or row['attempt']!=attempt:
                raise SourceDenied('Stale manifest state or attempt')
            fields={'status':next_state}
            if next_state=='transferring':fields['attempt']=attempt+1
            if stage is not None:fields['stage_dev'],fields['stage_ino']=checked_identity(stage)
            if next_state=='verified':
                if row['kind']=='file':
                    if type(hashes) is not tuple or len(hashes)!=2 or checked_digest(hashes[0])!=checked_digest(hashes[1]):
                        raise SourceDenied('Independent source/stage hashes must match')
                    fields['source_sha256'],fields['staged_sha256']=hashes
                elif hashes is not None:raise SourceDenied('Unexpected nonfile hash')
            if output is not None:
                exact=checked_identity(output)
                if row['kind']=='file' and exact!=(row['stage_dev'],row['stage_ino']):
                    raise SourceDenied('Published file must retain verified stage identity')
                fields['output_dev'],fields['output_ino']=exact
            self._authorize()
            try:
                result=conn.execute('UPDATE import_plan_entries SET '+','.join(k+'=?' for k in fields)+
                                    ' WHERE job_id=? AND revision=? AND ordinal=? AND status=? AND attempt=?',
                                    (*fields.values(),self.job,self.rev,ordinal,expected,attempt))
            except sqlite3.IntegrityError as exc:raise SourceDenied('Invalid persisted state evidence') from exc
            if result.rowcount!=1:raise SourceDenied('Concurrent manifest transition')
            return fields.get('attempt',attempt)


def publication_progress(conn,user,job):
    """Report durable publication only. The caller separately enforces root access."""
    row=conn.execute("""SELECT MAX(p.revision) AS revision,COUNT(e.ordinal) AS files,
        COUNT(CASE WHEN e.status='published' THEN 1 END) AS published,
        COALESCE(SUM(CASE WHEN e.status='published' THEN e.bytes ELSE 0 END),0) AS bytes,
        COUNT(CASE WHEN e.status IN ('staged','verified','publishing') THEN 1 END) AS pending
        FROM import_plans p JOIN jobs j ON j.id=p.job_id
        LEFT JOIN import_plan_entries e ON e.job_id=p.job_id AND e.revision=p.revision AND e.kind='file'
        WHERE j.user_id=? AND j.id=? AND j.operation='import' AND p.state='sealed'
        AND (p.source_generation,p.scope_digest)=(SELECT source_generation,scope_digest
            FROM import_plans WHERE job_id=j.id ORDER BY revision DESC LIMIT 1)
        GROUP BY p.job_id""",(user,job)).fetchone()
    return dict(row) if row is not None else None
