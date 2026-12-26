"""Web-facing D+ adapter.

The web process controls only the helper's enabled state over a peer-checked
Unix socket. It never receives a block path, device node or Docker access.
"""
from .devices import DisabledAdapter
from .dplus_authority import helper_health
from .dplus_hotplug import manager_health, set_manager_enabled


class DplusAdapter(DisabledAdapter):
    def __init__(self):
        super().__init__("D+")

    def set_enabled(self, value):
        return set_manager_enabled(value)

    def summary(self, *, refresh=True):
        manager = manager_health()
        authority = helper_health()
        return {
            "adapter": "dynamic Docker hotplug helper",
            "state": manager["state"],
            "enabled": manager["enabled"],
            "active_mapping": manager["active"],
            "reviewed_slots": manager.get("protocol")=="generation-v2",
            "candidates": authority["candidates"],
            "configured_ports": 0,
            "eligible_hints": authority["protected"],
            "authority": authority,
        }


# Reviewed browser acquisition is an explicit trusted disposable-lab
# composition, just like Option C. Never discover block devices in the web app.
from types import SimpleNamespace
import json
import re
import socket
import struct
from .c_adapter import CAdapter
from .c_authority import record_token, probe
from .dplus_authority import DYNAMIC_SOCKET, HELPER_UID
from .devices import SourceDenied


class _ReviewedDynamicObservation:
    def __init__(self, record, epoch=None, *, binding=None):
        self.binding=binding
        if binding is not None:
            from .dplus_generations import GenerationBinding
            if type(binding) is not GenerationBinding or binding.request.record()!=record or epoch is None:
                raise SourceDenied('Unbound D+ generation')
        if (record.reason!="DOCKER_HOTPLUG_AUTHORIZED" or record.name!="sdz"
                or not record.eligible or not record.read_only):
            raise SourceDenied("Exact reviewed dynamic observation required")
        self.record=record
        self.required_epoch=epoch
        self.policy=SimpleNamespace(ports={record.port})
        self.last=None
        self.initialized=False
        self.withdrawn=False

    def epoch(self):
        if self.withdrawn:return None
        current=self._observe_epoch()
        if current is None and self.required_epoch is not None:self.withdrawn=True
        return current

    def _observe_epoch(self):
        try:
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
                conn.settimeout(.75);conn.connect(str(self.binding.socket_path if self.binding else DYNAMIC_SOCKET))
                _,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if uid!=(self.binding.uid if self.binding else HELPER_UID):return None
                with conn.makefile("rwb") as stream:
                    stream.write(b'{"op":"status"}\n');stream.flush()
                    raw=stream.readline(65537)
            if not raw.endswith(b"\n"):return None
            status=json.loads(raw)
            if status.get("ok") is not True or status.get("qualified") is not False or status.get("state")!="docker-hotplug":
                return None
            source,=status["sources"]
            if source.get("read_only") is True and source.get("observation")==record_token(self.record):
                cid=source.get("connection")
                if isinstance(cid,str) and re.fullmatch(r"[a-f0-9]{32}",cid) and self.required_epoch in (None,cid):return cid
        except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
        return None

    def scan(self):
        return [self.record] if self.epoch() is not None else []

    def changed(self):
        epoch=self.epoch()
        changed=self.initialized and epoch!=self.last
        self.last=epoch
        self.initialized=True
        return changed

    def close(self):
        self.last=None


class DplusReviewedRegistry(CAdapter):
    """Pinned dynamic observation with fresh authority epoch reconciliation."""
    def __init__(self,db,record,*,epoch=None):
        observer=_ReviewedDynamicObservation(record,epoch)
        super().__init__(db,observer,observer,monitor_required=True)
        self.method="D+"

    def summary(self,*,refresh=True):
        if refresh:self.discover()
        result=DplusAdapter().summary()
        return result

    def set_enabled(self,value):
        return set_manager_enabled(value)

    def _pinned_current(self,source,record):
        with self.lock:
            # One live peer query per check for an immutable reviewed epoch.
            # A missing or changed epoch is terminal for this registry.
            if self.inventory is None:return False
            if self.inventory.required_epoch is not None:
                return (self.active.get(source.id)==(source,record) and self.inventory.record==record
                        and self.inventory.epoch()==self.inventory.required_epoch)
            self._refresh()
            return self.active.get(source.id)==(source,record)

    def reviewed_import(self,source,operator,root,parts,name,preflight,job,parent_pin):
        from .reviewed_import import ReviewedImportAdapter
        with self.lock:
            self._refresh()
            current,record=self._checked(source.id)
            if source!=current:raise SourceDenied("Stale reviewed dynamic observation")
        return ReviewedImportAdapter(self.db,record,source,operator,root,parts,name,preflight,job,
            socket_path=DYNAMIC_SOCKET,authority_uid=HELPER_UID,
            source_current=lambda r:self._pinned_current(source,r),require_expiring_intent=True,parent_pin=parent_pin)

    def reviewed_image(self,source,operator,root,parts,name,attempt,expected_digest,parent_pin,retries):
        from .reviewed_imaging import ReviewedImageAdapter
        from .c_client import QualificationReader
        from .dplus_capture import DplusCaptureLease
        with self.lock:
            self._refresh()
            current,record=self._checked(source.id)
            if source!=current:raise SourceDenied("Stale reviewed dynamic observation")
        def factory(a,allowed):
            control=QualificationReader(record,a.receipt,operator,root,
                lambda r:r==record and allowed(),path=DYNAMIC_SOCKET,expected_uid=HELPER_UID,capture=True)
            return DplusCaptureLease(record,control,expected_digest,domain=a.domain)
        return ReviewedImageAdapter(self.db,record,source,operator,root,parts,name,attempt,expected_digest,
            source_current=lambda r:self._pinned_current(source,r),lease_factory=factory,
            registry=self,parent_pin=parent_pin,reviewed_retries=retries)
