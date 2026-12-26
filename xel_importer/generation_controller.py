"""Root-journal to generation-worker reconciliation for the candidate D+ manager.

This component uses the approved private JournalStore and independent slot
backends. The trusted caller owns the root journal, authenticated host event
channel and durable administrator toggle. No socket, raw-device allowance or
production installer is introduced here. Unknown teardown never fabricates
an acknowledgement, including after a manager restart.
"""
import contextlib
import fcntl
import json
import os
import stat
from threading import RLock

from .devices import SourceDenied
from .dplus_generations import GenerationSet
from .generation_journal import JournalStore, ObservationRefused, SUPERVISOR, unique_pairs


class GenerationController:
    def __init__(self,journal,backend_factory,*,ownership=None):
        self.ownership=ownership
        if not isinstance(journal,JournalStore):raise TypeError('Private generation journal required')
        self.journal=journal;self.workers=GenerationSet(backend_factory,ownership=ownership);self.lock=RLock()
        self.pending=set()
        self.toggle=0

    def enable(self):
        with self.lock:
            try:
                if self.ownership:self.ownership.preference(True)
            except BaseException:
                self.workers.disable()
                raise
            self.toggle+=1
            self.workers.enable();return self.refresh()

    def disable(self):
        with self.lock:
            self.toggle+=1
            try:
                if self.ownership:self.ownership.preference(False)
            finally:self.workers.disable()
            return self.refresh()

    def control(self,row):
        """Status and global preference only, from the authenticated manager peer."""
        with self.lock:
            if not self.ownership:raise SourceDenied('Independent D+ supervisor required')
            if type(row) is not dict:raise SourceDenied('Invalid supervisor request')
            if set(row)=={'op','key'} and row['op']=='slots-released':
                self.ownership.require_open()
                return dict(protocol='generation-v2',released=self.journal.released(row['key'])
                            and not self.status()['blocked'])
            if (set(row)=={'op','enabled'} and row['op'] in ('set-enabled','slots-set-enabled')
                    and type(row['enabled']) is bool):
                if not row['enabled']:
                    self.disable()
                elif not self.workers.enabled:
                    # An old add record cannot grant a new worker on a web
                    # request. Require the host to reconcile it first.
                    if self.status()['blocked'] or self.journal.load().entries:
                        raise SourceDenied('Fresh host observation required before enabling')
                    self.enable()
            elif row not in ({'op':'status'},{'op':'slots-status'}):
                raise SourceDenied('Invalid supervisor request')
            try:self.ownership.require_open()
            except BaseException:
                self.workers.disable()
                raise
            status=self.status()
            active=bool(status['active'] or status['blocked'])
            state=('blocked' if status['blocked'] else 'disabled' if not status['enabled']
                   else 'active' if active else 'waiting')
            return dict(protocol='generation-v2',enabled=status['enabled'],state=state,active=active)

    def attach_host(self,observe,*,expected_toggle=None):
        """Accept two matching trusted host observations. No worker grant here.

        The operator can disable during a slow host scan. Never hold the
        manager lock across host queries and never admit across a toggle.
        """
        from .dplus_hotplug import admit
        def permitted():
            if not self.ownership or not self.workers.enabled or not self.ownership.enabled:
                raise SourceDenied('Supervised D+ admission disabled')
            try:self.ownership.require_open()
            except BaseException:
                self.workers.disable()
                raise
            return self.toggle
        with self.lock:
            epoch=permitted()
            if expected_toggle is not None and epoch!=expected_toggle:
                raise SourceDenied('D+ preference changed before observation')
        policy,device=observe()
        request,authority=admit(policy,device)
        with self.lock:
            if permitted()!=epoch:raise SourceDenied('D+ enable state changed')
        second_policy,second_device=observe()
        if second_policy!=policy:raise SourceDenied('D+ host policy changed')
        if second_device!=device:raise ObservationRefused('D+ device changed')
        with self.lock:
            if permitted()!=epoch:raise SourceDenied('D+ enable state changed')
            if request.generation in self.workers.retired:raise ObservationRefused('Withdrawn host generation')
            binding=self.journal.attach(policy,device)
            if binding.request!=request:raise SourceDenied('Host generation changed')
            return binding,authority

    def withdraw(self,slot,generation):
        # Record withdrawal before waiting for a worker. The import callback
        # can observe this even while a peer or a mount operation is blocked.
        with self.lock:
            if not self.ownership:raise SourceDenied('Supervised removal required')
            try:self.ownership.require_open()
            except BaseException:
                self.workers.disable()
                raise
            self.journal._identity(slot,generation)
            current=self.workers.active.get(slot)
            bound=current is not None and current.request.generation==generation
            try:
                if not bound and not any(b.slot==slot and b.request.generation==generation
                                         for b in self.journal.load().entries):
                    raise SourceDenied('Removal does not match generation')
                # A reserved add may have no worker yet. Inhibit that exact
                # generation before persistence, even if the disk is full.
                self.workers.retired.add(generation)
                self.pending.add(slot)
                self.journal.remove(slot,generation)
            finally:
                # A failed durable write cannot leave an exact, withdrawn
                # generation readable or reported as available. An unrelated
                # event must never inhibit its replacement.
                if bound:
                    self.workers.blocked.add(slot)
                    self.workers.backends[slot].revoke()

    def reconcile_removed(self,slot,generation,verify_release):
        """Trusted supervisor only. Never infer release from a missing process.

        The caller must independently verify the old worker exit, exact alias
        removal and absence of surviving holders for this specific generation.
        A live or uncertain local backend must finish its own teardown.
        """
        with self.lock:
            self.journal._identity(slot,generation)
            prior=self.journal.load()
            binding=next((b for b in prior.entries if b.slot==slot),None)
            if (binding is None or binding.request.action!='remove'
                    or binding.request.generation!=generation
                    or slot in self.workers.active or slot in self.workers.blocked
                    or slot in self.workers.backends or slot not in self.pending):
                raise SourceDenied('Only a pending removal without a local backend can be reconciled')
            if verify_release(binding) is not True:
                raise SourceDenied('Independent exact release required')
            if self.ownership:self.ownership.release(binding,optional=True)
            self.journal.acknowledge(slot,generation,prior.boot_id)
            self.workers.retired.add(generation)
            self.pending.discard(slot)
            return self.status()

    def refresh(self):
        with self.lock:
            try:
                if self.ownership:self.ownership.require_open()
                journal=self.journal.load()
            except BaseException:
                # Missing/malformed trusted observation never proves release.
                if self.ownership:self.workers.disable()
                else:self.workers.invalidate_events(True)
                raise
            entries={entry.slot:entry for entry in journal.entries}
            # Missing or replaced an active record without a matching remove
            # transition. Revoke all uncertain leases, do not admit anything
            # until a fresh trusted snapshot/explicit reconciliation.
            if any(slot not in entries or entries[slot].request.generation!=old.request.generation
                   for slot,old in self.workers.active.items()):
                self.workers.invalidate_events(True)
                raise SourceDenied('Generation journal changed without exact removal')
            self.pending={slot for slot,b in entries.items() if b.request.action=='add'
                          and b.request.generation in self.workers.retired}
            for slot,entry in entries.items():
                request=entry.request
                if request.action!='remove':continue
                try:
                    self.workers.apply(entry)
                    if self.workers.released.get(slot)!=request.generation or slot in self.workers.blocked:
                        # A restarted controller cannot infer that an old
                        # process was reaped from the journal alone.
                        self.pending.add(slot);continue
                    self.workers.retired.add(request.generation)
                    self.journal.acknowledge(slot,request.generation,journal.boot_id)
                except Exception:self.pending.add(slot)
            if self.workers.enabled:
                for slot,entry in entries.items():
                    if entry.request.action!='add' or slot in self.pending:continue
                    if self.ownership and slot in self.ownership.held and slot not in self.workers.active:
                        self.pending.add(slot)
                        continue
                    try:
                        self.workers.apply(entry)
                    except Exception:self.pending.add(slot)
            return self.status()

    def status(self):
        with self.lock:
            held=set(self.ownership.held) if self.ownership else set()
            orphaned=held.difference(self.workers.active)
            return {'enabled':self.workers.enabled,
                    'active':tuple(sorted(slot for slot in self.workers.active if slot not in self.workers.blocked)),
                    'blocked':tuple(sorted(self.pending|self.workers.blocked|orphaned))}


