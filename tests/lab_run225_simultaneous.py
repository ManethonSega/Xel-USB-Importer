"""Up to three generated disks and helpers, one unprivileged HTTPS app and queue."""
from contextlib import ExitStack,contextmanager
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import select
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch
import uuid

from xel_importer import mounted_session
from xel_importer.dplus_authority import DYNAMIC_SOCKET
from xel_importer.dplus_hotplug import HostHotplugPolicy
from xel_importer.dplus_profile import DeploymentReview,PROFILE
from xel_importer.generation_journal import JournalStore
from xel_importer.generation_controller import supervisor_session
from lab_reviewed_loop import browser_fixture,browser_manifest,BROWSER_FILES
from test_dplus_hotplug import source,policy_row


def exercise(origin,passwords,params,app):
    from playwright.sync_api import sync_playwright
    with socket.socket(fileno=params['sync']) as sync,sync_playwright() as pw:
        sync.settimeout(75)
        browser=pw.chromium.launch()
        viewport={'width':390,'height':844} if params['case'] in ('midcopy','mid-disable','crash','recovery') else {'width':1366,'height':920}
        page=browser.new_context(ignore_https_errors=True,viewport=viewport).new_page()
        page.goto(origin)
        for key,value in [('username','operator'),('password',passwords['operator'])]:
            page.locator('#login [name="'+key+'"]').fill(value)
        page.locator('#login button').click()
        page.locator('#workspace').wait_for(state='visible')
        def post(path,body,deny=False):
            response=page.request.post(origin+'/api/'+path,data=body,
                headers={'origin':origin,'x-xel-request':'1'},timeout=60000)
            assert (response.status in (403,409) if deny else response.ok),(path,response.status,response.text())
            return response.json()
        def prepare_toggle(enable):
            from browser_smoke import navigate
            from playwright.sync_api import expect
            post('activation',dict(requested=enable),True)
            admin=browser.new_context(ignore_https_errors=True,viewport=viewport).new_page()
            admin.goto(origin)
            admin.locator('#login [name="username"]').fill('administrator')
            admin.locator('#login [name="password"]').fill(passwords['administrator'])
            admin.locator('#login button').click()
            admin.locator('#workspace').wait_for(state='visible')
            navigate(admin,'settings-panel')
            button=admin.locator('#dplus-toggle')
            expect(button).to_have_text('Enable D+' if enable else 'Disable D+',timeout=30000)
            return admin,button
        # Finish login before either disk starts publishing. A fast import
        # must not turn a mid-transfer disable test into a post-job click.
        prepared=prepare_toggle(False) if params['case']=='mid-disable' else None
        def toggle(enable):
            from playwright.sync_api import expect
            admin,button=prepared or prepare_toggle(enable)
            with admin.expect_response(lambda r:r.url==origin+'/api/activation' and r.request.method=='POST',timeout=30000) as response:
                button.click()
            assert response.value.ok,response.value.text()
            status=response.value.json()
            assert status['effective'] is enable and status['requested'] is enable and not status['release_unconfirmed'],status
            expect(button).to_have_text('Disable D+' if enable else 'Enable D+',timeout=30000)
            assert not page.request.get(origin+'/api/sources').json()['sources']
            with app.state.db.connect() as conn:
                assert not conn.execute('SELECT 1 FROM source_grants').fetchone()
            admin.screenshot(path=str(Path(params['evidence'])/(params['slots'][0]['name']+('-enabled.png' if enable else '-disabled.png'))))
            admin.close()
            print('PASS: administrator toggle, operator denied, no source grants issued, enabled',enable,flush=True)
        if params['case']=='enable':
            toggle(True)
            browser.close()
            return
        if params['case']=='recovery':
            from browser_smoke import navigate
            from playwright.sync_api import expect
            job=params['paused']
            assert not page.request.get(origin+'/api/sources').json()['sources']
            report=page.request.get(origin+'/api/imports/'+job).json()
            assert report['reviewed_import'] and report['state']=='interrupted'
            assert report['held_reservation_bytes']>0 and report['verified_files']==0
            assert report['mounted_transfer']==dict(attempt=1,release='unconfirmed',publication_verified=False)
            assert not any(e['kind']=='mounted-released' for e in report['events'])
            with app.state.db.connect() as conn:
                row=conn.execute("""SELECT r.bytes,c.attached FROM jobs j
                    JOIN reservations r ON r.job_id=j.id JOIN connections c ON c.id=j.connection_id
                    JOIN connection_details d ON d.connection_id=c.id
                    JOIN source_quarantine q ON q.device_id=d.device_id WHERE j.id=?""",(job,)).fetchone()
                assert row and tuple(row)==(report['held_reservation_bytes'],0)
                assert not conn.execute('SELECT 1 FROM source_grants').fetchone()
                rows=conn.execute("""SELECT dest_path,source_sha256,staged_sha256 FROM import_plan_entries
                    WHERE job_id=? AND kind='file' AND status='published'""",(job,)).fetchall()
                assert 0<len(rows)<params['burst_count']
                proofs={tuple(e['path']):e['publication'] for e in report['entries'] if 'publication' in e}
                assert len(proofs)==len(rows)
                csv_response=page.request.get(origin+'/api/jobs/'+job+'/report?format=csv')
                assert csv_response.ok
                import csv,io
                receipts=[r for r in csv.reader(io.StringIO(csv_response.text())) if r[0]=='publication']
                assert len(receipts)==len(rows)
                assert {r[1]:r[3] for r in receipts}=={'/'.join(k):v['sha256'] for k,v in proofs.items()}
                for path,source,staged in rows:
                    assert proofs[tuple(json.loads(path))]==dict(revision=1,sha256=source)
                    volume,*names=json.loads(path)
                    assert volume=='volume-01' and names and all(n not in ('','.','..') and '/' not in n for n in names)
                    target=Path(params['root'])/params['slots'][0]['name']/volume/Path(*names)
                    assert source==staged==hashlib.sha256(target.read_bytes()).hexdigest()
            navigate(page,'history-panel')
            card=page.locator(f'#jobs [data-job-id="{job}"]')
            expect(card).to_have_attribute('data-state','interrupted')
            expect(card.get_by_role('button',name=re.compile('Resume|Retry'))).to_have_count(0)
            card.get_by_role('button',name='View report',exact=True).click()
            expect(page.locator('#report-summary')).to_contain_text('Release unconfirmed')
            expect(page.locator('#report-summary')).not_to_contain_text('resuming')
            expect(page.locator('#report-summary')).to_contain_text('Incomplete.')
            expect(page.locator('#report-entries')).to_contain_text('Historical publication')
            expect(page.locator('#report-entries')).to_contain_text(next(iter(proofs.values()))['sha256'])
            print('PASS: historical file receipts in report, browser and CSV',len(proofs),flush=True)
            post('imports/'+job+'/resume',dict(connection=report['source_connection']),True)
            post('jobs/'+job+'/retry',dict(name='no-retry',connection=report['source_connection']),True)
            page.screenshot(path=str(Path(params['evidence'])/'crash-recovery.png'))
            browser.close()
            print('PASS: restart without profile, quarantined source, retained reservation, no stale retry, published hashes',len(rows),flush=True)
            return
        rows=page.request.get(origin+'/api/sources').json()['sources']
        sources={s['port']:s['id'] for s in rows if s.get('reviewed_c_import')}
        assert len(rows)==len(sources)==len(params['slots']),rows
        requests=[]
        screens=[]
        previous_cursor=None
        if params['case'] in ('reconnected','fresh-copy','continue'):
            with app.state.db.connect() as conn:
                old=conn.execute('SELECT connection_id,state FROM jobs WHERE id=?',(params['paused'],)).fetchone()
                assert old[1]=='interrupted' and old[0] not in sources.values()
                assert not conn.execute('SELECT 1 FROM connections WHERE id=? AND attached=1',(old[0],)).fetchone()
            post('imports/'+params['paused']+'/resume',dict(connection=next(iter(sources.values()))),True)
            history=page.request.get(origin+'/api/jobs').json()
            assert next(j for j in history if j['id']==params['paused'])['reviewed_import']
            post('jobs/'+params['paused']+'/retry',dict(name='refused-stale-retry',connection=next(iter(sources.values()))),True)
        automatic=params['case']=='continue' and params['slots'][0]['name']=='dplus-restart-0'
        for slot in params['slots']:
            cid=sources[slot['port']]
            if automatic:continue
            req=dict(connection=cid,root='root',name=slot['name'],selection=None)
            post('imports/inventory',req,True)
            if params['case']=='idle-preview' and slot['selected']:continue
            if params['case']=='ui-dual':
                from browser_smoke import navigate
                from playwright.sync_api import expect
                screen=page if not screens else page.context.new_page()
                if screens:
                    screen.set_viewport_size(dict(width=390,height=844))
                    screen.goto(origin)
                screens.append(screen)
                navigate(screen,'import-panel')
                expect(screen.locator('#import-source option')).to_have_count(2)
                screen.locator('#import-source').select_option(cid)
                expect(screen.locator('#import-source option:checked')).to_contain_text(slot['port'])
                screen.locator('#once').click()
                expect(screen.locator('#device-info')).to_contain_text('Allowed once')
                expect(screen.locator('#import-name')).to_have_value(slot['name'])
                expect(screen.locator('#import-name')).not_to_be_editable()
                screen.locator('#inventory').click()
                expect(screen.locator('#selection')).to_contain_text('études.txt',timeout=30000)
                if slot['selected']:
                    screen.locator('#all-files').uncheck()
                    screen.get_by_label('Folder · volume-01 / DOCS',exact=True).check()
                    req['selection']=[['volume-01','DOCS']]
                with screen.expect_response(lambda r:r.url==origin+'/api/imports/preflight' and r.request.method=='POST') as observed:
                    screen.locator('#preview').click()
                assert observed.value.ok,observed.value.status
                preview=observed.value.json()
                assert preview['can_start'] and preview['files']==(1 if slot['selected'] else 2)
                expect(screen.locator('#start')).to_be_enabled()
                requests.append(dict(req,parts=[],plan_id=preview['plan_id']))
                screen.screenshot(path=str(Path(params['evidence'])/(slot['name']+'-preview.png')))
                continue
            post('sources/decision',dict(connection=cid,decision='once'))
            if params['case']=='fresh-copy':
                # New authorization must not make the old job resumable.
                post('imports/'+params['paused']+'/resume',dict(connection=cid),True)
                post('jobs/'+params['paused']+'/retry',dict(name='refused-stale-retry',connection=cid),True)
                post('imports/inventory',dict(req,name='dplus-midcopy-0'),True)
            if params['case']=='dual':
                if previous_cursor:
                    post('imports/inventory',dict(req,page_size=2,cursor=previous_cursor),True)
                first=post('imports/inventory',dict(req,page_size=2))
                assert len(first['entries'])==2 and first['entry_count']>2
                previous_cursor=first['next_cursor']
                second=post('imports/inventory',dict(req,page_size=2,cursor=previous_cursor))
                assert first['inventory_revision']==second['inventory_revision']
                assert second['entries'][0]['id']==3
                print('PASS: independently paged D+ inventory',len(requests),flush=True)
            else:post('imports/inventory',req)
            if slot['selected']:req['selection']=[['volume-01','DOCS']]
            preview=post('imports/preflight',req)
            assert preview['can_start'] and re.fullmatch('[a-f0-9]{64}',preview['plan_id']),preview.get('conflict')
            if params['case']=='continue':assert preview['continuation']==params['paused']
            requests.append(dict(req,plan_id=preview['plan_id']))
        if params['case']=='idle-preview':
            assert len(requests)==1
            toggle(False)
            browser.close()
            return
        if len(requests)==2:
            assert requests[0]['plan_id']!=requests[1]['plan_id']
            post('imports',dict(requests[0],plan_id=requests[1]['plan_id']),True)
            if params['case']=='dual':
                altered=dict(requests[0],selection=[['volume-01','DOCS']])
                post('imports',altered,True)
                forged=page.request.post(origin+'/api/imports',data=dict(requests[0],engine='rsync'),
                    headers={'origin':origin,'x-xel-request':'1'})
                assert forged.status in (400,403,409,422),forged.status
                print('PASS: changed selection, unrelated plan and browser engine override refused',flush=True)
        waiting=params['case']=='queue'
        for i,(req,slot) in enumerate(zip(requests,params['slots'])):
            if waiting and i==2:
                # The third source was previewed before either job started.
                # Force both private mounts to be live before submitting it.
                assert sync.recv(32)==b'mounted'
                post('imports/inventory',{k:v for k,v in req.items() if k!='plan_id'},True)
            if screens:
                screen=screens[i]
                with screen.expect_response(lambda r:r.url==origin+'/api/imports' and r.request.method=='POST') as observed:
                    screen.locator('#start').click()
                result=observed.value
                assert result.status==202 and result.json()=={'job':slot['job']}
                assert result.request.post_data_json==req
                expect(screen.locator('#history-panel')).to_be_visible()
            else:assert post('imports',req)=={'job':slot['job']}
            assert post('imports',req)=={'job':slot['job']}
        if not waiting:assert sync.recv(32)==b'mounted'
        with app.state.db.connect() as conn:
            if automatic:
                assert not conn.execute("SELECT 1 FROM source_grants").fetchone()
                assert conn.execute("SELECT COUNT(*) FROM source_events WHERE connection_id=? AND kind='auto-continue'",(cid,)).fetchone()[0]==1
                print('PASS: web crash successor admitted without operator action',flush=True)
            jobs={r[0] for r in conn.execute("SELECT id FROM jobs WHERE state='running'")}
            assert jobs=={s['job'] for s in params['slots'][:2]},jobs
            assert {s['job'] for s in params['slots']}=={r[0] for r in conn.execute('SELECT job_id FROM reservations')}
            if waiting:
                third=params['slots'][2]['job']
                assert conn.execute('SELECT state FROM jobs WHERE id=?',(third,)).fetchone()[0]=='queued'
                assert not conn.execute("SELECT 1 FROM events WHERE job_id=? AND kind='mounted-open'",(third,)).fetchone()
                print('PASS: third reviewed import queued and reserved while both peers held their mounts',flush=True)
        if params['case'] in ('pause','cancel'):
            post('jobs/'+params['paused']+'/action',dict(action=params['case']))
        from browser_smoke import navigate
        from playwright.sync_api import expect
        if screens:
            for screen in screens:
                expect(screen.locator('#jobs [data-state="running"][data-operation="import"]')).to_have_count(2,timeout=15000)
                for item in params['slots']:
                    expect(screen.locator(f'#jobs [data-job-id="{item["job"]}"]')).to_contain_text(item['port'])
                assert screen.evaluate('document.documentElement.scrollWidth <= innerWidth')
            screens[1].screenshot(path=str(Path(params['evidence'])/'mobile-two-imports.png'),full_page=True)
            screens[1].close()
            print('PASS: desktop and mobile controls submitted full and selected imports, both visible on both screens',flush=True)
        else:navigate(page,'history-panel')
        if waiting:
            expect(page.locator(f'#jobs [data-job-id="{third}"]')).to_have_attribute('data-state','queued')
        if len(params['slots'])>=2:
            expect(page.locator('#jobs [data-state="running"][data-operation="import"]')).to_have_count(2,timeout=15000)
            page.screenshot(path=str(Path(params['evidence'])/(params['case']+'-overlap.png')),full_page=True)
        if params['case']=='active-disable':toggle(False)
        else:sync.sendall(b'continue')
        if params['case'] in ('midcopy','mid-disable','crash'):
            job=params['paused']
            card=page.locator(f'#jobs [data-job-id="{job}"]')
            expect(card.locator('.mounted-progress')).to_contain_text(re.compile(r'· [1-9][0-9]* of '),timeout=75000)
            # Send the real control at first visible progress. The long
            # workload measures rate and ETA separately, without delaying Stop.
            assert card.get_attribute('data-state')=='running'
            if params['case']=='crash':
                browser.close()
                return 'interrupt-live-app'
            page.screenshot(path=str(Path(params['evidence'])/(params['case']+'-published-before-stop.png')))
            started=time.monotonic()
            if params['case']=='mid-disable':toggle(False)
            else:card.get_by_role('button',name='Stop and keep files',exact=True).click()
        for slot in params['slots']:
            job=slot['job']
            deadline=time.monotonic()+120
            while True:
                report=page.request.get(origin+'/api/imports/'+job).json()
                if report['state'] not in ('running','queued'):break
                assert time.monotonic()<deadline,report['state']
                time.sleep(.25)
            paused=params['case']=='active-disable' or (params['pause'] and job==params['paused'])
            stopped='cancelled' if params['case']=='cancel' else 'interrupted'
            assert report['state']==(stopped if paused else 'completed'),(report.get('detail'),report['issues'])
            kinds=[e['kind'] for e in report['events']]
            assert 'mounted-open' in kinds and 'mounted-released' in kinds,kinds
            assert report['mounted_transfer']==dict(attempt=1,release='confirmed',publication_verified=not paused),(params["case"],job,report["mounted_transfer"],kinds[-10:])
            if paused and params['case'] in ('midcopy','mid-disable'):
                confirmed=sum(r['entries'] for r in report['mounted_manifest']
                              if r['kind']=='file' and r['status']=='published')
                assert 0<confirmed<params['burst_count'],confirmed
                assert report['reviewed_import'] is True
                with app.state.db.connect() as conn:
                    records=conn.execute('''SELECT dest_path,source_sha256,staged_sha256 FROM import_plan_entries
                        WHERE job_id=? AND kind='file' AND status='published' ''',(job,)).fetchall()
                assert len(records)==confirmed
                for path,source,staged in records:
                    volume,*names=json.loads(path)
                    assert volume=='volume-01' and names and all(n not in ('','.','..') and '/' not in n for n in names)
                    target=Path(params['root'])/slot['name']/volume/Path(*names)
                    assert source==staged==hashlib.sha256(target.read_bytes()).hexdigest()
                elapsed=time.monotonic()-started
                if params['case']=='mid-disable':
                    card.get_by_role('button',name='View report',exact=True).click()
                    expect(page.locator('#report-summary')).to_contain_text('Retained output')
                    expect(page.locator('#report-summary')).to_contain_text('Automatic continuation is on hold')
                    print('PASS: mobile admin disable after publication',confirmed,'including admin login seconds',elapsed,flush=True)
                else:print('PASS: published before mobile stop',confirmed,'stop to report seconds',elapsed,flush=True)
            if not paused:
                total=params['burst_count'] if params['case'] in ('fresh-copy','continue') else 1 if slot['selected'] else 2
                assert kinds.count('mounted-rsync')==1 and report['verified_files']==total
                if params['case']=='continue':
                    assert 'continued-from' in kinds and 'revalidated' in kinds
                    old=page.request.get(origin+'/api/imports/'+params['paused']).json()
                    assert old['state']=='interrupted' and old['source_connection']!=report['source_connection']
                    assert old['destination_parts']==report['destination_parts']
                if params['case']=='fresh-copy':
                    old=page.request.get(origin+'/api/imports/'+params['paused']).json()
                    assert old['state']=='interrupted' and old['source_connection']!=report['source_connection']
                    assert old['destination_parts']!=report['destination_parts']
                    assert any(r['kind']=='file' and r['status']=='published' for r in old['mounted_manifest'])
            with app.state.db.connect() as conn:
                assert not conn.execute('SELECT 1 FROM reservations WHERE job_id=?',(job,)).fetchone()
                assert not conn.execute('SELECT 1 FROM source_quarantine').fetchone()
                if waiting and job==third:
                    history=[tuple(r) for r in conn.execute("SELECT job_id,kind FROM events WHERE kind IN ('mounted-open','mounted-released') ORDER BY id")]
                    index=history.index((third,'mounted-open'))
                    assert any((s['job'],'mounted-released') in history[:index] for s in params['slots'][:2])
                    print('PASS: third import opened only after earlier release, all three jobs completed',flush=True)
        page.screenshot(path=str(Path(params['evidence'])/(params['case']+'.png')))
        if params['case']=='dual':toggle(False)
        browser.close()


