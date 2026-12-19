"""CI-only sidecar entrypoint. Actual mapped loop, generated USB/monitor metadata.
Never included as a deployable service. Host lab creates the loop and all inputs.
"""
from pathlib import Path
import os
import re
from dataclasses import replace
from xel_importer.c_source import BlockIdentity, SourceDenied
from xel_importer.c_authority import trusted_json
from xel_importer.dplus_authority import (DplusPolicy, DplusAuthority, runtime_guard,
    POLICY, TICKET, DESTINATION, serve_authority)

config = DplusPolicy.load()
data = trusted_json(POLICY.parent / "lab-record.json")
data["dev"] = tuple(data["dev"])
data["partitions"] = ()
record = BlockIdentity(**data)
if not re.fullmatch(r"/sys/devices/virtual/block/loop[0-9]+", record.path):
    raise SourceDenied("CI fixture only")
assert config.matches(record) and runtime_guard(config)
try:
    fd = os.open("/dev/" + config.node, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
except OSError:
    print("PASS: non-root cap-free static device mapping refused writable open", flush=True)
else:
    os.close(fd)
    raise SourceDenied("Writable mapping unexpectedly opened")


class LabInventory:
    def scan(self):
        path = Path(record.path)
        try:
            actual = replace(record, dev=tuple(map(int, (path/"dev").read_text().split(":"))),
                diskseq=int((path/"diskseq").read_text()), size=int((path/"size").read_text())*512,
                sector=int((path/"queue/logical_block_size").read_text()), read_only=(path/"ro").read_text().strip()=="1")
            return [actual] if actual.read_only else []
        except (OSError, ValueError):
            return []


class LabMonitor:
    def changed(self):
        signal = trusted_json(POLICY.parent/"lab-monitor.json")
        if signal == {"state":"lost"}:
            raise SourceDenied("Injected monitor loss")
        return signal != {"state":"present"}


authority = DplusAuthority(config, LabInventory(), LabMonitor(), guard=lambda: runtime_guard(config),
    policy_current=lambda: DplusPolicy.load()==config,
    ticket=lambda: trusted_json(TICKET), destination=lambda: trusted_json(DESTINATION))
serve_authority(authority)
