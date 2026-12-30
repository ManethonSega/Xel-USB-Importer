"""Xel USB Importer, launched on the NAS from an administrator's web shell."""
import argparse
import hashlib
import os
import ssl
import sys
import zipfile
import json

from manager import Manager, Stop, need, read_seed, network
from payload import Payload


def heading(text):
    print('\n  Xel USB Importer   /   TrueNAS 25.10\n  '+text+'\n')


def summary(api,r):
    lan=r.get('lan')
    if not lan or r.get('fixed_version')==r['current']:
        return f"https://{r['host']}:8765/xel/"
    try:
        address=network(api,lan)[0]
    except Stop:
        address=None
    links=[f'https://{host}:8765/xel/' for host in (lan['dns'],address) if host]
    return '  or  '.join(links) or 'when your network connection returns.'


def run(api,args,payload):
    manager=Manager(api,payload,lambda line:print('  •',line,flush=True))
    heading('Managed installation    ·    Option C')
    r=manager.locate()
    action='install'
    if args.check:
        _,host,_=manager.preflight()
        print('  Read-only checks passed. Server address:',host)
        print('  No app, VM, permissions or network settings changed.')
        return
    if r and r.get('ready'):
        need(not r.get('removed'),'Xel was removed. Its private data is retained for recovery.')
        print('  Open Xel at',summary(api,r))
        print('  1  Check and repair      2  Add test destination')
        print('  3  Update                4  Return to previous version')
        print('  5  Remove application    6  Show initial login     0  Exit')
        action={'1':'repair','2':'destination','3':'update','4':'rollback','5':'remove','6':'login'}.get(input('  Choose an option: ').strip())
        if not action:return
    if action=='install':
        r,host,card=manager.preflight()
        print('  Apps pool:',manager.pool,'  USB card:',card)
        print('  Xel sets up a Linux VM (4 CPUs, 8 GiB RAM, 40 GiB sparse disks) and its private link.')
        print('  The portal uses host networking and follows address changes on the selected adapter.')
        print('  DHCP stays enabled if in use. Access may pause briefly. Keep the USB card empty.')
        print('  Test build. Leave original drives disconnected. No import destination is needed yet.')
        print('  Browser address: https://'+host+':8765/xel/')
        if input('  Type INSTALL to continue: ').strip()!='INSTALL':return
        r=manager.install()
    elif action!='login':
        pool=None
        if action=='destination':
            print('  Choose a test location. Xel creates a private 16 GiB test dataset,')
            print('  a hidden SMB share and a dedicated SMB account. Check existing SMB access first.')
            pool=input('  Name of the test pool: ').strip()
        if action!='repair':
            print('  Finish all transfers. Shut down only when drives have been released.')
            print('  Remove disconnects the app and guest. Xel files and imports are preserved.')
            if input('  Type '+action.upper()+' to proceed: ').strip()!=action.upper():return
        r=manager.maintain(action,pool)
        if action=='remove':
            print('  Removed the app and VM. Private disks and imports are retained.')
            return
    cfg=read_seed(manager.folder(r))
    if action=='install':print('\n  Installation complete.')
    print('\n  Open',summary(api,r))
    print('  Certificate SHA-256:',hashlib.sha256(ssl.PEM_cert_to_DER_cert(cfg['server.pem'])).hexdigest())
    print('  Username: xel')
    if action in ('install','login'):
        print('  Your initial Xel password:',cfg['password'])
        print('  Save it privately. Do not post a screenshot of this screen.')
    print('  Use test media only. USB protection on this server is not yet qualified.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='check compatibility without changes')
    parser.add_argument('--verify',action='store_true',help='verify installer contents offline')
    args=parser.parse_args()
    payload=Payload(sys.argv[0])
    if args.verify:
        with zipfile.ZipFile(payload.path) as z:
            need(z.testzip() is None,'Corrupt installer.')
            print('Verified installer archive',json.loads(z.read('images.json'))['revision'])
        return
    need(os.geteuid()==0,'Open the TrueNAS administrator shell and run the installer with sudo.')
    try:from truenas_api_client import Client
    except ImportError:raise Stop('Install directly on TrueNAS 25.10. No software is needed on your computer.')
    os.umask(0o077)
    with socket_lock(),Client(call_timeout=300) as api:
        run(api,args,payload)


def socket_lock():
    import socket
    lock=socket.socket(socket.AF_UNIX)
    try:lock.bind(b'\x00xel-truenas-install')
    except OSError:raise Stop('Another Xel installation may already be running.')
    return lock


if __name__=='__main__':
    try:main()
    except Stop as exc:sys.exit('  Setup stopped. '+str(exc))
    except (KeyboardInterrupt,EOFError):sys.exit('  Cancelled. No automatic deletion.')
    except Exception as exc:
        # Never echo API requests, account secrets, private paths or passwords.
        sys.exit('  Setup stopped ('+type(exc).__name__+'). Check the last step and TrueNAS alerts. Keep all Xel folders.')
