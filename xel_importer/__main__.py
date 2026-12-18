"""Installer-controlled account and root setup, and single-process service launcher."""
import argparse
from getpass import getpass
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

import uvicorn
from .app import create_app
from .auth import password_hash
from .db import Database
from .storage import absolute_directory, validate_root

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--state",type=Path,required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init")
    init.add_argument("--demo",action="store_true")
    init.add_argument("--username",default="xel")
    root=sub.add_parser("grant-share")
    root.add_argument("--id",required=True)
    root.add_argument("--label",required=True)
    root.add_argument("--mount",type=Path,required=True)
    root.add_argument("--source",required=True,help="Exact CIFS source from /proc/self/mountinfo")
    serve=sub.add_parser("serve")
    serve.add_argument("--mode",choices=["demo","C","D+"],default="demo")
    serve.add_argument("--origin",default="http://127.0.0.1:8765")
    serve.add_argument("--bind",default="127.0.0.1")
    serve.add_argument("--cert")
    serve.add_argument("--key")
    args=parser.parse_args()
    os.umask(0o077)
    db=Database(args.state)
    if args.command=="init":
        with db.singleton(), db.connect() as conn:
            if conn.execute("SELECT 1 FROM users").fetchone():
                sys.exit("Operator already exists; initialization will not replace data")
            password=getpass("New operator password (12+ characters): ")
            if password!=getpass("Repeat password: "):
                sys.exit("Passwords differ")
            conn.execute("INSERT INTO users(username,password_hash) VALUES (?,?)",(args.username,password_hash(password)))
            if args.demo:
                folder=db.state/"demo-archive"
                folder.mkdir(mode=0o700,exist_ok=True)
                st=folder.lstat()
                if folder.is_symlink() or not folder.is_dir():
                    sys.exit("Invalid demo root")
                conn.execute("INSERT INTO roots VALUES (?,?,?,?,?,?,?)",("demo","Synthetic archive",str(folder),"demo",None,st.st_dev,st.st_ino))
                conn.execute("INSERT INTO root_grants SELECT id,'demo' FROM users")
        print("Operator initialized")
    elif args.command=="grant-share":
        mount=str(args.mount.absolute())
        item={"kind":"cifs","path":mount,"source":args.source}
        fd=absolute_directory(mount)
        try:
            validate_root(fd,item)
        finally:
            os.close(fd)
        with db.singleton(),db.connect() as conn:
            conn.execute("INSERT INTO roots VALUES (?,?,?,?,?,?,?)",(args.id,args.label,mount,"cifs",args.source,None,None))
            conn.execute("INSERT INTO root_grants SELECT id,? FROM users",(args.id,))
        print("Share granted")
    else:
        origin=urlsplit(args.origin)
        secure=origin.scheme=="https"
        if secure and (not args.cert or not args.key):
            sys.exit("HTTPS requires a certificate and private key")
        if not secure and (args.bind not in ("127.0.0.1","::1") or args.cert or args.key):
            sys.exit("HTTP is restricted to loopback development")
        app=create_app(db.state,args.mode,args.origin)
        uvicorn.run(app,host=args.bind,port=origin.port or (443 if secure else 80),
                    ssl_certfile=args.cert,ssl_keyfile=args.key,proxy_headers=False,
                    access_log=False,workers=1)
if __name__=="__main__":
    main()
