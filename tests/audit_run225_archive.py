"""Audit the trusted Run 22.5 development archive without extraction or Docker.

Run in the matching checkout with PYTHONPATH=. and the manifest SHA-256
recorded independently by the build. This covers the current uncompressed
docker-save layout. It cannot verify publisher identity or a deployed service.
"""
import argparse
import hashlib
import json
import re
import shlex
from pathlib import Path, PurePosixPath
import tarfile

from deployment.standalone import bundle_metadata

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ('static/app.js', 'static/style.css', 'static/index.html')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def member_path(name):
    path = PurePosixPath(name)
    require(not path.is_absolute() and '..' not in path.parts, 'Nonlocal archive member')
    return path


def read_member(archive, item):
    require(item.isfile() and item.size <= 16 * 1024**2, 'Expected a bounded regular member')
    with archive.extractfile(item) as source:
        return source.read()


def checkout(path):
    item = ROOT / path
    require(item.resolve().is_relative_to(ROOT) and not item.is_symlink() and item.is_file(),
            'Missing or nonlocal checkout member')
    return item.read_bytes()


def required_members(suffix):
    # Parse the fixed development recipe as data, without executing the shell.
    recipe = checkout('deployment/standalone/build_bundle.sh').decode()
    commands = [shlex.split(line) for line in recipe.replace(chr(92) + chr(10), ' ').splitlines()
                if line.startswith('tar -czf ')]
    lists = [args[3:] for args in commands if args[2] == '$archive' + suffix]
    require(len(lists)==1,'Ambiguous package recipe')
    items=lists[0]
    modules='deployment/standalone/import_service_modules.txt'
    if suffix in ('.c-config.tar.gz','.dplus-disabled.tar.gz'):
        require(items[-3:]==['--verbatim-files-from','-T',modules],'Unexpected module recipe')
        raw=checkout(modules)
        require(0<len(raw)<=65536,'Missing or excessive module list')
        paths=raw.decode('ascii').splitlines()
        require(paths and all(re.fullmatch(r'xel_importer/[a-zA-Z0-9_]+\.py',p) for p in paths),
                'Unexpected module path')
        items=items[:-3]+paths
    require(items and len(items)==len(set(items)) and all(
        p and not p.startswith('-') and str(member_path(p))==p for p in items),
        'Ambiguous package file list')
    return set(items)


def reader_hash(text):
    matches = re.findall(r'^([0-9a-f]{64})  /usr/local/bin/xel-fs-reader$', text, flags=re.MULTILINE)
    require(len(matches) == 1, 'Expected one native reader inventory entry')
    return matches[0]


def verify_labels(labels, manifest):
    for label, field in (('org.opencontainers.image.revision', 'source_revision'),
                         ('org.opencontainers.image.base.name', 'base_image'),
                         ('org.xel.qualification', 'qualification')):
        require(labels.get(label) == manifest[field], 'Unexpected image label ' + label)


def inventory(archive, reference, required=None):
    seen = set()
    for item in archive:
        path = member_path(item.name)
        require(path not in seen, 'Duplicate configuration file')
        require(read_member(archive, item) == reference(path), 'Configuration differs from checkout')
        seen.add(path)
    require(seen, 'Empty configuration archive')
    if required is not None:
        require({str(path) for path in seen} == required, 'Configuration member list differs')
    return len(seen)


def verify_layer(stream, digest, expected):
    require('sha256:' + hashlib.file_digest(stream, 'sha256').hexdigest() == digest,
            'Layer digest mismatch')
    stream.seek(0)
    found = {}
    parents = {p for name in expected for p in PurePosixPath(name).parents}
    with tarfile.open(fileobj=stream, mode='r:') as layer:
        for item in layer:
            path = member_path(item.name)
            name = str(path)
            if path.name.startswith('.wh.'):
                hidden = path.parent if path.name == '.wh..wh..opq' else path.parent / path.name[4:]
                require(hidden not in parents and str(hidden) not in expected, 'Hidden runtime member')
            if path in parents:
                require(item.isdir(), 'Replaced runtime ancestor')
            if name in expected:
                require(name not in found, 'Repeated runtime file')
                data = read_member(layer, item)
                found[name] = hashlib.sha256(data).hexdigest()
    return found


def verify_visible(found, expected):
    # The base image already contains blkid. The pinned layer upgrades it.
    # A later replacement overrides the prior regular file, in image order.
    require(found == expected, 'Missing or changed final runtime files')


def check_receipt(archive, revision, receipt):
    actual = bundle_metadata.receipt(archive, revision)
    require(actual == receipt, 'Manifest differs from the independent build receipt')
    return json.loads(Path(str(archive) + '.manifest.json').read_text(encoding='utf-8'))


def audit(archive, revision, receipt):
    manifest = check_receipt(archive, revision, receipt)
    configs = {}
    for suffix in ('.config.tar.gz', '.c-config.tar.gz', '.dplus-disabled.tar.gz'):
        with tarfile.open(str(archive) + suffix, mode='r:gz') as package:
            configs[suffix] = inventory(package, checkout, required_members(suffix))

    lock = json.loads(checkout('deployment/standalone/run225-tool-lock.json'))
    require(lock['intake_base'] == manifest['base_image'], 'Unexpected base image')
    files = sorted(p.name for p in (ROOT / 'xel_importer').glob('*.py')) + list(ASSETS)
    expected = {'opt/xel-importer/xel_importer/' + name:
                hashlib.sha256(checkout('xel_importer/' + name)).hexdigest() for name in files}
    expected.update({key.lstrip('/'): value for key, value in lock['executables'].items()})

    listing = Path(str(archive) + '.inventory.txt').read_text(encoding='utf-8')
    reader = 'usr/local/bin/xel-fs-reader'
    expected[reader] = reader_hash(listing)
    with tarfile.open(archive, mode='r:') as image:
        names = image.getnames()
        require(len(names) == len(set(names)), 'Repeated image member')
        description, = json.loads(read_member(image, image.getmember('manifest.json')))
        config = read_member(image, image.getmember(description['Config']))
        require('sha256:' + hashlib.sha256(config).hexdigest() == manifest['image_id'],
                'Unexpected image configuration')
        settings = json.loads(config)
        verify_labels(settings['config']['Labels'], manifest)
        require((settings['os'], settings['architecture'], settings['config']['User']) ==
                ('linux', 'amd64', '10001:10001'), 'Unexpected platform or account')
        ids = settings['rootfs']['diff_ids']
        found = {}
        for name, digest in zip(description['Layers'], ids, strict=True):
            layer = image.getmember(name)
            require(layer.isfile(), 'Expected a regular layer')
            with image.extractfile(layer) as stream:
                found.update(verify_layer(stream, digest, expected))
        verify_visible(found, expected)
    return dict(revision=revision, image_id=manifest['image_id'], manifest_sha256=receipt,
                layers=len(ids), configuration_files=configs, application_files=len(files),
                locked_executables=sorted(lock['executables']), native_reader_sha256=expected[reader])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('revision')
    parser.add_argument('manifest_sha256')
    args = parser.parse_args()
    print(json.dumps(audit(args.archive, args.revision, args.manifest_sha256), sort_keys=True))
