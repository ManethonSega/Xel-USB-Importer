"""Installed, offline Run 21 FFmpeg and LibRaw derivative qualification."""
import base64
from pathlib import Path
import subprocess
import tempfile

from make_run21_dng import make
from xel_importer.media_preview import generate

with tempfile.TemporaryDirectory(prefix="xel-run21-installed-") as temporary:
    root=Path(temporary);dng=root/"synthetic.dng";make(dng)
    raw=generate(dng.read_bytes(),dng.name,lambda:True)
    assert raw["engine"]=="LibRaw + FFmpeg" and base64.b64decode(raw["data"]).startswith(b"\x89PNG\r\n\x1a\n")
    video=root/"sample.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=blue:s=16x16:d=0.1",
                    "-frames:v","1","-pix_fmt","yuv420p",str(video)],check=True,timeout=20)
    media=generate(video.read_bytes(),video.name,lambda:True)
    assert media["engine"]=="FFmpeg/ffprobe" and base64.b64decode(media["data"]).startswith(b"\x89PNG\r\n\x1a\n")
print("PASS: installed confined LibRaw and FFmpeg derivatives")
