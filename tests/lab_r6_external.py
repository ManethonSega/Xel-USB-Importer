from lab_r6_socket import command
import bz2,sys,pathlib,os,hashlib,shutil,tempfile
from deployment.standalone.qualify_dftt import load_case,CASES
from deployment.standalone.qualify_run20_nist import CASES as nist
base=pathlib.Path(sys.argv[1])
def check(f,b):
    try:
        rows=command(os.environ['UE6'],'undelete',b,fs=f)
        print(f,'accepted',len(rows),rows[:4])
    except Exception as e:print(f,str(e))
for case,f in zip(CASES,['fat16','ntfs']):
    data=load_case(base/'../src/tests/data/dftt',case)
    print(data[54:62])
    check(f,data)
raw=bz2.decompress((base/'nist/dfr-01-xfat.dd.bz2').read_bytes())
off,sz=2048,124928
check('exfat',raw[off*512:(off+sz)*512] if 0<sz<len(raw)//512 else raw)
with tempfile.TemporaryFile() as t:
    with bz2.open(base/'nist/dfr-01-ext.dd.bz2','rb') as f:shutil.copyfileobj(f,t)
    t.seek(0)
    assert hashlib.file_digest(t,'sha256').hexdigest()==nist['ext'][3]
    for start,length,fs in [(61,651175,'ext2'),(651236,651236,'ext3'),(1302472,651236,'ext4')]:
        t.seek(start*512)
        check(fs,t.read(length*512))
