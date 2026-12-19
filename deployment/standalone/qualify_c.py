"""Offline image check: actual C metadata parser and deny-only worker boundary.

All paths are generated under a temporary directory, not host device paths.
It is deliberately not a controller, hotplug or physical I/O test.
"""
from pathlib import Path
import tempfile

from xel_importer.c_source import GuestPolicy,LinuxInventory,ConnectionTracker,SourceLease,LeaseChecks,SourceDenied
from xel_importer.c_adapter import CAdapter
from xel_importer.db import Database
from xel_importer.auth import password_hash


def main():
    with tempfile.TemporaryDirectory(prefix="xel-c-package-") as tmp:
        base=Path(tmp);sys=base/"sys";block=sys/"class/block";block.mkdir(parents=True)
        controller=sys/"devices/pci0000:00/0000:00:14.0"
        usb=controller/"usb1/1-2";iface=usb/"1-2:1.0"
        disk=iface/"host0/target0:0:0/0:0:0:0/block/sda";disk.mkdir(parents=True)
        for path,value in [(controller/"class","0x0c0330"),(usb/"idVendor","1234"),(usb/"idProduct","abcd"),
                           (usb/"devpath","2"),(iface/"bInterfaceClass","08"),(disk/"dev","8:0"),
                           (disk/"diskseq","1"),(disk/"size","2048"),(disk/"ro","1"),
                           (disk/"queue/logical_block_size","512"),(disk/"device/model","Package fixture")]:
            path.parent.mkdir(parents=True,exist_ok=True);path.write_text(value)
        (disk/"holders").mkdir();(block/"sda").symlink_to(disk)
        mount=base/"mountinfo";mount.write_text("1 0 0:1 / / rw - tmpfs tmpfs rw\n")
        swaps=base/"swaps";swaps.write_text("Filename Type Size Used Priority\n")
        inventory=LinuxInventory(GuestPolicy("0000:00:14.0",frozenset({"usb1/2"})),sys,mount,swaps)
        db=Database(base/"state")
        with db.connect() as c:c.execute("INSERT INTO users VALUES(1,'fixture',?)",(password_hash("package-fixture-only"),))
        adapter=CAdapter(db,inventory)
        [source]=adapter.discover()
        assert adapter.describe(source.id,1)["source_eligible_hint"]
        adapter.decide(source.id,1,"once")
        try:adapter.open_readonly(source.id,1)
        except SourceDenied:pass
        else:raise AssertionError("Physical acquisition unexpectedly enabled")
        try:adapter.qualification_reader(source.id,1,"ungranted-root",[],"qualification")
        except SourceDenied:pass
        else:raise AssertionError("Independent application destination gate ignored")
        record=inventory.scan()[0]
        try:SourceLease(record,lambda r:LeaseChecks(True,True,True,True,False))
        except SourceDenied:pass
        else:raise AssertionError("Missing target gate was ignored")
        (disk/"diskseq").write_text("2")
        [replacement]=adapter.discover()
        assert replacement.id!=source.id and adapter.describe(replacement.id,1)["authorization"]=="ask"
        (disk/"ro").write_text("0")
        [writable]=adapter.discover()
        assert not adapter.describe(writable.id,1)["source_eligible_hint"]
        adapter.shutdown()
        print("PASS: packaged C guest metadata, epoch invalidation, writable denial and closed physical gate (generated sysfs only)")


if __name__=="__main__":main()
