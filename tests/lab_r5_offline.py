"""HTTPS. Stop Chromium or power off its VM while the real server workers hold generated drives."""
import os
import base64
from xel_importer.raw_fixture import whole_disk
from contextlib import contextmanager
from test_r5_recovery import DATA,register
from xel_importer import recovery_workspace as rw
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright,expect
from test_r5_recovery import prepare,usb

def run(pw,mode,scenario="queue"):
    guest=bool(os.getenv('XEL_CLIENT_VM'))
    host='10.0.2.2' if guest else '127.0.0.1'
    size=4*1024**2
    devices=[dict(connection=str(i)*32,eligible=True,read_only=True,model=f'Disk {i}',
                  sector=512,bytes=size,port=str(i),observation=str(i)*64,medium=str(i),
                  provider=('D+' if i%2 else 'C') if mode=='Combined' else mode) for i in range(1,6)]
    chain=scenario=='queue'
    if chain:
        disk=whole_disk('fixture-a')
        devices[-1]['bytes']=len(disk)
    def contents(d):
        return disk if chain and d==devices[-1] else d['medium'].encode()*size
    present=list(devices)
    gate=threading.Event()
    real_reader=rw.Task.reader
    @contextmanager
    def hold(task,*args,**kwargs):
        with real_reader(task,*args,**kwargs) as obj:
            entered.add(task.key)
            if not gate.wait(300):raise TimeoutError('No browser shutdown')
            yield obj
    entered=set()
    meter=usb.meter
    def measure(row,phase,count,total):
        meter(row,phase,count,total)
        if phase=='Creating disk image' and count and row['medium'] not in entered:
            entered.add(row['medium'])
            if not gate.wait(300):raise TimeoutError('No browser shutdown')
    def channel(item,active):
        stream=object.__new__(usb.QualificationReader)
        stream.record=SimpleNamespace(size=item['bytes'],sector=512)
        stream.read=lambda start,n:contents(item)[start:start+n]
        read=stream.read
        def generate(start,n):
            if item not in present:raise usb.SourceDenied('USB drive disconnected')
            return read(start,n)
        stream.read=generate
        stream.check=lambda:None
        stream.close=lambda:True
        return stream
    with socket.socket() as sock,tempfile.TemporaryDirectory() as work:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        origin=f'https://{host}:{port}'
        base=Path(work)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
            '-subj','/CN=localhost','-keyout',str(base/'key'),'-out',str(base/'crt')],check=True,stderr=subprocess.PIPE)
        with (patch.dict(os.environ,XEL_MANAGED_USB='1'),patch('test_r5_recovery.ORIGIN',origin),
              patch.object(usb.c_authority,'admin_status',return_value=dict(state='docker-hotplug',enabled=True,sources=devices)),
              patch.object(usb,'combined_status',return_value=dict(enabled=True,sources=devices,providers={'C':'ready','D+':'ready'},errors=[])),
              patch.object(usb,'inventory',side_effect=lambda:list(present)),patch.object(usb,'channel',side_effect=channel),patch.object(usb,'meter',measure)):
            if mode=='Combined':os.environ['XEL_COMBINED']='[4,4]'
            app=prepare(base,'C' if mode=='C' else 'D+')
            with app.state.db.connect() as db:db.execute('UPDATE performance SET slots=4,deep_slots=4,cpu=4')
            server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,
                    ssl_keyfile=str(base/'key'),ssl_certfile=str(base/'crt'),log_level='error'))
            thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
            thread.start()
            def until(check):
                for _ in range(1800):
                    if check():return
                    time.sleep(.05)
                raise TimeoutError(app.state.usb.history)
            def connect():
                if guest:
                    from lab_r5_client import Client
                    b=Client(pw)
                else:
                    b=pw.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM'))
                page=b.new_page(ignore_https_errors=True,viewport=dict(width=1440,height=1080))
                page.goto(origin)
                expect(page.locator('#overview')).to_contain_text('Jobs on TrueNAS',timeout=20000)
                expect(page.locator('#overview')).to_be_visible(timeout=20000)
                return b,page
            try:
                until(lambda:server.started)
                b,page=connect()
                out=base/'output'
                def call(endpoint,**args):
                    return page.evaluate("""async ([endpoint,payload])=>{
                        const res=await fetch('/api/'+endpoint,{method:'POST',headers:{'Content-Type':'application/json','X-Xel-Request':'1'},body:JSON.stringify(payload)});
                        if(!res.ok)throw Error(await res.text());
                        return res.json()
                    }""",[endpoint,args])
                def recovery(action,**args):
                    return call('recovery',action=action,**args)
                mixed=scenario=='mixed'
                unplug=scenario=='unplug'
                batch=devices[:1] if mixed else devices
                if mixed:
                    image=register(app)
                    run=recovery('scan',mode='signature',image=image)['session']
                    until(lambda:not app.state.recovery.active)
                    keys=recovery('select',session=run)['ids']
                    targets=[]
                    for m in ['fast','advanced']:
                        (out/(m+'.img')).write_bytes(whole_disk('fixture-a'))
                        job,key=app.state.archives.queue_register(1,'archive',[],m+'.img',m,[],512)
                        app.state.archives.run_catalog(job)
                        targets.append(dict(mode=m,image=key))
                    with patch.object(rw.Task,'reader',hold):
                        for args in targets:recovery('scan',**args)
                        recovery('recover',session=run,selected=keys,root='archive',parts=[],folder='Saved')
                        until(lambda:len(entered)==3)
                for d in batch:
                    args=dict(action='image',connection=d['connection'],parts=[],root='archive',folder=d['medium'],requestId=d['connection'])
                    if chain and d==devices[-1]:args['chain']=True
                    if d==devices[0]:
                        # Intercept the response in Chromium so the request
                        # originates on the guest network even under QEMU.
                        cdp=page.context.new_cdp_session(page)
                        def lose(event):
                            assert event['responseStatusCode']==200
                            cdp.send('Fetch.failRequest',dict(requestId=event['requestId'],errorReason='ConnectionClosed'))
                        cdp.on('Fetch.requestPaused',lose)
                        cdp.send('Fetch.enable',dict(patterns=[dict(urlPattern='*/api/usb?drop=reply',requestStage='Response')]))
                        try:call('usb?drop=reply',**args)
                        except Exception as e:assert 'Failed to fetch' in str(e),e
                        else:raise AssertionError('Expected connection loss')
                        cdp.detach()
                        receipt=call('usb',action='lookup',requestId=d['connection'])
                        assert receipt.get('job') and receipt==call('usb',**args)
                    else:call('usb',**args)
                until(lambda:len(entered)==4)
                b.close()
                def report():
                    with app.state.usb.lock:
                        return [(r['job'],r['provider'],r['stage'],r['done']) for r in app.state.usb.history]
                before=report()
                assert len(before)==len(batch) and sum(r[3]>0 for r in before)==(1 if mixed else 4),before
                print(mode,scenario,'Chromium exited',time.time(),before,flush=True)
                b,page=connect()
                expect(page.locator('#overview .server-job')).to_have_count(5)
                assert receipt==call('usb',action='lookup',requestId=devices[0]['connection'])
                for jid,provider,stage,done in before:
                    status=page.locator('#overview .server-job').filter(has=page.locator(f'[title="Job {jid}"]'))
                    if done:
                        expect(status.locator('progress')).to_have_js_property('value',done)
                if mixed:
                    initial=recovery('monitor')['jobs']
                    assert sum(row['working'] for row in initial)==3
                    for row in initial:
                        expect(page.locator('#overview')).to_contain_text(row['stage'])
                    if os.getenv('CHECK_ACTIVE_BUTTONS'):
                        page.locator('#rail a[href="#recovery"]').click()
                        active=page.locator('#rs-jobs button')
                        expect(active).to_have_count(3,timeout=20000)
                        for row in initial:
                            if not row['working']:
                                continue
                            active.filter(has_text=row['label']).click()
                            expect(page.locator('#rs-source')).to_have_value(row['source'],timeout=20000)
                            assert page.url.endswith('#recovery')
                        refreshed=recovery('monitor')['jobs']
                        assert {j['job'] for j in initial}=={j['job'] for j in refreshed}
                    print(mode,'active recovery jobs',[(r['job'],r['stage'],r['started']) for r in initial],flush=True)
                else:expect(page.locator('#overview')).to_contain_text('Waiting for a transfer slot',timeout=12000)
                if scenario=='queue' and os.getenv('RECOVERY_GALLERY'):
                    page.screenshot(path=Path(os.environ['RECOVERY_GALLERY'])/(mode+'-live.png'))
                b.close()
                if unplug:present.remove(batch[0])
                print(mode,scenario,'workers released with client off',time.time(),report(),flush=True)
                gate.set()
                until(lambda:not app.state.usb.active)
                until(lambda:not app.state.recovery.active)
                if unplug:
                    broken=next(r for r in app.state.usb.history if r['medium']=='1')
                    print(mode,'source offline',time.time(),report(),flush=True)
                    assert broken['resume'] and broken['done']>=1048576 and broken.get('partial_found'),broken
                    for d in batch[1:]:
                        assert (out/d['medium']/'disk.img').read_bytes()==contents(d)
                    b,page=connect()
                    expect(page.locator('#overview')).to_contain_text('Waiting for the original drive')
                    b.close()
                    present.append(batch[0])
                    until(lambda:broken.get('image') and not app.state.usb.active)
                    assert broken['reused']>=1048576,broken
                if mixed:
                    assert next((out/'Saved').rglob('*.pdf')).read_bytes()==DATA
                    rows=app.state.recovery.monitor()['jobs']
                    assert {r['job'] for r in rows}=={r['job'] for r in initial}
                    assert len(rows)==4 and all(r['complete'] and not r['working'] and
                        not r.get('error') and r['done']==r['total'] for r in rows),rows
                    for scan in ('fast','advanced'):
                        session=next(r['session'] for r in rows if r['mode']==scan)
                        found=app.state.recovery.request(dict(action='results',session=session))
                        lost=next(e for e in found['entries'] if e['name'].endswith('OST.TXT'))
                        sample=app.state.recovery.request(dict(action='preview',session=session,entry=lost['id']))
                        assert base64.b64decode(sample['data'])==b'Deleted but still recoverable on fixture-a\n'
                        print(mode,scan,'verified offline search result',session,flush=True)
                    assert len(list(out.rglob('*.pdf')))==1
                    print(mode,'completed recovery jobs',time.time(),[(r['job'],r['stage'],r['done'],r['total']) for r in rows],flush=True)
                if chain:
                    fifth=next(r for r in app.state.usb.history if r['medium']=='5')
                    child=fifth['recovery_job']
                    until(lambda:app.state.archives._task(child)['state']=='completed')
                    matches=list((out/'5-recovered').rglob('*.TXT'))
                    assert len(matches)==1 and matches[0].read_bytes()==b'Deleted but still recoverable on fixture-a\n',matches
                    print(mode,'verified offline handoff',fifth['job'],child,flush=True)
                after=report()
                assert {r[0] for r in after}=={r[0] for r in before}
                for d in batch:
                    assert (base/'output'/d['medium']/'disk.img').read_bytes()==contents(d)
                print(mode,'exact output with Chromium off',time.time(),after,flush=True)
                b,page=connect()
                expect(page.locator('#overview .server-job')).to_have_count(5)
                assert len(app.state.usb.history)==len(batch)
                assert {r[0] for r in report()}=={r[0] for r in before}
                assert all(row.get('image') for row in app.state.usb.history)
                if chain:
                    jobs=page.evaluate("async()=>await (await fetch('/api/jobs')).json()")
                    assert [j['id'] for j in jobs if j['operation']=='recovery']==[child],jobs
                for jid,provider,stage,done in after:
                    summary=page.locator('#overview .server-job').filter(has=page.locator(f'[title="Job {jid}"]'))
                    expect(summary).to_contain_text(stage)
                    expect(summary.locator('progress')).to_have_js_property('value',done)
                summary.get_by_role('button',name='View transfer').click()
                expect(page.locator(f'#transfers [data-job="{jid}"]')).to_have_count(1)
                print(mode,scenario,'fresh client matched all server receipts and opened',jid,flush=True)
                if mixed:
                    assert rows==recovery('monitor')['jobs']
                    for row in rows:expect(page.locator('#overview')).to_contain_text(row['stage'])
                b.close()
            finally:
                gate.set()
                server.should_exit=True
                thread.join(30)
                assert not thread.is_alive()

if __name__=='__main__':
    with sync_playwright() as pw:
        for scenario in os.getenv('SCENARIOS','mixed unplug queue').split():
            for mode in os.getenv('MODES','C D+ Combined').split():run(pw,mode,scenario)
