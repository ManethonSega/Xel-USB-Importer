"""Installer-controlled account and root setup, and single-process service launcher."""
import argparse
import json
from getpass import getpass
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

import uvicorn
from .app import create_app
from .auth import password_hash, token_hash
from .db import Database
from .storage import absolute_directory, validate_root
from . import maintenance, performance, archive_portability

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--state",type=Path,required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("rotate-managed")
    init=sub.add_parser("init")
    init.add_argument("--demo",action="store_true")
    init.add_argument("--username",default="xel")
    root=sub.add_parser("grant-share")
    root.add_argument("--id",required=True)
    root.add_argument("--label",required=True)
    root.add_argument("--mount",type=Path,required=True)
    root.add_argument("--source",required=True,help="Exact CIFS source from /proc/self/mountinfo")
    root.add_argument("--user",help="Grant to this existing local account only; omit to register an ungranted root")
    account=sub.add_parser("create-user",help="Create another local operator while service is stopped")
    account.add_argument("--username",required=True)
    role=sub.add_parser("set-admin",help="Locally assign independent review administrator while service is stopped")
    role.add_argument("--username",required=True)
    backup=sub.add_parser("backup",help="Stopped-service private control-plane backup (not archive files)")
    backup.add_argument("--to",type=Path,required=True)
    restore=sub.add_parser("restore",help="Restore a trusted backup into an empty state directory")
    restore.add_argument("--from-backup",type=Path,required=True)
    restore.add_argument("--rollback-exact",action="store_true",help="Preserve backup schema for the matching older runtime")
    manifest=sub.add_parser("archive-manifest",help="Stopped-service image/map and optional completed tree verification")
    manifest.add_argument("--root",required=True)
    manifest.add_argument("--to",type=Path,required=True)
    manifest.add_argument("--include-completed-trees",action="store_true",help="Include exact completed import/recovery inventories; exclude incomplete jobs explicitly")
    copy=sub.add_parser("verify-archive-copy",help="Verify copied manifest-listed files and trees without granting or rebinding them")
    copy.add_argument("--manifest",type=Path,required=True)
    copy.add_argument("--copy-root",type=Path,required=True)
    switch=sub.add_parser("switch-mode",help="Stopped local mode transition, with a new backup")
    switch.add_argument("--from-mode",choices=maintenance.MODES,required=True)
    switch.add_argument("--to-mode",choices=maintenance.MODES,required=True)
    switch.add_argument("--backup-to",type=Path,required=True)
    envelope=sub.add_parser("resource-envelope",help="Print a stopped-service Compose resource-only override; never change host limits")
    envelope.add_argument("--admin-cpu",type=float,required=True)
    envelope.add_argument("--admin-ram-gib",type=float,required=True)
    review=sub.add_parser("review-root",help="Revalidate the configured destination as the service identity")
    review.add_argument("--id",required=True)
    serve=sub.add_parser("serve")
    serve.add_argument("--mode",choices=["demo","C","D+"],default="demo")
    serve.add_argument("--origin",default="http://127.0.0.1:8765")
    serve.add_argument("--bind",default="127.0.0.1")
    serve.add_argument("--cert")
    serve.add_argument("--key")
    args=parser.parse_args()
    os.umask(0o077)
    if args.command=="backup":
        maintenance.backup(args.state,args.to)
        print("Private metadata backup completed; archive bytes are not included")
        return
    if args.command=="restore":
        maintenance.restore(args.state,args.from_backup,rollback_exact=args.rollback_exact)
        print("State restored without replacing existing state; review destinations and source approvals")
        return
    if args.command=="verify-archive-copy":
        print(f"Verified {archive_portability.verify_copy(args.manifest,args.copy_root)} manifest-listed entries; no grants changed")
        return
    db=Database(args.state)
    if args.command=="archive-manifest":
        result=archive_portability.write(db,args.root,args.to,args.include_completed_trees)
        print(f"Verified {len(result['entries'])} image/map files; {len(result.get('trees',[]))} completed trees; {len(result.get('excluded_jobs',[]))} incomplete tree jobs excluded; {len(result['not_initialized'])} uninitialized images; archive data not included")
    elif args.command=="resource-envelope":
        with db.singleton():
            try:result=performance.resource_envelope(performance.settings(db),args.admin_cpu,args.admin_ram_gib)
            except ValueError as exc:sys.exit(str(exc))
        print(json.dumps(result,indent=2))
    elif args.command=="switch-mode":
        maintenance.switch_mode(db,args.from_mode,args.to_mode,args.backup_to)
        print("Stopped local mode transition recorded; live hardware remains disabled")
    elif args.command=="review-root":
        maintenance.review_root(db,args.id)
        print("Configured root revalidated; retained file identities must still match")
    elif args.command=="rotate-managed":
        with db.singleton(),db.connect() as conn:
            password=sys.stdin.readline().rstrip("\n")
            if conn.execute("UPDATE users SET password_hash=? WHERE id=1 AND username='xel'",
                            (password_hash(password),)).rowcount!=1:
                sys.exit("Managed account missing")
            conn.execute("DELETE FROM sessions")
    elif args.command=="init":
        with db.singleton(), db.connect() as conn:
            if conn.execute("SELECT 1 FROM users").fetchone():
                sys.exit("Operator already exists; initialization will not replace data")
            password=getpass("New operator password (12+ characters): ")
            if password!=getpass("Repeat password: "):
                sys.exit("Passwords differ")
            uid=conn.execute("INSERT INTO users(username,password_hash) VALUES (?,?)",(args.username,password_hash(password))).lastrowid
            conn.execute("INSERT INTO user_roles VALUES (?,'admin')",(uid,))
            if args.demo:
                folder=db.state/"demo-archive"
                folder.mkdir(mode=0o700,exist_ok=True)
                st=folder.lstat()
                if folder.is_symlink() or not folder.is_dir():
                    sys.exit("Invalid demo root")
                conn.execute("INSERT INTO roots VALUES (?,?,?,?,?,?,?)",("demo","Synthetic archive",str(folder),"demo",None,st.st_dev,st.st_ino))
                conn.execute("INSERT INTO root_grants SELECT id,'demo' FROM users")
        print("Operator initialized")
    elif args.command=="create-user":
        with db.singleton(),db.connect() as conn:
            password=getpass("New operator password (12+ characters): ")
            if password!=getpass("Repeat password: "):sys.exit("Passwords differ")
            conn.execute("INSERT INTO users(username,password_hash) VALUES (?,?)",(args.username,password_hash(password)))
        print("Operator created without destination grants")
    elif args.command=="set-admin":
        with db.singleton(),db.connect() as conn:
            user=conn.execute("SELECT id FROM users WHERE username=?",(args.username,)).fetchone()
            if user is None:sys.exit("Unknown operator")
            conn.execute("INSERT OR IGNORE INTO user_roles VALUES (?,'admin')",(user[0],))
        print("Local administrator role assigned")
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
            if args.user:
                user=conn.execute("SELECT id FROM users WHERE username=?",(args.user,)).fetchone()
                if user is None:sys.exit("Unknown operator; share registration rolled back")
                conn.execute("INSERT INTO root_grants VALUES (?,?)",(user[0],args.id))
        print("Share registered; grant scoped to selected account if supplied")
    else:
        origin=urlsplit(args.origin)
        secure=origin.scheme=="https"
        if secure and (not args.cert or not args.key):
            sys.exit("HTTPS requires a certificate and private key")
        if not secure and (args.bind not in ("127.0.0.1","::1") or args.cert or args.key):
            sys.exit("HTTP is restricted to loopback development")
        if args.mode=="D+" and os.environ.get("XEL_MANAGED_USB")=="1":
            import secrets
            with db.singleton(), db.connect() as conn:
                if not conn.execute("SELECT 1 FROM users").fetchone():
                    conn.execute("INSERT INTO users VALUES (1,'xel',?)",(password_hash(secrets.token_urlsafe(32)),))
                    conn.execute("INSERT INTO user_roles VALUES (1,'admin')")
                if source:=os.environ.get("XEL_DATASET"):
                    mount="/mnt/xel-archive"
                    fd=absolute_directory(mount)
                    try:validate_root(fd,dict(kind="zfs",source=source,path=mount))
                    finally:os.close(fd)
                    conn.execute("INSERT OR IGNORE INTO roots VALUES('archive','Xel imports',?,'zfs',?,NULL,NULL)",(mount,source))
                    conn.execute("INSERT OR IGNORE INTO root_grants VALUES(1,'archive')")
        app=create_app(db.state,args.mode,args.origin)
        uvicorn.run(app,host=args.bind,port=origin.port or (443 if secure else 80),
                    ssl_certfile=args.cert,ssl_keyfile=args.key,proxy_headers=False,
                    access_log=False,workers=1)
if __name__=="__main__":
    main()
