"""Unqualified Linux block-event diagnostics. Never opens a device node.

Run inside the proposed guest, not on production TrueNAS. Kernel metadata is
a discovery hint, not proof of identity, read-only protection or authorization.
"""
import argparse
import json
import subprocess
import uuid

def records(lines):
    """Parse udevadm info --export-db or monitor --property records."""
    current={}
    for raw in lines:
        line=raw.rstrip("\r\n")
        if not line:
            if current:
                yield current
                current={}
        elif line.startswith("E: "):
            key,sep,value=line[3:].partition("=")
            if sep:current[key]=value
        elif "=" in line and not line.startswith(("P: ","N: ","S: ")):
            key,_,value=line.partition("=")
            if key.isupper():current[key]=value
    if current:yield current

class Inventory:
    def __init__(self):
        self.disks={}
        self.partitions={}
    
    @staticmethod
    def _usb(row):
        return row.get("SUBSYSTEM")=="block" and row.get("ID_BUS")=="usb"
    
    def event(self,row):
        path=row.get("DEVPATH")
        if not path or not path.startswith("/devices/"):return []
        action=row.get("ACTION","add")
        kind=row.get("DEVTYPE")
        changes=[]
        if action=="remove":
            if path in self.disks:
                old=self.disks.pop(path)
                self.partitions={p:v for p,v in self.partitions.items() if not p.startswith(path+"/")}
                changes.append({"kind":"removed","connection":old["connection"],"qualified":False})
            elif path in self.partitions:
                self.partitions.pop(path)
            return changes
        if kind=="disk" and self._usb(row):
            old=self.disks.get(path)
            # Even a repeated change invalidates the diagnostic connection.
            if old:
                changes.append({"kind":"removed","connection":old["connection"],"qualified":False})
                self.partitions={p:v for p,v in self.partitions.items() if not p.startswith(path+"/")}
            current={"connection":uuid.uuid4().hex,"port_hint":row.get("ID_PATH"),"model":row.get("ID_MODEL"),
                     "serial_hint":row.get("ID_SERIAL_SHORT"),"disk_sequence":row.get("DISKSEQ"),
                     "medium_hint":row.get("ID_FS_UUID"),"filesystem":row.get("ID_FS_TYPE"),
                     "read_only":None,"qualified":False}
            self.disks[path]=current
            changes.append({"kind":"candidate",**current})
        elif kind=="partition":
            parent=path.rsplit("/",1)[0]
            if parent in self.disks:
                self.partitions[path]={"partition":row.get("ID_PART_ENTRY_NUMBER"),"filesystem":row.get("ID_FS_TYPE"),
                                       "label":row.get("ID_FS_LABEL"),"uuid_hint":row.get("ID_FS_UUID"),"qualified":False}
        return changes

    def snapshot(self):
        return [{**d,"partitions":[p for path,p in self.partitions.items() if path.startswith(key+"/")]}
                for key,d in self.disks.items()]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--watch",action="store_true")
    args=parser.parse_args()
    inventory=Inventory()
    try:
        # Keep monitor running before reading initial inventory so intervening events
        # can be reconciled. This diagnostic never grants source permissions.
        monitor=subprocess.Popen(["udevadm","monitor","--udev","--property","--subsystem-match=block"],
                                 stdout=subprocess.PIPE,text=True) if args.watch else None
        try:
            startup=subprocess.run(["udevadm","info","--export-db"],capture_output=True,text=True,check=True,timeout=10)
            rows=list(records(startup.stdout.splitlines()))
            for row in sorted(rows,key=lambda r:r.get("DEVTYPE")!="disk"):inventory.event(row)
            print(json.dumps({"qualified":False,"candidates":inventory.snapshot()}),flush=True)
            if monitor:
                for row in records(monitor.stdout):
                    for event in inventory.event(row):
                        print(json.dumps(event),flush=True)
                    print(json.dumps({"qualified":False,"candidates":inventory.snapshot()}),flush=True)
        finally:
            if monitor:
                monitor.terminate();monitor.wait(timeout=5);monitor.stdout.close()
    except (OSError,subprocess.SubprocessError) as exc:
        print(json.dumps({"qualified":False,"error":"udev inventory unavailable","type":type(exc).__name__}))
        return 2
    return 0
if __name__=="__main__":
    raise SystemExit(main())
