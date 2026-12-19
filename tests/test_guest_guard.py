"""Systemd command-boundary contracts; real systemd is exercised in the guest lab."""
import subprocess
import unittest
from unittest.mock import patch

from xel_importer import c_authority


SAFE = {"ControlPID":"0", "Id":"", "ActiveState":"inactive",
        "UnitFileState":"masked", "MainPID":"0", "NeedDaemonReload":"no",
        "SubState":"dead", "LoadState":"masked"}


def command_result(args, properties=None, automounts="", returncode=0):
    if args[0].endswith("systemd-detect-virt"):
        return subprocess.CompletedProcess(args,0,"","")
    if "show" in args:
        unit=args[-1]
        state={**SAFE,"Id":unit,**(properties or {})}
        content="\n".join(f"{key}={value}" for key,value in state.items())+"\n"
        return subprocess.CompletedProcess(args,returncode,content,"")
    if "is-enabled" in args:
        return subprocess.CompletedProcess(args,1,(properties or {}).get("UnitFileState","masked")+"\n","")
    if "is-active" in args:
        return subprocess.CompletedProcess(args,3,(properties or {}).get("ActiveState","inactive")+"\n","")
    if "list-units" in args:
        if "--state=active" in args:
            automounts="\n".join(line for line in automounts.splitlines() if len(line.split())>=3 and line.split()[2]=="active")
        return subprocess.CompletedProcess(args,0,automounts,"")
    raise AssertionError(f"Unexpected command {args}")


class GuestGuardTests(unittest.TestCase):
    def evaluate(self, properties=None, automounts="", returncode=0):
        with patch.object(c_authority.os,"geteuid",return_value=0), patch.object(
            c_authority,"_command",side_effect=lambda args,**kw:command_result(
                args,properties,automounts,returncode)):
            return c_authority.guest_guard()

    def test_masked_inactive_named_properties_any_order(self):
        self.assertTrue(self.evaluate())
        self.assertTrue(self.evaluate(automounts="other.automount loaded inactive dead Description\n"))

    def test_exact_unit_masks_and_inactive_states_required(self):
        for change in ({"LoadState":"not-found"}, {"UnitFileState":"masked-runtime"},
                       {"ActiveState":"failed"},{"ActiveState":"activating"},
                       {"SubState":"running"},{"MainPID":"14"},{"ControlPID":"15"},
                       {"NeedDaemonReload":"yes"},{"Id":"unexpected.service"}):
            with self.subTest(change=change):self.assertFalse(self.evaluate(change))
        self.assertFalse(self.evaluate(returncode=1))

    def test_active_transitional_unknown_or_malformed_automounts_deny(self):
        for row in ("proc-sys-fs-binfmt_misc.automount loaded active running Description",
                    "test.automount loaded activating waiting Description",
                    "test.automount loaded deactivating waiting Description",
                    "test.automount loaded failed failed Description",
                    "test.automount loaded future waiting Description", "junk"):
            with self.subTest(row=row):self.assertFalse(self.evaluate(automounts=row+"\n"))

    def test_malformed_missing_duplicate_or_extra_properties_deny(self):
        for change in ({"MainPID":"0\nMainPID=0"}, {"ControlPID":"0\nFoo=bar"},
                       {"LoadState":""}, {"ActiveState":"inactive\nmalformed"}):
            with self.subTest(change=change):self.assertFalse(self.evaluate(change))
        def missing(args,**kw):
            result=command_result(args)
            if "show" in args:result.stdout=result.stdout.replace("MainPID=0\n","")
            return result
        with patch.object(c_authority.os,"geteuid",return_value=0), patch.object(c_authority,"_command",side_effect=missing):
            self.assertFalse(c_authority.guest_guard())

    def test_query_errors_fail_closed_and_diagnostic_identifies_unit(self):
        def failure(args,**kw):
            if "show" in args and args[-1]=="autofs.service":
                raise subprocess.TimeoutExpired(args,3)
            return command_result(args)
        with patch.object(c_authority.os,"geteuid",return_value=0), patch.object(c_authority,"_command",side_effect=failure):
            report=c_authority.guest_guard_report()
            self.assertFalse(report["ok"])
            self.assertEqual(report["services"]["autofs.service"]["error"],"timeout")
            self.assertTrue(report["services"]["udisks2.service"]["ok"])
            self.assertFalse(c_authority.guest_guard())
        with patch.object(c_authority.os,"geteuid",return_value=0), patch.object(c_authority,"_command",side_effect=OSError("unavailable")):
            self.assertFalse(c_authority.guest_guard())

    def test_no_systemd_queries_as_non_root_or_outside_vm(self):
        with patch.object(c_authority.os,"geteuid",return_value=1000), patch.object(c_authority,"_command") as cmd:
            self.assertFalse(c_authority.guest_guard());cmd.assert_not_called()
        with patch.object(c_authority.os,"geteuid",return_value=0), patch.object(c_authority,"_command",return_value=subprocess.CompletedProcess([],1,"","")) as cmd:
            self.assertFalse(c_authority.guest_guard());self.assertEqual(cmd.call_count,1)
