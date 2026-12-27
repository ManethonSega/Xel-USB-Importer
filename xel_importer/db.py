"""Durable job and identity records; one app instance per state directory."""
import contextlib
import fcntl
import hashlib
import json
import os
import sqlite3
import stat
import threading
import time
from pathlib import Path

def reviewed_import_history(conn,job):
    # Older mounted jobs predate the admission marker. Their release does
    # not turn a single-use import into a resumable generic job.
    return conn.execute('''SELECT 1 FROM events WHERE job_id=?
        AND kind IN ('reviewed-import','mounted-open','mounted-released') LIMIT 1''',(job,)).fetchone() is not None


def mounted_pending(conn,job):
    row=conn.execute("""SELECT kind FROM events WHERE job_id=?
        AND kind IN ('mounted-open','mounted-released') ORDER BY id DESC LIMIT 1""",(job,)).fetchone()
    return row is not None and row[0]=='mounted-open'


def release_reservations(conn,job=None):
    """Retain the reservation across restart until the mounted peer confirms exit."""
    conn.execute("""DELETE FROM reservations WHERE
        ((? IS NULL AND job_id IN (SELECT id FROM jobs WHERE state NOT IN ('queued','running'))) OR job_id=?)
        AND NOT EXISTS (SELECT 1 FROM events e WHERE e.job_id=reservations.job_id AND e.kind='mounted-open'
            AND NOT EXISTS (SELECT 1 FROM events closed WHERE closed.job_id=e.job_id
                            AND closed.kind='mounted-released' AND closed.id>e.id))""",(job,job))


