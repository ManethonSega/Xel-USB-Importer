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

def verify(archive):
    archive=Path(archive)
    with open(str(archive)+".manifest.json",encoding="utf-8") as fh:m=json.load(fh)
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
    args=parser.parse_args()
    if args.action=="create":print(json.dumps(create(args.archive,args.image_id,args.base,args.revision),indent=2))
    else:print(verify(args.archive))

if __name__=="__main__":main()
