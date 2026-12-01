"""Personal git-only credentials. Plaintext is returned once; only SHA-256 is persisted."""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from iho.errors import IhoError


class GitTokens:
    def __init__(self, db_path: Path):
        self._db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        self._db.execute("""CREATE TABLE IF NOT EXISTS git_tokens (
            id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, email TEXT NOT NULL,
            created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
        )""")

    def create(self, email: str, ttl_days: int = 30) -> dict:
        if type(ttl_days) is not int or not 1 <= ttl_days <= 90:
            raise IhoError(400, "invalid_ttl", "ttl_days must be between 1 and 90.")
        token = "iho_git_" + secrets.token_urlsafe(32)
        now = int(time.time())
        item = {"id": secrets.token_hex(16), "email": email, "scope": "git", "created_at": now,
                "expires_at": now + ttl_days * 86400}
        with self._lock:
            self._db.execute("INSERT INTO git_tokens (id, token_hash, email, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                             (item["id"], self._hash(token), email, now, item["expires_at"]))
        return {**item, "token": token}

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def subject(self, token: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT email FROM git_tokens WHERE token_hash = ? AND revoked = 0 AND expires_at > ?",
                                   (self._hash(token), int(time.time()))).fetchone()
        return row[0] if row else None

    def list(self, email: str) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT id, created_at, expires_at, revoked FROM git_tokens WHERE email = ?"
                                    " ORDER BY created_at, id", (email,)).fetchall()
        return [{"id": i, "created_at": c, "expires_at": e, "revoked": bool(r), "scope": "git"}
                for i, c, e, r in rows]

    def revoke(self, email: str, token_id: str) -> bool:
        with self._lock:
            return self._db.execute("UPDATE git_tokens SET revoked = 1 WHERE email = ? AND id = ? AND revoked = 0",
                                    (email, token_id)).rowcount > 0

    def revoke_for(self, email: str) -> int:
        with self._lock:
            return self._db.execute("UPDATE git_tokens SET revoked = 1 WHERE email = ? AND revoked = 0",
                                    (email,)).rowcount
