"""Offline change of method. Only private Xel state is copied. No import is moved."""
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import manager as m


def take_state(src,dst,uid):
    # Copy only ordinary local files from the stopped service. Never follow a
    # symlink or change ownership on the retained source or an external link.
    m.need(src.is_dir() and not src.is_symlink(),'Missing Xel state.')
    dst.mkdir(mode=0o700)
    for p in src.iterdir():
        entry=dst/p.name
        st=p.lstat()
        if stat.S_ISDIR(st.st_mode):
            take_state(p,entry,uid)
        else:
            m.need(stat.S_ISREG(st.st_mode) and st.st_nlink==1,'Unexpected state file. Previous files kept.')
            with p.open('rb') as f,entry.open('xb') as out:
                shutil.copyfileobj(f,out,1024**2)
                out.flush()
                os.fchmod(out.fileno(),0o600)
                os.fchown(out.fileno(),uid,10001)
                os.fsync(out.fileno())
    os.chown(dst,uid,10001)


def read_guest(manager,r,staging):
    # rdump restores the guest owner. Export as that uid, never the NAS share uid.
    uid=10001
    # Never mount guest filesystems on the NAS. Only an unprivileged process
    # can parse the stopped private state disk. The only inherited fd is read-only.
    raw=staging/'state-copy.raw'
    m.copy_sparse(manager.folder(r)/'state.raw',raw)
    os.chown(raw,uid,10001)
    dump=staging/'copy'
    dump.mkdir()
    os.chown(dump,uid,10001)
    with raw.open('rb') as src:
        fd=src.fileno()
        result=subprocess.run(['debugfs','-R','rdump /xel-importer .','/proc/self/fd/'+str(fd)],
            pass_fds=(fd,),cwd=dump,user=uid,group=10001,extra_groups=(),
            stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,check=True)
    if os.getenv('RUNNER_ENVIRONMENT')=='github-hosted':
        print('State copy diagnostic',result.stderr.decode(errors='replace'))
    m.need((dump/'xel-importer/state.sqlite').is_file() and
           not any(line and not line.startswith(b'debugfs ') for line in result.stderr.splitlines()),
           'Could not copy the stopped app database. The original is retained.')
    raw.unlink()
    return dump/'xel-importer'


def to_guest(manager,old,r,staging):
    version='v'+secrets.token_hex(6)
    folder=manager.base/version
    folder.mkdir()
    folder.chmod(0o711)
    manager.payload.unpack(folder,system_only=True)
    manager.prepare_portal(folder)
    cfg=m.read_seed(manager.folder(old))
    if any(entry.get('id') is None for entry in ([r['share']] if r.get('share') else [])+r.get('extra',[])):
        import reinstall
        # A D+ direct dataset acquires its private share on transition to C.
        reinstall.restore_storage(manager,r,cfg)
    if r.get('share'):cfg['location']=r['share']['path']
    cfg.update(card=r['card'],rotate=version,capacity=manager.host_capacity())
    m.private_file(folder/'seed.raw',m.seed_bytes(cfg))
    tree=staging/'root'
    tree.mkdir()
    for name in ('xel-state-v1','switching'):
        (tree/name).touch()
    if cfg.get('share'):
        (tree/'destination').write_text('//10.231.79.1/'+cfg['share'])
    (tree/'xel-importer-authority').mkdir(mode=0o700)
    take_state(manager.base/old.get('state','app-state'),tree/'xel-importer',10001)
    m.need((tree/'xel-importer/state.sqlite').is_file(),'Database missing. Original storage retained.')
    raw=folder/'state.raw'
    with raw.open('xb') as f:
        f.truncate(max(30*m.GIB,2*sum(p.stat().st_size for p in tree.rglob('*'))))
    subprocess.run(['mke2fs','-q','-F','-t','ext4','-L','XELSTATE','-d',str(tree),str(raw)],check=True)
    r['current']=version
    if old.get('parked'):
        saved=old['parked']
        r.update(vm=saved['vm'],pending=version,current=saved['current'])
        manager.validate(r)
        manager.switch(r,version)
        r.pop('pending',None)
    m.save(manager.base,r)
    return manager.install()


def restore(manager,old):
    r=manager.locate()
    if manager.apps():
        m.need(manager.portal_owned(),'Unexpected app during recovery.')
        manager.call('app.stop',m.APP,job=True) if manager.apps()[0]['state']!='STOPPED' else None
        manager.call('app.delete',m.APP,{'remove_images':False,'remove_ix_volumes':False},job=True)
    manager.service(r,stop=True)
    if r.get('vm') and old.get('method')=='D+':
        if manager.owned(r)['status']['state']=='RUNNING':manager.stop(r)
        if old.get('parked'):
            r.update(pending=old['parked']['current'])
            manager.switch(r,r['pending'])
        else:
            manager.call('vm.delete',r['vm'],{'zvols':False,'force':False})
    m.save(manager.base,old)
    if old.get('method')=='D+':
        import dplus
        dplus.deploy(manager,old,'repair')
    else:
        manager.start(old)
    (manager.base/'transition.json').unlink(missing_ok=True)
    return old


