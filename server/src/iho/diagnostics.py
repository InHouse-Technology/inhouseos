"""Read-only operator diagnostics. Never initialize stores or return company content."""
from __future__ import annotations

import contextlib
import fcntl
import os
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from iho.brain_access import legacy_access


@contextlib.contextmanager
def readonly_db(path: Path):
    def stamp(p):
        try:
            s = p.stat()
            return s.st_ino, s.st_size, s.st_mtime_ns
        except FileNotFoundError:
            return None

    wal, shm = Path(str(path) + "-wal"), Path(str(path) + "-shm")
    lock = None
    try:
        if shm.exists():
            lock = os.open(shm, os.O_RDONLY)
            # SQLite Unix WAL locks: writer, checkpoint, recovery at bytes 120..122.
            # Shared OS locks block those operations without writing the shared index.
            fcntl.lockf(lock, fcntl.LOCK_SH | fcntl.LOCK_NB, 3, 120)
        before = stamp(path), stamp(wal)
        live_wal = wal.exists() and wal.stat().st_size > 32
        if live_wal and lock is None:
            raise OSError("WAL shared index missing; cannot inspect read-only")
        # SQLite's regular mode=ro can update WAL read marks. unix-none + exclusive
        # uses a private heap WAL index; the OS locks above protect its snapshot.
        suffix = "?mode=ro&vfs=unix-none" if live_wal else "?mode=ro&immutable=1"
        with contextlib.closing(sqlite3.connect(path.resolve().as_uri() + suffix, uri=True)) as db:
            if live_wal:
                db.execute("PRAGMA locking_mode=EXCLUSIVE")
            db.execute("PRAGMA query_only=ON")
            yield db
        if before != (stamp(path), stamp(wal)):
            raise OSError("database changed during diagnosis; retry")
    finally:
        if lock is not None:
            os.close(lock)


def search_log_status(data_dir: Path, retention_days: int) -> dict:
    path = data_dir / "search-log" / "gaps.sqlite3"
    if not path.exists():
        return {"expired_rows": 0, "retention_days": retention_days}
    cutoff = datetime.now(UTC).date() - timedelta(days=retention_days)
    first_week = cutoff if cutoff.weekday() == 0 else cutoff + timedelta(days=7 - cutoff.weekday())
    # Same ISO-week boundary as search_log._db, without its DELETE or schema writes.
    week = first_week.strftime("%G-W%V")
    with readonly_db(path) as db:
        count = db.execute("SELECT COUNT(*) FROM gaps WHERE week < ?", (week,)).fetchone()[0]
    return {"expired_rows": count, "retention_days": retention_days}


def brain_access_status(data_dir: Path) -> dict:
    """Counts only, never emails or brain names: what is left of shared brains, access groups and read
    grants (before LAB-265). None of it grants anything; the server logs the details at startup."""
    path = data_dir / "iho.db"
    with (readonly_db(path) if path.exists() else contextlib.closing(sqlite3.connect(":memory:"))) as db:
        found = legacy_access(db, data_dir / "repos")
    return {"shared_brains": len(found["shared_brains"]), "group_members": len(found["group_members"]),
            "inactive_grants": len(found["inactive_grants"]),
            "people_to_regrant": len({g["email"] for g in found["group_writers"]})}
