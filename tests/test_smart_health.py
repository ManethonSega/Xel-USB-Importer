"""SMART interpretation only: synthetic responses, not physical health evidence."""
import json
import unittest
from xel_importer.smart_health import interpret_smart_json, image_first


def response(code=0, passed=True):
    return json.dumps({"json_format_version":[1,0],"smartctl":{"exit_status":code},
                       "smart_status":{"passed":passed}}).encode()


class SmartHealthTests(unittest.TestCase):
    def test_explicit_reported_pass_not_safety_guarantee(self):
        self.assertEqual(interpret_smart_json(response(),0),"reported-pass")
        self.assertFalse(image_first("reported-pass",irreplaceable=False))
        self.assertTrue(image_first("reported-pass",irreplaceable=True))

    def test_failing_and_historical_warnings(self):
        self.assertEqual(interpret_smart_json(response(8,False),8),"alert")
        for code in (16,32,64,128):
            self.assertEqual(interpret_smart_json(response(code),code),"alert")
        self.assertTrue(image_first("alert",irreplaceable=False))

    def test_unknown_is_not_pass(self):
        for data,code in ((response(2),2),(response(4),4),(response(1),1),
                          (response(8,True),8),(response(0,False),0),
                          (response(),-9),(response(),None),(response(),2),
                          (response(0,1),0),(b'{}',0),(b'[]',0),(b'not-json',0),
                          (b'x'*65537,0),(response(),True),
                          (b'{"json_format_version":[1,0],"smartctl":{"exit_status":0},"smart_status":{"passed":false,"passed":true}}',0)):
            with self.subTest(data=data[:120],code=code):
                self.assertEqual(interpret_smart_json(data,code),"unknown")
        self.assertTrue(image_first("unknown",irreplaceable=False))

    def test_malformed_support_and_error_messages_are_unknown(self):
        for support in (None,False,{"available":False},{"enabled":False}):
            row=json.loads(response());row["smart_support"]=support
            self.assertEqual(interpret_smart_json(json.dumps(row).encode(),0),"unknown")
        for messages in (None,False,[{}],[{"severity":"error"}],[{"severity":"warning"}]):
            row=json.loads(response());row["smartctl"]["messages"]=messages
            self.assertEqual(interpret_smart_json(json.dumps(row).encode(),0),"unknown")

    def test_unsupported_timeout_and_missing_status(self):
        data=json.dumps({"json_format_version":[1,0],"smartctl":{"exit_status":2},
                         "smart_support":{"available":False}}).encode()
        self.assertEqual(interpret_smart_json(data,2),"unknown")
        self.assertEqual(interpret_smart_json(b'',None),"unknown")
        data=json.dumps({"json_format_version":[1,0],"smartctl":{"exit_status":0}}).encode()
        self.assertEqual(interpret_smart_json(data,0),"unknown")