class _Ownership:
    """One trusted manager per initialized private journal.

    The enable flag is a preference only. Persist a slot before creating its
    alias and forget it only after exact teardown. A crash can over-retain a
    slot, never manufacture a worker-release receipt.
    """
    def __init__(self,journal,fd):
        self.fd=fd
        self.journal=journal
        try:
            src=os.open(SUPERVISOR,os.O_NOFOLLOW|os.O_NONBLOCK|os.O_RDONLY|os.O_CLOEXEC,dir_fd=fd)
            with os.fdopen(src,'rb') as handle:
                info=os.fstat(src)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid!=journal.uid
                        or info.st_mode&0o077 or info.st_nlink!=1 or info.st_size>8192):
                    raise SourceDenied('Untrusted D+ supervisor record')
                data=handle.read(8193)
            row=json.loads(data,object_pairs_hook=unique_pairs)
            if (len(data)>8192 or type(row) is not dict or set(row)!={'version','enabled','held'}
                    or type(row['version']) is not int or row['version']!=1
                    or type(row['enabled']) is not bool or type(row['held']) is not dict):
                raise ValueError('Malformed supervisor record')
            self.enabled=row['enabled']
            self.held={}
            for key,token in row['held'].items():
                slot=int(key)
                if key!=str(slot):raise ValueError('Noncanonical slot')
                journal._identity(slot,token)
                self.held[slot]=token
            current={b.slot:b.request.generation for b in journal.load().entries}
            if any(current.get(i)!=gen for i,gen in self.held.items()):
                raise SourceDenied('Missing or changed generation for unreleased worker')
        except (OSError,ValueError,TypeError,RecursionError) as exc:
            raise SourceDenied('Missing or invalid D+ supervisor record') from exc

    def require_open(self):
        try:
            if self.fd is None or not os.path.samestat(os.fstat(self.fd),self.journal.root.lstat()):
                raise SourceDenied('Supervisor session closed or journal replaced')
            # Validate the actual private file and every retained generation
            # again before admission, refresh or an atomic state replacement.
            current=_Ownership(self.journal,self.fd)
            if (self.enabled,self.held)!=(current.enabled,current.held):
                raise SourceDenied('D+ supervisor state changed outside this session')
        except OSError as exc:raise SourceDenied('Supervisor directory unavailable') from exc

    def _save(self,enabled,held):
        self.require_open()
        data=json.dumps(dict(version=1,enabled=enabled,held=held),sort_keys=True).encode()
        self.journal._replace(self.fd,SUPERVISOR,data)
        self.enabled=enabled
        self.held=held

    def preference(self,value):
        self._save(value,self.held)

    def claim(self,binding):
        self.require_open()
        if (not self.enabled or binding.slot in self.held
                or binding not in self.journal.load().entries):
            raise SourceDenied('Generation missing, disabled or awaiting release')
        self._save(True,{**self.held,binding.slot:binding.request.generation})

    def release(self,binding,*,optional=False):
        self.require_open()
        if optional and binding.slot not in self.held:return
        if self.held.get(binding.slot)!=binding.request.generation:
            raise SourceDenied('Worker ownership mismatch')
        remaining=dict(self.held)
        del remaining[binding.slot]
        self._save(self.enabled,remaining)


