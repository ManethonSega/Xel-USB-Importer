"""Read-only guest inventory probe. Never opens a device node or mounts a filesystem."""
from pathlib import Path
import argparse
import json
import time
import uuid

def usb_inventory(sysfs=Path("/sys/bus/usb/devices")):
    if not sysfs.is_dir():
        return {"available":False,"candidates":[],"qualified":False}
    candidates=[]
    for node in sorted(sysfs.iterdir()):
        try:
            if (node/"bInterfaceClass").read_text().strip().lower()=="08":
                # A mass-storage interface is only a candidate, not an authorized drive.
                candidates.append({"interface":node.name,"qualified":False})
        except OSError:
            continue
    return {"available":True,"candidates":candidates,"qualified":False}

class CandidateObserver:
    """Poll for candidate presence; udev-driven connection identity is owed in Run 2."""
    def __init__(self):
        self.seen={}
    def update(self,inventory):
        current={row["interface"] for row in inventory["candidates"]} if inventory["available"] else set()
        events=[]
        for name in sorted(set(self.seen)-current):
            events.append({"kind":"removed","interface":name,"id":self.seen.pop(name),"qualified":False})
        for name in sorted(current-set(self.seen)):
            self.seen[name]=uuid.uuid4().hex
            events.append({"kind":"candidate","interface":name,"id":self.seen[name],"qualified":False})
        return events

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--watch",action="store_true")
    args=parser.parse_args()
    if not args.watch:
        print(json.dumps(usb_inventory(),indent=2))
    else:
        observer=CandidateObserver()
        try:
            while True:
                for event in observer.update(usb_inventory()):
                    print(json.dumps(event),flush=True)
                time.sleep(1)
        except KeyboardInterrupt:
            pass
