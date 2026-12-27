"""Independent, root-owned disposable C deployment review.

The browser cannot create a profile, choose a raw device, or issue receipts.
A single review binds both preflight and import to the independent authority
epoch and observation, operator and exact destination. No production enablement.
"""
from dataclasses import dataclass
import ctypes
import json
import os
from pathlib import Path
import re
import select
import signal
import stat
import subprocess
import sys
import threading
import time
from .active_transfer import active as running_review, scanning

from . import storage
from .c_authority import CID, TOKEN, Destination, Ticket, SOCKET, _command, admin_status, record_token, trusted_json
from .devices import SourceDenied

PROFILE = Path('/etc/xel-importer/c-review/profile.json')


PROFILE_PATHS = (PROFILE, PROFILE.with_name('profile-2.json'))


def _identity(value):
    if (type(value) is not list or len(value)!=2 or any(type(n) is not int or not 0<=n<2**63 for n in value)
            or not value[1]):
        raise ValueError('Exact destination identity required')
    return tuple(value)


def _parent(root,parts,root_identity,parent):
    """Check the exact CIFS mount and parent as the caller's OS identity."""
    def walk():
        fd=storage.absolute_directory(root['path'])
        try:
            storage.validate_root(fd,root)
            st=os.fstat(fd)
            if (st.st_dev,st.st_ino)!=root_identity:
                raise SourceDenied('Independent destination root changed')
            mid=storage.mount_id(fd)
            for part in parts:
                child=os.open(storage.component(part),storage.DIR_FLAGS,dir_fd=fd)
                os.close(fd);fd=child
                if storage.mount_id(fd)!=mid:raise SourceDenied('Nested destination mount denied')
            # With no descendants fd is still the exact root checked above.
            if parts:st=os.fstat(fd)
            if (st.st_dev,st.st_ino)!=parent:raise SourceDenied('Independent destination parent changed')
            if not os.access(f'/proc/self/fd/{fd}',os.W_OK|os.X_OK,effective_ids=True):
                raise SourceDenied('Independent destination access denied')
            return parent,mid
        finally:os.close(fd)
    first=walk()
    # Detect a changed named destination, not merely an old pinned descriptor.
    # This is not an atomic namespace lock: the SMB server must confine writes.
    if walk()!=first:raise SourceDenied('Independent destination mount changed')
    return first


