"""Read-only qualification helpers for Run 21 format candidates.

These are deliberately not connected to image registration.  Passing metadata
inspection does not establish allocation semantics, deleted-file recovery, or
the whole-image identity needed by ArchiveEngine.
"""
import json
import os

from .devices import SourceDenied
from .engine_identity import checked_tool
from . import native_process
from .tool_engines import regular_readonly

QEMU_FORMATS={"vpc","vhdx","dmg","qcow2"}
LIBYAL={"ewfinfo":"EWF/E01","fsapfsinfo":"APFS","fsntfsinfo":"NTFS","bdeinfo":"BitLocker"}


def qemu_info(fd,work,authorized):
    if os.environ.get("XEL_RUN21_SYNTHETIC_FORMAT_LAB")!="1":
        raise SourceDenied("QEMU probing is restricted to the synthetic Run 21 laboratory")
    source=regular_readonly(fd)
    raw=native_process.run([checked_tool("qemu-img"),"info","--output=json","--force-share",source],
                           [fd],work,authorized,timeout=20,limit=1024**2)
    try:info=json.loads(raw)
    except (json.JSONDecodeError,UnicodeDecodeError) as exc:raise SourceDenied("QEMU returned invalid metadata") from exc
    if type(info) is not dict or info.get("format") not in QEMU_FORMATS:
        raise SourceDenied("Container format is outside the Run 21 candidate allowlist")
    if any(key in info for key in ("backing-filename","full-backing-filename","data-file")):
        raise SourceDenied("External backing or data files are not allowed")
    size=info.get("virtual-size")
    if type(size) is not int or not 0<size<=8*1024**4:raise SourceDenied("Invalid or excessive virtual size")
    specifics=info.get("format-specific",{}).get("data",{}) if type(info.get("format-specific")) is dict else {}
    if type(specifics) is dict and (specifics.get("encrypted") or specifics.get("encrypt")):
        raise SourceDenied("Encrypted QEMU containers are not adopted")
    return {"format":info["format"],"virtual_size":size,"actual_size":info.get("actual-size"),
            "decision":"synthetic-metadata-only-not-adopted"}


def libyal_info(name,fd,work,authorized):
    if name not in LIBYAL:raise ValueError("Unknown libyal candidate")
    if os.environ.get("XEL_RUN21_SYNTHETIC_FORMAT_LAB")!="1":
        raise SourceDenied("Libyal probing is restricted to the synthetic Run 21 laboratory")
    source=regular_readonly(fd)
    output=native_process.run([checked_tool(name),source],[fd],work,authorized,timeout=20,limit=1024**2)
    if not output.strip():raise SourceDenied("Libyal candidate returned no metadata")
    return {"format":LIBYAL[name],"tool":name,"metadata":output.decode("utf-8","replace")[:16384],
            "decision":"candidate-interface-only-not-format-qualified"}


def decisions():
    return {
      "libguestfs_qemu":{"status":"rejected-for-runtime-adoption","reason":"Metadata probing cannot prove safe allocation reads, deleted-file semantics, or Xel whole-image identity. Host mounting is forbidden."},
      "libewf":{"status":"interface-evaluated-not-format-qualified","reason":"Fixed invocation and malformed refusal only. No known-good EWF or ArchiveEngine logical-reader binding."},
      "libfsapfs":{"status":"interface-evaluated-not-format-qualified","reason":"Fixed invocation and malformed refusal only. No known-good APFS or deleted-file recovery claim."},
      "libfsntfs":{"status":"interface-evaluated-not-format-qualified","reason":"Fixed invocation and malformed refusal only. TSK remains the adopted NTFS reader."},
      "libbde":{"status":"rejected-for-runtime-adoption","reason":"No password handling or decrypted logical-reader identity contract is present."},
    }
