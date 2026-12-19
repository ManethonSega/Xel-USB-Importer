"""One executable identity contract for native engines and diagnostics.

The packaged runtime requires its build-time manifest. An unpackaged developer
checkout may lack it; a present but invalid manifest never permits execution.
This check assumes the packaged executable tree is independently read-only.
It is not a defense against a concurrent privileged host replacement.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil

TOOL_HASHES=Path('/opt/xel-importer/tool-sha256.txt')


def _entries(manifest):
    with manifest.open('r',encoding='ascii') as f:
        text=f.read(65537)
    if len(text)>65536:raise ValueError('Executable manifest too large')
    entries={}
    for line in text.splitlines():
        digest,path=line.split(None,1)
        name=Path(path).name
        if not re.fullmatch(r'[a-f0-9]{64}',digest) or not Path(path).is_absolute() or name in entries:
            raise ValueError('Invalid or duplicate executable identity')
        entries[name]=(digest,path)
    if not entries:raise ValueError('Empty executable manifest')
    return entries


def status(name,actual,manifest=None):
    if not actual:return 'missing'
    manifest=TOOL_HASHES if manifest is None else manifest
    try:entries=_entries(manifest)
    except FileNotFoundError:
        return 'unavailable' if os.environ.get('XEL_REQUIRE_TOOL_MANIFEST')=='1' else 'not recorded'
    except (OSError,ValueError,UnicodeError):return 'unavailable'
    if name not in entries:return 'unavailable'
    digest,path=entries[name]
    if actual!=path:return 'mismatch'
    try:
        with open(actual,'rb') as f:
            return 'matches' if hashlib.file_digest(f,'sha256').hexdigest()==digest else 'mismatch'
    except OSError:return 'unavailable'


def checked_tool(name):
    actual=shutil.which(name)
    if status(name,actual) not in ('matches','not recorded'):
        raise RuntimeError(name+' executable identity is unavailable or unverified')
    return actual