@dataclass(frozen=True)
class CDeploymentReview:
    epoch: str
    observation: str
    operator: int
    expires: float
    root: str
    root_path: str
    source: str
    root_identity: tuple
    parts: tuple
    parent: tuple
    name: str
    preflight: str
    job: str
    recovery_folder: str | None = None

    @classmethod
    def parse(cls,row):
        fields={'version','purpose','epoch','observation','operator','expires','root','root_path','source',
                'root_identity','parts','parent','name','preflight','job'}
        if (type(row) is not dict or set(row) not in (fields,fields|{'recovery_folder'}) or type(row['version']) is not int
                or row['version']!=1 or row['purpose']!='disposable-c-browser'):
            raise ValueError('Invalid disposable C profile')
        epoch,observation,operator,expires,root,path,source,parts,preflight,job=(
            row[k] for k in ('epoch','observation','operator','expires','root','root_path','source',
                             'parts','preflight','job'))
        if (not isinstance(epoch,str) or not CID.fullmatch(epoch)
                or not isinstance(observation,str) or not re.fullmatch(r'[0-9a-f]{64}',observation)
                or type(operator) is not int or not 0<operator<2**31
                or type(expires) not in (int,float) or not 0<expires<=time.time()+900
                or type(parts) is not list or len(parts)>512
                or any(not isinstance(j,str) or not TOKEN.fullmatch(j) for j in (preflight,job))
                or preflight==job):
            raise ValueError('Malformed or expired C review')
        Destination.parse({'id':root,'path':path,'source':source,'operators':[operator]})
        result=cls(epoch,observation,operator,float(expires),root,path,source,_identity(row['root_identity']),
                   tuple(storage.component(part) for part in parts),_identity(row['parent']),
                   storage.component(row['name']),preflight,job,
                   storage.component(row['recovery_folder']) if 'recovery_folder' in row else None)
        if result.recovery_folder and result.name.casefold()==result.recovery_folder.casefold():
            raise ValueError('Recovery must use a separate folder')
        if time.time()>=expires and not running_review(result):raise ValueError('Expired C review')
        return result

    @classmethod
    def load(cls):
        return cls.parse(trusted_json(PROFILE))

    @classmethod
    def available(cls):
        # Independent aliases, so a reconnect cannot replace another drive's
        # active receipt. Each alias has the original root ownership checks.
        profiles=[]
        for i,path in enumerate(PROFILE_PATHS):
            try:
                profile=cls.load() if i==0 else cls.parse(trusted_json(path))
            except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):
                continue
            profiles.append(profile)
        outputs=[(p.parent,n.casefold()) for p in profiles for n in (p.name,p.recovery_folder) if n]
        if (len({p.epoch for p in profiles})!=len(profiles)
                or len({p.observation for p in profiles})!=len(profiles)
                or len(set(outputs))!=len(outputs)
                or len({t for p in profiles for t in (p.preflight,p.job)})!=2*len(profiles)
                or len({p.operator for p in profiles})>1):
            raise SourceDenied('Conflicting guest source reviews')
        return tuple(profiles)

    def ticket(self,cid,job,operator,root,observation):
        if ((cid,operator,root,observation)!=(self.epoch,self.operator,self.root,self.observation)
                or job not in (self.preflight,self.job)):
            raise SourceDenied('Exact independent C review required')
        return Ticket.parse(dict(connection=cid,job=job,operator=operator,destination=root,expires=self.expires),time.time())

    def configured(self,root):
        return ((root.id,root.path,root.source)==(self.root,self.root_path,self.source)
                and self.operator in root.operators)

    def authority_current(self):
        try:
            status=admin_status()
            if status.get('state')!='disposable-qualification' or status.get('qualified') is not False:return False
            matches=[r for r in status['sources'] if r.get('observation')==self.observation and r.get('read_only') is True]
            return len(matches)==1 and matches[0].get('connection')==self.epoch
        except (OSError,ValueError,TypeError,KeyError,AttributeError,SourceDenied):return False

    def parent_pin(self,db):
        with db.connect() as conn:
            row=conn.execute('SELECT * FROM roots WHERE id=?',(self.root,)).fetchone()
        if row is None or (row['kind'],row['path'],row['source'])!=('cifs',self.root_path,self.source):
            raise SourceDenied('Independent CIFS destination differs from registered root')
        return _parent(row,self.parts,self.root_identity,self.parent)

    def compose(self,db,adapter):
        from .reviewed_import import ReviewedImportAdapter
        with adapter.lock:
            adapter._refresh()
            matches=[(c,r) for c,r in adapter.active.values() if r.eligible and r.read_only
                     and r.reason=='TARGET_QUALIFICATION_REQUIRED' and record_token(r)==self.observation]
            if len(matches)!=1 or not self.authority_current():
                raise SourceDenied('Exact independent C observation unavailable')
            source,record=matches[0]
            pin=self.parent_pin(db)
        revoked=threading.Event()
        def current(r):
            if revoked.is_set():return False
            try:
                if (time.time()>=self.expires and not running_review(self)) or self not in self.available():
                    revoked.set();return False
                with adapter.lock:
                    adapter._refresh()
                    valid=adapter.active.get(source.id)==(source,r) and r==record
                if not valid:revoked.set()
                return valid
            except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):
                revoked.set();return False
        return ReviewedImportAdapter(db,record,source,self.operator,self.root,self.parts,self.name,
            self.preflight,self.job,socket_path=SOCKET,authority_uid=0,source_current=current,
            require_expiring_intent=True,parent_pin=pin,c_deployment_review=self)


def guest_routes(db,adapter,previous,revoked):
    """Retain the exact preflight object when its neighbour comes or goes."""
    from .reviewed_import import ReviewedImports
    from .importer import ImportDenied
    old=previous.routes.values() if isinstance(previous,ReviewedImports) else ([previous] if previous else [])
    by_review={a.c_deployment_review:a for a in old}
    try:
        current=tuple(p for p in CDeploymentReview.available() if p.authority_current())
    except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):
        current=()
    for profile in by_review:
        if profile not in current:revoked.update((profile.preflight,profile.job))
    routes=[]
    for profile in current:
        if len(revoked)>=512 or {profile.preflight,profile.job}&revoked:continue
        try:routes.append(by_review.get(profile) or profile.compose(db,adapter))
        except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied,ImportDenied):
            continue
    if not routes:return None
    return routes[0] if len(routes)==1 else ReviewedImports(routes)


