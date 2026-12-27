"""Packaged end-to-end disposable saved-image test with independent expected bytes."""
import hashlib
from pathlib import Path
import tempfile
from xel_importer.raw_fixture import whole_disk,PDF,png
from .jobs import Workspace

def exercise(workspace):
    with tempfile.TemporaryDirectory(prefix="xel-desktop-") as directory:
        root=Path(directory);src=root/"test.raw";original=whole_disk("fixture-a")
        src.write_bytes(original);out=root/"out";out.mkdir()
        image=workspace.register(src);workspace.index(image)
        assert len(workspace.page(image))==1
        job=workspace.submit(image,out);workspace.run(job)
        dest=Path(workspace.job(job)["output"])/"files"/"volume-2"
        assert workspace.job(job)["status"]=="verified"
        assert (dest/"DOCS/HELLO.TXT").read_bytes()==b"Saved on fixture-a\n"
        assert (dest/"EMPTY").is_dir()
        deleted=workspace.page(image,deleted=1)
        job=workspace.submit(image,out,"deleted",[r["id"] for r in deleted]);workspace.run(job)
        dest=Path(workspace.job(job)["output"])/"files"
        assert [p.read_bytes() for p in dest.iterdir()]==[b"Deleted but still recoverable on fixture-a\n"]
        workspace.scan_signatures(image)
        candidates=workspace.page(image,deleted=2)
        job=workspace.submit(image,out,"signature",[r["id"] for r in candidates]);workspace.run(job)
        dest=Path(workspace.job(job)["output"])/"files"
        assert any(p.read_bytes()==PDF.rstrip(b"\n") for p in dest.glob("*.pdf"))
        assert any(p.read_bytes()==png() for p in dest.glob("*.png"))
        job=workspace.submit(image,out,"image");workspace.run(job)
        copied=Path(workspace.job(job)["output"])/"files/disk.raw"
        assert copied.read_bytes()==original and src.read_bytes()==original
        print("PASS: actual TSK browse, verified copy, deleted candidate, signature candidates, complete raw file copy and unchanged image")
