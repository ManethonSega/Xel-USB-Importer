"""Normal D+ deployment review admission and the independent profile broker."""
import copy
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from test_dplus_hotplug import source, policy_row
from xel_importer import auth, storage
from xel_importer.c_authority import record_token
from xel_importer.devices import SourceDenied
from xel_importer.dplus_authority import DplusPolicy
from xel_importer.dplus_hotplug import HostHotplugPolicy, admit
from xel_importer.dplus_profile import DeploymentGrantBroker, DeploymentReview


def profile():
    request, policy = admit(HostHotplugPolicy.parse(policy_row(destinations={"root":[1]})), source())
    return {
        "version":1,"purpose":"disposable-dplus-browser","request":request.row(),
        "epoch":"f"*32,"operator":1,"expires":time.time()+300,"root":"root",
        "parts":[],"parent":[1,2],"import":{"name":"import","preflight":"a"*32,"job":"b"*32},
        "image":{"name":"image","job":"c"*32,"receipt":"c"*32,"image_hash":None,"map_hash":None,
                 "domain":None,"source_hash":"d"*64,"retries":0},
    }, DplusPolicy.parse(policy)


class ProfileTests(unittest.TestCase):
    def test_exact_profile_and_claim_revocation(self):
        row, policy = profile()
        reviewed = DeploymentReview.parse(row)
        for changes in ({"epoch":"invalid"},{"expires":time.time()-1},{"operator":True},
                        {"parts":[".."]},{"parent":[1,True]},{"purpose":"production"}):
            with self.subTest(changes=changes), self.assertRaises((ValueError,storage.StorageDenied)):
                DeploymentReview.parse({**row,**changes})
        broker = DeploymentGrantBroker(Path("/unused"),policy,lambda:None,lambda:None)
        with patch.object(DeploymentReview,"load",return_value=reviewed):
            for args in (("x"*32,"a"*32,1,"root",10001),("f"*32,"a"*32,2,"root",10001),
                         ("f"*32,"a"*32,1,"other",10001),("f"*32,"z"*32,1,"root",10001)):
                with self.assertRaises(SourceDenied):broker.issue(*args)
            with self.assertRaises(SourceDenied):broker.issue("f"*32,"c"*32,1,"root",10001)
            with self.assertRaises(SourceDenied):broker.issue("f"*32,"a"*32,1,"root",10001,capture=True)
            image = broker.issue("f"*32,"c"*32,1,"root",10001,capture=True)
            self.assertEqual(broker.checks(image),(True,True))
            broker.capture_scope(image.job,{"domain":None,"retries":0})
            with self.assertRaises(SourceDenied):broker.capture_scope(image.job,{"domain":[0,512],"retries":0})
            with self.assertRaises(SourceDenied):broker.capture_scope(image.job,{"domain":None,"retries":1})
            with self.assertRaises(SourceDenied):broker.capture_scope(image.job,{"domain":None,"retries":0,"max_read_rate":524288})
            claim = broker.issue("f"*32,"a"*32,1,"root",10001)
            self.assertEqual(broker.checks(claim),(True,True))
            with self.assertRaises(SourceDenied):broker.issue("f"*32,"a"*32,1,"root",10001)
        changed = copy.deepcopy(row);changed["import"]["name"]="another"
        with patch.object(DeploymentReview,"load",return_value=DeploymentReview.parse(changed)):
            self.assertEqual(broker.checks(claim),(False,False))
        with patch.object(DeploymentReview,"load",side_effect=FileNotFoundError):
            self.assertEqual(broker.checks(claim),(False,False))

    def test_normal_http_app_loads_only_authenticated_current_profile(self):
        from fastapi.testclient import TestClient
        from xel_importer.app import create_app
        row,_ = profile()
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); origin="https://127.0.0.1:8765"
            app=create_app(base/"state","D+",origin)
            with app.state.db.connect() as conn:
                conn.execute("INSERT INTO users VALUES(1,'fixture',?)",(auth.password_hash("fixture-only-password"),))
            headers={"Origin":origin,"X-Xel-Request":"1"}
            with patch.object(DeploymentReview,"load",side_effect=FileNotFoundError):
                with TestClient(app,base_url=origin) as client:
                    assert client.post("/api/login",headers=headers,json={"username":"fixture","password":"fixture-only-password"}).status_code==200
                    assert not client.get("/api/setup").json()["reviewed_c_import"]
                    assert client.get("/api/sources").json()["sources"]==[]
                    with patch.object(DeploymentReview,"load",return_value=DeploymentReview.parse(row)), \
                         patch.object(DeploymentReview,"parent_pin",return_value=((1,2),1)), \
                         patch("xel_importer.dplus_adapter._ReviewedDynamicObservation.epoch",return_value="f"*32):
                        # Direct authenticated import calls must refresh the
                        # independent profile without a preceding setup GET.
                        denied=client.post("/api/imports/inventory",headers=headers,json={"connection":"unreviewed","root":"root","name":"import"})
                        self.assertEqual(denied.status_code,403)
                        self.assertIsNotNone(app.state.reviewed_import)
                        setup=client.get("/api/setup").json()
                        self.assertTrue(setup["reviewed_c_import"] and setup["reviewed_c_imaging"])
                        self.assertFalse(setup["live_usb"])
                        sources=client.get("/api/sources").json()["sources"]
                        self.assertEqual(len(sources),1)
                        self.assertEqual(sources[0]["authorization"],"ask")
                        self.assertTrue(sources[0]["reviewed_c_import"] and sources[0]["reviewed_c_imaging"])
                        denied=client.post("/api/imports/inventory",headers=headers,json={"connection":sources[0]["id"],"root":"root","name":"import"})
                        self.assertEqual(denied.status_code,403)
