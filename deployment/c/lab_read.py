"""Local peer test only. Reads a bounded range from an independently ticketed
disposable source and prints its digest. No files are created or transferred.
Run as the configured unprivileged peer in the disposable guest.
"""
import argparse
import base64
import hashlib
import json
import socket
import struct
from xel_importer.c_authority import SOCKET, MAX_READ

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--connection",required=True)
    parser.add_argument("--job",required=True)
    parser.add_argument("--operator",type=int,required=True)
    parser.add_argument("--destination",required=True)
    parser.add_argument("--offset",type=int,default=0)
    parser.add_argument("--length",type=int,default=512)
    args=parser.parse_args()
    if not 0<args.length<=MAX_READ or args.offset<0:parser.error("Invalid test range")
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(30);conn.connect(str(SOCKET))
        _,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if uid!=0:raise SystemExit("Authority is not root-owned")
        with conn.makefile("rwb") as stream:
            def call(row):
                stream.write(json.dumps(row).encode()+b"\n");stream.flush()
                reply=json.loads(stream.readline(2*MAX_READ+4096))
                if reply.get("ok") is not True:raise SystemExit("Authority denied test read")
                return reply
            call({"op":"acquire","connection":args.connection,"job":args.job,"operator":args.operator,"destination":args.destination})
            payload=base64.b64decode(call({"op":"read","offset":args.offset,"length":args.length})["data"],validate=True)
            if len(payload)!=args.length:raise SystemExit("Unexpected byte count")
            if call({"op":"release"}).get("released") is not True:raise SystemExit("Release not confirmed")
    print(f"Disposable source read: {len(payload)} bytes; SHA-256 {hashlib.sha256(payload).hexdigest()}; release confirmed")

if __name__=="__main__":main()
