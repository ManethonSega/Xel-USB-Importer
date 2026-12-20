"""Run 18.4 developer-only comparison; never accepts original media.

The hosted workflow generates a regular ext4 image and mounts only that image
read-only in a private namespace. Workers use the same local destination FS.
No rsync production dependency or publication path is introduced.
"""
from contextlib import ExitStack, contextmanager, nullcontext
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import random
import resource
import stat
import subprocess
import sys
import time
import threading
from unittest.mock import patch

CHUNK = 1024 * 1024


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            h.update(block)
    return h.hexdigest()


def manifest(root):
    """Independent paths, sizes, SHA256 and entry mtime (whole seconds)."""
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("Not a real directory")
    result = {}
    for path in sorted(root.rglob("*")):
        st = path.lstat()
        name = path.relative_to(root).as_posix()
        if stat.S_ISDIR(st.st_mode):
            result[name] = ["dir", st.st_mtime_ns // 10**9]
        elif stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
            result[name] = ["file", st.st_size, digest(path), st.st_mtime_ns // 10**9]
        else:
            raise ValueError("Link, hardlink or special entry refused: " + name)
    return result


def new_destination(dest):
    # Even an existing empty directory is refused; no update/merge.
    dest.mkdir(mode=0o700, exist_ok=False)


def advise_cold(path):
    # Per-file advisory only; never drop global caches or claim physical cold.
    with path.open("rb") as f:
        os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def rsync_copy(source, dest, *, cold=False):
    if not os.statvfs(source).f_flag & os.ST_RDONLY:
        raise ValueError("Detached source is not kernel read-only")
    manifest(source)  # Reject links and special files before launching engine.
    if cold:
        for path in source.rglob("*"):
            if path.is_file():
                advise_cold(path)
    new_destination(dest)
    # Official options: https://download.samba.org/pub/rsync/rsync.1
    # Fixed local absolute paths, no archive/delete/inplace/remote options.
    subprocess.run(["rsync", "--recursive", "--times", "--no-links",
                    "--no-specials", "--no-devices", "--ignore-existing", "--fsync",
                    "--", str(source) + "/", str(dest) + "/"],
                   check=True, timeout=120)
    # Rsync --fsync covers files; sync directory entries as well. This is
    # still not equivalent to Xel's atomic publication and grant rechecks.
    for directory in sorted([dest, *(p for p in dest.rglob("*") if p.is_dir())],
                            key=lambda p: len(p.parts), reverse=True):
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def prepare(base):
    tree = base / "generated"
    tree.mkdir()
    (base / "ro").mkdir()
    (tree / "Empty").mkdir()
    deep = tree.joinpath(*[f"d{i:02}" for i in range(32)])
    deep.mkdir(parents=True)
    (deep / ".études-مرحبا.txt").write_bytes(b"known independent payload\n")
    rng = random.Random(1804)
    for i in range(8):
        with (tree / f"dense-{i}.bin").open("xb") as f:
            for _ in range(4):
                f.write(rng.randbytes(CHUNK))
    tiny = tree / "tiny"
    tiny.mkdir()
    for i in range(24):
        (tiny / f"{i:03}.txt").write_bytes(rng.randbytes(1024))
    for p in tree.rglob("*"):
        os.utime(p, (1700000000, 1700000000))
    expected = manifest(tree)
    (base / "expected.json").write_text(json.dumps(expected, sort_keys=True))
    image = base / "source.img"
    with image.open("xb") as f:
        f.truncate(64 * CHUNK)
    subprocess.run(["mkfs.ext4", "-q", "-F", "-d", str(tree), str(image)],
                   check=True, timeout=90)
    # Remove mkfs-created root-only system directory from this generated image.
    # The independent expected tree does not contain filesystem administration data.
    subprocess.run(["debugfs", "-w", "-R", "rmdir lost+found", str(image)],
                   check=True, timeout=30)
    image.chmod(0o444)
    (base / "image.sha256").write_text(digest(image))


def checked_lab(base):
    st = base.lstat()
    if (os.geteuid() == 0 or not stat.S_ISDIR(st.st_mode)
            or st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) != 0o700
            or not base.name.startswith("xel-run18-rsync-")):
        raise ValueError("Not a private unprivileged generated lab")
    source = base / "ro"
    if (not source.is_mount() or source.is_symlink()
            or not os.statvfs(source).f_flag & os.ST_RDONLY):
        raise ValueError("No detached kernel read-only image mount")
    expected = json.loads((base / "expected.json").read_text())
    if manifest(source) != expected:
        raise ValueError("Detached source differs from generated ground truth")
    return expected


def checked_image(base, *, cold=False):
    # Reject device nodes, symlinks and unbounded files before any content read.
    fd = os.open(base / "source.img", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
                or st.st_uid != os.getuid() or st.st_mode & 0o222
                or st.st_size != 64 * CHUNK):
            raise ValueError("Not a sealed generated regular image")
        if cold:
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        payload = f.read(64 * CHUNK + 1)
    if (len(payload) != 64 * CHUNK or
            hashlib.sha256(payload).hexdigest() != (base / "image.sha256").read_text()):
        raise ValueError("Generated image hash differs")
    return payload


class PhaseTimings:
    """Fixed-label, inclusive wall times for the disposable test process only."""

    def __init__(self):
        self.lock = threading.Lock()
        self.stats = {}

    def wrap(self, label, operation):
        @wraps(operation)
        def timed(*args, **kwargs):
            with self.lock:
                stats = self.stats.setdefault(label, dict(calls=0, completed=0, errors=0,
                                                           inflight=0, inclusive_seconds=0.0))
                stats["calls"] += 1
                stats["inflight"] += 1
            start = time.monotonic()
            failed = False
            try:
                return operation(*args, **kwargs)
            except BaseException:
                failed = True
                raise
            finally:
                elapsed = time.monotonic() - start
                with self.lock:
                    stats["completed"] += 1
                    stats["inflight"] -= 1
                    stats["errors"] += int(failed)
                    stats["inclusive_seconds"] += elapsed
        return timed

    def snapshot(self):
        with self.lock:
            return {key: {**value, "inclusive_seconds": round(value["inclusive_seconds"], 6)}
                    for key, value in self.stats.items()}

    def context_entry(self, label, operation):
        @contextmanager
        def timed(*args, **kwargs):
            with ExitStack() as stack:
                value = self.wrap(label, lambda: stack.enter_context(operation(*args, **kwargs)))()
                yield value
        return timed


@contextmanager
def profile_xel(index):
    # Test-worker only; record counts and durations, never arguments or payloads.
    # Categories overlap (e.g. authority checks nested inside native reads).
    # In-flight operations are counted but not included in completed durations.
    import sqlite3
    from xel_importer import native_reader, importer
    from xel_importer.reviewed_import import ReviewedImportAdapter
    from xel_importer.c_client import QualificationReader
    phases = PhaseTimings()
    with ExitStack() as stack:
        for obj, attr, label in (
            (native_reader.ImageReader, "inventory", "native_inventory"),
            (native_reader.ImageReader, "read", "native_file_read_including_eof"),
            (native_reader, "_run", "native_oneshot"),
            (native_reader.PersistentReadSession, "start", "native_stream_start"),
            (native_reader.PersistentReadSession, "read", "native_stream_frame"),
            (ReviewedImportAdapter, "_local", "local_permission"),
            (QualificationReader, "check", "authority_recheck"),
            (QualificationReader, "read", "authority_read"),
            (importer.ImportEngine, "_check", "import_checkpoint"),
            (importer.ImportEngine, "_hash_destination", "destination_readback"),
            (sqlite3, "connect", "sqlite_connect"),
            (os, "fsync", "fsync"),
        ):
            stack.enter_context(patch.object(obj, attr, phases.wrap(label, getattr(obj, attr))))
        for obj, attr, label in (
            (importer.ImportEngine, "_tracked_dir", "tracked_ancestor_entry"),
            (importer.ImportEngine, "_dirs", "destination_scope_entry"),
        ):
            stack.enter_context(patch.object(obj, attr, phases.context_entry(label, getattr(obj, attr))))
        def emit(status):
            print("RUN18_XEL_PHASES " + json.dumps({"trial": index, "snapshot": status,
                  "overlapping_inclusive_wall_times": True, "phases": phases.snapshot()},
                  sort_keys=True), flush=True)

        # One bounded early snapshot survives a later hung shutdown/parent kill.
        done = threading.Event()
        def partial():
            if not done.wait(90):
                emit("partial")
        reporter = threading.Thread(target=partial, daemon=True)
        reporter.start()
        try:
            yield
        finally:
            done.set()
            reporter.join(1)
            emit("final")


def worker(base, route, index, cold, *, diagnostic=False):
    # Separate processes make peak RSS measurements independent of trial order.
    expected = checked_lab(base)
    if diagnostic and route != "xel":
        raise ValueError("Phase diagnostics are available only for Xel")
    output = base / (f"{route}-diagnostic-{index}" if diagnostic else f"{route}-{index}")
    start = time.monotonic()
    if route == "xel":
        from deployment.standalone.qualify_run14 import run_one
        with profile_xel(index) if diagnostic else nullcontext():
            report, root = run_one(output, checked_image(base, cold=cold), "C")
        assert report["state"] == "completed"
        assert report["verified_files"] == sum(x[0] == "file" for x in expected.values())
        assert {p.name for p in root.iterdir()} == {"volume-01"}
        output = root / "volume-01"
    elif route == "rsync":
        rsync_copy(base / "ro", output, cold=cold)
    else:
        raise ValueError("Unknown route")
    actual = manifest(output)
    if actual != expected:
        differing = sorted(k for k in actual.keys() | expected.keys()
                           if actual.get(k) != expected.get(k))
        raise AssertionError(f"Exact output mismatch: {differing[:20]}")
    elapsed = time.monotonic() - start
    own, children = (resource.getrusage(w) for w in
                     (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    size = sum(x[1] for x in expected.values() if x[0] == "file")
    result_label = "RUN18_RSYNC_DIAGNOSTIC" if diagnostic else "RUN18_RSYNC_METRIC"
    print(result_label + " " + json.dumps({
        "phase_instrumented": diagnostic,
        "route": route, "trial": index, "cache": "eviction-advised" if cold else "pre-read",
        "payload_bytes": size,
        "files": sum(x[0] == "file" for x in expected.values()),
        "entries": len(expected), "seconds_including_verification": round(elapsed, 6),
        "MiB_per_second": round(size / CHUNK / elapsed, 3),
        "cpu_seconds_self_and_waited_children": round(own.ru_utime + own.ru_stime +
            children.ru_utime + children.ru_stime, 6),
        "peak_rss_worker_KiB": own.ru_maxrss,
        "peak_rss_largest_waited_child_KiB": children.ru_maxrss,
        "manifest_sha256": hashlib.sha256(json.dumps(actual, sort_keys=True).encode()).hexdigest(),
    }, sort_keys=True), flush=True)


def compare(base):
    expected = checked_lab(base)
    source = base / "ro"
    initial = (base / "image.sha256").read_text()
    assert hashlib.sha256(checked_image(base)).hexdigest() == initial
    subprocess.run(["rsync", "--version"], check=True, timeout=10)
    print("RUN18_RSYNC_CONTEXT two pre-read and two per-file cache-eviction-advised trials; alternating order;"
          " no cache flushing or phase instrumentation; Xel includes simulated authority, actual parser, writer,"
          " report and independent readback; Rsync starts after detached mount.", flush=True)
    try:
        for i, order in enumerate((("rsync", "xel"), ("xel", "rsync"),
                                   ("rsync", "xel"), ("xel", "rsync")), 1):
            for route in order:
                try:
                    subprocess.run([sys.executable, __file__, "worker", str(base), route, str(i), "cold" if i <= 2 else "warm"],
                                   check=True, timeout=180)
                except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as error:
                    print("RUN18_RSYNC_WORKER_FAILURE " + json.dumps({"route": route, "trial": i,
                          "kind": type(error).__name__}, sort_keys=True), flush=True)
                    raise
    finally:
        assert manifest(source) == expected
        assert hashlib.sha256(checked_image(base)).hexdigest() == initial
        print("RUN18_RSYNC_SOURCE_UNCHANGED " + initial, flush=True)
    print("RUN18_RSYNC_PASS unchanged image SHA256=" + initial, flush=True)


if __name__ == "__main__":
    action, base = sys.argv[1:3]
    base = Path(base).resolve(strict=True)
    if action == "prepare":
        prepare(base)
    elif action == "compare":
        compare(base)
    elif action in ("worker", "diagnostic"):
        worker(base, sys.argv[3], int(sys.argv[4]), sys.argv[5] == "cold", diagnostic=action == "diagnostic")
    else:
        raise ValueError("Unknown action")