def checked_destination(review,root,uid,gid):
    if not review.configured(root):return False
    payload=json.dumps(dict(path=root.path,source=root.source,parts=review.parts,
                            root_identity=review.root_identity,parent=review.parent))
    result=_command([sys.executable,'-m','xel_importer.c_profile','check-destination'],
                    input=payload,user=uid,group=gid,extra_groups=[])
    return result.returncode==0


class ScopedWriterChecker:
    """One immutable scope, capability-free child, and a fresh check per request.

    No raw or destination FD, credentials, or caller-selected command is
    passed. A lost or late response permanently fails this checker.
    """
    def __init__(self,review,root,uid,gid):
        if not review.configured(root) or uid<=0 or gid<=0:
            raise SourceDenied('Independent unprivileged writer required')
        payload=json.dumps(dict(path=root.path,source=root.source,parts=review.parts,
                                   root_identity=review.root_identity,parent=review.parent))
        if len(payload)>32768:raise SourceDenied('Oversized destination scope')
        self.process=subprocess.Popen([sys.executable,'-m','xel_importer.c_profile',
            'check-destination-loop',str(uid),str(gid),str(os.getpid()),payload],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            close_fds=True,user=uid,group=gid,extra_groups=[])
        self.closed=False;self.failed=False

    def check(self):
        if self.closed or self.failed:return False
        p=self.process
        try:
            if p.poll() is None and os.write(p.stdin.fileno(),b'?')==1:
                if select.select([p.stdout],[],[],3)[0]:
                    if os.read(p.stdout.fileno(),1)==b'1' and p.poll() is None:return True
        except (OSError,ValueError):pass
        self.failed=True
        return False

    def close(self):
        if self.closed:return
        self.failed=True
        p=self.process
        try:
            if not p.stdin.closed:p.stdin.close()
            try:p.wait(timeout=1)
            except subprocess.TimeoutExpired:
                p.kill();p.wait(timeout=3)
            # Do not mark the checker released until child exit is confirmed.
            self.closed=True
        finally:
            if not p.stdout.closed:p.stdout.close()


def _check_destination_payload(data):
    if len(data)>32768:raise SourceDenied('Oversized destination scope')
    row=json.loads(data)
    if set(row)!={'path','source','parts','root_identity','parent'}:raise SourceDenied('Invalid destination scope')
    _parent({'kind':'cifs','path':row['path'],'source':row['source']},tuple(row['parts']),
            _identity(row['root_identity']),_identity(row['parent']))


