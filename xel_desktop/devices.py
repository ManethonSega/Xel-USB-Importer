"""Read-only inventory of attached USB disks. No raw opens or protection changes.

This is discovery only. It deliberately has no physical acquisition route until
the platform-specific protection authority and its qualification exist.
"""
import json
import os
from pathlib import Path
import subprocess

def windows_inventory():
    system=Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    code=r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
@(
Get-Disk | Where-Object { $_.BusType -eq 'USB' } | ForEach-Object {
 [PSCustomObject]@{
  name=[string]$_.FriendlyName
  number=[int]$_.Number
  size=[uint64]$_.Size
  readonly=[bool]$_.IsReadOnly
  system=[bool]($_.IsSystem -or $_.IsBoot)
  offline=[bool]$_.IsOffline
 }
}
) | ConvertTo-Json -Compress
"""
    # Output (if any) is public disk metadata. Do not execute anything
    # derived from observed device names. No shell/elevation.
    result=subprocess.run([str(system),"-NoProfile","-NonInteractive","-Command",code],
                          stdin=subprocess.DEVNULL,capture_output=True,timeout=10,
                          check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    data=json.loads(result.stdout.decode("utf-8-sig",errors="strict") or "[]")
    if isinstance(data,dict):data=[data]
    if not isinstance(data,list):raise ValueError("Invalid Windows disk inventory")
    for item in data:
        if not (isinstance(item,dict) and type(item.get("number")) is int and
                type(item.get("size")) is int and type(item.get("readonly")) is bool):
            raise ValueError("Incomplete Windows disk observation")
        item["reason"]="System disk excluded" if item.get("system") else "Protection and acquisition authority not qualified"
    return data

def linux_inventory(sysfs=Path("/sys/class/block")):
    out=[]
    for node in sorted(sysfs.iterdir()):
        try:
            resolved=node.resolve(strict=True)
            if (node/"partition").exists() or not any(p.startswith("usb") for p in resolved.parts):
                continue
            size=int((node/"size").read_text().strip())*512
            ro=(node/"ro").read_text().strip()
            if ro not in ("0","1") or size<=0:continue
            out.append({"name":node.name,"size":size,"readonly":ro=="1",
                        "reason":"Protection and acquisition authority not qualified"})
        except (OSError,ValueError):
            continue
    return out

def inventory():
    return windows_inventory() if os.name=="nt" else linux_inventory()
