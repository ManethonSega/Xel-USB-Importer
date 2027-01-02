"""Run 21 bounded FFmpeg and LibRaw preview contracts."""
import json
import ctypes.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from xel_importer import media_preview
from xel_importer.importer import ImportDenied


class Run21MediaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and media_preview.confinement_available(),"Confined FFmpeg unavailable")
    def test_actual_video_derivative_and_audio_metadata(self):
        video=self.base/"sample.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=blue:s=16x16:d=0.1",
                        "-frames:v","1","-pix_fmt","yuv420p",str(video)],check=True,timeout=20)
        result=media_preview.generate(video.read_bytes(),"sample.mp4",lambda:True)
        self.assertEqual(result["engine"],"FFmpeg/ffprobe")
        self.assertEqual(result["media_type"],"image/png")
        self.assertTrue(result["data"])
        audio=self.base/"sample.wav"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=440:duration=0.05",str(audio)],check=True,timeout=20)
        result=media_preview.generate(audio.read_bytes(),"sample.wav",lambda:True)
        self.assertEqual(result["metadata"]["streams"][0]["codec_type"],"audio")
        self.assertIsNone(result["data"])

    def test_allowlist_revocation_and_fixed_raw_arguments(self):
        with self.assertRaises(ImportDenied):media_preview.generate(b"x","../sample.mp4",lambda:True)
        with self.assertRaises(ImportDenied):media_preview.generate(b"x","sample.m3u",lambda:True)
        with self.assertRaises(ImportDenied):media_preview.generate(b"x","sample.mp4",lambda:False)
        calls=[]
        def worker(argv,fds,work,authorized,**kwargs):
            calls.append(argv)
            if "raw-identify" in argv[0]:return b"RAW test\n"
            output=kwargs["preview_output"]
            if "dcraw_emu" in argv[0]:
                output.write(b"P6 2048 1536 255\n")
                for _ in range(9):output.write(b"x"*1024**2)
            else:
                self.assertGreater(kwargs["confinement_path"].stat().st_size,8*1024**2)
                output.write(b"\x89PNG\r\n\x1a\n")
            return b""
        with patch.object(media_preview,"confinement_available",return_value=True),patch.object(media_preview,"checked_tool",side_effect=lambda n:"/usr/bin/"+n),patch.object(media_preview.native_process,"run",side_effect=worker):
            result=media_preview.generate(b"raw","sample.nef",lambda:True)
        self.assertEqual(result["engine"],"LibRaw + FFmpeg")
        self.assertIn("-h",calls[1]);self.assertIn("-W",calls[1]);self.assertEqual(calls[1][-3:-1],["-Z","-"]);self.assertNotIn("-c",calls[1])
        self.assertIn("pipe",calls[2]);self.assertNotIn("cache,pipe",calls[2]);self.assertFalse(any("http" in part for call in calls for part in call))

    @unittest.skipUnless(shutil.which("ffmpeg") and media_preview.confinement_available(),"Confined FFmpeg unavailable")
    def test_preview_pipe_streams_beyond_diagnostic_budget(self):
        source=self.base/"media.ppm"
        source.write_bytes(b"P6\n2048 1536\n255\n"+b"x"*(9*1024**2))
        work=self.base/"work"
        work.mkdir()
        with source.open("rb") as stream, tempfile.TemporaryFile() as output:
            fd=stream.fileno()
            data=media_preview._run([media_preview.checked_tool("ffmpeg"),"-v","error","-nostdin",
                "-protocol_whitelist","pipe","-i",f"pipe:{fd}","-frames:v","1","-c:v","copy","-f","image2pipe","pipe:1"],
                [fd],work,lambda:True,source,preview_output=output)
            self.assertEqual(data,b"")
            self.assertEqual(output.tell(),source.stat().st_size)
            output.seek(0)
            self.assertEqual(output.read(),source.read_bytes())

    def test_malformed_and_oversized_results_fail_closed(self):
        with patch.object(media_preview,"confinement_available",return_value=True),patch.object(media_preview,"checked_tool",return_value="/usr/bin/ffprobe"),patch.object(media_preview.native_process,"run",return_value=b"not-json"):
            with self.assertRaises(ImportDenied):media_preview.generate(b"data","sample.mp4",lambda:True)
        blocks=(b"x"*524288,b"y"*1000)
        def probe(argv,fds,work,authorized,**kwargs):
            self.assertEqual(kwargs["confinement_path"].read_bytes(),b"".join(blocks))
            return b'{"streams":[{"codec_type":"audio"}]}'
        with patch.object(media_preview,"confinement_available",return_value=True),patch.object(media_preview,"checked_tool",return_value="/usr/bin/ffprobe"),patch.object(media_preview.native_process,"run",side_effect=probe):
            info=media_preview.generate_blocks(iter(blocks),"sample.mp4",lambda:True)
            self.assertEqual(info["metadata"]["streams"][0]["codec_type"],"audio")
        with patch.object(media_preview,"confinement_available",return_value=False):
            with self.assertRaisesRegex(ImportDenied,"confinement"):
                media_preview.generate(b"data","sample.mp4",lambda:True)

    @unittest.skipUnless(ctypes.util.find_library("seccomp"),"libseccomp unavailable")
    def test_media_filter_allows_threads_without_allowing_process_clone(self):
        code=("import threading; from xel_importer.native_process import _media_seccomp; "
              "_media_seccomp(); t=threading.Thread(target=lambda:None); t.start(); t.join()")
        result=subprocess.run([shutil.which("python") or "python", "-c", code],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)


if __name__=="__main__":unittest.main()
