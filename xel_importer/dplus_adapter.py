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
            "candidates": authority["candidates"],
            "configured_ports": 0,
            "eligible_hints": authority["protected"],
            "authority": authority,
        }
