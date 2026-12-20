"""Hosted test-only, generated regular ext4 image; never mount or open a device.

Qualifies a >4 GiB logical sparse file across the 32-bit boundary, full bytes
(not merely first/last samples), and an 80-level Unicode/hidden/empty tree.
Does not qualify dense disk throughput or the independent C + SMB UI path.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

from xel_importer.native_reader import ImageReader

CHUNK = 1024 * 1024
LENGTH = 2**32 + 3 * CHUNK + 17


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while block := f.read(CHUNK):
            h.update(block)
    return h.hexdigest()


def main():
    with tempfile.TemporaryDirectory(prefix='xel-run18-scale-') as tmp:
        base = Path(tmp)
        tree = base / 'source-tree'
        tree.mkdir()
        large = tree / 'large.bin'
        with large.open('xb') as f:
            f.truncate(LENGTH)
            for i, offset in enumerate((0, CHUNK - 13, 2**32 - 13, 2**32 + CHUNK, LENGTH - 17)):
                f.seek(offset)
                f.write(bytes([i + 1]) * 17)
        # Independent ground truth, computed on the ordinary generated file.
        expected = digest(large)
        deep = tuple(f'd{i:03}' for i in range(80))
        leaf = tree.joinpath(*deep)
        leaf.mkdir(parents=True)
        (leaf / '.études-مرحبا.txt').write_bytes(b'Independent deep payload\n')
        (leaf / 'Empty').mkdir()
        image = base / 'regular.img'
        with image.open('xb') as f:
            f.truncate(64 * CHUNK)
        # e2fsprogs copies sparse extents from source tree; no device path,
        # mount, root privilege, runtime dependency or original input.
        subprocess.run(['mkfs.ext4', '-q', '-F', '-d', str(tree), str(image)],
                       check=True, timeout=90)
        before = digest(image)
        start = time.monotonic()
        output = base / 'verified-payload.bin'
        with ImageReader(image.read_bytes(), persistent=True) as reader:
            [volume] = reader.inventory()
            assert volume.status == 'readable' and volume.filesystem == 'ext4', volume
            entries = {e.path: e for e in volume.entries}
            assert entries[('large.bin',)].size == LENGTH
            assert entries[(*deep, 'Empty')].kind == 'dir'
            assert reader.read(volume.id, (*deep, '.études-مرحبا.txt'), 0, CHUNK) == b'Independent deep payload\n'
            with output.open('xb') as f:
                for offset in range(0, LENGTH, CHUNK):
                    block = reader.read(volume.id, ('large.bin',), offset, min(CHUNK, LENGTH - offset))
                    assert len(block) == min(CHUNK, LENGTH - offset)
                    f.write(block)
            assert reader.read(volume.id, ('large.bin',), LENGTH, 1) == b''
        actual = digest(output)
        assert output.stat().st_size == LENGTH and actual == expected
        assert digest(image) == before
        print(json.dumps({'status': 'PASS', 'logical_payload_bytes': LENGTH,
                          'source_allocated_bytes': large.stat().st_blocks * 512,
                          'source_sha256': expected, 'copied_sha256': actual,
                          'unchanged_image_sha256': before, 'deep_components': len(deep),
                          'wall_seconds_including_readback': round(time.monotonic() - start, 3),
                          'scope': 'sealed disposable ext4 parser and full output, not C/SMB or dense throughput'}, sort_keys=True))


if __name__ == '__main__':
    main()