def change(manager,old):
    import control,dplus
    base=manager.base
    to_c=old.get('method')=='D+'
    m.need(shutil.which('mke2fs' if to_c else 'debugfs'),'TrueNAS is missing the offline state copy tool. Your installation is unchanged.')
    m.need(manager.portal_owned(),'The Xel app definition changed.')
    data=control.status(manager,old)
    m.need(not any(data.get(k) for k in ('active_jobs','active_large_previews','active_source_previews')),
           'Wait for active jobs to finish or pause them before changing method.')
    r={k:old[k] for k in ('schema','id','pool','host','keys','lan','share','extra','offline','quotas') if k in old}
    r.update(ready=False,method='C' if to_c else 'D+')
    if to_c:
        r['card']=m.pci(manager.api,bool(old.get('parked')))
    else:
        manager.validate(old)
        r.update(parked=dict(vm=old['vm'],current=old['current']),origin=old['current'],
                 capacity=manager.host_capacity(),limits=[data['requested']['cpu'],data['requested']['ram_gib']])
    staging=base/('migration-'+secrets.token_hex(8))
    staging.mkdir()
    m.private_file(staging/'before.json',json.dumps(old).encode())
    m.private_file(base/'transition.json',json.dumps(old).encode())
    try:
        if not to_c:manager.stop(old)
        if manager.apps()[0]['state']!='STOPPED':manager.call('app.stop',m.APP,job=True)
        manager.service(old,stop=True)
        manager.call('app.delete',m.APP,{'remove_images':False,'remove_ix_volumes':False},job=True)
        if to_c:
            result=to_guest(manager,old,r,staging)
        else:
            uid=10001
            if old.get('share'):
                account=m.one(manager.call('user.query',[['id','=',old['share']['account']]]),'Xel account missing.')
                m.need(account['username']==old['share']['name'] and account['uid']>0 and not account['builtin'] and not account['roles'],'Xel account changed.')
                uid=account['uid']
            r['state']='state-'+secrets.token_hex(8)
            take_state(read_guest(manager,old,staging),base/r['state'],uid)
            m.save(base,r)
            result=dplus.deploy(manager,r,'install')
    except BaseException:
        restore(manager,old)
        raise m.Stop('Could not change method. Xel restarted the previous installation.')
    (base/'transition.json').unlink()
    return result


def park(manager,r,remove=False):
    """Stop only this installation's card reader, retaining its private disks."""
    if not manager.vms():
        r.pop('parked',None)
        return
    reader=r['reader']
    manager.stop(reader)
    if remove:
        manager.call('vm.delete',reader['vm'],{'zvols':False,'force':False})
        r.pop('parked',None)
    else:
        r['parked']=dict(vm=reader['vm'],current=reader['current'])


def start_reader(manager,r):
    import card_link
    reader=r['reader']
    vm=manager.validate(reader)
    if vm['status']['state']=='STOPPED':
        manager.call('vm.start',reader['vm'],{'overcommit':False})
    m.need(card_link.ready(manager.base/r['keys']/'keys',r['host']),
           'Dedicated card reader did not answer on the private bridge. Check the VM and USB card.')
    device=manager.call("vm.device.passthrough_device_choices").get(reader['card'],{})
    m.need(device.get('drivers')==['vfio-pci'] and device.get('available') is True,
           'The dedicated USB controller was not assigned to Xel.')
    manager.call('vm.update',reader['vm'],{'autostart':True})
    reader['allocation']=[vm['cores']*vm['threads']*vm['vcpus'],vm['memory']/1024]


def recover_reader(manager):
    """Restore both sides of an interrupted Combined configuration change."""
    marker=manager.base/'card-change.json'
    data=json.loads(marker.read_text())
    old=data['before']
    current=manager.locate()
    m.need(old['id']==current['id'],'Card change belongs to another instance.')
    previous=old.get('reader') or old.get('parked')
    if manager.apps():
        cfg=manager.call('app.config',m.APP)
        m.need(manager.portal_owned() or cfg==manager.portal_spec(old,old['current']),
               'The app definition changed during card configuration.')
    if manager.vms():
        vm=m.one(manager.vms(),'Unexpected second VM.')
        rec=dict(id=old['id'],vm=vm['id'],card=data['card'],current=data['version'])
        manager.owned(rec)
        if previous:
            rec.update(pending=previous['current'])
            if vm['status']['state']!='STOPPED':
                try:manager.validate(rec)
                except m.Stop:manager.validate(dict(rec,current=previous['current']))
                manager.shutdown(rec,vm)
            manager.switch(rec,previous['current'],persist=False)
            manager.validate(rec)
        else:
            manager.validate(rec,partial=True)
            manager.shutdown(rec,vm)
            manager.call('vm.delete',vm['id'],{'zvols':False,'force':False})
    if old.get('combined') and manager.vms():
        try:start_reader(manager,old)
        except (m.Stop,OSError):manager.report('Card offline. Restoring standard ports and library access.')
    m.save(manager.base,old)
    if manager.apps() and manager.call('app.config',m.APP)!=manager.portal_spec(old,old['current']):
        manager.call('app.update',m.APP,dict(custom_compose_config=manager.portal_spec(old,old['current'])),job=True)
    manager.service(old)
    manager.portal(old)
    marker.unlink()
    return old


