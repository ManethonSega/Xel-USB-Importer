"""Generate distinct PNGs and compare the real PhotoRec CLI, batches and catalog."""
import base64
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zlib

from xel_importer import native_recovery as native, recovery_scan
from xel_importer.devices import SourceDenied


def picture(value):
    def block(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    header=struct.pack('>IIBBBBB',1,1,8,2,0,0,0)
    return (b'\x89PNG\r\n\x1a\n'+block(b'IHDR',header)+
            block(b'IDAT',zlib.compress(value.to_bytes(4,'big')))+block(b'IEND',b''))


def exercise(count):
    files={hashlib.sha256(picture(i)).hexdigest():picture(i) for i in range(count)}
    assert len(files)==count
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        stage=base/'out'
        stage.mkdir()
        image=base/'disk.dd'
        with image.open('wb') as f:
            f.seek(1024**2)
            for data in files.values():
                f.write(data.ljust(4096,b'\0'))
            f.write(bytes(1024**2))
        source_hash=hashlib.sha256(image.read_bytes()).digest()
        exe=shutil.which('photorec')
        opts='partition_none,options,keep_corrupted_file_no,fileopt,everything,enable'
        if native.supports_mail(exe):
            opts+=',dovecot,disable'
        subprocess.run([exe,'/log','/d',str(stage/'carved'),'/cmd',str(image),opts+',wholespace,search'],
                       cwd=stage,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,check=True)
        actual=list(stage.glob('carved.*/*.png'))
        assert len(actual)==count,(len(actual),count)
        assert {hashlib.sha256(x.read_bytes()).hexdigest() for x in actual}==set(files)
        receipts=[]
        batches=[]
        def consume(batch):
            batches.append(len(batch))
            state=recovery_scan.native_scan_state(batch,'whole',0,image.stat().st_size)
            for e in state['entries']:
                assert base64.b64decode(state['native_payloads'][e['id']])==files[e['sha256']]
                receipts.append(e['sha256'])
        consume(native._outputs(stage,'whole',on_batch=consume))
        assert sorted(receipts)==sorted(files)
        assert hashlib.sha256(image.read_bytes()).digest()==source_hash
        link=actual[-1].with_name('unsafe.png')
        link.symlink_to(image)
        try:
            native._outputs(stage,'whole',on_batch=consume)
        except SourceDenied:
            assert len(receipts)==count
        else:
            raise AssertionError('unsafe link accepted')
        print('PASS',count,'independent PNG hashes, real PhotoRec, catalog payloads, batches',batches,
              'late link rejected, source unchanged',source_hash.hex())


if __name__=='__main__':
    for n in (3,2051):
        exercise(n)
