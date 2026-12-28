"""Emit only named synthetic test screens for review, never a desktop capture."""
from pathlib import Path
import base64, hashlib, sys
for file in sys.argv[1:]:
    path=Path(file)
    if not path.exists():continue
    data=path.read_bytes()
    encoded=base64.b64encode(data).decode()
    print('XELIMAGE',path.name,hashlib.sha256(data).hexdigest())
    for i in range(0,len(encoded),5000):
        print('XELCHUNK',path.name,i,encoded[i:i+5000])

