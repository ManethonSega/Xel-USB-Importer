"""Read-only PCI isolation preflight; run on host only under admin review.

No binding/unbinding, reset, controller selection automation, /dev opens or
TrueNAS mutations. A singleton IOMMU group is necessary in this conservative
design, not sufficient for exclusive VM ownership or read-only protection.
"""
import argparse
import json
from pathlib import Path
import re


def inspect_controller(bdf, sysfs=Path("/sys")):
    result={"controller_class_usb":False,"isolated_group_hint":False,
            "vfio_driver_hint":False,"host_devices_absent_hint":False,"qualified":False}
    if not isinstance(bdf,str) or not re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]",bdf):
        return result
    try:
        node=(sysfs/"bus/pci/devices"/bdf).resolve(strict=True)
        if not node.is_relative_to((sysfs/"devices").resolve(strict=True)) or node.name!=bdf:
            return result
        result["controller_class_usb"]=(node/"class").read_text().strip().startswith("0x0c03")
        if not result["controller_class_usb"]:return result
        group=(node/"iommu_group").resolve(strict=True)
        if not group.is_relative_to((sysfs/"kernel/iommu_groups").resolve(strict=True)):
            return result
        members={p.name for p in (group/"devices").iterdir()}
        result["isolated_group_hint"]=members=={bdf}
        result["vfio_driver_hint"]=(node/"driver").resolve(strict=True).name=="vfio-pci"
        # A USB root hub or child visible under the controller means host
        # ownership or attached devices still require review.
        result["host_devices_absent_hint"]=not any(re.fullmatch(r"usb\d+",p.name) for p in node.iterdir())
    except (OSError,ValueError,RuntimeError):
        pass
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bdf",help="Administrator-selected PCI controller address")
    args=parser.parse_args()
    print(json.dumps(inspect_controller(args.bdf),sort_keys=True,indent=2))
