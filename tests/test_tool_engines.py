import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xel_importer.tool_engines import ddrescue_argv,parse_ddrescue_map,tsk_argv,photorec_argv,validate_rescue_domain
from xel_importer import raw_fixture as fixture

class ToolContracts(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.work=Path(self.temp.name)
        self.p=self.work/"fixture.img";self.p.write_bytes(fixture.whole_disk("fixture-a"))
        self.source=os.open(self.p,os.O_RDONLY)
        self.output=os.open(self.work/"image.img",os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
        os.ftruncate(self.output,fixture.SIZE)
        self.addCleanup(os.close,self.source);self.addCleanup(os.close,self.output)
        self.patch=patch("xel_importer.tool_engines.tool",side_effect=lambda t:"/fixture-bin/"+t)
        self.patch.start();self.addCleanup(self.patch.stop)

    def test_ddrescue_arguments_no_force_and_readonly(self):
        args=ddrescue_argv(self.source,self.output,self.work/"map",512,fixture.SIZE)
        self.assertIn("--no-scrape",args);self.assertIn("--no-trim",args);self.assertNotIn("--force",args)
        self.assertIn(f"/proc/self/fd/{self.source}",args)
        with self.assertRaises(ValueError):ddrescue_argv(self.output,self.source,self.work/"map",512,512)
        with self.assertRaises(ValueError):ddrescue_argv(self.source,self.output,self.work/"map",512,fixture.SIZE,9)
        same=os.open(self.p,os.O_RDWR)
        try:
            with self.assertRaises(ValueError):ddrescue_argv(self.source,same,self.work/"map",512,fixture.SIZE)
        finally:os.close(same)

    def test_ddrescue_argv_binds_exact_logical_size_and_output_offset(self):
        with self.assertRaisesRegex(ValueError,"geometry"):
            ddrescue_argv(self.source,self.output,self.work/"map",512,fixture.SIZE-512)
        args=ddrescue_argv(self.source,self.output,self.work/"map",512,fixture.SIZE,offset=512,length=1024)
        self.assertIn("--input-position=512",args)
        self.assertIn("--output-position=512",args)
        self.assertIn("--size=1024",args)
        os.ftruncate(self.output,fixture.SIZE-512)
        with self.assertRaisesRegex(ValueError,"geometry"):
            ddrescue_argv(self.source,self.output,self.work/"map",512,fixture.SIZE)

    def test_map_coverage_independent_of_hash(self):
        result=parse_ddrescue_map("# header\n0x0 ? 1\n0x0 0x200 +\n0x200 0x200 -\n0x400 0x200 *\n",1536)
        self.assertEqual((result["readable_bytes"],result["bad_bytes"],result["pending_bytes"]),(512,512,512))
        for bad in ["0x0 ? 1\n0x200 0x200 +","0x0 ? 1\n0x0 0x200 X","0x0 ? 1\n0x0 0x0 +","0x0 ? 1\n0x0 0x200 +"]:
            with self.assertRaises(ValueError):parse_ddrescue_map(bad,1024)

    def test_map_validates_status_line_before_counting_rescued_bytes(self):
        for header in ("invalid ? 1", "-1 ? 1", "0 F 1", "0 G 1", "0 + 0",
                       "0 + 0x1", "0 + 1_0", "0 + 2147483648", "513 + 1"):
            with self.subTest(header=header), self.assertRaises(ValueError):
                parse_ddrescue_map(header+"\n0 512 +\n",512)

    def test_map_preserves_phase_and_distinguishes_untried_and_failed_sectors(self):
        map_text=("0x800 % 2 # sweeping\n0 01000 +\n0x200 512 *\n"
                  "0x400 512 /\n0x600 512 -\n0x800 512 ? # beyond current position\n")
        result=parse_ddrescue_map(map_text,2560,sector=512)
        self.assertEqual(result["phase"],(2048,"%",2))
        self.assertEqual(result["status_bytes"],{s:512 for s in "?*/-+"})
        self.assertEqual(result["pending_bytes"],1536)
        self.assertEqual(parse_ddrescue_map("512 +\n0 512 +\n",512)["phase"],(512,"+",1))
        self.assertEqual(parse_ddrescue_map("512 + 1\r\n0 512 ?\r\n",512)["readable_bytes"],0)
        with self.assertRaises(ValueError):
            parse_ddrescue_map("0 ? 1\v0 512 +",512)

    def test_map_rejects_misaligned_extents_and_out_of_bounds_geometry(self):
        for data,size in (("0 ? 1\n0 513 +\n513 511 ?\n",1024),
                          ("0 ? 1\n0 1536 +\n",1024),
                          ("0 ? 1\n0 513 +\n",513)):
            with self.subTest(data=data), self.assertRaisesRegex(ValueError,"geometry|extent"):
                parse_ddrescue_map(data,size,sector=512)

    def test_map_update_keeps_prior_statuses_outside_the_authorized_domain(self):
        before=[(0,512,"?"),(512,512,"+"),(1024,1024,"?")]
        validate_rescue_domain(before,[(0,512,"?"),(512,1024,"+"),(1536,512,"?")],1024,512)
        for after in ([(0,1536,"+"),(1536,512,"?")],[(0,512,"?"),(512,1536,"+")]):
            with self.subTest(after=after),self.assertRaisesRegex(ValueError,"outside"):
                validate_rescue_domain(before,after,1024,512)

    def test_tsk_and_photorec_safe_arguments(self):
        self.assertIn("-d",tsk_argv("fls",self.source,offset=fixture.START,deleted=True))
        self.assertIn("-r",tsk_argv("icat",self.source,offset=fixture.START,inode="5",deleted=True))
        with self.assertRaises(ValueError):tsk_argv("icat",self.source,offset=fixture.START,inode="--help")
        with self.assertRaises(ValueError):tsk_argv("testdisk",self.source)
        a=photorec_argv(self.source,self.work/"carve",["png"],True)
        self.assertIn("everything,disable,png,enable",a[-1]);self.assertIn("freespace",a[-1])
        with self.assertRaises(ValueError):photorec_argv(self.source,self.work/"carve",["search,write"],True)
        with self.assertRaises(ValueError):photorec_argv(self.source,self.p,["png"],True)