@contextlib.contextmanager
def supervisor_session(journal,backend_factory,*,rediscover=None):
    """Restart a disposable D+ controller without replaying device grants."""
    with journal._locked() as root:
        fd=os.dup(root)
    try:
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise SourceDenied('D+ supervisor already running') from exc
        journal._supervisor_boundary(fd)
        ownership=_Ownership(journal,fd)
        manager=GenerationController(journal,backend_factory,ownership=ownership)
        finished=False
        try:
            if ownership.enabled:manager.workers.enable()
            status=manager.refresh()
            # A saved preference authorizes observation only. Do not mix a
            # clean startup scan with reconciliation of any previous slot.
            # In particular, do not refresh newly discovered records into
            # workers until the supervisor has supplied independent reviews.
            if (rediscover is not None and status['enabled'] and not status['blocked']
                    and not status['active'] and not journal.load().entries):
                rediscover(manager)
                ownership.require_open()
            yield manager
            finished=True
        finally:
            # Service shutdown releases workers without changing the saved
            # administrator preference. Explicit Disable persists separately.
            with manager.lock:
                try:
                    if manager.workers.disable():
                        raise SourceDenied('Unconfirmed worker shutdown retained')
                    if finished and not ownership.held and not manager.pending:
                        journal._supervisor_boundary(fd,closing=ownership.enabled)
                finally:ownership.fd=None
    finally:os.close(fd)
