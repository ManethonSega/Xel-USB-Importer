"""Local protocol and input contracts; the separate CI job boots a real guest."""
import hashlib
import io
import unittest
from virtual_lab import host


class VirtualLabTests(unittest.TestCase):
    def test_manifest_exact_unique_and_digest(self):
        digest=hashlib.sha512(b"x").hexdigest()
        name=host.IMAGE
        self.assertEqual(host.manifest_digest(f"{digest}  ./{name}\n",name),digest)
        for text in (f"{digest}  {name}.old\n",f"{digest} {name}\n{digest} {name}\n",
                     f"bad  {name}\n"):
            with self.assertRaises(ValueError):host.manifest_digest(text,name)

    def test_qmp_events_before_result_and_matching_id(self):
        data=io.BytesIO(b'{"QMP":{"version":{}}}\n'
                        b'{"event":"DEVICE_DELETED","data":{"device":"b"}}\n'
                        b'{"return":{},"id":1}\n')
        output=io.BytesIO()
        q=host.QMP(data,output)
        self.assertEqual(q.command("qmp_capabilities"),{})
        self.assertEqual(q.events[0]["data"]["device"],"b")
        self.assertIn(b'"id": 1',output.getvalue())

    def test_qmp_failure_and_mismatched_reply(self):
        for response in (b'{"error":{"desc":"denied"},"id":1}\n',
                         b'{"return":{},"id":2}\n',b''):
            with self.assertRaises(RuntimeError):
                host.QMP(io.BytesIO(b'{"QMP":{}}\n'+response),io.BytesIO()).command("qmp_capabilities")