MIGRATIONS = (
    """
    CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL);
    CREATE TABLE sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires REAL NOT NULL);
    CREATE TABLE roots(id TEXT PRIMARY KEY, label TEXT NOT NULL, path TEXT NOT NULL, kind TEXT NOT NULL,
        source TEXT, device INTEGER, inode INTEGER);
    CREATE TABLE root_grants(user_id INTEGER REFERENCES users(id), root_id TEXT REFERENCES roots(id),
        PRIMARY KEY(user_id,root_id));
    CREATE TABLE media(id TEXT PRIMARY KEY, label TEXT NOT NULL, identity TEXT NOT NULL);
    CREATE TABLE connections(id TEXT PRIMARY KEY, medium_id TEXT REFERENCES media(id), port TEXT NOT NULL,
        attached INTEGER NOT NULL CHECK(attached IN (0,1)));
    CREATE TABLE source_grants(user_id INTEGER REFERENCES users(id), connection_id TEXT REFERENCES connections(id),
        PRIMARY KEY(user_id,connection_id));
    CREATE TABLE folder_requests(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
        requested TEXT NOT NULL, created REAL NOT NULL);
    CREATE TABLE jobs(id TEXT PRIMARY KEY, user_id INTEGER REFERENCES users(id), connection_id TEXT REFERENCES connections(id),
        root_id TEXT REFERENCES roots(id), relative_path TEXT NOT NULL, operation TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('queued','running','interrupted','completed','failed','cancelled')),
        created REAL NOT NULL, detail TEXT NOT NULL DEFAULT '');
    CREATE TABLE reservations(job_id TEXT PRIMARY KEY REFERENCES jobs(id), root_id TEXT REFERENCES roots(id), bytes INTEGER NOT NULL CHECK(bytes>=0));
    CREATE TABLE outputs(id INTEGER PRIMARY KEY, job_id TEXT REFERENCES jobs(id), relative_path TEXT NOT NULL,
        UNIQUE(job_id,relative_path));
    CREATE TABLE image_maps(job_id TEXT PRIMARY KEY REFERENCES jobs(id), relative_path TEXT NOT NULL, identity TEXT NOT NULL);
    CREATE TABLE manifests(job_id TEXT REFERENCES jobs(id), relative_path TEXT, bytes INTEGER NOT NULL CHECK(bytes>=0),
        sha256 TEXT, verified INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(job_id,relative_path));
    CREATE TABLE events(id INTEGER PRIMARY KEY, job_id TEXT REFERENCES jobs(id), kind TEXT NOT NULL, detail TEXT NOT NULL, created REAL NOT NULL);
    """,
    "CREATE INDEX events_job ON events(job_id, id); CREATE INDEX jobs_state ON jobs(state);",
    """
    CREATE TABLE devices(id TEXT PRIMARY KEY, label TEXT NOT NULL, model TEXT NOT NULL, serial TEXT, last_port TEXT NOT NULL);
    CREATE TABLE connection_details(connection_id TEXT PRIMARY KEY REFERENCES connections(id), device_id TEXT NOT NULL REFERENCES devices(id),
        fingerprint TEXT NOT NULL, reliable INTEGER NOT NULL CHECK(reliable IN (0,1)), volumes TEXT NOT NULL);
    CREATE TABLE medium_rules(user_id INTEGER REFERENCES users(id), medium_id TEXT REFERENCES media(id), fingerprint TEXT NOT NULL,
        decision TEXT NOT NULL CHECK(decision IN ('allow','block')), PRIMARY KEY(user_id,medium_id));
    CREATE TABLE connection_blocks(user_id INTEGER REFERENCES users(id), connection_id TEXT REFERENCES connections(id),
        PRIMARY KEY(user_id,connection_id));
    CREATE TABLE source_events(id INTEGER PRIMARY KEY, connection_id TEXT REFERENCES connections(id), user_id INTEGER REFERENCES users(id),
        kind TEXT NOT NULL, detail TEXT NOT NULL, created REAL NOT NULL);
    CREATE TABLE imports(job_id TEXT PRIMARY KEY REFERENCES jobs(id), medium_id TEXT NOT NULL REFERENCES media(id), fingerprint TEXT NOT NULL,
        selection TEXT NOT NULL, destination_parts TEXT NOT NULL, destination_name TEXT NOT NULL, stage_name TEXT NOT NULL,
        parent_device INTEGER NOT NULL, parent_inode INTEGER NOT NULL, root_identity TEXT NOT NULL,
        output_device INTEGER, output_inode INTEGER, stage_device INTEGER, stage_inode INTEGER,
        estimated_bytes INTEGER NOT NULL, reserved_bytes INTEGER NOT NULL, bytes_verified INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE import_entries(job_id TEXT NOT NULL REFERENCES jobs(id), path TEXT NOT NULL, kind TEXT NOT NULL,
        bytes INTEGER NOT NULL, mtime_ns INTEGER, atime_ns INTEGER, expected_hash TEXT, status TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '', device INTEGER, inode INTEGER, PRIMARY KEY(job_id,path));
    CREATE TABLE import_issues(id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id), path TEXT NOT NULL,
        severity TEXT NOT NULL, detail TEXT NOT NULL);
    CREATE TABLE import_settings(id INTEGER PRIMARY KEY CHECK(id=1), min_free_bytes INTEGER NOT NULL CHECK(min_free_bytes>=0));
    INSERT INTO import_settings VALUES(1,1073741824);
    CREATE INDEX imports_medium ON imports(medium_id);
    CREATE INDEX import_entries_status ON import_entries(job_id,status);
    """,
    """
    CREATE TABLE archive_tasks(job_id TEXT PRIMARY KEY REFERENCES jobs(id), parent_device INTEGER NOT NULL,
      parent_inode INTEGER NOT NULL, root_identity TEXT NOT NULL, parent_parts TEXT NOT NULL, name TEXT NOT NULL,
      output_device INTEGER, output_inode INTEGER, image_id TEXT, mode TEXT NOT NULL, selection TEXT,
      byte_budget INTEGER NOT NULL, bytes_done INTEGER NOT NULL DEFAULT 0, parent_job TEXT REFERENCES jobs(id));
    CREATE TABLE images(id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), job_id TEXT UNIQUE REFERENCES jobs(id),
      root_id TEXT NOT NULL REFERENCES roots(id), parts TEXT NOT NULL, filename TEXT NOT NULL, label TEXT NOT NULL,
      medium TEXT, fingerprint TEXT, source_fingerprint TEXT, size INTEGER NOT NULL, sector INTEGER NOT NULL,
      engine TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL, tags TEXT NOT NULL DEFAULT '[]',
      hash TEXT, root_identity TEXT NOT NULL, device INTEGER, inode INTEGER, map_device INTEGER, map_inode INTEGER,
      protected INTEGER NOT NULL DEFAULT 0, stop INTEGER NOT NULL DEFAULT 0,
      retries INTEGER NOT NULL DEFAULT 0, chain TEXT, chain_state TEXT, chain_job TEXT REFERENCES jobs(id));
    CREATE TABLE image_ranges(image_id TEXT REFERENCES images(id), offset INTEGER NOT NULL, bytes INTEGER NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('?','+','-')), attempts INTEGER NOT NULL DEFAULT 0, hash TEXT,
      PRIMARY KEY(image_id,offset));
    CREATE TABLE recovery_entries(job_id TEXT REFERENCES jobs(id), path TEXT NOT NULL, bytes INTEGER NOT NULL,
      sha256 TEXT, note TEXT NOT NULL, kind TEXT NOT NULL, PRIMARY KEY(job_id,path));
    CREATE INDEX archive_task_image ON archive_tasks(image_id);
    """,
    """
    CREATE TABLE job_controls(job_id TEXT PRIMARY KEY REFERENCES jobs(id), queue_order INTEGER NOT NULL,
        not_before REAL, local_time TEXT, timezone TEXT, request TEXT CHECK(request IN ('pause','cancel')),
        started REAL, finished REAL, queue_reason TEXT, settings TEXT NOT NULL DEFAULT '{}',
        retry_of TEXT REFERENCES jobs(id), progress_bytes INTEGER NOT NULL DEFAULT 0,
        progress_at REAL, speed REAL, stage TEXT NOT NULL DEFAULT 'queued');
    CREATE TABLE performance(id INTEGER PRIMARY KEY CHECK(id=1), profile TEXT NOT NULL,
        cpu REAL NOT NULL, ram_gib REAL NOT NULL, slots INTEGER NOT NULL, deep_slots INTEGER NOT NULL,
        priority TEXT NOT NULL, rate_mib REAL);
    INSERT INTO performance VALUES(1,'Balanced',2,4,2,1,'normal',NULL);
    CREATE INDEX controls_queue ON job_controls(queue_order);
    CREATE INDEX manifests_hash ON manifests(bytes,sha256) WHERE verified=1;
    """,
    """
    CREATE TABLE deployment(id INTEGER PRIMARY KEY CHECK(id=1), mode TEXT CHECK(mode IN ('demo','C','D+')),
      generation INTEGER NOT NULL DEFAULT 0, activation_requested INTEGER NOT NULL DEFAULT 0 CHECK(activation_requested IN (0,1)));
    INSERT INTO deployment(id) VALUES(1);
    CREATE TABLE root_review(root_id TEXT PRIMARY KEY REFERENCES roots(id), reason TEXT NOT NULL);
    CREATE TABLE review_approvals(user_id INTEGER REFERENCES users(id), medium_id TEXT REFERENCES media(id), fingerprint TEXT NOT NULL,
      PRIMARY KEY(user_id,medium_id));
    CREATE TABLE maintenance_events(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, created REAL NOT NULL, detail TEXT NOT NULL);
    """,
    """
    CREATE TABLE device_labels(user_id INTEGER NOT NULL REFERENCES users(id), device_id TEXT NOT NULL REFERENCES devices(id),
      label TEXT NOT NULL CHECK(length(label) BETWEEN 1 AND 100), PRIMARY KEY(user_id,device_id));
    CREATE TABLE c_grant_expiry(user_id INTEGER NOT NULL, connection_id TEXT NOT NULL, expires REAL NOT NULL,
      PRIMARY KEY(user_id,connection_id), FOREIGN KEY(user_id,connection_id)
      REFERENCES source_grants(user_id,connection_id) ON DELETE CASCADE);
    """,

    """
    CREATE TABLE user_roles(user_id INTEGER PRIMARY KEY REFERENCES users(id), role TEXT NOT NULL CHECK(role IN ('admin')));
    CREATE TABLE destination_reviews(request_id INTEGER PRIMARY KEY REFERENCES folder_requests(id), reviewer INTEGER NOT NULL REFERENCES users(id),
        root_id TEXT REFERENCES roots(id), decision TEXT NOT NULL CHECK(decision IN ('approve','deny')),
        reviewed REAL NOT NULL, CHECK((decision='approve' AND root_id IS NOT NULL) OR (decision='deny' AND root_id IS NULL)));
    CREATE TABLE destination_events(id INTEGER PRIMARY KEY, actor INTEGER REFERENCES users(id), user_id INTEGER REFERENCES users(id),
        root_id TEXT REFERENCES roots(id), kind TEXT NOT NULL, created REAL NOT NULL);
    """,

    """
    ALTER TABLE archive_tasks ADD COLUMN payload_bytes INTEGER;
    CREATE TABLE verified_chunks(image_id TEXT PRIMARY KEY REFERENCES images(id),
        size INTEGER NOT NULL, sha256 TEXT NOT NULL, chunk_size INTEGER NOT NULL,
        digests BLOB NOT NULL, created REAL NOT NULL);
    """,

    """
    CREATE TABLE recovery_scans(image_id TEXT PRIMARY KEY REFERENCES images(id),
        digest TEXT NOT NULL, payload TEXT NOT NULL, updated REAL NOT NULL);
    """,
    """
    CREATE TABLE source_quarantine(device_id TEXT PRIMARY KEY REFERENCES devices(id), reason TEXT NOT NULL, created REAL NOT NULL);
    """,
    """
    CREATE TABLE settings_events(id INTEGER PRIMARY KEY, actor INTEGER NOT NULL REFERENCES users(id),
        scope TEXT NOT NULL CHECK(scope IN ('space','performance','activation')),
        before TEXT NOT NULL, after TEXT NOT NULL, created REAL NOT NULL);
    """,
    """
    CREATE TABLE native_checkpoints(
        image_id TEXT PRIMARY KEY REFERENCES images(id), generation INTEGER NOT NULL CHECK(generation>0),
        publish_state TEXT NOT NULL CHECK(publish_state IN ('pending','committed')),
        map_data BLOB NOT NULL CHECK(length(map_data)>0 AND length(map_data)<=8388608),
        map_sha256 TEXT NOT NULL CHECK(length(map_sha256)=64), prior_map_sha256 TEXT NOT NULL CHECK(length(prior_map_sha256)=64),
        range_sha256 TEXT NOT NULL CHECK(length(range_sha256)=64),
        image_device INTEGER NOT NULL, image_inode INTEGER NOT NULL, map_device INTEGER NOT NULL, map_inode INTEGER NOT NULL,
        root_identity TEXT NOT NULL, size INTEGER NOT NULL CHECK(size>0), sector INTEGER NOT NULL CHECK(sector IN (512,4096)),
        phase_position INTEGER NOT NULL CHECK(phase_position>=0), phase_status TEXT NOT NULL CHECK(phase_status IN ('?','*','%','/','-','+')),
        phase_pass INTEGER NOT NULL CHECK(phase_pass>0));
    """,
    """
    CREATE TABLE recovery_catalog(
        user_id INTEGER NOT NULL REFERENCES users(id), image_id TEXT NOT NULL REFERENCES images(id),
        digest TEXT NOT NULL, entry_id TEXT NOT NULL, path TEXT NOT NULL, name TEXT NOT NULL,
        extension TEXT NOT NULL, kind TEXT NOT NULL, bytes INTEGER NOT NULL CHECK(bytes>=0),
        mtime_ns INTEGER, deleted INTEGER CHECK(deleted IN (0,1) OR deleted IS NULL),
        reconstructed INTEGER NOT NULL CHECK(reconstructed IN (0,1)), note TEXT NOT NULL,
        PRIMARY KEY(user_id,image_id,entry_id));
    CREATE VIRTUAL TABLE recovery_catalog_fts USING fts5(
        user_id UNINDEXED,image_id UNINDEXED,entry_id UNINDEXED,path,name,note,
        tokenize='unicode61 remove_diacritics 2');
    CREATE TABLE recovery_sessions(
        id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), image_id TEXT NOT NULL REFERENCES images(id),
        name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 100), query TEXT NOT NULL,
        created REAL NOT NULL, updated REAL NOT NULL, UNIQUE(user_id,image_id,name));
    CREATE TABLE recovery_catalog_refresh(
        user_id INTEGER NOT NULL REFERENCES users(id), image_id TEXT NOT NULL REFERENCES images(id),
        source_key TEXT NOT NULL, updated REAL NOT NULL, PRIMARY KEY(user_id,image_id));
    CREATE TABLE notifications(
        id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), job_id TEXT NOT NULL REFERENCES jobs(id),
        kind TEXT NOT NULL, detail TEXT NOT NULL, created REAL NOT NULL, read INTEGER NOT NULL DEFAULT 0 CHECK(read IN (0,1)));
    CREATE TRIGGER notify_job_event AFTER INSERT ON events
      WHEN NEW.kind IN ('completed','failed','interrupted','cancelled','partial','approval-required','low-space')
      BEGIN
        INSERT INTO notifications(user_id,job_id,kind,detail,created)
        SELECT user_id,NEW.job_id,NEW.kind,NEW.detail,NEW.created FROM jobs WHERE id=NEW.job_id;
      END;
    CREATE INDEX recovery_catalog_scope ON recovery_catalog(user_id,image_id,extension,deleted,bytes);
    CREATE INDEX recovery_sessions_scope ON recovery_sessions(user_id,image_id,updated DESC);
    CREATE INDEX notifications_scope ON notifications(user_id,read,created DESC);
    """,
    """
    CREATE TABLE import_plans(
        job_id TEXT NOT NULL REFERENCES jobs(id), revision INTEGER NOT NULL CHECK(revision>0),
        source_generation TEXT NOT NULL CHECK(length(source_generation)=64 AND source_generation NOT GLOB '*[^0-9a-f]*'),
        scope_digest TEXT NOT NULL CHECK(length(scope_digest)=64 AND scope_digest NOT GLOB '*[^0-9a-f]*'),
        state TEXT NOT NULL CHECK(state IN ('scanning','sealed','abandoned')),
        created REAL NOT NULL, entry_count INTEGER NOT NULL DEFAULT 0 CHECK(entry_count>=0), logical_bytes INTEGER NOT NULL DEFAULT 0 CHECK(logical_bytes>=0),
        rolling_digest TEXT CHECK(rolling_digest IS NULL OR (length(rolling_digest)=64 AND rolling_digest NOT GLOB '*[^0-9a-f]*')),
        manifest_digest TEXT CHECK(manifest_digest IS NULL OR (length(manifest_digest)=64 AND manifest_digest NOT GLOB '*[^0-9a-f]*')),
        CHECK(state!='sealed' OR manifest_digest IS NOT NULL),
        PRIMARY KEY(job_id,revision));
    CREATE TABLE import_plan_entries(
        job_id TEXT NOT NULL, revision INTEGER NOT NULL, ordinal INTEGER NOT NULL CHECK(ordinal>0),
        volume TEXT NOT NULL CHECK(length(volume) BETWEEN 1 AND 100),
        raw_path TEXT NOT NULL CHECK(length(raw_path) BETWEEN 2 AND 262144 AND json_valid(raw_path) AND json_type(raw_path)='array'),
        dest_path TEXT CHECK(dest_path IS NULL OR (length(dest_path) BETWEEN 2 AND 262144 AND json_valid(dest_path) AND json_type(dest_path)='array')),
        dest_key TEXT CHECK(dest_key IS NULL OR (length(dest_key) BETWEEN 2 AND 262144 AND json_valid(dest_key) AND json_type(dest_key)='array')),
        source_key TEXT CHECK(source_key IS NULL OR (length(source_key) BETWEEN 2 AND 262144 AND json_valid(source_key) AND json_type(source_key)='array')),
        source_stamp TEXT CHECK(source_stamp IS NULL OR (json_valid(source_stamp) AND json_type(source_stamp)='array')),
        detail TEXT NOT NULL DEFAULT '' CHECK(length(detail)<=1024),
        kind TEXT NOT NULL CHECK(kind IN ('file','dir','excluded')),
        bytes INTEGER NOT NULL CHECK(typeof(bytes)='integer' AND bytes>=0),
        mtime_ns INTEGER, atime_ns INTEGER, name_evidence TEXT CHECK(name_evidence IS NULL OR json_valid(name_evidence)),
        time_evidence TEXT CHECK(time_evidence IS NULL OR json_valid(time_evidence)),
        status TEXT NOT NULL CHECK(status IN ('planned','skipped','transferring','staged','verified','publishing','published')),
        attempt INTEGER NOT NULL CHECK(typeof(attempt)='integer' AND attempt>=0),
        source_sha256 TEXT CHECK(source_sha256 IS NULL OR (length(source_sha256)=64 AND source_sha256 NOT GLOB '*[^0-9a-f]*')),
        staged_sha256 TEXT CHECK(staged_sha256 IS NULL OR (length(staged_sha256)=64 AND staged_sha256 NOT GLOB '*[^0-9a-f]*')),
        stage_dev INTEGER, stage_ino INTEGER, output_dev INTEGER, output_ino INTEGER,
        CHECK(kind!='dir' OR bytes=0),
        CHECK(kind!='excluded' OR status='skipped'),
        CHECK(status='skipped' OR dest_path IS NOT NULL),
        CHECK((dest_path IS NULL)=(dest_key IS NULL)),
        CHECK((stage_dev IS NULL)=(stage_ino IS NULL) AND (output_dev IS NULL)=(output_ino IS NULL)),
        CHECK(stage_dev IS NULL OR (stage_dev>=0 AND stage_ino>0)),
        CHECK(output_dev IS NULL OR (output_dev>=0 AND output_ino>0)),
        CHECK(status NOT IN ('transferring','staged','verified','publishing','published') OR attempt>0),
        CHECK(status NOT IN ('staged','verified','publishing','published') OR stage_dev IS NOT NULL),
        CHECK(status NOT IN ('verified','publishing','published') OR kind!='file'
              OR (source_sha256 IS NOT NULL AND staged_sha256 IS NOT NULL AND source_sha256=staged_sha256)),
        CHECK(status!='published' OR output_dev IS NOT NULL),
        CHECK(status!='published' OR kind!='file' OR (output_dev=stage_dev AND output_ino=stage_ino)),
        PRIMARY KEY(job_id,revision,ordinal),
        UNIQUE(job_id,revision,volume,raw_path),
        UNIQUE(job_id,revision,dest_path),
        UNIQUE(job_id,revision,dest_key),
        FOREIGN KEY(job_id,revision) REFERENCES import_plans(job_id,revision));
    CREATE INDEX import_plan_entry_state ON import_plan_entries(job_id,revision,status,ordinal);
    CREATE INDEX import_plan_source_key ON import_plan_entries(job_id,revision,volume,source_key);
    """,
    """
    CREATE TABLE scan_matches(
        image_id TEXT NOT NULL REFERENCES images(id), digest TEXT NOT NULL,
        ordinal INTEGER NOT NULL CHECK(ordinal>=0), entry_id TEXT NOT NULL,
        payload TEXT NOT NULL, PRIMARY KEY(image_id,digest,ordinal),
        UNIQUE(image_id,digest,entry_id)) WITHOUT ROWID;
    """,
)

