"""Approved v2 D+ generation model, not yet connected to the host broker.

The root-owned journal will supply exact already validated observations.
This module is a control-plane model only: no node, privilege, socket, worker
process or source grant is created by importing it. The injected backend must
independently validate ownership and release before any real integration.
"""
from dataclasses import dataclass
import re
from threading import RLock

from .dplus_hotplug import BOOT_ID, HotplugRequest, current_boot_id
from .devices import SourceDenied
from .c_source import _event_path

SLOTS = 64


def _scsi_lun(request):
    # The independent host broker has already validated sysfs and USB
    # ancestry. A same-port second LUN is accepted only with the exact same
    # SCSI target parent and a distinct explicit kernel LUN number.
    match=re.fullmatch(r'(.+/host([0-9]+)/target([0-9]+):([0-9]+):([0-9]+))/([0-9]+):([0-9]+):([0-9]+):([0-9]+)/block/'+re.escape(request.host_name),request.sysfs_path)
    if not match:return None
    parent,h,th,tc,tt,lh,lc,lt,lun=match.groups()
    if h!=th or (th,tc,tt)!=(lh,lc,lt):return None
    return parent,int(lun)


def same_port_conflict(left,right):
    if left.port!=right.port:return False
    a,b=_scsi_lun(left),_scsi_lun(right)
    return a is None or b is None or a[0]!=b[0] or a[1]==b[1]


