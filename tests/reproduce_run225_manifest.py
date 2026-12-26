"""Reproduce the hosted lab's expected.json byte stream without any disk images.

Run with Python 3.12. This computes a reference manifest from the published
workload specification, independent of the importer, filesystem and SMB server.
"""
import argparse
import hashlib
import json
import random
import sys

from lab_run225_inventory_scale import MIB, PAYLOAD_WORKLOADS, payload_specs


def reference(workload):
    rows = {}
    stamp = 1700000000
    generator = random.Random('xel-run225-' + workload)
    for parts, size in payload_specs(workload):
        for end in range(1,len(parts)):
            rows['/'.join(parts[:end])] = ['dir', stamp]
        digest = hashlib.sha256()
        for start in range(0,size,MIB):
            digest.update(generator.randbytes(min(MIB,size-start)))
        rows['/'.join(parts)] = ['file', size, digest.hexdigest(), stamp]
    return json.dumps(rows,sort_keys=True).encode('ascii')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workload',choices=PAYLOAD_WORKLOADS)
    sys.stdout.buffer.write(reference(parser.parse_args().workload))
