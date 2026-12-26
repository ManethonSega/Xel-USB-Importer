"""Private, durable v2 root journal primitive, not a host integration.

The future host broker supplies the trusted fixed directory and a verified
manager release acknowledgement. Nothing here opens media, grants a device,
acknowledges a process directly or trusts a browser-provided receipt.
"""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import uuid

from .devices import SourceDenied
from .dplus_generations import GenerationBinding, GenerationJournal, SLOTS
from .dplus_hotplug import current_boot_id, removal_request, DIGEST

JOURNAL='generations.json'
LOCK='generations.lock'
SUPERVISOR='supervisor.json'
RECEIPTS='issued.json'
CLEAN_BOOT='clean-boot.json'
MAX_BYTES=2*1024*1024
MAX_RETIRED=8192


class ObservationRefused(SourceDenied):
    """One host candidate was denied before mutation of the trusted journal."""


def unique_pairs(items):
    result={}
    for key,value in items:
        if key in result:raise SourceDenied('Duplicate journal field')
        result[key]=value
    return result


def release_key(job,operator,digest):
    if (type(job) is not str or type(operator) is not int or operator<=0
            or type(digest) is not str or not DIGEST.fullmatch(digest)):
        raise SourceDenied('Invalid transfer identity')
    return hashlib.sha256(json.dumps([job,operator,digest]).encode()).hexdigest()


