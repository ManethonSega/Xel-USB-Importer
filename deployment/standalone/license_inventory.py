"""Build-time dependency/license evidence. Not an assertion of legal compliance."""
import importlib.metadata as md
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

def main():
    out=Path(sys.argv[1]);out.mkdir(mode=0o755)
    osdir=out/"os";osdir.mkdir();pydir=out/"python";pydir.mkdir()
    packages=[]
    listing=subprocess.check_output(["dpkg-query","-W","-f=${Package}\t${Version}\t${Architecture}\n"],text=True)
    for line in listing.splitlines():
        name,version,arch=line.split("\t");license_path=Path("/usr/share/doc")/name/"copyright"
        destination=osdir/(name+".copyright")
        if license_path.is_file():shutil.copyfile(license_path,destination)
        packages.append({"name":name,"version":version,"architecture":arch,
                         "license_evidence":str(destination.relative_to(out)) if destination.exists() else None})
    python=[]
    for dist in sorted(md.distributions(),key=lambda d:d.metadata["Name"].lower()):
        name=dist.metadata["Name"];version=dist.version
        safe=re.sub(r"[^a-zA-Z0-9._-]","_",name)
        folder=pydir/safe;folder.mkdir(exist_ok=True)
        for file in dist.files or []:
            parts=file.parts
            if not any(part.endswith(".dist-info") for part in parts):continue
            base=file.name.lower()
            if base=="metadata" or any(word in base for word in ("license","licence","copying","notice","copyright")):
                source=Path(dist.locate_file(file))
                if source.is_file():
                    dest=folder/("_".join(parts[1:]) if len(parts)>1 else file.name)
                    shutil.copyfile(source,dest)
        python.append({"name":name,"version":version,"license":dist.metadata.get("License-Expression") or dist.metadata.get("License"),
                       "evidence":[str(p.relative_to(out)) for p in sorted(folder.iterdir())]})
    shutil.copytree(Path("/opt/xel-importer/rust-evidence"),out/"rust")
    rust=json.loads((out/"rust"/"inventory.json").read_text())
    media=[]
    source=out.parent/"media-source"
    for package,filename,version,rev,license_name in (
        ("ntfs-3g","ntfs.tar.gz","2026.12.17","54f904ce9ac2abcbc357bc67cebc9eb521f34279","ntfs-COPYING"),
        ("testdisk","testdisk.tar.gz","7.2","281be432dd79121e08e0898887a9ee1f30fb3e96","testdisk-COPYING"),
        ("ffmpeg","ffmpeg.tar.gz","9.1","74e4393595cf2b5857f0da925c4e0dd74ea306e5","COPYING.LGPLv2.1"),
        ("libraw-bin","libraw.tar.gz","0.22+snapshot.a8f6488f","a8f6488f4403ea3bd8d7ec6b16e904b2e82b89b3","LICENSE.LGPL")):
        import hashlib
        with (source/filename).open("rb") as stream:
            digest=hashlib.file_digest(stream,"sha256").hexdigest()
        shutil.copyfile(source/license_name,out/license_name)
        media.append(dict(name=package,version=version,commit=rev,source=filename,
                          sha256=digest,license_evidence=license_name))
    data={"format":1,"media":media,"scope":"installed dependency inventory and available licensing evidence; not a legal review or signed SBOM",
          "os":packages,"python":python,"rust_lock_resolved":rust}
    (out/"inventory.json").write_text(json.dumps(data,indent=2)+"\n")
    # CycloneDX inventory of installed components, not signed or vulnerability-scanned.
    from urllib.parse import quote
    from xel_importer import __version__
    components=[]
    for item in packages:
        purl="pkg:deb/debian/"+quote(item["name"],safe="")+"@"+quote(item["version"],safe="")+"?arch="+quote(item["architecture"],safe="")
        components.append({"type":"library","name":item["name"],"version":item["version"],"purl":purl,"bom-ref":purl})
    for item in media:
        components.append({"type":"library" if item["name"]=="ntfs-3g" else "application","name":item["name"],"version":item["version"],
                           "bom-ref":"source-"+item["name"],
                           "properties":[{"name":"xel:source-commit","value":item["commit"]},
                                         {"name":"xel:source-sha256","value":item["sha256"]}]})
    for item in python:
        purl="pkg:pypi/"+quote(item["name"].lower().replace("_","-"),safe="")+"@"+quote(item["version"],safe="")
        components.append({"type":"library","name":item["name"],"version":item["version"],"purl":purl,"bom-ref":purl})
    for index,item in enumerate(rust["packages"]):
        purl="pkg:cargo/"+quote(item["name"],safe="")+"@"+quote(item["version"],safe="")
        components.append({"type":"library" if item["name"]!="unearth" else "application","name":item["name"],"version":item["version"],
                           "purl":purl,"bom-ref":"rust-lock-"+str(index),
                           "properties":[{"name":"xel:inventory-scope","value":"lock-resolved (not necessarily installed)"}]})
    components.append({"type":"application","name":"xel-fs-reader","version":__version__,"bom-ref":"xel-fs-reader"})
    sbom={"bomFormat":"CycloneDX","specVersion":"1.5","version":1,"metadata":{"component":{"type":"application","name":"Xel USB Importer","version":__version__}},"components":components}
    (out/"sbom.cdx.json").write_text(json.dumps(sbom,indent=2)+"\n")
    print("Dependency license inventory:",len(packages),"OS packages,",len(python),"Python packages;",
          sum(p["license_evidence"] is None for p in packages),"OS copyright files unavailable")
    if not packages or not python:raise RuntimeError("Empty dependency inventory")

if __name__=="__main__":main()
