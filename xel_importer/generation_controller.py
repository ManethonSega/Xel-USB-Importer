"""Root-journal to generation-worker reconciliation for the candidate D+ manager.

This component uses the approved private JournalStore and independent slot
backends. The trusted caller owns the root journal, authenticated host event
channel and durable administrator toggle. No socket, raw-device allowance or
production installer is introduced here. Unknown teardown never fabricates
an acknowledgement, including after a manager restart.
"""
from threading import RLock

from .devices import SourceDenied
from .dplus_generations import GenerationSet
from .generation_journal import JournalStore


class GenerationController:
    def __init__(self,journal,backend_factory):
        if not isinstance(journal,JournalStore):raise TypeError('Private generation journal required')
        self.journal=journal;self.workers=GenerationSet(backend_factory);self.lock=RLock()
        self.pending=set()

    def enable(self):
        with self.lock:
            self.workers.enable();return self.refresh()

    def disable(self):
        with self.lock:
            self.workers.disable();return self.refresh()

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
            self.journal.acknowledge(slot,generation,prior.boot_id)
            self.workers.retired.add(generation)
            self.pending.discard(slot)
            return self.status()

    def refresh(self):
        with self.lock:
            try:journal=self.journal.load()
            except BaseException:
                # Missing/malformed trusted observation never proves release.
                self.workers.invalidate_events(True)
                raise
            entries={entry.slot:entry for entry in journal.entries}
            # Missing or replaced an active record without a matching remove
            # transition. Revoke all uncertain leases, do not admit anything
            # until a fresh trusted snapshot/explicit reconciliation.
            if any(slot not in entries or entries[slot].request.generation!=old.request.generation
                   for slot,old in self.workers.active.items()):
                self.workers.invalidate_events(True)
                raise SourceDenied('Generation journal changed without exact removal')
            self.pending=set()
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
                    if entry.request.action!='add':continue
                    try:
                        self.workers.apply(entry)
                    except Exception:self.pending.add(slot)
            return self.status()

    def status(self):
        with self.lock:
            return {'enabled':self.workers.enabled,
                    'active':tuple(sorted(slot for slot in self.workers.active if slot not in self.workers.blocked)),
                    'blocked':tuple(sorted(self.pending|self.workers.blocked))}
