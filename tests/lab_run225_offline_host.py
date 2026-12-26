"""Run generated host-side broker and helper Python from the verified offline image.

The checkout supplies expected bytes and test drivers only. There is no host
installation, no original USB media and no device passed to the export process.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
ASSETS=('static/app.js','static/style.css','static/index.html')
VERIFY_TOOLS="""
import sys, shutil
sys.path.insert(0,'/opt/xel-importer')
from xel_importer.engine_identity import status
for tool in ('xel-fs-reader','blkid','rsync'):
    if status(tool,shutil.which(tool))!='matches':
        raise RuntimeError('Missing or different packaged tool '+tool)
"""
EXPORT="""
from pathlib import Path
import sys
root=Path('/opt/xel-importer/xel_importer')
for name in sys.argv[1:]:
    path=root/name
    if not path.is_file() or path.is_symlink():raise ValueError('Missing packaged member')
    data=path.read_bytes()
    sys.stdout.buffer.write(len(data).to_bytes(8,'big'))
    sys.stdout.buffer.write(data)
"""


def check_names(names):
    for name in names:
        if name not in ASSETS and not re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9]*\.py',name):
            raise ValueError('Unexpected packaged input')


def package_inputs():
    root=ROOT/'xel_importer'
    names=sorted(p.name for p in root.glob('*.py'))+list(ASSETS)
    check_names(names)
    return {name:(root/name).read_bytes() for name in names}


def docker_command(image,names):
    if not re.fullmatch('sha256:[0-9a-f]{64}',image):raise ValueError('Exact offline image required')
    check_names(names)
    return ['docker','run','--rm','--pull','never','--network','none','--read-only',
            '--cpus','2','--memory','512m','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--entrypoint','python',image,'-I','-B','-c',VERIFY_TOOLS+EXPORT,*names]


def stage_sources(root,expected,payload):
    check_names(expected)
    # Check every frame before making any module available for import.
    data={}
    offset=0
    for name,reference in expected.items():
        end=offset+8+len(reference)
        if payload[offset:offset+8]!=len(reference).to_bytes(8,'big') or payload[offset+8:end]!=reference:
            raise ValueError('Missing or changed offline input '+name)
        data[name]=payload[offset+8:end]
        offset=end
    if offset!=len(payload):raise ValueError('Unexpected offline data')
    target=root/'xel_importer'
    target.mkdir(mode=0o755)
    (target/'static').mkdir(mode=0o755)
    for name,raw in data.items():
        path=target/name
        with path.open('xb') as handle:handle.write(raw)
        path.chmod(0o444)


def check_offline_marker(image):
    from xel_importer.ntfs_probe import offline_marker
    from xel_importer.native_reader import Slice
    from xel_importer.devices import SourceDenied
    # Export only the generated, archived NTFS corpus. No host reader build.
    cmd=docker_command(image,[])
    cmd[-1]=VERIFY_TOOLS+"\nimport gzip;sys.stdout.buffer.write(gzip.open('/opt/xel-importer/native-corpus/ntfs.img.gz','rb').read(33554433))"
    data=subprocess.check_output(cmd,timeout=60)
    if len(data)!=33554432:raise ValueError('Unexpected packaged NTFS fixture')
    class Fixture:
        def __init__(self,raw):self.raw=raw
        def read(self,offset,n):return self.raw[offset:offset+n]
    scope=Slice(0,len(data))
    if offline_marker(image,Fixture(data),len(data),scope,lambda:True)!='clean':
        raise ValueError('Expected clean generated NTFS')
    try:offline_marker(image,Fixture(bytes(len(data))),len(data),scope,lambda:True)
    except SourceDenied:pass
    else:raise ValueError('Expected invalid NTFS rejection')
    print('PASS: offline image NTFS inspector accepted generated corpus and refused invalid bytes',flush=True)


def main(evidence,image):
    if (os.geteuid()!=0 or os.environ.get('CI')!='true' or os.environ.get('GITHUB_ACTIONS')!='true'
            or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted'):
        raise RuntimeError('Generated hosted lab only')
    from lab_run225_package import verify_image
    verify_image(image)
    expected=package_inputs()
    raw=subprocess.check_output(docker_command(image,list(expected)),timeout=60)
    with tempfile.TemporaryDirectory(prefix='xel-225-runtime-',dir='/run') as temp:
        stage_sources(Path(temp),expected,raw)
        print('PASS: image reader, blkid, rsync, host modules and assets matched',len(expected),image,flush=True)
        env=dict(os.environ,XEL_LAB_OFFLINE_ROOT=temp,
                 PYTHONPATH=os.pathsep.join((temp,str(ROOT/'tests'),str(ROOT))))
        subprocess.run([sys.executable,'-B','-c','from lab_run225_offline_host import check_offline_marker; import sys; check_offline_marker(sys.argv[1])',image],
                       cwd=temp,env=env,check=True)
        subprocess.run([sys.executable,'-B',str(ROOT/'tests/lab_run225_c_browser.py'),
                        '--packaged',evidence,image],env=env,check=True)


if __name__=='__main__':main(*sys.argv[1:])
