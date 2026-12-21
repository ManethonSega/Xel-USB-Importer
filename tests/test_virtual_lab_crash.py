"""Non-device tests for Run 17C's actual guest-process evidence contract."""
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest

from virtual_lab import guest, host
from xel_importer.c_authority import AuthorityJournal


class VirtualLabCrashTests(unittest.TestCase):
    def test_guest_requires_independent_crash_outcome(self):
        old=["XEL:PROVISIONED","SMART:LIMIT","XEL:OFFLINE","UDISKS:PASS","XEL:UNPLUG","XEL:REATTACH","USBREAD:PASS","IO:PASS","C:PASS","XEL:PASS"]
        with self.assertRaises(RuntimeError):host.verify_guest_outcomes(old)
        good=old[:7]+["CRASH:PASS","SERVICE:PASS"]+old[7:]
        host.verify_guest_outcomes(good)
        with self.assertRaises(RuntimeError):host.verify_guest_outcomes(good+["CRASH:PASS"])

    def test_guest_requires_systemd_outcome_separate_from_process_crash(self):
        old=["XEL:PROVISIONED","SMART:LIMIT","XEL:OFFLINE","UDISKS:PASS","XEL:UNPLUG","XEL:REATTACH","USBREAD:PASS","CRASH:PASS","IO:PASS","C:PASS","XEL:PASS"]
        with self.assertRaises(RuntimeError):host.verify_guest_outcomes(old)
        good=old[:8]+["SERVICE:PASS"]+old[8:]
        host.verify_guest_outcomes(good)
        with self.assertRaises(RuntimeError):host.verify_guest_outcomes(good+["SERVICE:PASS"])

    def test_lab_service_preserves_hardening_and_exact_guest_paths(self):
        template=(Path(__file__).resolve().parents[1]/"deployment/c/xel-c-authority.service.example").read_text()
        text=guest.lab_service_unit(template,Path("/mnt/xel-crash-test"))
        for setting in ("ProtectSystem=strict","NoNewPrivileges=true","PrivateTmp=true","KillMode=control-group",
                        "Restart=no","RuntimeDirectory=xel-crash-test","StateDirectory=xel-crash-test",
                        "RuntimeDirectoryMode=0755","StateDirectoryMode=0700",
                        "ReadWritePaths=/mnt/xel-crash-test/writer",
                        "ExecStart=/usr/bin/python3 /opt/xel-lab/guest.py --crash-authority"):
            self.assertIn(setting,text)
        self.assertNotIn("ExecStart=/usr/bin/python3 -m xel_importer.c_authority serve",text)
        self.assertNotIn("WantedBy=",text)
        with self.assertRaises(ValueError):guest.lab_service_unit(template,Path("/etc/other"))
        with self.assertRaises(ValueError):guest.lab_service_unit(template.replace("PrivateTmp=true","PrivateTmp=false"),Path("/mnt/xel-crash-test"))

    def test_sigkill_leaves_durable_journal_on_real_process_exit(self):
        # Actual process death, synthetic metadata only; hosted guest proves
        # active kernel FD and real service/peer behavior.
        with tempfile.TemporaryDirectory() as tmp:
            fd=os.open(tmp,os.O_DIRECTORY|os.O_RDONLY)
            try:
                AuthorityJournal.initialize(fd)
                code="""import os,sys,time
from types import SimpleNamespace
from xel_importer.c_authority import AuthorityJournal
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY)
with AuthorityJournal(fd) as j:
    j.reserve('0123456789abcdef0123456789abcdef',SimpleNamespace(path='/generated',port='usb1/1',dev=(8,0),diskseq=1))
    print('durable',flush=True)
    time.sleep(60)
"""
                proc=subprocess.Popen([sys.executable,"-c",code,tmp],stdout=subprocess.PIPE,text=True)
                try:
                    self.assertTrue(select.select([proc.stdout],[],[],10)[0])
                    self.assertEqual(proc.stdout.readline(),"durable\n")
                    guest.process_stop(proc,crash=True)
                    with AuthorityJournal(fd) as journal:
                        self.assertTrue(journal.restart_blocked)
                        self.assertEqual(set(journal.holders),{"0123456789abcdef0123456789abcdef"})
                finally:
                    guest.process_stop(proc);proc.stdout.close()
            finally:os.close(fd)


if __name__=="__main__":unittest.main()
