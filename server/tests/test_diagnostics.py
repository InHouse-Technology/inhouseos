"""Read-only operator diagnostics (iho.diagnostics): a reader of a live WAL database keeps writers out."""
from __future__ import annotations

import contextlib
import sqlite3
import subprocess
import sys

from iho.diagnostics import readonly_db


def test_readonly_db_reads_live_wal_and_blocks_concurrent_writer(tmp_path):
    path = tmp_path / "live.sqlite3"
    with contextlib.closing(sqlite3.connect(path)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("CREATE TABLE state (value INTEGER)")
        writer.execute("INSERT INTO state VALUES (123)")
        writer.commit()
        with readonly_db(path) as reader:
            assert reader.execute("SELECT value FROM state").fetchone()[0] == 123
            child = subprocess.run([sys.executable, "-c", """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], timeout=0)
try:
    db.execute('UPDATE state SET value=456')
    db.commit()
except sqlite3.OperationalError as exc:
    sys.exit(0 if 'locked' in str(exc) else 2)
sys.exit(1)
""", str(path)], capture_output=True)
            assert child.returncode == 0
        assert writer.execute("SELECT value FROM state").fetchone()[0] == 123
