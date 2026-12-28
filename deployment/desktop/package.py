"""Build on each target OS, package the exact executable and offline installer."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

def main():
    root=Path(__file__).resolve().parents[2]
    base=Path(__file__).resolve().parent
    work=root/"desktop-dist"
    work.mkdir(exist_ok=True)
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onedir",
                    "--name","XelDesktop","--distpath",str(work),"--workpath",str(work/"build"),
                    "--specpath",str(work),"--paths",str(root),str(base/"launch.py")],check=True,cwd=root)
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onedir",
                    "--name","XelDeviceAuthority","--distpath",str(work),"--workpath",str(work/"build"),
                    "--specpath",str(work),"--paths",str(root),str(base/"launch_authority.py")],check=True,cwd=root)
    subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onedir",
                    "--name","XelSetup","--distpath",str(work),"--workpath",str(work/"build"),
                    "--specpath",str(work),str(base/"setup_ui.py")],check=True,cwd=root)
    bundle=work/"package"
    bundle.mkdir()
    shutil.copytree(work/"XelSetup",bundle/"XelSetup")
    shutil.copytree(work/"XelDesktop",bundle/"XelDesktop")
    shutil.copytree(work/"XelDeviceAuthority",bundle/"XelDeviceAuthority")
    installer="install-windows.ps1" if os.name=="nt" else "install-linux.sh"
    shutil.copy2(base/installer,bundle/installer)
    helper_setup="setup-windows-authority.ps1" if os.name=="nt" else "setup-linux-authority.sh"
    shutil.copy2(base/helper_setup,bundle/helper_setup)
    shutil.copy2(base/"README.md",bundle/"README.md")
    # Include distribution license/notice and installed runtime inventory.
    shutil.copy2(root/"LICENSE",bundle/"LICENSE") if (root/"LICENSE").is_file() else None
    d=importlib.metadata.distribution("pytsk3")
    notices=bundle/"dependency-notices";notices.mkdir()
    for entry in d.files or ():
        if "license" in str(entry).lower() or "copying" in str(entry).lower():
            p=d.locate_file(entry)
            if p.is_file():
                relative=Path(str(entry))
                if not relative.is_absolute() and ".." not in relative.parts:
                    dest=notices/relative
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(p,dest)
    (bundle/"runtime.json").write_text(json.dumps({"revision":os.environ.get("GITHUB_SHA","local"),
       "platform":sys.platform,"python":sys.version,"pytsk3":d.version,
       "build_tool":importlib.metadata.version("pyinstaller"),"physical_usb":"optional_authority_development_not_hardware_qualified",
       "parser_source":"https://pypi.org/project/pytsk3/20261210/"},indent=2)+"\n")
    if os.name=="nt":
        portable = work/"portable"
        portable.mkdir()
        subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--clean",
                        "--onefile","--windowed","--noupx","--name","Xel","--distpath",str(portable),
                        "--workpath",str(work/"build"),"--specpath",str(work),"--paths",str(root),
                        str(base/"launch_portable.py")],check=True,cwd=root)
        usb = portable/"USB tools"
        usb.mkdir()
        for name in ("XelSetup","XelDeviceAuthority"):
            shutil.copytree(bundle/name,usb/name)
        shutil.copy2(bundle/helper_setup,usb/helper_setup)
        shutil.copytree(notices,portable/"dependency-notices")
        for name in ("runtime.json","LICENSE"):
            if (bundle/name).exists():
                shutil.copy2(bundle/name,portable/name)
        shutil.copy2(base/"START-HERE.txt",portable/"START-HERE.txt")
        with (portable/"SHA256SUMS.txt").open("x",encoding="utf-8") as receipt:
            for file in sorted(portable.rglob("*")):
                if file.is_file() and file.name!="SHA256SUMS.txt":
                    receipt.write(hashlib.sha256(file.read_bytes()).hexdigest()+"  "+file.relative_to(portable).as_posix()+"\n")
    output=shutil.make_archive(str(work/"XelDesktop-dev"),"zip" if os.name=="nt" else "gztar",bundle)
    h=hashlib.sha256()
    with open(output,"rb") as f:
        for buf in iter(lambda:f.read(1024**2),b""):h.update(buf)
    (work/"SHA256SUMS").write_text(h.hexdigest()+"  "+Path(output).name+"\n")
if __name__=="__main__":main()