def clean_boot_boundary(journal_dir,enabled):
    """Simulated kernel ID only between fully released generated attachments."""
    def unexpected(binding):
        raise AssertionError('Previous-boot worker was restarted')
    boot=str(uuid.uuid4())
    journal=JournalStore(journal_dir)
    with ExitStack() as stack:
        for module in ('generation_journal','dplus_hotplug','dplus_generations'):
            stack.enter_context(patch('xel_importer.'+module+'.current_boot_id',return_value=boot))
        with supervisor_session(journal,unexpected) as manager:
            assert manager.status()==dict(enabled=enabled,active=(),blocked=())
            assert journal.load().boot_id==boot
    # Return to the real runner boot ID before any new host observation.
    with supervisor_session(journal,unexpected) as manager:
        assert manager.status()==dict(enabled=enabled,active=(),blocked=())
        assert journal.load().boot_id!=boot
    print('PASS: simulated clean boot change without grant replay, enabled',enabled,flush=True)


@contextmanager
def attachment(image,index,controller):
    from lab_run225_c_browser import observed
    loop=Path(subprocess.check_output(['losetup','--find','--show','--read-only',str(image)],
                                    text=True,timeout=10).strip())
    assert re.fullmatch(r'/dev/loop[0-9]+',str(loop))
    path=(Path('/sys/class/block')/loop.name).resolve()
    req=None
    def owned():return (path/'loop/backing_file').read_text().strip()==str(image)
    try:
        assert owned()
        port='usb1/'+str(2+index)
        host=HostHotplugPolicy.parse(policy_row(allowed_ports=[port],allowed_majors=[7],destinations={'root':[1]}))
        def snapshot():
            assert owned() and (path/'ro').read_text().strip()=='1'
            device=source(host_name=['sdb','sdc','sdd'][index],port=port,sysfs_path=str(path),
                dev=tuple(map(int,(path/'dev').read_text().split(':'))),diskseq=int((path/'diskseq').read_text()),
                size=int((path/'size').read_text())*512,sector=int((path/'queue/logical_block_size').read_text()))
            return host,device
        assigned,policy=controller.attach_host(snapshot)
        req=assigned.request
        assert assigned.slot==index
        assert req.size==image.stat().st_size and observed(req.record(),image)
        yield req,policy
    finally:
        from xel_importer.c_source import verify_fd
        status=controller.status()
        if index in status['active'] or index in status['blocked'] or not owned():
            raise RuntimeError('Refusing to detach an uncertain disposable loop')
        fd=os.open(loop,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        try:
            if req is not None:
                assert observed(req.record(),image)
                verify_fd(fd,req.record())
        finally:os.close(fd)
        if not owned():raise RuntimeError('Disposable loop identity changed before detach')
        subprocess.run(['losetup','--detach',str(loop)],check=True,timeout=10)


def simultaneous(base,mount,share,uid,gid,evidence,*,image_id=None):
    if image_id is not None:
        from lab_run225_package import launch,offline_launcher
        import secrets
        credentials={actor:secrets.token_urlsafe(24) for actor in ('operator','administrator')}
    from lab_run225_c_browser import observed
    case_root=base/'simultaneous';case_root.mkdir(mode=0o755)
    state=case_root/'state';state.mkdir(mode=0o700);os.chown(state,uid,gid)
    images=[];hashes=[];expected=[]
    for i in range(3):
        folder=case_root/str(i);folder.mkdir(mode=0o755)
        image=folder/'disposable.img'
        payload={k:v+bytes([i])*2048 for k,v in BROWSER_FILES.items()}
        with patch.dict(BROWSER_FILES,payload):browser_fixture(folder,image)
        image.chmod(0o600)
        expected.append(payload);images.append(image);hashes.append(hashlib.sha256(image.read_bytes()).digest())
    burst={**expected[0],**{f'DOCS/part-{i:03}.txt':bytes([i%256])*1024 for i in range(320)}}
    extras=case_root/'burst';extras.mkdir()
    burst_image=extras/'disposable.img'
    with patch.dict(BROWSER_FILES,burst):browser_fixture(extras,burst_image)
    burst_image.chmod(0o600)
    # Allow the mobile stop to land before completion. Give the administrator
    # a longer active publication window for the separate Disable trial.
    disable_files={**burst,**{f'DOCS/part-{i:03}.txt':bytes([i%256])*1024 for i in range(320,960)}}
    disable_dir=case_root/'disable';disable_dir.mkdir()
    disable_image=disable_dir/'disposable.img'
    with patch.dict(BROWSER_FILES,disable_files):browser_fixture(disable_dir,disable_image)
    disable_image.chmod(0o600)
    originals=images,hashes,expected
    paused=None;previous=None
    journal_dir=case_root/'journal';journal_dir.mkdir(mode=0o700)
    JournalStore(journal_dir).initialize()
    for trial in ('dual','idle-preview','queue','ui-dual','cancel','pause','midcopy','fresh-copy','continue','withdraw','reconnected','active-disable','mid-disable','restart-loss','restart-resume','crash'):
        case={'restart-loss':'crash','restart-resume':'continue'}.get(trial,trial)
        images,hashes,expected=originals
        if case in ('midcopy','fresh-copy','continue','mid-disable','crash'):
            payload_image=disable_image if case=='mid-disable' else burst_image
            images=[payload_image,images[1]]
            hashes=[hashlib.sha256(payload_image.read_bytes()).digest(),hashes[1]]
            expected=[disable_files if case=='mid-disable' else burst,expected[1]]
        journal=JournalStore(journal_dir)
        assert not journal.load().entries
        restart=case!='dual'
        count=1 if case in ('reconnected','fresh-copy','continue','mid-disable','crash') else 3 if case=='queue' else 2
        area=case_root/trial;area.mkdir(mode=0o755)
        with ExitStack() as stack:
            for folder in (PROFILE.parent,DYNAMIC_SOCKET.parent.parent,DYNAMIC_SOCKET.parent.parent/'slots'):
                folder.mkdir(mode=0o755)
                stack.callback(folder.rmdir)
            # Unwind the supervisor before the peers, review and loop images
            # even if a browser assertion raises midway through a job.
            media=stack.enter_context(ExitStack())
            from xel_importer.dplus_service import MountedService
            rows=[];policies=[];slots=[]
            service=MountedService(journal,uid,gid,lambda b: observed(b.request.record(),images[b.slot]))
            discovered=[]
            def rediscover(manager):
                # Generated observations only. The supervisor must initiate
                # discovery before the control socket and fresh reviews exist.
                assert not PROFILE.exists() and not manager.workers.backends
                for index in range(count):
                    discovered.append(media.enter_context(attachment(images[index],index,manager)))
                assert not manager.workers.backends
            controller=stack.enter_context(service.open(rediscover))
            assert len(discovered)==(count if restart else 0)
            if restart:print('PASS: startup rediscovered before independent review',case,len(discovered),flush=True)
            result=controller.status()
            if not restart:
                assert result==dict(enabled=False,active=(),blocked=())
                result=controller.enable()
            assert result==dict(enabled=True,active=(),blocked=())
            parent=[mount.stat().st_dev,mount.stat().st_ino]
            for i in range(count):
                req,policy=discovered[i] if restart else media.enter_context(attachment(images[i],i,controller))
                if i==0:
                    assert req.generation!=previous
                    previous=req.generation
                name='dplus-midcopy-0' if case=='continue' else f'dplus-{case}-{i}'
                if trial.startswith('restart-'):name='dplus-restart-0'
                policies.append(policy)
                rows.append((req,name))
            from xel_importer.c_authority import Destination
            target=Destination('root',str(mount),'//127.0.0.1/archive',(1,))
            bindings={b.request:b for b in journal.load().entries}
            profile=service.admit([(bindings[req],policies[i]) for i,(req,name) in enumerate(rows)],
                                  target,1,names={bindings[req]:name for req,name in rows})
            for binding,review in profile.entries:
                i=binding.slot
                name,_,job=review.import_review
                assert binding.request==rows[i][0] and name==rows[i][1]
                if case in ('pause','cancel','midcopy','mid-disable','withdraw','crash') and i==0:paused=job
                slots.append(dict(port=binding.request.port,job=job,name=name,selected=bool(i)))
            print('PASS: supervisor issued independent one-use D+ reviews',len(slots),flush=True)
            local,remote=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
            stack.enter_context(local);stack.enter_context(remote)
            local.settimeout(35)
            released=threading.Event()
            def overlap():
                local.sendall(b'mounted')
                if case=='active-disable':
                    # Wait for both supervisor revocations, independently of
                    # the manager lock held during synchronous Disable.
                    assert all(slot.withdrawn.wait(timeout=30) for slot in active_slots)
                else:assert local.recv(32)==b'continue'
                if case=='withdraw':
                    # Model a host removal while both private mounts are live.
                    # Retain the generated backing until exclusive reopen proves exit.
                    controller.withdraw(0,profile.entries[0][0].request.generation)
                released.set()
                print('Confirmed simultaneous private read-only mount count',min(count,2),case,flush=True)
            barrier=threading.Barrier(min(count,2),action=overlap,timeout=45)
            original=mounted_session.receive_view
            def view(channel):
                fd,pin=original(channel)
                try:
                    if not released.is_set():barrier.wait()
                except BaseException:os.close(fd);raise
                return fd,pin
            stack.enter_context(patch.object(mounted_session,'receive_view',view))
            result=service.start()
            if restart:
                print('Enabled supervisor restarted with freshly validated slots',result['active'],flush=True)
            assert result['active']==tuple(range(count)) and not result['blocked'],result
            active_slots=tuple(controller.workers.backends[b.slot].slot for b,_ in profile.entries)
            workers=dict(controller.workers.backends)
            rec=profile.entries[-1][0].request.record()
            params=area/'parameters.json'
            params.write_text(json.dumps(dict(record=asdict(rec),root=str(mount),state=str(state),owned_image=str(images[0]),
                case=case,evidence=str(evidence),mounted=True,mode='D+',slots=slots,sync=remote.fileno(),restart=restart,
                pause=case in ('pause','cancel','midcopy','mid-disable','withdraw'),paused=paused,burst_count=len(expected[0]))))
            params.chmod(0o644)
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','HOME':pwd.getpwuid(uid).pw_dir}
            if image_id is not None:
                start=offline_launcher(image_id,state,mount,uid,gid,tuple(s['job'] for s in slots))
                stack.enter_context(patch.object(mounted_session,'start_consumer',start))
            def run_browser(fault=False):
                if image_id is not None:
                    launch(image_id,credentials,uid,gid,params,remote,env)
                else:
                    child=subprocess.run([sys.executable,'-B',str(Path.cwd()/'lab_run225_c_browser.py'),'--child',str(params)],
                        user=uid,group=gid,extra_groups=[],pass_fds=(remote.fileno(),),env=env,timeout=240)
                    assert child.returncode==(75 if fault else 0),child.returncode
            with service.serve(state,area) as results:
                try:
                    run_browser(case=='crash')
                    if case=='crash':
                        # The peer, not the harness, must detect the lost client and reap.
                        results[0].result(timeout=40)
                        from xel_importer.c_authority import probe
                        holder=profile.entries[0][0]
                        deadline=time.monotonic()+10
                        while True:
                            status=probe(holder.socket_path,expected_uid=holder.uid)
                            if status['protected']==1 and status['busy']==0:break
                            assert time.monotonic()<deadline,status
                            time.sleep(.05)
                        print('PASS: independent helper reports no live lease after web loss',flush=True)
                finally:
                    barrier.abort()
            for i,slot in enumerate(slots):
                output=share/slot['name']
                if case=='idle-preview':
                    assert not output.exists()
                elif case in ('midcopy','mid-disable','crash') and i==0:
                    published=output/'volume-01'
                    partial={p.relative_to(published).as_posix():(p.stat().st_ino,p.read_bytes())
                             for p in published.rglob('*') if p.is_file()}
                    assert 0<len(partial)<len(expected[0])
                    assert all(payload==expected[0][key] for key,(_,payload) in partial.items())
                elif case=='active-disable' or (case in ('pause','cancel','withdraw') and i==0):
                    assert output.is_dir() and not any(p.is_file() for p in output.rglob('*'))
                    retained=output.stat().st_ino
                else:
                    with patch.dict(BROWSER_FILES,expected[i]):
                        browser_manifest(output,'selected' if i else 'full')
                assert hashes[i]==hashlib.sha256(images[i].read_bytes()).digest()
            if case=='continue':
                assert all((published/key).stat().st_ino==ino and (published/key).read_bytes()==data
                           for key,(ino,data) in partial.items())
                print('PASS: new generation continued in place, unchanged inodes',len(partial),'of',len(burst),flush=True)
                partial={p.relative_to(published).as_posix():(p.stat().st_ino,p.read_bytes())
                         for p in published.rglob('*') if p.is_file()}
            if case in ('reconnected','fresh-copy'):
                assert not (share/'refused-stale-retry').exists()
                assert partial=={p.relative_to(published).as_posix():(p.stat().st_ino,p.read_bytes())
                                 for p in published.rglob('*') if p.is_file()}
            if case=='fresh-copy':
                recovered=share/slots[0]['name']/'volume-01'
                assert all((recovered/key).stat().st_ino!=inode and (recovered/key).read_bytes()==payload
                           for key,(inode,payload) in partial.items())
                print('PASS: new generation verified full tree',len(burst),'files and preserved',len(partial),'old files',flush=True)
            if case=='reconnected':
                prior=share/'dplus-withdraw-0'
                assert prior.stat().st_ino==retained and not any(p.is_file() for p in prior.rglob('*'))
            if case in ('dual','active-disable','mid-disable','idle-preview'):
                assert controller.status()==dict(enabled=False,active=(),blocked=())
                assert all(not binding.socket_path.exists() for binding,_ in profile.entries)
            for binding,review in profile.entries:
                controller.withdraw(binding.slot,binding.request.generation)
                status=controller.refresh()
                assert binding.slot not in status['active'] and not status['blocked'],status
                expected_ids=sorted(review.import_review[1:])
                if case=='idle-preview':expected_ids=[] if binding.slot else [review.import_review[1]]
                assert workers[binding.slot].receipts==expected_ids
            assert not journal.load().entries
            if case in ('dual','active-disable','mid-disable','idle-preview'):
                service.retire()
                assert not PROFILE.exists()
                params.write_text(json.dumps(dict(json.loads(params.read_text()),case='enable',restart=True)))
                run_browser()
                assert controller.status()==dict(enabled=True,active=(),blocked=())
            if trial=='crash':
                # A missing receipt ledger must retain the reservation and quarantine.
                (journal_dir/'released.json').rename(journal_dir/'withheld.json')
                assert controller.disable()==dict(enabled=False,active=(),blocked=())
                service.retire()
                assert not PROFILE.exists()
                params.write_text(json.dumps(dict(json.loads(params.read_text()),case='recovery')))
                run_browser()
                assert partial=={p.relative_to(published).as_posix():(p.stat().st_ino,p.read_bytes())
                                 for p in published.rglob('*') if p.is_file()}
                assert not (share/'no-retry').exists()
                assert hashes[0]==hashlib.sha256(images[0].read_bytes()).digest()
        print('PASS: D+ ordinary simultaneous lab',trial,'independent outputs, exclusive reopen and unchanged source hashes',flush=True)
        if case=='dual':clean_boot_boundary(journal_dir,True)
    clean_boot_boundary(journal_dir,False)
    def unexpected_scan(manager):
        raise AssertionError('Disabled supervisor scanned devices')
    with supervisor_session(JournalStore(journal_dir),service.backend,rediscover=unexpected_scan) as stopped:
        assert stopped.status()==dict(enabled=False,active=(),blocked=())
        print('PASS: explicit disable survives supervisor restart',flush=True)

