"""Verify immutable approved tool versions, binaries, notices and source bytes."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def digest(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def verify(lock_path, evidence):
    lock=json.loads(Path(lock_path).read_text())
    evidence=Path(evidence)
    arch=subprocess.check_output(['dpkg','--print-architecture'],text=True).strip()
    if arch!=lock['architecture']: raise RuntimeError('Tool architecture differs')
    for package, version in lock['packages'].items():
        actual=subprocess.check_output(['dpkg-query','-W','-f=${Version}',package],text=True)
        if actual!=version: raise RuntimeError(f'{package} version differs')
        notice=evidence/'licenses'/f'{package}.copyright'
        installed=Path('/usr/share/doc')/package/'copyright'
        if not notice.is_file() or notice.stat().st_size==0 or digest(notice)!=digest(installed):
            raise RuntimeError(f'{package} copyright evidence differs')
    for path, expected in lock['executables'].items():
        if digest(path)!=expected: raise RuntimeError(f'{path} executable differs')
    sources=evidence/'source'
    if set(p.name for p in sources.iterdir())!=set(lock['sources']):
        raise RuntimeError('Corresponding source inventory differs')
    for name, expected in lock['sources'].items():
        if digest(sources/name)!=expected: raise RuntimeError(f'{name} source archive differs')
    print('PASS: locked Debian binaries, package versions, copyright and exact corresponding source')


if __name__=='__main__': verify(*sys.argv[1:])
