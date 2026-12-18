"""Durable job and identity records; one app instance per state directory."""
import contextlib
import fcntl
import os
import sqlite3
import time
from pathlib import Path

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
)

def prepare_state(path: Path) -> Path:
    path = path.absolute()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.lstat()
    if path.is_symlink() or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise RuntimeError("State directory must be owned by this user, private (0700), and not a symlink")
    return path

class Database:
    def __init__(self, path: Path):
        self.state = prepare_state(path)
        self.path = self.state / "state.sqlite"
        if self.path.is_symlink():
            raise RuntimeError("Refusing symlink database")
        self.initialize()

    @contextlib.contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self):
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        os.chmod(self.path, 0o600)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            current = db.execute("PRAGMA user_version").fetchone()[0]
            if current > len(MIGRATIONS):
                raise RuntimeError("Database is newer than this app")
            for version in range(current, len(MIGRATIONS)):
                db.executescript("BEGIN IMMEDIATE;\n" + MIGRATIONS[version] +
                                 f"\nPRAGMA user_version={version+1}; COMMIT;")

    def recover(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT INTO events(job_id,kind,detail,created)
                       SELECT id,'interrupted','Service restarted',? FROM jobs WHERE state='running'""", (time.time(),))
            db.execute("UPDATE jobs SET state='interrupted',detail='Service restarted; check before resuming' WHERE state='running'")
            db.execute("UPDATE connections SET attached=0")
            db.execute("DELETE FROM source_grants")
            db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))

    @contextlib.contextmanager
    def singleton(self):
        with (self.state / "service.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("Another instance owns this state directory") from exc
            yield
