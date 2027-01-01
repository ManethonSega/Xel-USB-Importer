"""One disposable Chromium guest per visit. Runs only in the virtual client lab."""
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.request import urlopen


class Client:
    def __init__(self, pw):
        lab = Path(os.environ['XEL_CLIENT_VM'])
        log = lab/'serial'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        accel = ['-accel','kvm','-cpu','host'] if os.access('/dev/kvm',os.W_OK) else ['-accel','tcg','-cpu','max']
        self.vm = subprocess.Popen([
            'qemu-system-x86_64', *accel, '-m','1800','-smp','2',
            '-no-reboot','-display','none','-monitor','none','-serial',f'file:{log}',
            '-kernel',str(lab/'kernel'),'-initrd',str(lab/'initrd'),
            '-append','console=ttyS0 quiet panic=1 net.ifnames=0 rdinit=/init',
            '-nic',f'user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:{port}-:9223'
        ])
        try:
            url=f'http://127.0.0.1:{port}'
            until=time.monotonic()+65
            while self.vm.poll() is None and time.monotonic()<until:
                try:
                    with urlopen(url+'/json/version',timeout=1) as r:
                        if r.status==200:break
                except (OSError,ValueError):
                    time.sleep(.15)
            else:raise RuntimeError('No browser on the guest')
            self.boot=next(s for s in log.read_text(errors='replace').splitlines() if s.startswith('CLIENT_BOOT '))
            print(self.boot,self.vm.pid,time.time(),flush=True)
            self.browser=pw.chromium.connect_over_cdp(url,timeout=20000)
        except BaseException:
            print(log.read_text(errors='replace')[-3200:],flush=True)
            self.close()
            raise

    def new_page(self,**kwargs):
        return self.browser.new_page(**kwargs)

    def close(self):
        # Remove power without closing the browser or asking Xel to stop.
        self.vm.kill()
        rc=self.vm.wait(timeout=10)
        print('CLIENT_OFF',self.vm.pid,rc,time.time(),flush=True)
        assert rc==-9