@dataclass(frozen=True)
class CMountedLayout:
    """Optional disposable guest launcher. No paths come from the web peer."""
    state: Path
    private: Path
    writer: tuple
    pins: tuple
    automatic: bool=False

    @staticmethod
    def identities(state,private,uid):
        pins=[]
        for path,owner in ((state,uid),(private,0)):
            for parent in path.parents:
                st=parent.lstat()
                if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
                    raise SourceDenied('Untrusted C deployment ancestor')
            st=path.lstat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid!=owner or stat.S_IMODE(st.st_mode)!=0o700:
                raise SourceDenied('Private C deployment directory required')
            pins.append((st.st_dev,st.st_ino))
        if pins[0]==pins[1]:raise SourceDenied('Separate C deployment directories required')
        return tuple(pins)

    @classmethod
    def load(cls,config,profile_mode):
        auto=os.environ.get('XEL_C_DISPOSABLE_MOUNT_STATE')
        value=os.environ.get('XEL_C_DISPOSABLE_EXT4_STATE')
        if auto is not None:
            if value is not None:raise SourceDenied('Ambiguous C deployment mode')
            value=auto
        if value is None:return None
        state=Path(value)
        if (not profile_mode or not state.is_absolute() or '..' in state.parts
                or str(state)!=value or min(config.peer_uid,config.peer_gid)<=0):
            raise SourceDenied('Explicit private C deployment and profile required')
        private=SOCKET.parent/'mounts'
        pins=cls.identities(state,private,config.peer_uid)
        return cls(state,private,(config.peer_uid,config.peer_gid),pins,auto is not None)

    def verify(self):
        if self.identities(self.state,self.private,self.writer[0])!=self.pins:
            raise SourceDenied('C deployment directory changed')

    def reviewed_worker(self,broker,claim,record,native):
        if type(broker) is not CDeploymentGrantBroker or self.writer!=(broker.config.peer_uid,broker.config.peer_gid):
            raise SourceDenied('Independent C deployment broker required')
        self.verify()
        with broker.lock:
            if broker.checks(claim)!=(True,True):raise SourceDenied('Independent C receipt revoked')
            _,review=broker.issued[claim.job]
            if review.observation!=record_token(record):raise SourceDenied('C observation changed')
            if claim.job==review.preflight:return native
            if (claim.job!=review.job or len(record.partitions)>128*int(self.automatic) or not record.eligible or not record.read_only
                    or broker.issued.get(review.preflight,(None,None))[1]!=review):
                raise SourceDenied('Reviewed whole-volume C import required')
        from .mount_worker import MountRequest
        from .native_reader import Slice
        from .dplus_hotplug import current_boot_id
        request=MountRequest('C',review.observation,current_boot_id(),Slice(0,record.size,record.sector),'auto' if self.automatic else 'ext4')
        config=dict(state=str(self.state),epoch=review.epoch,job=review.job,root=review.root,
                    operator=review.operator,parts=list(review.parts),name=review.name,root_path=review.root_path,
                    parent=list(review.parent),share=review.source)

        def open_worker(r,checks,**credentials):
            from .c_source import read_only_open
            from .mounted_session import MountedProtectedWorker
            if r!=record or not checks(r).allowed():raise SourceDenied('Independent C worker denied')
            fd=read_only_open(r)
            try:
                return MountedProtectedWorker(fd,r,checks,request=request,config=config,root=self.private,
                                              writer=self.writer,review=review,**credentials)
            finally:os.close(fd)
        return open_worker


