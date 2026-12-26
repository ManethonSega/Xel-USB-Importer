"""T06 private journal/controller and simultaneous real kernel slot workers.

Only newly created read-only loop images on an ephemeral hosted runner. The
observer supplies synthetic USB topology but exact actual loop dev/diskseq
identity; this is not ordinary host-rule or packaged authority acceptance.
"""
import hashlib
import signal
import os
from pathlib import Path
from dataclasses import replace
import re
import select
import stat
import subprocess
import sys
import tempfile

from xel_importer.dplus_generations import GenerationBinding
from xel_importer.dplus_hotplug import HostHotplugPolicy,admit
from xel_importer.generation_journal import JournalStore
from xel_importer.generation_controller import GenerationController
from test_dplus_hotplug import source,policy_row
from lab_run225_slice_mapping import denied_exclusive,require

WORKER=r"""
import errno,os,sys
from pathlib import Path
status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
assert status['NoNewPrivs'].strip()=='1'
assert all(int(status[k].strip(),16)==0 for k in ('CapEff','CapPrm','CapBnd','CapInh','CapAmb'))
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW)
try:
    try: bad=os.open(sys.argv[1],os.O_RDWR|os.O_NOFOLLOW)
    except OSError as exc: assert exc.errno==errno.EACCES
    else: os.close(bad);raise RuntimeError('Worker opened writable node')
    print(os.pread(fd,512,0).hex(),flush=True)
    for line in sys.stdin:
        command=line.strip()
        if command=='cross':
            try:bad=os.open(sys.argv[2],os.O_RDONLY|os.O_NOFOLLOW)
            except OSError as exc:assert exc.errno==errno.EACCES
            else:os.close(bad);raise RuntimeError('Cross-slot node accessible')
            print('cross-denied',flush=True)
        elif command=='read':print(os.pread(fd,512,0).hex(),flush=True)
        else:raise RuntimeError('Unknown lab command')
finally:os.close(fd)
"""


class Fixture:
    def __init__(self,base,slot,topology,config):
        self.file=base/f'backing-{slot}.img';self.payload=bytes((71+slot,))*512
        self.file.write_bytes(self.payload*2048);self.file.chmod(0o400)
        self.expected=hashlib.sha256(self.file.read_bytes()).hexdigest()
        raw=subprocess.check_output(['losetup','--find','--show','--read-only',str(self.file)],text=True,timeout=10).strip()
        require(re.fullmatch(r'/dev/loop[0-9]+',raw) is not None,'Unexpected disposable loop name')
        self.loop=Path(raw);self.sysfs=Path('/sys/class/block')/self.loop.name
        self.dev=(os.major(self.loop.stat().st_rdev),os.minor(self.loop.stat().st_rdev))
        self.diskseq=int((self.sysfs/'diskseq').read_text())
        record=replace(topology,dev=self.dev,diskseq=self.diskseq,size=self.file.stat().st_size)
        self.observation=record
        self.binding=GenerationBinding(slot,admit(config,record)[0]);self.check(self.binding)
    def check(self,binding):
        require(binding==self.binding,'Fixture binding mismatch')
        require((self.sysfs/'loop/backing_file').read_text().strip()==str(self.file),'Unknown loop backing')
        require((self.sysfs/'ro').read_text().strip()=='1' and int((self.sysfs/'diskseq').read_text())==binding.request.diskseq and
                tuple(map(int,(self.sysfs/'dev').read_text().split(':')))==binding.request.dev and
                int((self.sysfs/'size').read_text())*512==binding.request.size,'Actual loop identity or protection mismatch')
    def finish(self):
        self.check(self.binding)
        subprocess.run(['losetup','--detach',str(self.loop)],check=True,timeout=10)
        require(hashlib.sha256(self.file.read_bytes()).hexdigest()==self.expected,'Generated source hash changed')


