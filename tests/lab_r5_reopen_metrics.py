"""Measure the existing FAT fixture workflow with the installed native tools."""
from collections import Counter
import runpy
import time
from unittest.mock import patch

from fastapi.testclient import TestClient

from xel_importer import managed_usb as usb
from xel_importer.verified_image import VerifiedImage

totals = Counter()
send = TestClient.post
read = VerifiedImage.read
publish = usb.verified_file


def counted(reader, start, size):
    begin = time.monotonic()
    value = read(reader, start, size)
    totals['read'] += time.monotonic() - begin
    totals['input'] += len(value)
    return value


def written(folder, name, size, source, row, *args, **kwargs):
    result = publish(folder, name, size, source, row, *args, **kwargs)
    totals.update(row['timings'])
    return result


def timed(client, url, *args, **kwargs):
    data = kwargs.get('json', {})
    action = data.get('action')
    if action in ('scan', 'recover'):
        totals.clear()
        totals.update(start=time.monotonic(), cpu=time.process_time())
        timed.task = data.get('mode', action)
    response = send(client, url, *args, **kwargs)
    if action == 'results' and totals['start'] and not response.json()['busy']:
        seconds = time.monotonic() - totals['start']
        cpu = time.process_time() - totals['cpu']
        print('TIMING', timed.task, *(round(x, 6) for x in (
            seconds, cpu, totals['input'], totals['input']/seconds/1048576,
            totals['read'], totals['writer_wait'], totals['verify']
        )), flush=True)
        totals.clear()
    return response


if __name__ == '__main__':
    print('Module', usb.__file__)
    with patch.object(TestClient, 'post', timed), patch.object(
        VerifiedImage, 'read', counted
    ), patch.object(usb, 'verified_file', written):
        runpy.run_module('lab_r5_native_reopen', run_name='__main__')
