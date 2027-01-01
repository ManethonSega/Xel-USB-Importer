"""Install the offline TrueNAS custom app. It has no access to the host API or raw devices."""
import json
import os
from pathlib import Path
import secrets
import shutil
import uuid
import zipfile

import manager as m


def prepare(manager,version):
    folder=manager.base/version
    folder.mkdir()
    folder.chmod(0o711)
    manager.payload.unpack(folder,portal_only=True)
    manager.prepare_portal(folder)
    context=folder/'image'
    context.mkdir()
    with zipfile.ZipFile(manager.payload.path) as z:
        with z.open('dplus.tar') as src, open(context/'root.tar','xb') as out:
            shutil.copyfileobj(src,out,1024**2)
    m.private_file(context/'Dockerfile',b'''FROM scratch
ADD root.tar /
WORKDIR /opt/xel-importer
ENV PATH=/usr/local/bin:/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/opt/xel-importer XEL_NATIVE_FIXTURE_RECOVERY=1 XEL_NATIVE_IMAGING=1 XEL_REQUIRE_TOOL_MANIFEST=1
USER 10001:10001
ENTRYPOINT ["python","-m","xel_importer","--state","/var/lib/xel-importer"]
''')
    return folder


def app_config(base,r,version):
    spec=m.compose(base,r['host'],version,r['keys'],r['lan'])
    spec['services']['portal']['environment']['XEL_METHOD']='D+'
    def bind(src,dst,ro=False):
        return dict(type='bind',source=str(src),target=dst,read_only=ro,bind={'create_host_path':False})
    uid=r.get('web_uid',10001)
    paths=[bind(base/r.get('state','app-state'),'/var/lib/xel-importer'),
           bind(base/r.get('tls_version',r['keys'])/('web-keys' if 'tls_version' in r else 'keys'),'/tls',True),
           bind(base/'usb','/run/xel-importer-authority',True)]
    env={'XEL_MANAGED_USB':'1','XEL_EXPERIMENTAL_UNEARTH':'1','XEL_HOST_CAPACITY':json.dumps(r['capacity'] if len(r['capacity'])==3 else [*r['capacity'],None]),'XEL_ADMIN_CPU_MAX':str(r['capacity'][0]),'XEL_ADMIN_RAM_MAX_GIB':str(r['capacity'][1])}
    if r.get('combined'):
        spec['services']['portal']['environment']['XEL_COMBINED']='1'
        env['XEL_COMBINED']=json.dumps(r['reader']['allocation'])
    if r.get('quotas'):env['XEL_QUOTAS']=json.dumps(r['quotas'])
    if r.get('dataset'):
        if Path(r['dataset']).name not in r.get('offline',[]):
            paths.append(bind(m.MNT/r['dataset'],'/mnt/xel-archive'))
            env['XEL_DATASET']=r['dataset']
        env['XEL_LOCATION']=str(m.MNT/r['dataset'])
    if r.get('extra'):
        destinations=[]
        for item in r['extra']:
            if item['name'] not in r.get('offline',[]):paths.append(bind(item['path'],'/mnt/'+item['name']))
            destinations.append(dict(id=item['name'],location=item['path'],source=str(Path(item['path']).relative_to(m.MNT))))
        env['XEL_EXTRA']=json.dumps(destinations)
    cpu,ram=r['limits']
    spec['services']['web']={
        'build':{'context':str(base/version/'image')},'pull_policy':'build',
        'restart':'unless-stopped','user':str(uid)+':10001','read_only':True,
        'init':True,'cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],
        'ports':['127.0.0.1:18765:8765'],'volumes':paths,'environment':env,
        'cpus':cpu,'mem_limit':int(ram*m.GIB),
        'tmpfs':['/tmp:rw,noexec,nosuid,nodev',f'/run/xel-recovery:rw,noexec,nosuid,nodev,size=256m,nr_inodes=2048,mode=0700,uid={uid},gid=10001'],
        'command':['serve','--mode','D+','--origin','https://'+r['host']+':8765','--bind','0.0.0.0',
                   '--cert','/tls/server.pem','--key','/tls/server.key']}
    return spec


