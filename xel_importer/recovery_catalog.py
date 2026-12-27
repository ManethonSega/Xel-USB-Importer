"""Authorization-scoped Run 21 recovery catalog, history and notifications."""
import json
import shutil
from pathlib import PurePosixPath
import re
import time
import uuid

from .importer import ImportDenied
from . import storage

TOKEN=re.compile(r"[\w-]+",re.UNICODE)
ALLOWED_QUERY={"query","types","deleted","reconstructed","min_bytes","max_bytes","modified_after","path"}


def _scope(conn,uid,image):
    row=conn.execute("SELECT id,hash,root_id FROM images WHERE id=? AND user_id=?",(image,uid)).fetchone()
    if not row:raise PermissionError("Saved image access is unavailable")
    return row,storage.grant_snapshot(conn,uid,row["root_id"])


def fresh(db,uid,image,source_key):
    with db.connect() as conn:
        _scope(conn,uid,image)
        row=conn.execute("SELECT source_key FROM recovery_catalog_refresh WHERE user_id=? AND image_id=?",(uid,image)).fetchone()
    return bool(row and row[0]==source_key)


def replace(db,uid,image,digest,state,source_key=None):
    entries=state.get("entries",[])
    if type(entries) is not list:raise ImportDenied("Invalid recovery catalog")
    def records():
        for entry in entries:
            path=entry.get("path")
            if type(path) is not list or not path or any(type(p) is not str or not p or len(p)>255 for p in path):
                raise ImportDenied("Recovery catalog path is invalid")
            joined="/".join(path);name=path[-1];extension=PurePosixPath(name).suffix.lower().lstrip(".")[:32]
            row=(uid,image,digest,entry["id"],joined,name,extension,entry.get("kind","file"),int(entry.get("bytes",0)),
                 entry.get("mtime_ns"),entry.get("deleted"),int(bool(entry.get("reconstructed"))),str(entry.get("note",""))[:4096])
            yield row
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE");_scope(conn,uid,image)
        prior=conn.execute("SELECT count(*),min(digest),max(digest) FROM recovery_catalog WHERE user_id=? AND image_id=?",(uid,image)).fetchone()
        count=state.get("scan_count",0)
        if prior[0]==len(entries)+count and (not (entries or count) or prior[1]==prior[2]==digest):
            for _ in records():pass
            conn.execute("INSERT OR REPLACE INTO recovery_catalog_refresh VALUES(?,?,?,?)",(uid,image,source_key or digest,time.time()))
            return False
        if count and shutil.disk_usage(db.state).free < 64*1024**2+count*4096:
            raise ImportDenied("Low space on application storage. Search matches remain available by page.")
        conn.execute("DELETE FROM recovery_catalog WHERE user_id=? AND image_id=?",(uid,image))
        conn.execute("DELETE FROM recovery_catalog_fts WHERE user_id=? AND image_id=?",(uid,image))
        if count:
            # Populate the index directly from the same authorized image,
            # without a Python list proportional to the signature count.
            current,_=_scope(conn,uid,image)
            if current["hash"]!=state["scan_digest"]:
                raise ImportDenied("Scan image changed")
            inserted=conn.execute("""INSERT INTO recovery_catalog
                SELECT ?,image_id,?,entry_id,json_extract(payload,'$.path[0]'),
                  json_extract(payload,'$.path[0]'),CASE WHEN substr(entry_id,-4)='webp' THEN 'webp' ELSE substr(entry_id,-3) END,'file',
                  json_extract(payload,'$.bytes'),NULL,0,1,json_extract(payload,'$.note')
                FROM scan_matches WHERE image_id=? AND digest=? AND ordinal<?""",
                (uid,digest,image,current["hash"],count)).rowcount
            if inserted!=count:raise ImportDenied("Incomplete scan result index")
            conn.execute("""INSERT INTO recovery_catalog_fts(user_id,image_id,entry_id,path,name,note)
                          SELECT user_id,image_id,entry_id,path,name,note FROM recovery_catalog
                          WHERE user_id=? AND image_id=?""",(uid,image))
        import itertools
        stream=records()
        while batch:=list(itertools.islice(stream,256)):
            conn.executemany("INSERT INTO recovery_catalog VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",batch)
            conn.executemany("INSERT INTO recovery_catalog_fts(user_id,image_id,entry_id,path,name,note) VALUES(?,?,?,?,?,?)",
                             ((uid,image,r[3],r[4],r[5],r[-1]) for r in batch))
        conn.execute("INSERT OR REPLACE INTO recovery_catalog_refresh VALUES(?,?,?,?)",(uid,image,source_key or digest,time.time()))
    return True


