"""Reproduce selecting a candidate while a later batch is still scanning."""
import time
from threading import Event
from unittest.mock import patch

from test_recovery_scan import RecoveryScan
from xel_importer import recovery_scan as scan
from xel_importer.raw_fixture import png


test = RecoveryScan()
test.setUp()
hold = Event()
proceed = Event()
advance = scan.advance


def wait_in_second_batch(reader, state, size):
    if state["offset"]:
        hold.set()
        assert proceed.wait(10)
    advance(reader, state, size)


try:
    with patch.object(scan, "STEP", scan.BLOCK + 512), patch.object(scan, "advance", wait_in_second_batch):
        test.service.request(1, test.key, "start")
        assert hold.wait(5)
        status = test.service.request(1, test.key, "status")
        assert status["running"] and status["entries"]
        entry = status["entries"][0]
        job = test.engine.prepare_recovery(1, test.key, "root", [], "Early", "carve", [entry["id"]])
        test.jobs.submit(job)
        time.sleep(0.35)
        assert test.engine.report(1, job)["state"] == "queued"
        assert not (test.root / "Early").exists()
        test.service.request(1, test.key, "pause")
        proceed.set()
        for _ in range(250):
            if test.engine.report(1, job)["state"] == "completed":
                break
            time.sleep(.02)
        assert test.engine.report(1, job)["state"] == "completed"
        assert (test.root / "Early" / entry["path"][0]).read_bytes() == png()
        print("PASS: live selection queued behind the source lock, then recovered with matching bytes.")
finally:
    proceed.set()
    test.doCleanups()
