"""Web-facing D+ adapter: diagnostic status only, no physical acquisition."""
from .devices import DisabledAdapter
from .dplus_authority import helper_health


class DplusAdapter(DisabledAdapter):
    def __init__(self):
        super().__init__("D+")

    def summary(self, *, refresh=True):
        health = helper_health()
        return {"adapter": "restricted static helper", "state": "TARGET_QUALIFICATION_REQUIRED",
                "candidates": health["candidates"], "configured_ports": 0,
                "eligible_hints": 0, "authority": health}
