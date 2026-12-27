"""One disposable host supervisor and a private worker per approved disk."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
from pathlib import Path
import socket

from .c_mounted_service import suggested_name
from .devices import SourceDenied
from .dplus_authority import DplusPolicy
from .dplus_mounted import ReviewedSlot
from .dplus_peer import PeerBackend
from .generation_control import control_socket
from .generation_controller import supervisor_session
from .review_session import slot_reviews


def assignments(entries, observations, names):
    bindings = [binding for binding, _ in observations]
    if (not bindings or len(set(bindings)) != len(bindings) or set(bindings) != set(entries)
            or not set(names).issubset(bindings)):
        raise SourceDenied('Current, distinct host observations required')
    result = [(b, DplusPolicy.parse(policy), names.get(b) or suggested_name(b.request.record()))
              for b, policy in observations]
    if len({name for _, _, name in result}) != len(result):
        raise SourceDenied('Independent destinations required')
    return result


class MountedService:
    def __init__(self, journal, uid, gid, observed):
        self.journal = journal
        self.uid, self.gid = uid, gid
        self.observed = observed
        self.profile = None

    def backend(self, binding):
        if self.profile is None:
            raise SourceDenied('No current D+ admission')
        review = dict(self.profile.entries)[binding]
        slot = ReviewedSlot(self.journal, binding, review, lambda: self.observed(binding))
        return PeerBackend(slot, self.policies[binding], self.uid, self.gid, self.resources)

    @contextmanager
    def open(self, rediscover):
        with ExitStack() as stack:
            self.resources = stack.enter_context(ExitStack())
            self.controller = stack.enter_context(supervisor_session(
                self.journal, self.backend, rediscover=rediscover))
            stack.enter_context(control_socket(self.controller, self.uid, self.gid))
            yield self.controller

    def admit(self, observations, target, operator, *, names=None):
        if self.profile is not None:
            raise SourceDenied('Previous worker set outstanding')
        observations = tuple(observations)
        rows = assignments(self.journal.load().entries, observations, names or {})
        self.policies = dict(observations)
        self.target = target
        updates=[]
        self.profile = self.resources.enter_context(slot_reviews(self.controller, rows, target, operator,updates=updates))
        self.extend_review,=updates
        return self.profile

    def start(self):
        with self.controller.lock:
            status = self.controller.refresh()
            if (not self.profile or status['blocked'] or not status['enabled']
                    or set(status['active']) != {b.slot for b, _ in self.profile.entries}):
                raise SourceDenied('Incomplete D+ service startup')
            self.workers = dict(self.controller.workers.backends)
            return status

    @contextmanager
    def serve(self, state, private):
        with ThreadPoolExecutor(max_workers=len(self.workers)) as pool:
            running = []
            try:
                for binding, _ in self.profile.entries:
                    worker = self.workers[binding.slot]
                    folder = Path(private) / str(binding.slot)
                    folder.mkdir(mode=0o700)
                    running.append((worker, pool.submit(worker.serve, state, folder, self.target)))
                yield [future for _, future in running]
            finally:
                for worker, future in running:
                    if not future.done():
                        worker.revoke()
                        try:worker.channel.shutdown(socket.SHUT_RDWR)
                        except OSError:pass
                for _, future in running:future.result(timeout=40)

    def serve_live(self,state,private,stopping,discover,check):
        """Reap each exact generation while other disks keep their own workers."""
        import tempfile
        import time
        from .dplus_generations import SLOTS
        running={}
        unresolved=[]
        manager=self.controller
        next_scan=time.monotonic()+2
        with ThreadPoolExecutor(max_workers=SLOTS) as pool:
            def launch(b):
                worker=manager.workers.backends[b.slot]
                area=Path(tempfile.mkdtemp(dir=private))
                running[b]=(worker,pool.submit(worker.serve,state,area,self.target))
            try:
                for binding,_ in self.profile.entries:launch(binding)
                while running and not stopping.wait(.5) and manager.status()['enabled']:
                    for b,(worker,task) in list(running.items()):
                        if not task.done():continue
                        # A lost holder blocks its own slot and all new
                        # admissions. Let unrelated healthy workers drain.
                        if task.exception() is not None:unresolved.append(b.slot)
                        manager.withdraw(b.slot,b.request.generation)
                        status=manager.refresh()
                        if b.slot in status['blocked'] or b.slot in status['active']:
                            unresolved.append(b.slot)
                        del running[b]
                        del self.policies[b]
                    if not running:break
                    check([(b,w) for b,(w,_) in running.items()])
                    if unresolved or time.monotonic()<next_scan:continue
                    next_scan=time.monotonic()+2
                    fresh=tuple(discover(manager,tuple(running)))
                    if not fresh:continue
                    with manager.lock:
                        rows=assignments(manager.journal.load().entries,[*self.policies.items(),*fresh],{})
                        added=[item for item in rows if item[0] not in running]
                        self.profile=self.extend_review(self.profile,added)
                        self.policies.update(fresh)
                        self.start()
                        for b,_ in fresh:launch(b)
            finally:
                for worker,task in running.values():
                    if not task.done():
                        worker.revoke()
                        try:worker.channel.shutdown(socket.SHUT_RDWR)
                        except OSError:pass
                for _,task in running.values():task.result(timeout=40)
        if unresolved:raise SourceDenied('D+ slot needs independent release review')

    def retire(self):
        for binding, _ in self.profile.entries:
            if binding in self.journal.load().entries:
                self.controller.withdraw(binding.slot, binding.request.generation)
                self.controller.refresh()
        if self.journal.load().entries or self.controller.status()['blocked']:
            raise SourceDenied('Unconfirmed D+ release')
        self.resources.close()
        self.profile = None
