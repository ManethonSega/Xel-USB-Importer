"""One ordinary desktop workflow against externally provided native broker bytes.
Hosted disposable lab only. Runs without raw paths and uses the real job DB.
"""
import hashlib,json,os,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import threading
from xel_desktop.jobs import Workspace
from xel_desktop.live import list_sources


def exercise(state,name,known,deleted,expected_sha):
    ws=Workspace(state/'state');out=state/'output';out.mkdir()
    (ws.state/'device-authority.json').write_text(sys.stdin.readline(),encoding='ascii')
    sources={s['key']:s for s in list_sources(ws.state)};assert 'hosted-generated' in sources
    image=ws.register_live('hosted-generated');ws.index(image)
    files=[r for r in ws.page(image,search=name) if r['kind']=='file' and not r['problem'] and json.loads(r['path'])[-1].casefold()==name.casefold()]
    assert len(files)==1,files
    job=ws.submit(image,out,'files',[files[0]['id']])
    if 'hosted-second' in sources:
        second=ws.register_live('hosted-second');ws.index(second)
        candidates=[r for r in ws.page(second,search=name) if r['kind']=='file' and not r['problem'] and json.loads(r['path'])[-1].casefold()==name.casefold()]
        assert len(candidates)==1
        other=ws.submit(second,out,'files',[candidates[0]['id']])
        barrier=threading.Barrier(2,timeout=60)
        # Both independent native-source jobs must be active at publication.
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(ws.run,job,after_publish=lambda _:barrier.wait());b=pool.submit(ws.run,other,after_publish=lambda _:barrier.wait())
            a.result();b.result()
        assert ws.job(other)['status']=='verified'
        expected=b'Xel second disposable marker' if os.name=='nt' else b'Saved on fixture-b\n'
        assert (Path(ws.job(other)['output'])/'files'/Path(*json.loads(candidates[0]['path']))).read_bytes()==expected
        print('PASS two distinct native protected devices simultaneously imported independently verified data',flush=True)
    else:ws.run(job)
    assert ws.job(job)['status']=='verified'
    assert (Path(ws.job(job)['output'])/'files'/Path(*json.loads(files[0]['path']))).read_bytes()==known
    rows=[r for r in ws.page(image,deleted=1) if r['kind']=='file' and not r['problem'] and r['size']==len(deleted)]
    assert rows,'No known-size deleted candidate'
    recovery=ws.submit(image,out,'deleted',[r['id'] for r in rows]);ws.run(recovery)
    assert ws.job(recovery)['status']=='verified'
    assert deleted in [p.read_bytes() for p in (Path(ws.job(recovery)['output'])/'files').glob('*.bin')]
    raw=ws.submit(image,out,'image');ws.run(raw)
    result=Path(ws.job(raw)['output'])/'files/disk.raw'
    with result.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
    assert actual==expected_sha==ws.image(image)['sha']
    assert ws.job(raw)['status']=='verified' and ws.report(raw)['source_baseline_sha256']==actual
    imported=ws.register(result);ws.index(imported)
    assert ws.page(imported,search=name),'Saved image failed reopen'
    print('PASS desktop protected-source register, browse, selected copy, direct deleted recovery, full raw image and saved-image reopen',flush=True)


if __name__=='__main__':
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Hosted disposable lab only')
    windows=os.name=='nt'
    exercise(Path(sys.argv[1]),'known.txt' if windows else 'HELLO.TXT',b'Xel disposable marker' if windows else b'Saved on fixture-a\n',b'Xel deleted candidate on generated Windows disk' if windows else b'Deleted but still recoverable on fixture-a\n',sys.argv[2])
