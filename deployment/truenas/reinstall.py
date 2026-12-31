"""Reconcile an existing private installation. No pool or disk deletion."""
from pathlib import Path
import copy
import os
import re
import secrets
import json
import shutil
from payload import Payload
import manager as m


def report(manager,r):
    missing=[]
    if not manager.apps():missing.append("TrueNAS app")
    if (r.get("method")!="D+" or r.get("combined")) and not manager.vms():missing.append("virtual machine")
    if r.get("removed"):missing.append("previously removed installation")
    for share in shares(r):
        path=Path(share['path'])
        print('  Import location:',path,'(found)' if path.is_mount() else '(unavailable)')
        print('  Private read/write account:',share.get('username',share['name']))
        if not path.is_mount() or share['name'] in r.get('offline',[]):missing.append('storage link '+share['name'])
        if r.get('method')!='D+' and not any(s['name']==share['name'] and s['path']==str(path) for s in manager.call('sharing.smb.query')):
            missing.append('private share '+share['name'])
        if not any(a['username']==share.get('username',share['name']) for a in manager.call('user.query')):
            missing.append('file account '+share['name'])
    if missing:
        print('  Missing:',', '.join(missing))
        print('  Choose 6 to reinstall Xel and keep existing data. No disks will be formatted.')
    return missing


def shares(r):
    return ([r['share']] if r.get('share') else [])+r.get('extra',[])


def restore_storage(manager,r,cfg):
    """Reconnect only a private child named in both the root receipt and seed."""
    call=manager.call
    unavailable=[]
    quotas={}
    for i,rec in enumerate(shares(r)):
        entry=cfg if i==0 else cfg['extra'][i-1]
        name=rec['name']
        path=Path(rec['path'])
        m.need(re.fullmatch('xel_[a-f0-9]{12}',name) and name==entry['share'] and
               path.name==name and path.parent.parent==m.MNT and
               path.resolve()==path and str(path)==entry.get('location',str(path)),
               'The saved import location has changed. Existing files were left alone.')
        if path.is_dir() and path.is_mount():
            ds=m.one(call('pool.dataset.query',[['id','=',str(path.relative_to(m.MNT))]],
                              {'extra':{'retrieve_children':False}}),'The import dataset is missing.')
            m.need(ds['mountpoint']==str(path),'The import mount point changed. Existing files were left alone.')
            if not ds.get('locked'):
                m.require_pool(manager.api,path.parent.name)
                values=[ds.get(field) for field in ('quota','refquota')]
                limits=[v['parsed'] for v in values if isinstance(v,dict) and type(v.get('parsed'))==int and v['parsed']>0]
                if limits:quotas[name if i else 'archive']=min(limits)
            else:unavailable.append(name)
        else:unavailable.append(name)
        if name in unavailable:
            print('  Storage offline:',path,'. Other locations and USB browsing remain available.')
            print('  Bring the original dataset online and choose 1 to reconnect it.')
            continue
        username=r['share']['name']
        if i:rec['account']=r['share']['account']
        accounts=[u for u in call('user.query') if u['username']==username]
        rows=[s for s in call('sharing.smb.query') if s['name'].lower()==name]
        if rows:
            share=m.one(rows,'Multiple shares with the same name.')
            m.need(share['path']==str(path) and share['name']==name and share['id']==rec['id'],
                   'An existing share has changed. No permissions were replaced.')
        else:
            m.private_location(manager.api,path)
        if accounts:
            user=m.one(accounts,'Check the file sharing account.')
            m.need(user['id']==rec['account'] and not user['builtin'] and not user['roles'] and user['uid']>0,
                   'File account ownership changed. Existing permissions were preserved.')
            m.need(path.stat().st_uid==user['uid']==rec.get('uid',user['uid']),'Import folder owner changed. Permissions were preserved.')
            if user.get('locked') and r.get('removed'):
                call('user.update',user['id'],{'locked':False})
        else:
            m.need(not i,'Primary import account unavailable.')
            uid=rec.get('uid',r.get('web_uid',0) if r.get('method')=='D+' else 0)
            m.need(uid>0 and uid==path.stat().st_uid and not any(u.get('uid')==uid for u in call('user.query')),
                   'The previous import owner is unavailable. No files were reassigned.')
            spec=dict(username=name,full_name='Xel USB imports',uid=uid,
                      shell='/usr/sbin/nologin',smb=True,password=entry['secret'])
            groups=[g for g in call('group.query') if g['group']==name]
            if groups:
                g=m.one(groups,'Duplicate import groups.')
                m.need(not g['builtin'] and not g.get('users') and not g.get('roles'),'The old group is in use.')
                spec['group']=g['id']
            else:spec['group_create']=True
            user=call('user.create',spec)
            m.need(user['uid']==uid,'The restored account has a different owner.')
            rec['account']=user['id']
            m.save(manager.base,r)
        m.need(path.stat().st_uid==user['uid'],'Import folder owner changed. Permissions were preserved.')
        if not rows and r.get('method')=='D+':
            print('  Using the existing dataset directly. No SMB share is needed for D+.')
            continue
        if not rows:
            share=call('sharing.smb.create',dict(name=name,path=str(path),browsable=False))
            rec['id']=share['id']
            m.save(manager.base,r)
        elif share.get('enabled') is False and r.get('removed'):
            call('sharing.smb.update',share['id'],{'enabled':True})

    if unavailable:r['offline']=unavailable
    else:r.pop('offline',None)
    if quotas:r['quotas']=quotas
    else:r.pop('quotas',None)
    m.storage_flags(cfg,r)


