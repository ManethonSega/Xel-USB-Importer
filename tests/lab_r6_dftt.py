"""Recheck DFTT 11 on a separate local PhotoRec with the saved-image writer.

Pass the unmodified DFTT archive. This is a digest-pinned lab input.
This adapter does not exercise the installed launcher or its confinement.
"""
from pathlib import Path
import json
import sys
from unittest.mock import patch
from deployment.standalone.qualify_run20_carve import load, product_writer
from lab_r6_cli import generated
from xel_importer import native_recovery


if __name__ == "__main__":
    source = load(Path(sys.argv[1]))
    with (patch.object(native_recovery, "available", return_value=True),
          patch.object(native_recovery, "execute", generated)):
        print(json.dumps(product_writer(source), indent=2))