def _fts_query(value):
    words=TOKEN.findall(value or "")[:16]
    return " AND ".join('"'+word.replace('"','')+'"*' for word in words)


def search(db,uid,image,*,query="",types=(),deleted=None,reconstructed=None,min_bytes=None,max_bytes=None,
           modified_after=None,path="",limit=50,offset=0):
    if not 1<=limit<=100 or not 0<=offset<2**63:raise ValueError("Invalid page")
    where=["c.user_id=?","c.image_id=?"];args=[uid,image];joins=""
    match=_fts_query(query)
    if query and not match:return {"entries":[],"total":0,"limit":limit,"offset":offset}
    if match:
        joins=" JOIN recovery_catalog_fts f ON f.user_id=c.user_id AND f.image_id=c.image_id AND f.entry_id=c.entry_id"
        where.append("recovery_catalog_fts MATCH ?");args.append(match)
    if types:
        if any(type(x) is not str or not re.fullmatch(r"[a-z0-9]{1,32}",x.lower()) for x in types):
            raise ValueError("Invalid file type")
        clean=sorted({x.lower() for x in types})
        where.append("c.extension IN ("+",".join("?"*len(clean))+")");args.extend(clean)
    for column,value in (("deleted",deleted),("reconstructed",reconstructed)):
        if value is not None:where.append(f"c.{column}=?");args.append(int(value))
    for column,op,value in (("bytes",">=",min_bytes),("bytes","<=",max_bytes),("mtime_ns",">=",modified_after)):
        if value is not None:
            if type(value) is not int or value<0:raise ValueError("Invalid numeric filter")
            where.append(f"c.{column}{op}?");args.append(value)
    if path:
        if len(path)>2048 or path.startswith("/") or ".." in path.split("/"):raise ValueError("Invalid path filter")
        where.append("(c.path=? OR substr(c.path,1,length(?)+1)=?||'/')");args.extend((path,path,path))
    clause=" AND ".join(where)
    with db.connect() as conn:
        conn.execute("BEGIN");_,grant=_scope(conn,uid,image)
        total=conn.execute("SELECT count(*) FROM recovery_catalog c"+joins+" WHERE "+clause,args).fetchone()[0]
        rows=conn.execute("SELECT c.entry_id AS id,c.* FROM recovery_catalog c"+joins+" WHERE "+clause+" ORDER BY c.path COLLATE NOCASE,c.entry_id LIMIT ? OFFSET ?",(*args,limit,offset)).fetchall()
    with db.connect() as conn:
        _,current=_scope(conn,uid,image)
        if current!=grant:raise PermissionError("Saved image access changed during search")
    return {"entries":[dict(r) for r in rows],"total":total,"limit":limit,"offset":offset}


def save_session(db,uid,image,name,query):
    if not isinstance(name,str) or not 1<=len(name)<=100 or type(query) is not dict or set(query)-ALLOWED_QUERY:
        raise ValueError("Invalid saved search")
    encoded=json.dumps(query,sort_keys=True,separators=(",",":"))
    if len(encoded)>8192:raise ValueError("Saved search is too large")
    identifier=uuid.uuid4().hex;now=time.time()
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE");_scope(conn,uid,image)
        prior=conn.execute("SELECT id,created FROM recovery_sessions WHERE user_id=? AND image_id=? AND name=?",(uid,image,name)).fetchone()
        if prior:identifier=prior["id"];created=prior["created"]
        else:created=now
        conn.execute("INSERT OR REPLACE INTO recovery_sessions VALUES(?,?,?,?,?,?,?)",(identifier,uid,image,name,encoded,created,now))
    return identifier