def check_idle(manager,r):
    import control
    if r.get('method')=='D+':
        live=any(a.get('state')=='RUNNING' for a in manager.apps())
    else:
        live=bool(manager.vms()) and manager.owned(r)['status']['state']=='RUNNING'
    if live and isinstance(manager.payload,Payload):
        try:data=control.status(manager,r)
        except (OSError,ValueError,m.Stop):
            raise m.Stop('Could not check running transfers. Stop the Xel app or its VM in TrueNAS after transfers finish and retry option 6.')
        m.need(not any(data.get(k) for k in ('active_jobs','active_large_previews','active_source_previews')),
               'Finish or pause transfers first, then reopen setup.')


def rebuild(manager,r,pool=None):
    """The old state and seed are retained until a new runtime starts."""
    import dplus,transition
    base=manager.base
    folder=manager.folder(r)
    if manager.apps():m.need(manager.portal_owned(),'An unrelated app uses this name. It was left alone.')
    is_d=r.get('method')=='D+'
    if not is_d:
        manager.preflight()
        if manager.vms():manager.validate(r)
    check_idle(manager,r)
    cfg=m.read_seed(folder)
    backup=base/('before-reinstall-'+secrets.token_hex(8)+'.json')
    m.private_file(backup,json.dumps(r).encode())
    old=copy.deepcopy(r)
    restore_storage(manager,r,cfg)
    # Restored account/share IDs must survive rollback. The previous app
    # still has its original mounts and environment until deploy succeeds.
    for field in ('share','extra'):
        if field in r:old[field]=copy.deepcopy(r[field])
    r.pop('removed',None)
    r['ready']=False
    if is_d:
        had_app=bool(manager.apps())
        src=base/r.get('state','app-state')
        m.need(src.is_dir() and not src.is_symlink(),'The app database folder is missing. Restore the retained state first.')
        database=src/'state.sqlite'
        m.need(database.is_file() and not database.is_symlink() and database.stat().st_size>0,
               'Private database missing. Retained folders were not replaced.')
        if manager.apps() and manager.apps()[0]['state']!='STOPPED':
            manager.call('app.stop',m.APP,job=True)
        try:
            r['state']='state-'+secrets.token_hex(8)
            transition.take_state(src,base/r['state'],r.get('web_uid',10001))
            copied=base/r['state']/'state.sqlite'
            m.need(copied.stat().st_size==database.stat().st_size,'Private database copy incomplete.')
            if isinstance(manager.payload,Payload):
                with copied.open('rb') as file:
                    m.need(file.read(16)==b'SQLite format 3\0','Unexpected private database. Previous copy kept.')
            checkpoint=base/'reinstall.json'
            m.private_file(checkpoint,json.dumps(dict(before=old,staging=r['state'])).encode())
            result=dplus.deploy(manager,r,'update',pool)
            checkpoint.unlink()
            return result
        except Exception:
            if (not had_app and manager.apps() and
                    manager.call("app.config",m.APP)==dplus.app_config(base,r,r["current"])):
                manager.service(r,stop=True)
                manager.call("app.delete",m.APP,{"remove_images":False,"remove_ix_volumes":False},job=True)
            m.save(base,old)
            (base/'reinstall.json').unlink(missing_ok=True)
            if manager.apps() and manager.portal_owned():
                manager.service(old)
                manager.portal(old)
            raise
    if manager.vms():
        # Keep the known VM identity and its allocation. Stage a new system
        # and a stopped copy of its state through the existing rollback path.
        r['ready']=True
        m.save(base,r)
        return manager.maintain('update',pool)
    src=folder/'state.raw'
    m.need(src.is_file() and not src.is_symlink(),'The previous state disk is missing. No replacement was written.')
    new='v'+secrets.token_hex(6)
    dest=base/new
    dest.mkdir()
    dest.chmod(0o711)
    manager.payload.unpack(dest,system_only=True)
    manager.prepare_portal(dest)
    m.copy_sparse(src,dest/'state.raw')
    cfg.pop('pair',None)
    cfg.update(card=r['card'],capacity=manager.host_capacity(),password=secrets.token_urlsafe(24),rotate=new)
    if r.get('share'):cfg['location']=r['share']['path']
    m.private_file(dest/'seed.raw',m.seed_bytes(cfg))
    r.pop('vm',None)
    r.update(previous=r['current'],current=new)
    for k in ('pending','restore','adding'):r.pop(k,None)
    m.save(base,r)
    # From here normal install is idempotent and can finish a partial VM
    # after a lost response. No prior running VM existed to roll back to.
    return manager.install()