def deploy(manager,r,action,pool=None):
    call=manager.call
    address,lan,*_=m.network(manager.api,(r or {}).get('lan'),dplus=True)
    base=manager.base
    if not r:
        base=m.new_dataset(manager.api,manager.pool+'/'+m.APP)
        base.chmod(0o711)
        info=call('system.info')
        caps=[info['cores'],info['physmem']/m.GIB]
        r=dict(schema=1,id=uuid.uuid4().hex,pool=manager.pool,method='D+',host=address,lan=lan,
               ready=False,capacity=caps,limits=[min(caps[0],2),min(caps[1]/2,4)])
        m.save(base,r)
    m.need(r.get('method')=='D+','Choose the installed method to update.')
    if manager.apps():
        m.need(manager.portal_owned(),'An existing app configuration differs from this installation.')
    if action in ('update','remove','rollback','destination'):
        import reinstall
        reinstall.check_idle(manager,r)
    if action=='remove':
        if r.get('combined'):
            import transition
            transition.park(manager,r,remove=True)
        if manager.apps():call('app.delete',m.APP,{'remove_images':False,'remove_ix_volumes':False},job=True)
        manager.service(r,stop=True)
        for rec in r.get('extra',[]):manager.disable_share(rec)
        manager.disable_share(r.get('share'))
        r['removed']=True
        m.save(base,r)
        return r
    if r.get('share'):
        account=m.one(call('user.query',[['id','=',r['share']['account']]]),'Xel account missing.')
        m.need(account['username']==r['share']['name'] and account['uid']>0 and not account['builtin'] and not account['roles'],'The Xel account changed.')
        r.update(web_uid=account['uid'],dataset=str(Path(r['share']['path']).relative_to(m.MNT)))
    uid=r.get('web_uid',10001)
    for name in [r.get('state','app-state'),'usb']:
        p=base/name
        if not p.exists():
            p.mkdir()
            if name!='usb':os.chown(p,uid,10001)
            else:p.chmod(0o711)
        m.need(p.is_dir() and not p.is_symlink() and p.stat().st_uid==(uid if name!='usb' else 0),'Private folder changed.')
    old=r.copy()
    if action=='rollback':
        m.need(r.get('previous'),'No earlier app version retained.')
        r.update(current=r['previous'],previous=r['current'])
    elif not r.get('current') or action in ('update','destination'):
        version='v'+secrets.token_hex(6)
        manager.report('Preparing the offline D+ application')
        folder=prepare(manager,version)
        if r.get('current') or r.get('origin'):
            cfg=m.read_seed(base/(r.get('current') or r['origin']))
            r['previous']=r.get('current')
        else:
            cfg=m.seed(address,secrets.token_urlsafe(24),lan['dns'])
            keys=folder/'keys'
            keys.mkdir()
            keys.chmod(0o711)
            for k in ('server.pem','server.key'):
                m.private_file(keys/k,cfg[k].encode())
                os.chown(keys/k,10001,10001)
            r['keys']=version
        m.storage_flags(cfg,r)
        if pool and r.get('dataset'):
            manager.destination(r,folder,pool,cfg,direct=True)
        elif pool and not r.get('dataset'):
            manager.destination(r,folder,pool,cfg,direct=True)
            account=m.one(call('user.query',[['id','=',r['share']['account']]]),'Xel account missing.')
            uid=account['uid']
            r.update(web_uid=uid,dataset=str(Path(r['share']['path']).relative_to(m.MNT)))
            if old.get('current'):
                if manager.apps()[0]['state']!='STOPPED':call('app.stop',m.APP,job=True)
                import transition
                r['state']='state-'+secrets.token_hex(8)
                transition.take_state(base/old.get('state','app-state'),base/r['state'],uid)
            else:os.chown(base/r.get('state','app-state'),uid,10001)
        else:
            m.private_file(folder/'seed.raw',m.seed_bytes(cfg))
        keys=folder/'web-keys'
        keys.mkdir()
        os.chown(keys,uid,10001)
        for k in ('server.pem','server.key'):
            m.private_file(keys/k,cfg[k].encode())
            os.chown(keys/k,uid,10001)
        r['tls_version']=version
        r['current']=version
    previous=call('app.config',m.APP) if manager.apps() else None
    if previous:
        m.private_file(base/('config-'+secrets.token_hex(8)+'.json'),json.dumps(previous).encode())
    m.save(base,r)
    try:
        manager.service(r)
        spec=app_config(base,r,r['current'])
        if previous and spec!=previous:
            call('app.update',m.APP,dict(custom_compose_config=spec),job=True)
        manager.portal(r)
        cfg=m.read_seed(manager.folder(r))
        m.need(m.healthy(dict(cfg,address=address),True,120),'The D+ web service could not start.')
        r.pop('origin',None)
        r['ready']=True
        m.save(base,r)
        return r
    except Exception:
        if previous:
            m.save(base,old)
            call('app.update',m.APP,dict(custom_compose_config=previous),job=True)
            manager.service(old)
        raise
