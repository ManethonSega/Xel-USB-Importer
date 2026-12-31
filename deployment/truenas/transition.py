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
    r={k:old[k] for k in ('schema','id','pool','host','keys','lan','share','extra') if k in old}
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