class JournalStore:
    def _releases(self,fd):
        try:items=json.loads(self._private_bytes(fd,'released.json',MAX_BYTES))
        except FileNotFoundError:return []
        except (ValueError,RecursionError) as exc:raise SourceDenied('Invalid release history') from exc
        if (type(items) is not list or len(items)>MAX_RETIRED or
                any(type(k) is not str or not DIGEST.fullmatch(k) for k in items)):
            raise SourceDenied('Invalid release history')
        return items

    def released(self,key):
        if type(key) is not str or not DIGEST.fullmatch(key):raise SourceDenied('Invalid release key')
        with self._locked() as fd:return key in self._releases(fd)

    def record_release(self,key):
        if type(key) is not str or not DIGEST.fullmatch(key):raise SourceDenied('Invalid release key')
        with self._locked() as fd:
            prior=self._releases(fd)
            if key not in prior:
                self._replace(fd,'released.json',json.dumps((prior+[key])[-MAX_RETIRED:]).encode())


    def __init__(self,root,*,expected_uid=0):
        self.root=Path(root)
        self.uid=expected_uid

    @contextlib.contextmanager
    def _locked(self,*,initialize=False):
        fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        lock=None
        try:
            st=os.fstat(fd)
            if not stat.S_ISDIR(st.st_mode) or st.st_uid!=self.uid or st.st_mode&0o077:
                raise SourceDenied('Journal directory not private')
            # Only explicit initialization of an empty private directory
            # may create the lock. A lost lock or journal on restart is an
            # unknown reservation, not implicitly a new empty journal.
            if initialize and os.listdir(fd):
                raise SourceDenied('Generation journal already initialized or directory not empty')
            flags=os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
            if initialize:flags|=os.O_CREAT|os.O_EXCL
            lock=os.open(LOCK,flags,0o600,dir_fd=fd)
            info=os.fstat(lock)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=self.uid or info.st_nlink!=1 or info.st_mode&0o077:
                raise SourceDenied('Invalid journal lock')
            fcntl.flock(lock,fcntl.LOCK_EX)
            if initialize:os.fsync(fd)
            yield fd
        finally:
            if lock is not None:os.close(lock)
            os.close(fd)

    def _read(self,fd):
        boot=current_boot_id()
        try:source=os.open(JOURNAL,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=fd)
        except FileNotFoundError as exc:raise SourceDenied('Missing initialized generation journal') from exc
        try:
            info=os.fstat(source)
            if not stat.S_ISREG(info.st_mode) or info.st_uid!=self.uid or info.st_nlink!=1 or info.st_mode&0o077 or info.st_size>MAX_BYTES:
                raise SourceDenied('Untrusted journal file')
            with os.fdopen(source,'rb',closefd=False) as handle: raw=handle.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise SourceDenied('Journal exceeds read bound')
            try:
                row=json.loads(raw,object_pairs_hook=unique_pairs)
                if type(row) is not dict or set(row)!={'version','boot_id','entries','retired'}:
                    raise ValueError('Durable retirement state required')
                retired=row.pop('retired')
                journal=GenerationJournal.parse(row,current_boot=boot)
                if len(raw)+3*sum(b.request.action=='add' for b in journal.entries)>MAX_BYTES:
                    raise ValueError('Insufficient journal removal headroom')
                return journal,self._retired(journal,retired)
            except (ValueError,TypeError,RecursionError) as exc:raise SourceDenied('Invalid or stale generation journal') from exc
        finally:os.close(source)

    @staticmethod
    def _row(journal):
        return {'version':2,'boot_id':journal.boot_id,'entries':[
            {'slot':b.slot,'request':b.request.row()} for b in journal.entries]}

    @staticmethod
    def _retired(journal,values):
        if (type(values) is not list or len(values)>MAX_RETIRED
                or any(type(v) is not str or not DIGEST.fullmatch(v) for v in values)
                or len(set(values))!=len(values)
                or len(values)+len(journal.entries)>MAX_RETIRED
                or any(b.request.generation in values for b in journal.entries)):
            raise ValueError('Invalid or conflicting retired generations')
        return frozenset(values)

    def _write(self,fd,journal,retired):
        row=self._row(journal)
        try:
            checked=GenerationJournal.parse(row,current_boot=current_boot_id())
            row=self._row(checked)
            row['retired']=sorted(self._retired(checked,sorted(retired)))
        except (ValueError,TypeError) as exc:raise SourceDenied('Conflicting generation journal') from exc
        raw=(json.dumps(row,sort_keys=True,separators=(',',':'))+'\n').encode()
        # Reserve enough bytes for every add -> remove transition. A full
        # ledger must never strand a holder just because its removal is longer.
        if len(raw)+3*sum(b.request.action=='add' for b in checked.entries)>MAX_BYTES:
            raise SourceDenied('Journal exceeds write or removal headroom bound')
        self._replace(fd,JOURNAL,raw)

    @staticmethod
    def _replace(fd,target,raw):
        name='.journal-'+uuid.uuid4().hex
        out=os.open(name,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
        try:
            with os.fdopen(out,'wb',closefd=False) as handle:
                handle.write(raw);handle.flush();os.fsync(out)
            os.replace(name,target,src_dir_fd=fd,dst_dir_fd=fd)
            os.fsync(fd)
        finally:
            os.close(out)
            try:os.unlink(name,dir_fd=fd)
            except FileNotFoundError:pass

    def initialize(self):
        """One-time trusted setup only. Never repair missing/corrupt state."""
        with self._locked(initialize=True) as fd:
            self._replace(fd,RECEIPTS,b'[]\n')
            self._replace(fd,SUPERVISOR,b'{"version":1,"enabled":false,"held":{}}\n')
            self._write(fd,GenerationJournal(current_boot_id(),()),frozenset())

    def load(self):
        with self._locked() as fd:return self._read(fd)[0]

    def _private_bytes(self,fd,name,limit):
        src=os.open(name,os.O_NOFOLLOW|os.O_NONBLOCK|os.O_RDONLY|os.O_CLOEXEC,dir_fd=fd)
        with os.fdopen(src,'rb') as handle:
            info=os.fstat(src)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=self.uid or info.st_nlink!=1
                    or info.st_mode&0o077 or info.st_size>limit):
                raise SourceDenied('Untrusted D+ restart record')
            data=handle.read(limit+1)
            if len(data)>limit:raise SourceDenied('Oversized D+ restart record')
            return data

    def _clean_snapshot(self,fd):
        # Only an empty, already released journal can cross a boot boundary.
        # Bind the preference and both anti-replay ledgers byte for byte.
        raw=self._private_bytes(fd,JOURNAL,MAX_BYTES)
        control=self._private_bytes(fd,SUPERVISOR,8192)
        history=self._private_bytes(fd,RECEIPTS,MAX_BYTES)
        try:
            row=json.loads(raw,object_pairs_hook=unique_pairs)
            if type(row) is not dict or type(row.get('version')) is not int or row.get('entries')!=[]:
                raise ValueError('Unreleased generation')
            retired=row.pop('retired')
            prior=GenerationJournal.parse(row,current_boot=row['boot_id'])
            retired=self._retired(prior,retired)
            status=json.loads(control,object_pairs_hook=unique_pairs)
            if (type(status) is not dict or set(status)!={'version','enabled','held'}
                    or type(status['version']) is not int or status['version']!=1
                    or type(status['enabled']) is not bool or status['held']!={}):
                raise ValueError('Supervisor is not idle')
            issued=json.loads(history)
            if (type(issued) is not list or len(issued)%3 or len(issued)>3*MAX_RETIRED
                    or any(type(t) is not str or not DIGEST.fullmatch(t) for t in issued)
                    or len(issued)!=len(set(issued))):
                raise ValueError('Invalid review history')
        except (ValueError,TypeError,KeyError,RecursionError) as exc:
            raise SourceDenied('Unconfirmed D+ shutdown') from exc
        hashes=[hashlib.sha256(data).hexdigest() for data in (raw,control,history)]
        return json.dumps(hashes).encode(),prior.boot_id,retired,status['enabled']

    def _supervisor_boundary(self,root,*,closing=None):
        """Under the exclusive supervisor lock, consume or record one clean exit."""
        with self._locked() as fd:
            if not os.path.samestat(os.fstat(root),os.fstat(fd)):
                raise SourceDenied('Replaced D+ supervisor root')
            if closing is not None:
                if self._read(fd)[0].entries:return
                seal,boot,_,enabled=self._clean_snapshot(fd)
                if enabled is not closing or boot!=current_boot_id():
                    raise SourceDenied('Changed D+ shutdown state')
                self._replace(fd,CLEAN_BOOT,seal)
                return
            try:seal=self._private_bytes(fd,CLEAN_BOOT,512)
            except FileNotFoundError:return
            if seal==b'null':return
            # A normal same-boot attach between sessions can legitimately
            # change the journal. Ordinary validation still applies to it.
            try:self._read(fd)
            except SourceDenied:
                observed,boot,retired,_=self._clean_snapshot(fd)
                current=current_boot_id()
                if boot==current or observed!=seal:
                    raise SourceDenied('Stale or changed D+ clean-exit evidence')
                self._write(fd,GenerationJournal(current,()),retired)
            # Invalidate before any supervisor action. A crash during handoff
            # cannot replay the previous boot's grants or manufacture release.
            self._replace(fd,CLEAN_BOOT,b'null')

    def issue_review(self,binding,review):
        # Consume all three identifiers together before a new helper ever
        # opens its socket. A failed launch requires fresh approval as well.
        from .dplus_profile import DeploymentReview
        if (type(binding) is not GenerationBinding or type(review) is not DeploymentReview
                or binding.request!=review.request or binding.request.action!='add'
                or not review.import_review or review.image_review):
            raise SourceDenied('Invalid D+ review binding')
        tokens={hashlib.sha256(token.encode()).hexdigest()
                for token in (review.epoch,*review.import_review[1:])}
        if len(tokens)!=3:raise SourceDenied('Distinct D+ review identifiers required')
        with self._locked() as fd:
            if binding not in self._read(fd)[0].entries:raise SourceDenied('Unobserved D+ generation')
            try:
                src=os.open(RECEIPTS,os.O_NOFOLLOW|os.O_NONBLOCK|os.O_RDONLY|os.O_CLOEXEC,dir_fd=fd)
                with os.fdopen(src,'rb') as handle:
                    st=os.fstat(src)
                    if (not stat.S_ISREG(st.st_mode) or st.st_uid!=self.uid or st.st_nlink!=1
                            or st.st_size>MAX_BYTES or st.st_mode&0o077):
                        raise SourceDenied('Untrusted D+ issuance history')
                    data=handle.read(MAX_BYTES+1)
                issued=json.loads(data)
                if (len(data)>MAX_BYTES or type(issued) is not list or len(issued)%3
                        or len(issued)+3>3*MAX_RETIRED or any(type(t) is not str or not DIGEST.fullmatch(t) for t in issued)
                        or len(issued)!=len(set(issued)) or not tokens.isdisjoint(issued)):
                    raise SourceDenied('Invalid, exhausted or reused D+ review')
            except (OSError,ValueError,TypeError,RecursionError) as exc:
                raise SourceDenied('Missing or unreadable D+ issuance history') from exc
            self._replace(fd,RECEIPTS,json.dumps(issued+sorted(tokens)).encode())

    def attach(self,policy,observation):
        """Allocate once per validated host generation, including concurrent events."""
        from .dplus_hotplug import admit
        request,_=admit(policy,observation)
        with self._locked() as fd:
            prior,retired=self._read(fd)
            if request.generation in retired:
                raise ObservationRefused('Retired host generation')
            for entry in prior.entries:
                if entry.request==request:return entry
                if entry.request.host_name==request.host_name:
                    raise ObservationRefused('Host name awaiting exact release')
            used={entry.slot for entry in prior.entries}
            slot=next((n for n in range(SLOTS) if n not in used),None)
            if slot is None:raise ObservationRefused('No free generation slot')
            binding=GenerationBinding(slot,request)
            self._write(fd,GenerationJournal(prior.boot_id,(*prior.entries,binding)),retired)
            return binding

    def reserve(self,binding):
        if type(binding) is not GenerationBinding or binding.request.action!='add':
            raise SourceDenied('Expected validated addition')
        with self._locked() as fd:
            prior,retired=self._read(fd)
            if binding.request.generation in retired:
                raise SourceDenied('Acknowledged generation cannot be reserved again')
            for entry in prior.entries:
                if entry==binding:return
                if entry.slot==binding.slot:raise SourceDenied('Generation slot occupied until exact release')
            if len(retired)+len(prior.entries)>=MAX_RETIRED:
                raise SourceDenied('Retirement ledger full; independent reconciliation required')
            self._write(fd,GenerationJournal(prior.boot_id,(*prior.entries,binding)),retired)

    @staticmethod
    def _identity(slot,generation):
        if type(slot) is not int or not 0<=slot<SLOTS or type(generation) is not str or not DIGEST.fullmatch(generation):
            raise SourceDenied('Invalid release generation identity')

    def remove(self,slot,generation):
        self._identity(slot,generation)
        with self._locked() as fd:
            prior,retired=self._read(fd);entries=[]
            matched=False
            for binding in prior.entries:
                if binding.slot==slot and binding.request.generation==generation:
                    matched=True
                    if binding.request.action=='add':
                        binding=GenerationBinding(slot,removal_request(binding.request,binding.request.host_name))
                entries.append(binding)
            if not matched:raise SourceDenied('Removal does not match generation')
            self._write(fd,GenerationJournal(prior.boot_id,tuple(entries)),retired)

    def acknowledge(self,slot,generation,boot):
        """Apply an independently confirmed exact teardown receipt, not a grant."""
        self._identity(slot,generation)
        with self._locked() as fd:
            prior,retired=self._read(fd)
            if boot!=prior.boot_id:raise SourceDenied('Stale release acknowledgement')
            entries=tuple(b for b in prior.entries if not
                          (b.slot==slot and b.request.generation==generation and b.request.action=='remove'))
            if len(entries)!=len(prior.entries)-1:raise SourceDenied('Unconfirmed or mismatched release')
            self._write(fd,GenerationJournal(prior.boot_id,entries),retired|{generation})