def sessions(db,uid,image):
    with db.connect() as conn:
        _scope(conn,uid,image)
        rows=conn.execute("SELECT id,name,query,created,updated FROM recovery_sessions WHERE user_id=? AND image_id=? ORDER BY updated DESC",(uid,image)).fetchall()
    return [{**dict(r),"query":json.loads(r["query"])} for r in rows]


def entry(db,uid,image,identifier):
    with db.connect() as conn:
        _scope(conn,uid,image)
        row=conn.execute("SELECT * FROM recovery_catalog WHERE user_id=? AND image_id=? AND entry_id=?",
                         (uid,image,identifier)).fetchone()
    if not row:raise PermissionError("Recovery catalog entry is unavailable")
    return dict(row)


def delete_session(db,uid,image,identifier):
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE");_scope(conn,uid,image)
        if conn.execute("DELETE FROM recovery_sessions WHERE id=? AND user_id=? AND image_id=?",(identifier,uid,image)).rowcount!=1:
            raise PermissionError("Saved search is unavailable")


def history(db,uid,*,query="",states=(),operations=(),limit=50,offset=0):
    if not 1<=limit<=100 or not 0<=offset<2**63:raise ValueError("Invalid page")
    where=["j.user_id=?"];args=[uid]
    if query:
        if len(query)>200:raise ValueError("History query is too long")
        where.append("(j.detail LIKE ? ESCAPE '\\' OR j.id LIKE ? ESCAPE '\\' OR EXISTS(SELECT 1 FROM events e WHERE e.job_id=j.id AND e.detail LIKE ? ESCAPE '\\'))")
        term="%"+query.replace("%","\\%").replace("_","\\_")+"%";args.extend((term,term,term))
    for column,values,allowed in (("state",states,{"queued","running","interrupted","completed","failed","cancelled"}),("operation",operations,{"import","image","recovery","verify","register"})):
        clean=sorted(set(values))
        if set(clean)-allowed:raise ValueError("Invalid history filter")
        if clean:where.append(f"j.{column} IN ("+",".join("?"*len(clean))+")");args.extend(clean)
    clause=" AND ".join(where)
    with db.connect() as conn:
        total=conn.execute("SELECT count(*) FROM jobs j WHERE "+clause,args).fetchone()[0]
        rows=conn.execute("""SELECT j.*,c.started,c.finished,c.stage,c.progress_bytes,c.speed,
          (SELECT count(*) FROM events e WHERE e.job_id=j.id) event_count FROM jobs j
          LEFT JOIN job_controls c ON c.job_id=j.id WHERE """+clause+" ORDER BY j.created DESC,j.id LIMIT ? OFFSET ?",(*args,limit,offset)).fetchall()
    return {"jobs":[dict(r) for r in rows],"total":total,"limit":limit,"offset":offset}


def notifications(db,uid,*,unread=True,limit=100):
    if not 1<=limit<=100:raise ValueError("Invalid notification limit")
    with db.connect() as conn:
        rows=conn.execute("SELECT id,job_id AS job,kind,detail,created,read FROM notifications WHERE user_id=?"+(" AND read=0" if unread else "")+" ORDER BY created DESC,id DESC LIMIT ?",(uid,limit)).fetchall()
    return [dict(r) for r in rows]


def acknowledge(db,uid,identifiers):
    if type(identifiers) is not list or len(identifiers)>100 or any(type(i) is not int or i<=0 for i in identifiers):
        raise ValueError("Invalid notification selection")
    with db.connect() as conn:
        conn.executemany("UPDATE notifications SET read=1 WHERE id=? AND user_id=?",((i,uid) for i in identifiers))
