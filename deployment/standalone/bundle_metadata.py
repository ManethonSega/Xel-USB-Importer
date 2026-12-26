"""Write/read the development bundle's reproducibility and integrity metadata."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

def file_hash(path):
    with open(path,"rb") as fh:return hashlib.file_digest(fh,"sha256").hexdigest()

def validate_id(value):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",value):raise ValueError("Invalid image ID")
    return value

def validate_base(value):
    if not re.fullmatch(r"[a-zA-Z0-9._:/-]+@sha256:[0-9a-f]{64}",value):raise ValueError("Base image is not digest-pinned")
    return value

def create(archive, image_id, base, revision):
    archive=Path(archive)
    return {"schema":2,"qualification":"development-only","platform":"linux/amd64",
            "image_id":validate_id(image_id),"base_image":validate_base(base),"source_revision":revision,
            "archive":{"name":archive.name,"bytes":archive.stat().st_size,"sha256":file_hash(archive)},
            "dependency_inventory_sha256":file_hash(str(archive)+".inventory.txt"),
            "configuration_sha256":file_hash(str(archive)+".config.tar.gz"),
            "c_configuration_sha256":file_hash(str(archive)+".c-config.tar.gz"),
            "dplus_disabled_sha256":file_hash(str(archive)+".dplus-disabled.tar.gz")}

def receipt(archive,revision):
    """Compare build and clean-runner bytes, independent of artifact names."""
    if not isinstance(revision,str) or not re.fullmatch(r"[a-f0-9]{40}",revision):
        raise ValueError("Exact source revision required")
    raw=Path(str(archive)+".manifest.json").read_bytes()
    manifest=json.loads(raw.decode("utf-8"))
    if manifest.get("source_revision")!=revision:
        raise ValueError("Bundle source revision differs from this build")
    _verify(archive,manifest)
    return hashlib.sha256(raw).hexdigest()

def verify(archive):
    with open(str(archive)+".manifest.json",encoding="utf-8") as fh:
        return _verify(archive,json.load(fh))

def _verify(archive,m):
    archive=Path(archive)
    if m.get("schema")!=2 or m.get("qualification")!="development-only" or m.get("platform")!="linux/amd64":
        raise ValueError("Unexpected bundle metadata")
    expected=create(archive,m["image_id"],m["base_image"],m["source_revision"])
    if m!=expected:raise ValueError("Bundle archive or dependency fingerprint differs")
    checksum=Path(str(archive)+".sha256").read_text(encoding="utf-8").strip().split(None,1)
    if len(checksum)!=2 or checksum[0]!=m["archive"]["sha256"] or checksum[1]!=archive.name:
        raise ValueError("Bundle checksum sidecar differs")
    return m["image_id"]

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="action",required=True)
    write=sub.add_parser("create");write.add_argument("archive");write.add_argument("image_id");write.add_argument("base");write.add_argument("revision")
    read=sub.add_parser("verify");read.add_argument("archive")
    check=sub.add_parser("receipt");check.add_argument("archive");check.add_argument("revision")
    args=parser.parse_args()
    if args.action=="create":print(json.dumps(create(args.archive,args.image_id,args.base,args.revision),indent=2))
    elif args.action=="receipt":print(receipt(args.archive,args.revision))
    else:print(verify(args.archive))

if __name__=="__main__":main()
