"""App-level access review; only locally registered roots can be granted.
SMB credentials and ACL administration remain outside the web process.
"""
import time
from .storage import StorageDenied,absolute_directory,validate_root,probe_write
import os

def admin(db,uid):
    with db.connect() as conn:
        return bool(conn.execute("SELECT 1 FROM user_roles WHERE user_id=? AND role='admin'",(uid,)).fetchone())

def overview(db,uid):
    with db.connect() as conn:
        privileged=bool(conn.execute("SELECT 1 FROM user_roles WHERE user_id=? AND role='admin'",(uid,)).fetchone())
        own=[dict(r) for r in conn.execute("""SELECT f.id,f.requested,f.created,COALESCE(d.decision,'pending') AS status,
                      roots.label AS root FROM folder_requests f LEFT JOIN destination_reviews d ON f.id=d.request_id
                      LEFT JOIN roots ON roots.id=d.root_id WHERE f.user_id=? ORDER BY f.id DESC LIMIT 100""",(uid,))]
        pending=[];roots=[];grants=[]
        if privileged:
            pending=[dict(r) for r in conn.execute("""SELECT f.id,f.requested,f.created,u.username FROM folder_requests f
                JOIN users u ON u.id=f.user_id LEFT JOIN destination_reviews d ON d.request_id=f.id
                WHERE d.request_id IS NULL AND f.user_id<>? ORDER BY f.id LIMIT 100""",(uid,))]
            roots=[dict(r) for r in conn.execute("""SELECT id,label,kind,path FROM roots
                WHERE NOT EXISTS(SELECT 1 FROM root_review WHERE root_id=roots.id) ORDER BY label""")]
            grants=[dict(r) for r in conn.execute("""SELECT u.id AS user_id,u.username,r.id AS root_id,r.label
                FROM root_grants g JOIN users u ON u.id=g.user_id JOIN roots r ON r.id=g.root_id
                WHERE u.id<>? ORDER BY u.username,r.label LIMIT 200""",(uid,))]
        return {"role":"administrator" if privileged else "operator","requests":own,"pending":pending,"registered_roots":roots,"grants":grants}

def decide(db,uid,request_id,decision,root_id):
    if decision not in ("approve","deny") or (decision=="approve")!=(root_id is not None):
        raise StorageDenied("Select a registered root for approval; denial does not grant a root")
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("SELECT 1 FROM user_roles WHERE user_id=? AND role='admin'",(uid,)).fetchone():raise StorageDenied("Administrator review required")
        row=conn.execute("SELECT * FROM folder_requests WHERE id=?",(request_id,)).fetchone()
        if row is None or row["user_id"]==uid:raise StorageDenied("Request unavailable or self-approval disallowed")
        if conn.execute("SELECT 1 FROM destination_reviews WHERE request_id=?",(request_id,)).fetchone():raise StorageDenied("Request already reviewed")
        if decision=="approve":
            root=conn.execute("SELECT * FROM roots WHERE id=? AND NOT EXISTS(SELECT 1 FROM root_review WHERE root_id=roots.id)",(root_id,)).fetchone()
            if root is None:raise StorageDenied("Root is not registered or requires revalidation")
            if row["requested"]!=root["path"]:
                raise StorageDenied("Approval must match the exact requested registered root; register the requested subtree separately")
            fd=None
            try:
                fd=absolute_directory(root["path"]);validate_root(fd,dict(root))
                # A nominal rw mount does not prove that the configured service
                # credential can write this exact share/subtree. Keep the grant
                # and review pending if the real exclusive write probe fails.
                probe_write(fd)
            except OSError as exc:raise StorageDenied("Registered root unavailable") from exc
            finally:
                if fd is not None:os.close(fd)
            conn.execute("INSERT OR IGNORE INTO root_grants VALUES(?,?)",(row["user_id"],root_id))
        conn.execute("INSERT INTO destination_reviews VALUES(?,?,?,?,?)",(request_id,uid,root_id,decision,time.time()))
        conn.execute("INSERT INTO destination_events(actor,user_id,root_id,kind,created) VALUES(?,?,?,?,?)",
                     (uid,row["user_id"],root_id,decision,time.time()))

def revoke(db,uid,user,root):
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("SELECT 1 FROM user_roles WHERE user_id=? AND role='admin'",(uid,)).fetchone() or uid==user:
            raise StorageDenied("Independent administrator required")
        if not conn.execute("DELETE FROM root_grants WHERE user_id=? AND root_id=?",(user,root)).rowcount:
            raise StorageDenied("Destination grant unavailable")
        conn.execute("INSERT INTO destination_events(actor,user_id,root_id,kind,created) VALUES(?,?,?,?,?)",
                     (uid,user,root,"revoke",time.time()))
