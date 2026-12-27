"""One ordinary desktop workflow against externally provided native broker bytes.
Hosted disposable lab only. Runs without raw paths and uses the real job DB.
"""
import hashlib,json,os,sys
from pathlib import Path
from xel_desktop.jobs import Workspace
from xel_desktop.live import list_sources


def exercise(state,name,known,deleted,expected_sha):
    ws=Workspace(state/'state');out=state/'output';out.mkdir()
    (ws.state/'device-authority.json').write_text(sys.stdin.readline(),encoding='ascii')
    sources=list_sources(ws.state);assert len(sources)==1
    image=ws.register_live(sources[0]['key']);ws.index(image)
    files=[r for r in ws.page(image,search=name) if r['kind']=='file' and not r['problem'] and json.loads(r['path'])[-1].casefold()==name.casefold()]
    assert len(files)==1,files
    job=ws.submit(image,out,'files',[files[0]['id']]);ws.run(job)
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
