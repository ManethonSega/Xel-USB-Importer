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
    paths=[bind(base/'app-state','/var/lib/xel-importer'),
           bind(base/r['keys']/'keys','/tls',True),
           bind(base/'usb','/run/xel-importer-authority',True)]
    env={'XEL_MANAGED_USB':'1','XEL_ADMIN_CPU_MAX':str(r['capacity'][0]),'XEL_ADMIN_RAM_MAX_GIB':str(r['capacity'][1])}
    if r.get('dataset'):
        paths.append(bind(m.MNT/r['dataset'],'/mnt/xel-archive'))
        env['XEL_DATASET']=r['dataset']
    cpu,ram=r['limits']
    spec['services']['web']={
        'build':{'context':str(base/version/'image')},'pull_policy':'build',
        'restart':'unless-stopped','user':'10001:10001','read_only':True,
        'init':True,'cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],
        'ports':['127.0.0.1:18765:8765'],'volumes':paths,'environment':env,
        'cpus':cpu,'mem_limit':int(ram*m.GIB),
        'tmpfs':['/tmp:rw,noexec,nosuid,nodev','/run/xel-recovery:rw,noexec,nosuid,nodev,mode=0700,uid=10001,gid=10001'],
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
    if action=='remove':
        if manager.apps():call('app.delete',m.APP,{'remove_images':False,'remove_ix_volumes':False},job=True)
        manager.service(r,stop=True)
        r['removed']=True
        m.save(base,r)
        return r
    for name in ['app-state','usb']:
        p=base/name
        if not p.exists():
            p.mkdir()
            if name=='app-state':os.chown(p,10001,10001)
            else:p.chmod(0o711)
        m.need(p.is_dir() and not p.is_symlink() and p.stat().st_uid==(10001 if name=='app-state' else 0),'Private folder changed.')
    old=r.copy()
    if action=='rollback':
        m.need(r.get('previous'),'No earlier app version retained.')
        r.update(current=r['previous'],previous=r['current'])
    elif not r.get('current') or action=='update':
        version='v'+secrets.token_hex(6)
        manager.report('Preparing the offline D+ application')
        folder=prepare(manager,version)
        if r.get('current'):
            cfg=m.read_seed(manager.folder(r))
            r['previous']=r['current']
        else:
            cfg=m.seed(address,secrets.token_urlsafe(24),lan['dns'])
            keys=folder/'keys'
            keys.mkdir()
            keys.chmod(0o711)
            for k in ('server.pem','server.key'):
                m.private_file(keys/k,cfg[k].encode())
                os.chown(keys/k,10001,10001)
            r['keys']=version
        m.private_file(folder/'seed.raw',m.seed_bytes(cfg))
        r['current']=version
    if pool and not r.get('dataset'):
        dataset=m.require_pool(manager.api,pool)+'/xel_'+secrets.token_hex(6)
        path=m.new_dataset(manager.api,dataset)
        call('filesystem.setperm',dict(path=str(path),uid=10001,mode='700',options={'stripacl':True}),job=True)
        r['dataset']=dataset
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
        r['ready']=True
        m.save(base,r)
        return r
    except Exception:
        if previous:
            m.save(base,old)
            call('app.update',m.APP,dict(custom_compose_config=previous),job=True)
            manager.service(old)
        raise
