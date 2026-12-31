"""Both packaged routes must read the saved artifact after releasing the USB source."""
import hashlib
import time
import uuid


def disk(letter):
    # These are genuine FAT volumes, deliberately different from both hashes
    # recognized by the sample-only reader. One boot sector imitates an MBR.
    from xel_importer.raw_fixture import whole_disk,START,SECTOR
    raw=bytearray(whole_disk('fixture-'+letter))
    if letter=='a':
        raw=raw[START*SECTOR:]
        raw[28:32]=bytes(4)
        raw[450]=0xee
    else:
        raw[440:444]=b'TEST'
    return bytes(raw)


def saved(request, target, original):
    image=request('/api/images')['images'][0]
    assert image['status']=='registered',image
    endpoint='/api/images/'+image['id']
    report=request(endpoint+'/inspect')
    assert report['supported'] and report['entries']
    before=hashlib.sha256(original.read_bytes()).digest()
    for mode,sample in [('extract',b'Saved on fixture-'),('metadata',b'Deleted but still recoverable on fixture-')]:
        name='Check-'+uuid.uuid4().hex[:12]
        job=request(endpoint+'/recover',root='archive',name=name,parts=[],mode=mode)['job']
        for _ in range(120):
            row=next(r for r in request('/api/jobs') if r['id']==job)
            if row['state'] not in ('running','queued'):break
            time.sleep(.5)
        assert row['state']=='completed',row
        assert any(p.read_bytes().startswith(sample) for p in (target/name).rglob('*') if p.is_file()),name
        print('PASS: independent saved image',mode,'verified after USB release')
    assert hashlib.sha256(original.read_bytes()).digest()==before
