"""Preserve lock-resolved Rust metadata and available license notices."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

source,out=map(Path,sys.argv[1:3])
out.mkdir()
meta=json.loads(subprocess.check_output(
    ["cargo","metadata","--locked","--offline","--format-version","1"],cwd=source))
shutil.copyfile(source/"Cargo.lock",out/"Cargo.lock")
rows=[]
for index,p in enumerate(sorted(meta["packages"],key=lambda p:(p["name"],p["version"],p["id"]))):
    folder=out/str(index);folder.mkdir()
    root=Path(p["manifest_path"]).parent
    evidence=[]
    for f in root.iterdir():
        if f.is_file() and f.name.lower().startswith(("license","licence","copying","notice","copyright")):
            shutil.copyfile(f,folder/f.name);evidence.append(str((folder/f.name).relative_to(out)))
    if p.get("license_file"):
        f=root/p["license_file"]
        if f.is_file() and f.parent!=root:
            shutil.copyfile(f,folder/f.name);evidence.append(str((folder/f.name).relative_to(out)))
    rows.append(dict(name=p["name"],version=p["version"],source=p["source"],license=p["license"],
                     evidence=sorted(evidence)))
assert any(p["name"]=="unearth" and p["evidence"] for p in rows)
data=dict(repository="https://github.com/ManethonSega/Unearth",
          revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=source,text=True).strip(),
          cargo_lock_sha256=hashlib.sha256((source/"Cargo.lock").read_bytes()).hexdigest(),
          rust_image=sys.argv[3],toolchain=subprocess.check_output(["rustc","-Vv"],text=True),
          scope="Cargo lock-resolved graph including build and target-specific packages; not a legal review or compiled-component assertion",
          packages=rows)
(out/"inventory.json").write_text(json.dumps(data,indent=2)+"\n")