def combined(manager,old,enable):
    import copy,reinstall
    m.need(old['method']=='D+' and manager.portal_owned(),'Repair the host app first.')
    reinstall.check_idle(manager,old)
    r=copy.deepcopy(old)
    prev=r.get('reader') or r.get('parked')
    if enable:
        card=m.pci(manager.api,bool(prev))
        m.need(not any(d['attributes'].get('pptdev')==card and d.get('vm')!=(prev or {}).get('vm')
                   for d in manager.call('vm.device.query')),'The USB controller is already assigned.')
        if prev and manager.vms():manager.validate(dict(prev,card=card,id=r['id']))
        elif manager.vms():raise m.Stop('Unexpected VM. No changes made.')
        m.bridge(manager.api,r['lan'])
        version='v'+secrets.token_hex(6)
        folder=manager.base/version
        folder.mkdir()
        manager.payload.unpack(folder)
        cfg=m.read_seed(manager.folder(old))
        seed={key:cfg[key] for key in ('schema','server.key','server.pem','host')}
        seed.update(reader_only=True,card=card)
        m.private_file(folder/'seed.raw',m.seed_bytes(seed))
    else:
        card,version=prev['card'],prev['current']
    marker=manager.base/'card-change.json'
    m.private_file(marker,json.dumps(dict(before=old,card=card,version=version)).encode())
    try:
        if manager.apps()[0]['state']!='STOPPED':manager.call('app.stop',m.APP,job=True)
        manager.service(old,stop=True)
        if old.get('combined'):park(manager,r)
        if enable:
            reader=r['reader']=dict(id=r['id'],card=card,current=version)
            if prev and manager.vms():
                reader.update(vm=prev['vm'],current=prev['current'],pending=version)
                manager.stop(reader)
                manager.switch(reader,version,persist=False)
                reader.pop('pending')
            else:
                manager.attach(reader,lambda:None)
            manager.report('Connecting the card reader over the private VM link')
            start_reader(manager,r)
            r.pop('parked',None)
            r['combined']=True
        else:
            r.pop('combined',None)
            r.pop('reader',None)
        m.save(manager.base,r)
        manager.service(r)
        manager.call('app.update',m.APP,dict(custom_compose_config=manager.portal_spec(r,r['current'])),job=True)
        manager.portal(r)
        address=m.network(manager.api,r['lan'],dplus=True)[0]
        m.need(m.healthy(dict(m.read_seed(manager.folder(r)),address=address),True,120),'Host app did not return.')
    except BaseException:
        recover_reader(manager)
        raise
    marker.unlink()
    return r


def _select(manager,r,target):
    if target=='COMBINED':
        if r.get('method')!='D+':
            r=change(manager,r)
        elif not r.get('combined'):
            # Refresh an older D+ runtime before advertising a second provider.
            import dplus
            r=dplus.deploy(manager,r,'update')
        return combined(manager,r,True)
    if r.get('combined'):r=combined(manager,r,False)
    return r if r.get('method','C')==target else change(manager,r)


def select(manager,r,target):
    # An intermediate D+ stage is never the requested final state when
    # switching between standalone C and Combined. Keep the outer receipt.
    cross=(target=='COMBINED' and r.get('method')!='D+') or (target=='C' and r.get('combined'))
    if not cross:return _select(manager,r,target)
    marker=manager.base/'method-change.json'
    m.private_file(marker,json.dumps(r).encode())
    try:
        result=_select(manager,r,target)
    except BaseException:
        restore_selection(manager)
        raise
    marker.unlink()
    return result


def restore_selection(manager):
    marker=manager.base/'method-change.json'
    old=json.loads(marker.read_text())
    current=manager.locate()
    m.need(current['id']==old['id'],'Method record belongs to a different Xel installation.')
    if current.get('method')=='D+' and not current.get('combined'):
        if old.get('combined'):
            m.save(manager.base,old)
            manager.call('app.update',m.APP,dict(custom_compose_config=manager.portal_spec(old,old['current'])),job=True)
            manager.service(old)
            manager.portal(old)
            try:start_reader(manager,old)
            except (OSError,m.Stop):manager.report('Card offline. Standard USB and the library remain available.')
        else:
            restore(manager,old)
    marker.unlink()
    return manager.locate()