@dataclass(frozen=True)
class GenerationBinding:
    slot: int
    request: HotplugRequest

    def __post_init__(self):
        if type(self.slot) is not int or not 0 <= self.slot < SLOTS or type(self.request) is not HotplugRequest:
            raise ValueError('Invalid generation slot')
        if HotplugRequest.parse(self.request.row()) != self.request:
            raise ValueError('Invalid generation record')

    @property
    def socket_path(self):
        from .dplus_authority import DYNAMIC_SOCKET
        return DYNAMIC_SOCKET.parent.parent/'slots'/str(self.slot)/'control.sock'

    @property
    def node(self):
        # Finite, root-selected private aliases; never use caller path syntax.
        return 'sdx' + chr(97+self.slot//26) + chr(97+self.slot%26)

    @property
    def uid(self):
        return 10002+self.slot

    @property
    def gid(self):
        # Distinct candidate source-access groups. Not the common web group.
        return 11002+self.slot


@dataclass(frozen=True)
class GenerationJournal:
    boot_id: str
    entries: tuple[GenerationBinding, ...]

    @classmethod
    def parse(cls, row, *, current_boot):
        if (not isinstance(row, dict) or set(row) != {'version','boot_id','entries'}
                or row['version'] != 2 or not isinstance(current_boot, str)
                or not BOOT_ID.fullmatch(current_boot) or row['boot_id'] != current_boot
                or not isinstance(row['entries'], list) or len(row['entries']) > SLOTS):
            raise ValueError('Invalid or stale generation journal')
        bindings=[]
        devices=set();slots=set();generations=set();paths=set()
        for item in row['entries']:
            if not isinstance(item, dict) or set(item) != {'slot','request'}:
                raise ValueError('Invalid generation record')
            request=HotplugRequest.parse(item['request'])
            binding=GenerationBinding(item['slot'],request)
            numbers=(request.dev, *(p.dev for p in request.partitions))
            if (request.boot_id != current_boot or binding.slot in slots
                    or request.generation in generations or any(same_port_conflict(request,b.request) for b in bindings)
                    or request.sysfs_path in paths or len(set(numbers)) != len(numbers)
                    or devices.intersection(numbers) or any(p.size>request.size for p in request.partitions)):
                raise ValueError('Duplicate or conflicting generation journal')
            devices.update(numbers);slots.add(binding.slot);generations.add(request.generation)
            paths.add(request.sysfs_path);bindings.append(binding)
        return cls(current_boot,tuple(sorted(bindings,key=lambda b:b.slot)))


class GenerationSet:
    """Independent generation lifetimes over injected, identity-aware backends.

    Backend create must refuse collisions and report uncertain ownership;
    stop/remove must confirm exact release. A failure pins a slot instead of
    acknowledging it. This is not a substitute for durable journal or actual
    worker/node/host qualification.
    """
    def __init__(self, backend_factory, *, ownership=None):
        self.ownership=ownership
        self.factory=backend_factory
        self.boot=current_boot_id()
        self.active={}
        self.backends={}
        self.blocked=set()
        self.released={}
        self.retired=set()
        self.enabled=False
        self.lock=RLock()

    def enable(self):
        with self.lock:
            if self.blocked:
                raise SourceDenied('Unconfirmed generation release')
            self.enabled=True

    def _release(self, slot, *, retire=True):
        binding=self.active[slot];backend=self.backends[slot]
        try:
            backend.stop(binding)
            backend.remove(binding)
            if self.ownership:
                # Persist the exit evidence while the exact owner still holds
                # its claim. A failed write must be retryable without losing it.
                confirm=getattr(backend,'confirm_release',None)
                if confirm:confirm()
                self.ownership.release(binding)
        except BaseException:
            self.blocked.add(slot)
            raise
        self.released[slot]=binding.request.generation
        if retire:self.retired.add(binding.request.generation)
        del self.active[slot];del self.backends[slot]
        self.blocked.discard(slot)

    def apply(self,binding):
        if type(binding) is not GenerationBinding:
            raise TypeError('Validated generation binding required')
        with self.lock:
            slot=binding.slot;request=binding.request
            if request.boot_id!=self.boot or self.boot!=current_boot_id():
                raise SourceDenied('Stale generation boot identity')
            current=self.active.get(slot)
            if request.action=='remove':
                if current is not None and current.request.generation==request.generation:
                    self.retired.add(request.generation)
                    try:self.backends[slot].revoke()
                    except BaseException:
                        self.blocked.add(slot)
                        raise
                    self._release(slot)
                return
            if not self.enabled:
                raise SourceDenied('D+ generation set disabled')
            if request.generation in self.retired:
                raise SourceDenied('Retired generation cannot be admitted again')
            if current is not None:
                if current==binding and slot not in self.blocked:
                    return
                raise SourceDenied('D+ generation slot occupied or blocked')
            devices={request.dev,*(p.dev for p in request.partitions)}
            for other in self.active.values():
                prior=other.request
                if (prior.generation==request.generation or devices.intersection({prior.dev,*(p.dev for p in prior.partitions)})
                        or same_port_conflict(prior,request) or prior.sysfs_path==request.sysfs_path):
                    raise SourceDenied('D+ source already has a generation slot')
            backend=self.factory(binding)
            if any(backend is existing for existing in self.backends.values()):
                raise SourceDenied('D+ backend must be independent per slot')
            backend.validate(binding)
            if self.ownership:self.ownership.claim(binding)
            # Pin before creation. On ambiguous creation/start failure retain
            # identity for explicit verified cleanup; never reuse silently.
            self.active[slot]=binding;self.backends[slot]=backend
            self.released.pop(slot,None)
            try:
                backend.create(binding);backend.start(binding)
            except BaseException:
                self.blocked.add(slot)
                raise

    def disable(self):
        with self.lock:
            self.enabled=False
            # All admission and cooperative read channels are revoked before
            # any potentially slow release wait. Failure does not skip B.
            revoke_failed=set()
            for slot,backend in sorted(self.backends.items()):
                try: backend.revoke()
                except Exception:
                    self.blocked.add(slot);revoke_failed.add(slot)
            for slot in sorted(self.active):
                if slot in revoke_failed:
                    continue
                try: self._release(slot,retire=False)
                except Exception: pass
            return set(self.blocked)

    def invalidate_events(self,events):
        """Retire only proven known slot events; uncertain observations stop all.

        This control-plane primitive accepts KernelMonitor's authenticated
        event batch. Unknown/new events, malformed scope and monitor failure
        (passed as True) are global invalidation, not authorization. Runtime
        dispatch must prevent admission until fresh trusted observation.
        """
        with self.lock:
            if events is False:return set(self.blocked)
            slots=set()
            if isinstance(events,frozenset):
                for event in events:
                    if (not isinstance(event,tuple) or len(event)!=2 or
                            not _event_path(event[0]) or event[1] not in ('disk','partition')):
                        slots=set(self.active);break
                    path,kind=event;matches=set()
                    for slot,binding in self.active.items():
                        request=binding.request
                        disk=request.sysfs_path.removeprefix('/sys')
                        if kind=='disk' and path==disk:
                            matches.add(slot)
                        elif kind=='partition' and any(
                                path==disk+'/'+request.host_name+str(p.number) for p in request.partitions):
                            matches.add(slot)
                    if len(matches)!=1:
                        slots=set(self.active);break
                    slots.update(matches)
            else:slots=set(self.active)
            # Revoke the affected channels before any blocking teardown.
            failures=set()
            for slot in sorted(slots):
                self.retired.add(self.active[slot].request.generation)
                try:self.backends[slot].revoke()
                except Exception:
                    failures.add(slot);self.blocked.add(slot)
            for slot in sorted(slots-failures):
                try:self._release(slot)
                except Exception:pass
            return set(self.blocked)
