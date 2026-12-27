"""Fixed D+ import slots from one root-reviewed disposable deployment."""
from dataclasses import dataclass
from types import SimpleNamespace
import time
from .active_transfer import active as running_review
from .c_adapter import CAdapter
from .storage import StorageDenied
from .devices import SourceDenied
from .dplus_adapter import DplusReviewedRegistry,_ReviewedDynamicObservation
from .dplus_generations import GenerationJournal,SLOTS
from .dplus_hotplug import current_boot_id
from .dplus_profile import DeploymentReview
from .reviewed_import import ReviewedImportAdapter,ReviewedImports


@dataclass(frozen=True)
class MultiReview:
    entries: tuple
    image_review=None

    @classmethod
    def parse(cls,row):
        if (type(row) is not dict or set(row)!={'version','purpose','slots'}
                or type(row['version']) is not int or row['version']!=2
                or row['purpose']!='disposable-dplus-imports'
                or type(row['slots']) is not list or not 1<=len(row['slots'])<=SLOTS):
            raise ValueError('Invalid reviewed slot set')
        reviews={};outputs=set();tokens=set();operators=set()
        entries=[]
        for item in row['slots']:
            if type(item) is not dict or set(item)!={'slot','review'} or type(item['slot']) is not int:
                raise ValueError('Invalid reviewed slot')
            review=DeploymentReview.parse(item['review'],include_expired=True)
            if review.image_review is not None or not review.import_review:
                raise ValueError('Import-only slot required')
            operators.add(review.operator)
            folders={(review.parent,name.casefold()) for name in (review.import_review[0],review.recovery_folder) if name}
            ids={review.epoch,*review.receipts()}
            if len(operators)!=1 or len(ids)!=3 or ids&tokens or folders&outputs:
                raise ValueError('Distinct receipts, epochs and outputs required for one operator')
            outputs.update(folders);tokens.update(ids)
            reviews[item['slot']]=review
            entries.append(dict(slot=item['slot'],request=review.request.row()))
        boot=current_boot_id()
        journal=GenerationJournal.parse(dict(version=2,boot_id=boot,entries=entries),current_boot=boot)
        now=time.time()
        active=tuple((b,reviews[b.slot]) for b in journal.entries if reviews[b.slot].expires>now or running_review(reviews[b.slot]))
        if not active:raise ValueError('All D+ reviews expired')
        return cls(active)

    def receipts(self):
        return frozenset(token for _,review in self.entries for token in review.receipts())

    def ready_since(self,prior):
        # The trusted document must precede helper startup. Do not poison
        # a new observer by probing it while its socket is still being built.
        return all(_ReviewedDynamicObservation(b.request.record(),r.epoch,binding=b).epoch()==r.epoch
                   for b,r in self.entries if (b,r) not in prior.entries)

    def compose(self,db,registry=None,prior=None):
        carried={}
        if registry is None:
            registry=SlotRegistry(db,self.entries)
        else:
            if type(registry) is not SlotRegistry or type(prior) is not ReviewedImports:
                raise SourceDenied('Unrelated slot registry')
            carried={a.slot:a for a in prior.routes.values() if a.slot in self.entries}
            registry.replace(self.entries)
        try:
            sources={record:source for source,record in registry.snapshot()}
            adapters=[]
            for binding,review in self.entries:
                record=binding.request.record()
                source=sources.get(record)
                if source is None:continue
                if (binding,review) in carried:
                    previous=carried[binding,review]
                    if previous.connection!=source:raise SourceDenied('Slot identity changed')
                    adapters.append(previous)
                    continue
                try:pin=review.parent_pin(db)
                except (OSError,ValueError,SourceDenied,StorageDenied):continue
                observer=registry.inventory.observers[record]
                adapters.append(ReviewedImportAdapter(db,record,source,review.operator,review.root,review.parts,
                    *review.import_review,socket_path=binding.socket_path,authority_uid=binding.uid,
                    source_current=lambda r,s=source,o=observer:registry.current(s,r,o),
                    require_expiring_intent=True,parent_pin=pin,slot=(binding,review)))
            if not adapters:raise SourceDenied('No live reviewed D+ helper')
            return registry,ReviewedImports(adapters),None
        except BaseException:
            registry.shutdown()
            raise


class SlotInventory:
    def __init__(self,entries):
        self.entries=entries
        self.observers={b.request.record():_ReviewedDynamicObservation(b.request.record(),r.epoch,binding=b)
                        for b,r in entries}
        self.policy=SimpleNamespace(ports={r.port for r in self.observers})

    def scan(self):
        return [r for r,o in self.observers.items() if o.epoch()==o.required_epoch]


def slot_control(row):
    from .dplus_hotplug import manager_request
    try:
        result=manager_request(row)
        if (result.get('protocol')=='generation-v2' and result.get('state') in ('active','blocked','disabled','waiting')
                and type(result.get('enabled')) is bool and type(result.get('active')) is bool):
            return result
    except (OSError,ValueError,TypeError,SourceDenied):pass
    raise RuntimeError('Independent slot supervisor unavailable')


class SlotRegistry(DplusReviewedRegistry):
    def __init__(self,db,entries):
        CAdapter.__init__(self,db,SlotInventory(entries))
        self.method='D+'

    def summary(self,*,refresh=True):
        with self.lock:
            if refresh:self._refresh()
            count=len(self.active)
            ports=len(self.inventory.policy.ports) if self.inventory else 0
            try:manager=slot_control({'op':'slots-status'})
            except RuntimeError:
                # Lack of a trusted supervisor reply proves neither release
                # nor the saved preference. Never infer either from sockets.
                manager=dict(state='unavailable',enabled=False,active=True)
            return dict(adapter='Disposable D+ reviewed slots',state=manager['state'],reviewed_slots=True,
                enabled=manager['enabled'],active_mapping=manager['active'],candidates=count,
                configured_ports=ports,eligible_hints=count,
                authority=dict(state='reviewed-slots',protected=count,qualified=False))

    def set_enabled(self,value):
        if type(value) is not bool:raise ValueError('Boolean D+ preference required')
        command={'op':'slots-set-enabled','enabled':value}
        if value:return slot_control(command)
        # Revoke the local route even if peer shutdown cannot be verified.
        # Always deliver Disable, including after a local database error.
        try:
            with self.lock:
                for observer in self.inventory.observers.values():observer.withdrawn=True
                self._refresh()
        finally:
            result=slot_control(command)
        return result

    def replace(self,entries):
        with self.lock:
            updated=SlotInventory(entries)
            # Withdraw superseded observations before admitting any replacement,
            # even if a new epoch has identical kernel metadata.
            # A withdrawn observer may have no route. Its terminal state must
            # survive unrelated profile changes just like an active observer.
            retained={b.request.record():self.inventory.observers[b.request.record()]
                      for b,r in self.inventory.entries if (b,r) in entries}
            self.inventory.observers=retained
            self._refresh()
            updated.observers.update(retained)
            self.inventory=updated

    def snapshot(self):
        with self.lock:
            self._refresh()
            return tuple(self.active.values())

    def current(self,source,record,observer):
        with self.lock:
            return (self.inventory is not None and self.active.get(source.id)==(source,record)
                    and self.inventory.observers.get(record) is observer and observer.epoch()==observer.required_epoch)