class CDeploymentGrantBroker:
    """Exact one-use receipts in configured profile mode; never legacy fallback."""
    def __init__(self,config,*,loader=None,writer_current=None):
        self.config=config;self.loader=loader;self.writer_current=writer_current
        self.lock=threading.RLock();self.issued={};self.revoked=set();self.pinned=None
        self.profiles={};self.checkers={}
        self.writer=None;self.writer_scope=None;self.closed=False

    def close(self):
        with self.lock:
            self.closed=True
            try:self._close_writer()
            finally:
                for cid in tuple(self.checkers):self._release_checker(cid)

    def _release_checker(self,cid):
        pair=self.checkers.pop(cid,None)
        if pair:
            try:pair[1].close()
            except (OSError,subprocess.SubprocessError) as exc:
                self.closed=True
                raise SourceDenied('Guest writer release unconfirmed') from exc

    def release_writer(self,cid):
        with self.lock:
            self._release_checker(cid)
            # Supersession may already have started a checker for another
            # independent source. Only its owning connection may reap it.
            if self.writer_scope is not None and self.writer_scope[0].epoch==cid:
                self._close_writer()

    def _close_writer(self):
        if self.writer is not None:
            try:self.writer.close()
            except (OSError,subprocess.SubprocessError):
                self.closed=True
                raise SourceDenied('Independent destination checker release unconfirmed')
            self.writer=None;self.writer_scope=None

    def _writer_allowed(self,profile,root,uid,gid):
        if self.closed:return False
        if self.writer_current is not None:return self.writer_current(profile,root,uid,gid) is True
        scope=(profile,root,uid,gid)
        if self.loader is None:
            cid=profile.epoch
            if cid in self.checkers and self.checkers[cid][0]!=scope:self._release_checker(cid)
            if cid not in self.checkers:self.checkers[cid]=(scope,ScopedWriterChecker(*scope))
            if self.checkers[cid][1].check():return True
            self._release_checker(cid)
            return False
        if self.writer_scope!=scope:
            self._close_writer()
            self.writer=ScopedWriterChecker(*scope);self.writer_scope=scope
        if self.writer.check():return True
        self._close_writer()
        return False

    def _current(self,cid):
        if self.loader is None:
            current=None
            try:
                current=next((p for p in CDeploymentReview.available() if p.epoch==cid),None)
            finally:
                old=self.profiles.get(cid)
                if old is not None and current!=old:
                    self.revoked.update((old.preflight,old.job))
                    self._release_checker(cid)
                    del self.profiles[cid]
            if current is None:raise SourceDenied('Guest review withdrawn')
            return current
        # Both receipts belong to one immutable review, including the idle
        # period between preflight release and import acquisition.
        try:
            profile=self.loader()
        except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):
            if self.pinned:self.revoked.update((self.pinned.preflight,self.pinned.job))
            self._close_writer()
            raise
        if self.pinned is not None and profile!=self.pinned:
            self.revoked.update((self.pinned.preflight,self.pinned.job))
            self._close_writer()
        return profile

    def issue_record(self,cid,job,operator,root,peer_uid,record):
        with self.lock:
            if (self.closed or peer_uid!=self.config.peer_uid or job in self.issued or job in self.revoked
                    or len(self.issued)>=256 or not record.eligible or not record.read_only):
                raise SourceDenied('Independent C receipt unavailable')
            profile=self._current(cid)
            if (job in self.revoked or profile.preflight in self.revoked
                    or profile.job in self.revoked
                    or job==profile.job and self.issued.get(profile.preflight,(None,None))[1]!=profile):
                raise SourceDenied('Independent companion receipt revoked or missing')
            claim=profile.ticket(cid,job,operator,root,record_token(record))
            destination=next((d for d in self.config.destinations if profile.configured(d)),None)
            if destination is None:raise SourceDenied('Independent destination scope denied')
            self.pinned=profile
            if self.loader is None:self.profiles[cid]=profile
            self.issued[job]=(claim,profile)
            return claim

    def checks(self,claim):
        with self.lock:
            try:
                expected,profile=self.issued[claim.job]
                valid=(not self.closed and claim==expected and claim.job not in self.revoked and (time.time()<claim.expires
                       or claim.job==profile.job and running_review(profile) and not scanning(profile)
                       or claim.job==profile.preflight and scanning(profile)) and self._current(claim.connection)==profile)
            except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):valid=False
            if not valid:
                pinned=self.issued.get(claim.job)
                if pinned is not None:
                    self.revoked.update((pinned[1].preflight,pinned[1].job))
                    if self.writer_scope and self.writer_scope[0]==pinned[1]:self._close_writer()
            return valid,valid

    def destination_allowed(self,claim,root,uid,gid):
        with self.lock:
            if self.checks(claim)!=(True,True):return False
            _,profile=self.issued[claim.job]
            try:valid=(profile.configured(root) and self._writer_allowed(profile,root,uid,gid) is True)
            except Exception:valid=False
            if not valid:self.revoked.update((profile.preflight,profile.job))
            return valid and self.checks(claim)==(True,True)


if __name__=='__main__':
    try:
        if sys.argv[1:]==['check-destination']:
            _check_destination_payload(sys.stdin.read(32769))
        elif len(sys.argv)==6 and sys.argv[1]=='check-destination-loop':
            uid,gid,parent=map(int,sys.argv[2:5])
            libc=ctypes.CDLL(None,use_errno=True)
            if (uid<=0 or gid<=0 or (os.geteuid(),os.getegid(),os.getgroups())!=(uid,gid,[])
                    or libc.prctl(1,signal.SIGKILL,0,0,0) or os.getppid()!=parent
                    or libc.prctl(38,1,0,0,0) or libc.prctl(4,0,0,0,0)):
                raise SourceDenied('Unprivileged writer identity required')
            caps=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
            if any(int(caps[key].strip(),16)!=0 for key in ('CapEff','CapPrm','CapInh','CapAmb')):
                raise SourceDenied('Independent writer checker retains capability')
            while sys.stdin.buffer.read(1)==b'?':
                try:_check_destination_payload(sys.argv[5])
                except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):
                    sys.stdout.buffer.write(b'0');sys.stdout.buffer.flush();break
                sys.stdout.buffer.write(b'1');sys.stdout.buffer.flush()
        else:raise SourceDenied('Internal destination check required')
    except (OSError,ValueError,TypeError,KeyError,SourceDenied,storage.StorageDenied):sys.exit(2)
