"""Browser harness child: inject generated sysfs only, never actual devices."""
import sys
from pathlib import Path
from unittest.mock import patch

from test_run6 import SysfsFixture
from xel_importer.c_adapter import CAdapter
from xel_importer.__main__ import main

if __name__=="__main__":
    base=Path(sys.argv.pop(1))
    base.mkdir()
    fixture=SysfsFixture(base)
    with patch("xel_importer.app.CAdapter.from_guest",side_effect=lambda db:CAdapter(db,fixture.inv)), \
         patch("xel_importer.c_adapter.probe",return_value={"state":"disposable-qualification","candidates":1,"protected":1,"busy":0,"qualified":False}):
        main()
