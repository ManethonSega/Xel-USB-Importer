"""Actual TSK/PhotoRec worker for exact built-in fixture images only.

No arbitrary image is passed to a native parser: the worker copies already
hash-validated known bytes to its own disposable, read-only regular file.
The output is checked against the selected fixture inventory. This is native
application-path qualification, not general filesystem or live USB support.
"""
import hashlib
import os
from pathlib import Path
import re
import tempfile

from . import raw_fixture as fixture
from .tool_engines import tsk_argv, photorec_argv
from .native_process import run
from .native_reader import seal_image

class NativeFixtureDenied(RuntimeError):pass

def enabled():
    return os.environ.get("XEL_NATIVE_FIXTURE_RECOVERY")=="1"

def recover(data,entries,mode,types,free_only,authorized=lambda:True):
    if fixture.known_medium(fixture.sha(data)) is None:
        raise NativeFixtureDenied("Native fixture worker requires an exact built-in raw image")
    with tempfile.TemporaryDirectory(prefix="xel-native-fixture-") as directory:
        work=Path(directory);fd=seal_image(data)
        try:
            expected={e["id"]:data[e["offset"]:e["offset"]+e["bytes"]] for e in entries if e["kind"]=="file"}
            result={}
            if mode in ("extract","metadata"):
                listing=run(tsk_argv("fls",fd,offset=fixture.START,deleted=mode=="metadata"),[fd],work,authorized).decode(errors="strict")
                addresses={}
                for line in listing.splitlines():
                    m=re.search(r"([0-9]+(?:-[0-9]+){0,2}):\s+(.+)$",line)
                    if m:addresses.setdefault(m[2],[]).append(m[1])
                for e in entries:
                    if e["kind"]!="file":continue
                    name="/".join(e["path"])
                    # FAT deleted first character may be displayed as '_' or omitted.
                    alternatives=[name]
                    if e["deleted"] and name.startswith("_"):alternatives.extend((name[1:],"?"+name[1:]))
                    ids=[address for n in alternatives for address in addresses.get(n,[])]
                    if len(ids)!=1:raise NativeFixtureDenied("Native metadata address is missing or ambiguous")
                    result[e["id"]]=run(tsk_argv("icat",fd,offset=fixture.START,inode=ids[0],deleted=e["deleted"]),[fd],work,authorized)
            elif mode=="deep":
                run(photorec_argv(fd,work/"carved",types,free_only),[fd],work,authorized,timeout=90)
                candidates={}
                for path in work.glob("carved.*/**/*"):
                    if path.is_file() and not path.is_symlink() and path.stat().st_size<=len(data):
                        payload=path.read_bytes()
                        candidates[hashlib.sha256(payload).hexdigest()]=payload
                for entry_id,payload in expected.items():
                    found=candidates.get(hashlib.sha256(payload).hexdigest())
                    if found is None:raise NativeFixtureDenied("PhotoRec did not return every expected selected fixture signature")
                    result[entry_id]=found
            else:raise NativeFixtureDenied("Unsupported native fixture operation")
            if result!=expected:raise NativeFixtureDenied("Native recovery output differs from expected selected fixture bytes")
            if not authorized() or hashlib.sha256(os.pread(fd,len(data),0)).hexdigest()!=fixture.sha(data):
                raise NativeFixtureDenied("Native parser changed its disposable input")
            return result
        finally:os.close(fd)