class SlotBackend:
    """Independent actual disposable alias and capability-free process."""
    def __init__(self,base,fixture,other):
        self.fixture=fixture;self.node=base/fixture.binding.node;self.other=base/other.binding.node
        self.process=None;self.fail_stop=False
    def validate(self,binding):self.fixture.check(binding)
    def create(self,binding):
        self.validate(binding)
        require(not self.node.exists(),'Refusing occupied slot alias')
        previous=os.getegid();os.setegid(binding.gid)
        try:os.mknod(self.node,stat.S_IFBLK|0o440,os.makedev(*binding.request.dev))
        finally:os.setegid(previous)
        self.check_node(binding)
    def check_node(self,binding):
        self.validate(binding);st=self.node.lstat()
        require(stat.S_ISBLK(st.st_mode) and st.st_rdev==os.makedev(*binding.request.dev) and
                st.st_uid==0 and st.st_gid==binding.gid and stat.S_IMODE(st.st_mode)==0o440,'Unexpected slot alias identity')
    def start(self,binding):
        self.check_node(binding)
        require(self.process is None,'Slot worker already alive')
        self.process=subprocess.Popen(['/usr/bin/setpriv',f'--reuid={binding.uid}',f'--regid={binding.gid}','--groups=10001',
            '--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all','--no-new-privs',sys.executable,'-u','-c',WORKER,
            str(self.node),str(self.other)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env={'LC_ALL':'C'})
        self.receive(self.fixture.payload.hex())
        denied_exclusive(self.node)
    def receive(self,expected):
        require(bool(select.select([self.process.stdout],[],[],10)[0]),'Slot worker response timed out')
        require(self.process.stdout.readline().strip()==expected,'Slot worker response mismatch')
    def command(self,value,expected):
        self.process.stdin.write(value+'\n');self.process.stdin.flush();self.receive(expected)
    def revoke(self):
        if self.process is not None and not self.process.stdin.closed:self.process.stdin.close()
    def stop(self,binding):
        self.revoke()
        if self.fail_stop:raise RuntimeError('Injected unconfirmed release')
        require(self.process is not None and self.process.wait(timeout=10)==0,'Exact slot worker release unconfirmed')
        self.process.stdout.close()
    def remove(self,binding):
        self.check_node(binding)
        require(self.process is not None and self.process.poll()==0,'Worker not reaped')
        fd=os.open(self.node,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW)
        try:require(os.pread(fd,512,0)==self.fixture.payload,'A reacquired source differs')
        finally:os.close(fd)
        self.node.unlink()
    def emergency_cleanup(self):
        if self.process is not None and self.process.poll() is None:
            self.process.kill();self.process.wait(timeout=10)
        if self.node.exists():self.check_node(self.fixture.binding);self.node.unlink()


def main():
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('CI')=='true' and os.geteuid()==0,'Dedicated ephemeral hosted lab required')
    config=HostHotplugPolicy.parse(policy_row(allowed_ports=['auto'],allowed_majors=[7]))
    a=source();b=replace(a,host_name='sdc',sysfs_path=a.sysfs_path.replace('0:0:0:0/block/sdb','0:0:0:1/block/sdc'))
    with tempfile.TemporaryDirectory(prefix='xel-run225-slot-') as name:
        base=Path(name);base.chmod(0o711);journal_root=base/'journal';journal_root.mkdir(mode=0o700)
        journal=JournalStore(journal_root);fixtures=[];backends={};history=[]
        journal.initialize()
        try:
            for i,topology in enumerate((a,b)):
                fixture=Fixture(base,i,topology,config);fixtures.append(fixture)
                require(journal.attach(config,fixture.observation)==fixture.binding,'Atomic host admission mismatch')
            def factory(binding):
                backend=SlotBackend(base,fixtures[binding.slot],fixtures[1-binding.slot]);history.append(backend);backends[binding.slot]=backend
                return backend
            manager=GenerationController(journal,factory)
            require(manager.refresh()['active']==() and not history,'Default off launched workers')
            require(manager.enable()['active']==(0,1),'Independent slot launch failed')
            for backend in backends.values():backend.command('cross','cross-denied')
            print('PASS: actual independent same-port multi-LUN modeled records, exact loop identities, distinct no-cap worker credentials and exclusive read-only leases',flush=True)
            left,right=fixtures;backends[0].fail_stop=True
            journal.remove(0,left.binding.request.generation)
            state=manager.refresh();require(state['active']==(1,) and state['blocked']==(0,) and len(journal.load().entries)==2,'Uncertain A release not quarantined')
            denied_exclusive(backends[1].node);backends[1].command('read',right.payload.hex())
            backends[0].fail_stop=False;require(manager.refresh()['blocked']==() and journal.load().entries==(right.binding,),'Exact A release acknowledgement failed')
            require(not backends[0].node.exists(),'A alias retained after exact acknowledgement')
            backends[1].command('read',right.payload.hex())
            print('PASS: uncertain A release retains only A journal slot; B reads uninterrupted; exact teardown acknowledges A only',flush=True)
            old=backends[1].process
            require(manager.disable()['active']==() and old.poll()==0,'Disable did not reap B')
            require(journal.load().entries==(right.binding,),'Disable lost attached generation')
            require(manager.enable()['active']==(1,) and backends[1].process is not old,'Enable did not create fresh B worker')
            backends[1].command('read',right.payload.hex())
            # Lose manager state after teardown, before acknowledging the
            # persisted remove. A restarted manager cannot infer release.
            prior=backends[1]
            journal.remove(1,right.binding.request.generation)
            prior.stop(right.binding);prior.remove(right.binding)
            restarted=GenerationController(JournalStore(journal_root),factory)
            require(restarted.refresh()['blocked']==(1,),'Restart forgot pending teardown')
            def proved(binding):
                right.check(right.binding)
                if (binding.request.generation!=right.binding.request.generation or prior.process.poll()!=0
                        or os.path.lexists(prior.node)):return False
                fd=os.open(right.loop,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW)
                try:return os.pread(fd,512,0)==right.payload
                finally:os.close(fd)
            require(restarted.reconcile_removed(1,right.binding.request.generation,proved)['blocked']==()
                    and journal.load().entries==(),'Restart failed confirmed release')
            print('PASS: Disable reaps B; Enable starts a fresh worker; restart after teardown requires exact independent confirmation',flush=True)
            # Same modeled LUN, different real kernel generation. Keep the
            # previous sources owned and untouched through the trial.
            fresh_dir=base/'fresh';fresh_dir.mkdir()
            fresh=Fixture(fresh_dir,0,a,config);fixtures.append(fresh)
            require(fresh.binding.request.generation!=left.binding.request.generation,'Replacement reused a generation')
            require(journal.attach(config,fresh.observation)==fresh.binding,'Reconnection failed')
            def fresh_factory(binding):
                backend=SlotBackend(base,fresh,right);history.append(backend);return backend
            renewed=GenerationController(journal,fresh_factory)
            require(renewed.refresh()['active']==() and renewed.enable()['active']==(0,),'Reconnection did not revalidate')
            history[-1].command('read',fresh.payload.hex())
            journal.remove(0,fresh.binding.request.generation)
            require(renewed.refresh()['active']==() and journal.load().entries==(),'Replacement release unconfirmed')
            print('PASS: same modeled LUN fresh generation, new worker, exclusive read and exact retirement',flush=True)
            # Lose a real helper process with its exclusive read still active.
            # A signal is never a clean exit receipt. A separate supervisor
            # must recheck the alias and prove release for this generation.
            fault_dir=base/'helper-loss';fault_dir.mkdir()
            lost=Fixture(fault_dir,0,a,config);fixtures.append(lost)
            require(journal.attach(config,lost.observation)==lost.binding,'Lost helper admission failed')
            def loss_factory(binding):
                backend=SlotBackend(base,lost,right);history.append(backend);return backend
            owner=GenerationController(journal,loss_factory)
            require(owner.enable()['active']==(0,),'Missing generated helper')
            dead=history[-1]
            dead.command('read',lost.payload.hex())
            dead.process.kill()
            require(dead.process.wait(timeout=10)==-signal.SIGKILL,'Missing exact helper exit')
            dead.process.stdout.close()
            generation=lost.binding.request.generation
            journal.remove(0,generation)
            require(owner.refresh()['blocked']==(0,),'Abrupt helper exit must remain blocked')
            dead.check_node(lost.binding)
            dead.node.unlink()
            replacement=GenerationController(JournalStore(journal_root),loss_factory)
            require(replacement.refresh()['blocked']==(0,),'A missing alias is insufficient')
            def released(binding):
                lost.check(lost.binding)
                if (binding.request.generation!=generation or dead.process.poll()!=-signal.SIGKILL
                        or os.path.lexists(dead.node)):return False
                fd=os.open(lost.loop,os.O_RDONLY|os.O_EXCL|os.O_NOFOLLOW)
                try:return os.pread(fd,512,0)==lost.payload
                finally:os.close(fd)
            require(replacement.reconcile_removed(0,generation,released)['blocked']==()
                    and not journal.load().entries,'Independent release proof rejected')
            print('PASS: killed read-only helper retained its exact slot until independent exclusive reopen',flush=True)
        finally:
            for backend in reversed(history):backend.emergency_cleanup()
            for fixture in fixtures:fixture.finish()
            print('PASS: generated sources unchanged and exact owned loops released',flush=True)


if __name__=='__main__':main()
