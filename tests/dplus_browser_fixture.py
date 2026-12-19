"""Simulated healthy D+ broker summary, never source access."""
from unittest.mock import patch
from xel_importer.__main__ import main

if __name__ == "__main__":
    with patch("xel_importer.dplus_adapter.helper_health", return_value={
        "state":"disposable-qualification","candidates":1,"protected":1,"busy":0,"qualified":False
    }):
        main()
