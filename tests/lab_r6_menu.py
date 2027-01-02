"""Use the installer menu with simulated NAS APIs, stopped R5 state and real ext4.
Arguments: previous checkout, directory with deployment/truenas, e2fsprogs bin directory.
"""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack


def inventory(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def exercise(mode,previous,tools):
    import test_reinstall as fixture,manager,card_link
    case=fixture.Reinstall()
    new=Path.cwd()
    def run(step,checkout,base):
        subprocess.run([sys.executable,str(Path(__file__).with_name('lab_r6_state_upgrade.py').resolve()),
                        mode,step,str(base)],cwd=checkout,check=True,env=dict(os.environ,
                        PYTHONPATH=os.pathsep.join([str(checkout),str(checkout/'tests')])))
    with ExitStack() as stack:
        stack.callback(case.doCleanups)
        case.setUp()
        stack.enter_context(patch.object(card_link,'ready',return_value=True))
        m=case.manager
        rec=case.retained(mode)
        if mode=='Combined':
            case.launch('7','Combined','SWITCH')
            rec=m.locate()
            assert rec['combined']
        share=Path(rec['share']['path'])
        root=share/'lab'
        root.mkdir()
        run('create',previous,root)
        state=root/'state'
        truth=inventory(state)
        assert 'state.sqlite' in truth
        expected=inventory(root/'output')
        def target(r):
            if mode=='C':return m.folder(r)/'state.raw'
            return m.base/r.get('state','app-state')
        def inspect(r):
            current=target(r)
            if mode=='C':
                with tempfile.TemporaryDirectory() as work:
                    out=Path(work)/'restored'
                    out.mkdir()
                    subprocess.run([tools/'debugfs','-R','rdump / '+str(out),current],
                                   stdout=subprocess.DEVNULL,check=True)
                    assert inventory(out)==truth,(inventory(out),truth)
                    shutil.copytree(out,state)
                    # debugfs rdump creates the container in our lab, outside the private guest mount.
                    state.chmod(0o700)
            else:
                assert inventory(current)==truth
                shutil.copytree(current,state)
            try:
                assert inventory(root/'output')==expected
                run('verify',new,root)
                assert inventory(root/'output')==expected
                assert r.get('combined',False)==(mode=='Combined')
            finally:
                shutil.rmtree(state)
        if mode=='C':
            subprocess.run([tools/'mke2fs','-q','-F','-t','ext4','-d',str(state),str(target(rec)),'32M'],check=True)
        else:
            shutil.copytree(state,target(rec),dirs_exist_ok=True)
        shutil.rmtree(state)
        for option,word in [('3','UPDATE'),('3','UPDATE'),('6','REINSTALL')]:
            before=m.locate()
            case.launch(option,word)
            after=m.locate()
            assert after['current']!=before['current'],(mode,option)
            inspect(after)
            print('PASS',mode,option,word,len(expected),'artifacts',len(truth),'private files',truth['state.sqlite'],flush=True)
        before=m.locate()
        try:
            with patch.object(manager,'healthy',return_value=False):
                case.launch('6','REINSTALL')
        except manager.Stop:pass
        else:raise AssertionError('Expected unhealthy runtime')
        after=m.locate()
        assert after['current']==before['current']
        inspect(after)
        print('PASS',mode,'option 6 failed start, original state preserved',flush=True)


if __name__=='__main__':
    previous,repo,tools=map(lambda s:Path(s).resolve(),sys.argv[1:4])
    sys.path.insert(0,str(repo/'deployment/truenas'))
    for mode in sys.argv[4:] or ('C','D+','Combined'):exercise(mode,previous,tools)
