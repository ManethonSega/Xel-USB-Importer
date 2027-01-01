"""Profile the native FAT saved-image journey, retaining its byte assertions.

Run with PYTHONPATH=.:tests python tests/lab_r5_perf_probe.py and xel-fs-reader
on PATH. Times include child calls and concurrent work, so are not additive.
Counts include the real HTTP results polls and background worker activity.
saved_check_opens isolates SQLite opens inside saved-image authorization.
"""
from collections import Counter
from contextlib import ExitStack
import json
import os
import runpy
import sqlite3
import threading
import time
from unittest.mock import patch

from fastapi.testclient import TestClient

from xel_importer import imaging, native_reader, storage, verified_image


def main():
    timings = Counter()
    counts = Counter()
    lock = threading.Lock()
    scope = threading.local()
    post = TestClient.post

    def track(obj, name):
        original = getattr(obj, name)

        def observed(*args, **kwargs):
            key = 'native_' + args[2][0] if name == '_run' else name
            if name == '_check_saved':
                scope.authorizing = True
            start = time.perf_counter()
            try:
                result = original(*args, **kwargs)
                if name == 'read':
                    with lock:
                        counts['requested_bytes'] += len(result)
                return result
            finally:
                elapsed = time.perf_counter() - start
                if name == '_check_saved':
                    scope.authorizing = False
                with lock:
                    if name == 'connect' and getattr(scope, 'authorizing', False):
                        counts['saved_check_opens'] += 1
                    timings[key] += elapsed
                    counts[key] += 1

        return patch.object(obj, name, observed)

    stage = None

    def request(client, url, *args, **kwargs):
        nonlocal stage
        data = kwargs.get('json', {})
        action = data.get('action')
        if action in ('browse', 'preview', 'scan', 'recover'):
            with lock:
                counts.clear()
                timings.clear()
            mode = 'Combined' if os.getenv('XEL_COMBINED') else client.app.state.usb_method
            stage = (data.get('mode', action), mode, time.perf_counter(), time.process_time())
        if stage and action == 'results':
            with lock:
                counts['results_polls'] += 1
        response = post(client, url, *args, **kwargs)
        if stage and (action in ('browse', 'preview') or
                      action == 'results' and not response.json()['busy']):
            label, mode, wall, cpu = stage
            with lock:
                counts.setdefault('saved_check_opens', 0)
                print('PROFILE', json.dumps(dict(
                    action=label, mode=mode, api=url, elapsed=round(time.perf_counter() - wall, 5),
                    cpu=round(time.process_time() - cpu, 5), counts=counts,
                    seconds={k: round(v, 5) for k, v in timings.items()},
                ), sort_keys=True), flush=True)
            stage = None
        return response

    with ExitStack() as stack:
        stack.enter_context(patch.object(TestClient, 'post', request))
        for obj, name in ((sqlite3, 'connect'), (imaging.ArchiveEngine, '_check_saved'),
                          (storage, 'grant_snapshot'), (native_reader, '_run'),
                          (verified_image.VerifiedImage, 'read')):
            stack.enter_context(track(obj, name))
        runpy.run_module('lab_r5_native_reopen', run_name='__main__')


if __name__ == '__main__':
    main()
