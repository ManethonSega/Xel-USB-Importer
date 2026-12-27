"""Cross-check the exact packaged source archives against public commit queries."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import re
import tarfile
import tempfile


def validate(item, archive):
    with archive.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest() != item['sha256']:
            raise ValueError('Media archive hash differs')
    with tarfile.open(archive, 'r:gz') as package:
        package.next()
        if package.pax_headers.get('comment') != item['commit']:
            raise ValueError('Media revision differs from archived git commit')


def check(image, queries):
    if not re.fullmatch("sha256:[0-9a-f]{64}",image):
        raise ValueError("Content-addressed image required")
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        def read(name):
            output=root/Path(name).name
            with output.open("xb") as stream:
                subprocess.run(["docker","run","--rm","--network=none","--pull=never","--read-only",
                    "--cap-drop=ALL","--entrypoint","cat",image,"/opt/xel-importer/"+name],
                    stdout=stream,timeout=60,check=True)
            return output
        items=json.loads(read("licenses/inventory.json").read_bytes())["media"]
        if len(items)!=4 or {i["name"]:i["commit"] for i in items}!=queries or set(queries)!={"ffmpeg","libraw-bin","testdisk","ntfs-3g"}:
            raise ValueError("Unexpected media query coverage")
        for item in items:
            if item["source"] not in ("ffmpeg.tar.gz","libraw.tar.gz","ntfs.tar.gz","testdisk.tar.gz"):
                raise ValueError("Unexpected media source path")
            validate(item,read("media-source/"+item["source"]))
            print("PASS: verified archive commit and SHA-256",item["name"],item["commit"],item["sha256"])


if __name__=="__main__":
    report=json.loads(Path(sys.argv[1]).read_bytes())
    if report["image"]!=sys.argv[2] or report["status"]=="incomplete":
        raise RuntimeError("Missing or mismatched advisory evidence")
    check(sys.argv[2],report["media_commits"])