def record_settings_change(conn,actor,scope,before,after):
    """Append only nonsecret, fixed-schema settings values in the caller's transaction."""
    conn.execute("INSERT INTO settings_events(actor,scope,before,after,created) VALUES(?,?,?,?,?)",
                 (actor,scope,json.dumps(before,sort_keys=True),json.dumps(after,sort_keys=True),time.time()))

def prepare_state(path: Path) -> Path:
    path = path.absolute()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.lstat()
    if path.is_symlink() or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise RuntimeError("State directory must be owned by this user, private (0700), and not a symlink")
    return path

@contextlib.contextmanager
def state_lock(state):
    """One local state owner; no claim about inter-host filesystem lock semantics."""
    state=prepare_state(Path(state))
    fd=os.open(state/"service.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1:
            raise RuntimeError("Invalid service lock")
        os.fchmod(fd,0o600)
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise RuntimeError("Another instance owns this state directory; stop the service first") from exc
        yield
    finally:os.close(fd)


def restore_migration_backup(path:Path,version:int,destination:Path,*,digest=None):
    """Copy an exact pre-migration database into a clean, separately locked state."""
    if type(version) is not int or not 1<=version<=len(MIGRATIONS):raise ValueError("Invalid migration version")
    state=prepare_state(Path(path));backup=state/"migration-backups"/f"state-v{version}.sqlite"
    if digest is not None:
        if type(digest) is not str or len(digest)!=64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError("Invalid migration backup digest")
        backup=backup.with_name(f"state-v{version}-{digest}.sqlite")
    destination=prepare_state(Path(destination));target=destination/"state.sqlite"
    with state_lock(destination):
        if any(item.name!="service.lock" for item in destination.iterdir()):
            raise RuntimeError("Migration restore requires a clean destination state")
        info=backup.stat(follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077 or info.st_nlink!=1:
            raise RuntimeError("Invalid migration backup")
        if digest is not None:
            with backup.open("rb") as handle:
                if hashlib.file_digest(handle,"sha256").hexdigest()!=digest:
                    raise RuntimeError("Migration backup digest mismatch")
        source=sqlite3.connect(backup.as_uri()+"?mode=ro",uri=True)
        temporary=destination/f".migration-restore-{os.getpid()}.sqlite"
        fd=os.open(temporary,os.O_CREAT|os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600);os.close(fd)
        try:
            if source.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or source.execute("PRAGMA user_version").fetchone()[0]!=version:
                raise RuntimeError("Migration backup integrity or version mismatch")
            restored=sqlite3.connect(temporary)
            try:
                source.backup(restored)
                if version>=6:
                    from .maintenance import _invalidate
                    _invalidate(restored,"Migration rollback restore: review roots and source approvals")
                else:
                    restored.execute("DELETE FROM sessions");restored.execute("DELETE FROM source_grants")
                    if version>=3:restored.execute("DELETE FROM medium_rules WHERE decision='allow'")
                    restored.execute("UPDATE jobs SET state='interrupted',detail='Migration rollback restore: review before resuming' WHERE state IN ('queued','running')")
                    restored.execute("UPDATE connections SET attached=0");restored.execute("DELETE FROM reservations")
                    if version>=4:restored.execute("UPDATE images SET status='interrupted' WHERE status IN ('queued','running')")
                restored.execute("PRAGMA journal_mode=DELETE");restored.commit()
                if restored.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise RuntimeError("Restored database integrity failed")
            finally:restored.close()
            os.chmod(temporary,0o600)
            with open(temporary,"rb") as handle:os.fsync(handle.fileno())
            os.link(temporary,target)
            directory=os.open(destination,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(directory)
            finally:os.close(directory)
        finally:
            source.close()
            if temporary.exists():temporary.unlink()

class _WorkerConnection(sqlite3.Connection):
    """Finalize even partially consumed statements before returning to idle."""
    def __init__(self,*args,**kwargs):
        import weakref
        super().__init__(*args,**kwargs)
        self.live=weakref.WeakSet()

    def cursor(self,*args,**kwargs):
        cur=super().cursor(*args,**kwargs)
        self.live.add(cur)
        return cur

    def execute(self,*args):return self.cursor().execute(*args)
    def executemany(self,*args):return self.cursor().executemany(*args)
    def executescript(self,*args):return self.cursor().executescript(*args)

    def finish(self):
        for cur in list(self.live):cur.close()
        self.live.clear()


class Database:
    def __init__(self, path: Path):
        self._worker=threading.local()
        self.state = prepare_state(path)
        self.path = self.state / "state.sqlite"
        if self.path.is_symlink():
            raise RuntimeError("Refusing symlink database")
        self.initialize()

    @contextlib.contextmanager
    def worker_connections(self):
        """One thread and job only. Cache SQLite handles, never database rows."""
        if hasattr(self._worker,'idle'):raise RuntimeError('Nested database worker')
        pin=self.path.lstat()
        if not stat.S_ISREG(pin.st_mode) or pin.st_nlink!=1 or pin.st_uid!=os.geteuid() or pin.st_mode&0o077:
            raise RuntimeError('Unexpected worker state file')
        self._worker.pin=pin
        self._worker.idle=[]
        try:yield
        finally:
            idle=self._worker.idle
            del self._worker.pin,self._worker.idle
            for handle in idle:handle.close()

    @contextlib.contextmanager
    def connect(self):
        idle=getattr(self._worker,'idle',None)
        def verify():
            if idle is None:return
            st=self.path.lstat()
            if (not os.path.samestat(self._worker.pin,st) or st.st_nlink!=1
                    or st.st_uid!=os.geteuid() or st.st_mode&0o077):
                raise RuntimeError('Worker state database changed')
        verify()
        db=idle.pop() if idle else sqlite3.connect(self.path,timeout=45 if idle is not None else 5,
            factory=_WorkerConnection if idle is not None else sqlite3.Connection)
        reusable=False
        try:
            verify()
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db
            if idle is not None:db.finish()
            verify()
            db.commit()
            reusable=True
        except BaseException:
            db.rollback()
            raise
        finally:
            if reusable and idle is not None and len(idle)<4 and not db.in_transaction:
                idle.append(db)
            else:db.close()

    def initialize(self):
        fd=os.open(self.path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_nlink!=1:
                raise RuntimeError("Invalid state database")
            os.fchmod(fd,0o600)
        finally:os.close(fd)
        with self.connect() as conn:current=conn.execute("PRAGMA user_version").fetchone()[0]
        if current>len(MIGRATIONS):raise RuntimeError("Database is newer than this app; restore a matching backup into a clean state")
        if current==len(MIGRATIONS):return
        with state_lock(self.state),self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            current=conn.execute("PRAGMA user_version").fetchone()[0]
            if current>len(MIGRATIONS):raise RuntimeError("Database is newer than this app")
            if current:self._migration_backup(current)
            # A failed later step must not leave the application halfway upgraded.
            script = "\n".join(MIGRATIONS[current:])
            conn.executescript(f"BEGIN IMMEDIATE;\n{script}\nPRAGMA user_version={len(MIGRATIONS)}; COMMIT;")

    def _migration_backup(self,current):
        """Create and verify one private, durable backup before changing schema."""
        folder=self.state/"migration-backups"
        folder.mkdir(mode=0o700,exist_ok=True)
        if folder.is_symlink() or folder.stat().st_uid!=os.getuid() or folder.stat().st_mode&0o077:
            raise RuntimeError("Migration backup directory must be private")
        target=folder/f"state-v{current}.sqlite"
        if target.exists() and (target.is_symlink() or target.stat().st_uid!=os.getuid() or target.stat().st_mode&0o077 or target.stat().st_nlink!=1):
            raise RuntimeError("Invalid migration backup")
        temporary=folder/f".state-v{current}-{os.getpid()}.sqlite"
        fd=os.open(temporary,os.O_CREAT|os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        os.close(fd)
        try:
            source=sqlite3.connect(self.path)
            destination=sqlite3.connect(temporary)
            try:source.backup(destination)
            finally:destination.close();source.close()
            os.chmod(temporary,0o600)
            check=sqlite3.connect(temporary.as_uri()+"?mode=ro&immutable=1",uri=True)
            try:
                if check.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or check.execute("PRAGMA user_version").fetchone()[0]!=current:
                    raise RuntimeError("Migration backup verification failed")
            finally:check.close()
            with temporary.open("rb") as saved:
                os.fsync(saved.fileno())
                digest=hashlib.file_digest(saved,"sha256").hexdigest()
            if target.exists():
                with target.open("rb") as prior:
                    if hashlib.file_digest(prior,"sha256").hexdigest()!=digest:
                        target=folder/f"state-v{current}-{digest}.sqlite"
            try:
                os.link(temporary,target)
            except FileExistsError:
                st=target.lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
                    raise RuntimeError("Invalid migration backup")
                with target.open("rb") as prior:
                    if hashlib.file_digest(prior,"sha256").hexdigest()!=digest:
                        raise RuntimeError("Migration backup digest mismatch")
            temporary.unlink()
            directory=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
            try:os.fsync(directory)
            finally:os.close(directory)
        finally:
            if temporary.exists():temporary.unlink()

    def bind_mode(self,mode):
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row=conn.execute("SELECT mode FROM deployment WHERE id=1").fetchone()
            if row[0] is not None and row[0]!=mode:
                raise RuntimeError("Deployment mode differs; stop service and use switch-mode with a fresh backup")
            conn.execute("UPDATE deployment SET mode=? WHERE id=1",(mode,))

    def recover(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT OR IGNORE INTO source_quarantine(device_id,reason,created)
                       SELECT cd.device_id,'Reviewed capture restart; verify prior holder release',?
                       FROM jobs JOIN images ON images.job_id=jobs.id JOIN connection_details cd ON cd.connection_id=jobs.connection_id
                       WHERE jobs.state='running' AND images.engine='GNU ddrescue (reviewed disposable descriptor)'""",(time.time(),))
            db.execute("""INSERT OR IGNORE INTO source_quarantine(device_id,reason,created)
                       SELECT cd.device_id,'Reviewed import restart; verify prior holder release',?
                       FROM jobs JOIN connection_details cd ON cd.connection_id=jobs.connection_id
                       WHERE jobs.state='running' AND jobs.operation='import'
                       AND (cd.device_id LIKE 'reviewed-%' OR cd.device_id LIKE 'c-reader-%')""",(time.time(),))
            db.execute("""INSERT OR IGNORE INTO source_quarantine(device_id,reason,created)
                       SELECT cd.device_id,'Reviewed preflight restart; verify prior holder release',?
                       FROM source_events e JOIN connection_details cd ON cd.connection_id=e.connection_id
                       WHERE e.kind='reviewed-preflight-start' AND NOT EXISTS (
                           SELECT 1 FROM source_events closed WHERE closed.connection_id=e.connection_id
                           AND closed.user_id=e.user_id AND closed.detail=e.detail AND closed.id>e.id
                           AND closed.kind='reviewed-preflight-released')""",(time.time(),))
            # Never infer holder release from a process restart.
            db.execute("""INSERT INTO events(job_id,kind,detail,created)
                       SELECT j.id,'resume-ready','Matching drive review required after service restart',?
                       FROM jobs j JOIN connection_details d ON d.connection_id=j.connection_id
                       WHERE j.operation='direct' AND j.state='running'
                       AND EXISTS (SELECT 1 FROM events e WHERE e.job_id=j.id AND e.kind='scan-proof')
                       AND NOT EXISTS (SELECT 1 FROM source_quarantine q WHERE q.device_id=d.device_id)
                       AND NOT EXISTS (SELECT 1 FROM events e WHERE e.job_id=j.id AND
                           e.kind IN ('control','resume-disabled','resume-ready'))""",(time.time(),))
            db.execute("""INSERT INTO events(job_id,kind,detail,created)
                       SELECT id,'interrupted','Service restarted',? FROM jobs WHERE state IN ('running','queued')""", (time.time(),))
            db.execute("UPDATE jobs SET state='interrupted',detail='Service restarted. Check the report before continuing.' WHERE state IN ('running','queued')")
            db.execute("UPDATE images SET status='interrupted',chain_state=CASE WHEN chain IS NULL THEN NULL ELSE 'review required' END WHERE status IN ('queued','running')")
            db.execute("UPDATE images SET chain_state='recovery interrupted' WHERE chain_job IN (SELECT id FROM jobs WHERE state='interrupted')")
            db.execute("UPDATE images SET status='index interrupted' WHERE status='indexing'")
            db.execute("""UPDATE job_controls SET request=NULL,finished=?,speed=NULL,stage='interrupted',
                       queue_reason=CASE WHEN not_before IS NOT NULL THEN 'Schedule held after restart; review and resume explicitly'
                                         ELSE 'Service restarted. Review the retained work.' END
                       WHERE job_id IN(SELECT id FROM jobs WHERE state='interrupted') AND finished IS NULL""",(time.time(),))
            db.execute("""INSERT OR IGNORE INTO source_quarantine(device_id,reason,created)
                       SELECT cd.device_id,'Mounted restart, verify worker exit and retained outputs',?
                       FROM events e JOIN jobs j ON j.id=e.job_id JOIN connection_details cd ON cd.connection_id=j.connection_id
                       WHERE e.kind='mounted-open' AND NOT EXISTS (
                           SELECT 1 FROM events closed WHERE closed.job_id=e.job_id
                           AND closed.kind='mounted-released' AND closed.id>e.id)""",(time.time(),))
            release_reservations(db)
            db.execute("UPDATE connections SET attached=0")
            db.execute("DELETE FROM source_grants")
            db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))

    @contextlib.contextmanager
    def singleton(self):
        with state_lock(self.state):yield
