"""Agents as collaborators (iha). An agent signs in with its own token and is an actor like a person.

An admin registers the agent with a human owner; the token is shown once, through a single-use link,
and only its hash is kept. Pausing the agent revokes the token at once; resuming brings it back.

The agent's identity is the address `<id>@agents.iho`, a domain no person can sign in with. With it the
agent has its own brain (`agents/<id>`), its own queue in the tracker and its own audit trail, through
the same tools as a person. Unlike a person it never decides (tracker_decide, approvals) and stays out
of the adoption numbers. Its owner and the admins read its brain. Shared brain reads use only the agent's own collaborator grants.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mcp.server.auth.provider import AccessToken, TokenVerifier

from iho.errors import IhoError

AGENT_DOMAIN = "agents.iho"
TOKEN_PREFIX = "iha_"
AGENT_CLIENT_PREFIX = "agent:"
REVOKED_PREFIX = "revoked:"  # token_hash of a revoked token: no sha256 hex digest starts with it
_ID = re.compile(r"^[a-z][a-z0-9-]{1,38}[a-z0-9]$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    owner_email  TEXT NOT NULL,
    description  TEXT,
    token_hash   TEXT NOT NULL UNIQUE,
    status       TEXT NOT NULL DEFAULT 'active',
    created_at   TEXT NOT NULL,
    created_by   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_token_links (
    link_hash   TEXT PRIMARY KEY,
    agent_id    TEXT NOT NULL,
    token       TEXT NOT NULL,
    expires_at  INTEGER NOT NULL
);
"""


def agent_email(agent_id: str) -> str:
    return f"{agent_id}@{AGENT_DOMAIN}"


def is_agent_email(email: str) -> bool:
    return email.lower().endswith(f"@{AGENT_DOMAIN}")


def agent_id_of(email: str) -> str:
    return email.rsplit("@", 1)[0]


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    owner_email: str
    description: str | None
    status: str
    created_at: str
    created_by: str
    updated_at: str

    @property
    def email(self) -> str:
        return agent_email(self.id)

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "email": self.email, "name": self.name, "owner": self.owner_email,
                "description": self.description, "status": self.status, "created_at": self.created_at,
                "created_by": self.created_by, "updated_at": self.updated_at}


_COLUMNS = "id, name, owner_email, description, status, created_at, created_by, updated_at"


class AgentStore:
    def __init__(self, db_path: Path, link_ttl_seconds: int = 300):
        self._ttl = link_ttl_seconds
        self._db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript(SCHEMA)

    def _new_token(self, agent_id: str) -> tuple[str, str]:
        """A new agent token and the single-use link token that reveals it. Caller holds the lock."""
        token = TOKEN_PREFIX + secrets.token_urlsafe(32)
        link = secrets.token_urlsafe(32)
        self._db.execute("DELETE FROM agent_token_links WHERE agent_id = ? OR expires_at < ?",
                         (agent_id, int(time.time())))
        self._db.execute("INSERT INTO agent_token_links (link_hash, agent_id, token, expires_at) VALUES (?, ?, ?, ?)",
                         (_hash(link), agent_id, token, int(time.time()) + self._ttl))
        return token, link

    def register(self, *, agent_id: str, name: str, owner_email: str, description: str | None,
                 created_by: str) -> tuple[Agent, str]:
        agent_id = (agent_id or "").strip().lower()
        if not _ID.match(agent_id):
            raise IhoError(400, "invalid_agent_id", "Agent id: 3 to 40 of a-z, 0-9 and -, starting with a letter.")
        owner = (owner_email or "").strip().lower()
        if "@" not in owner or is_agent_email(owner):
            raise IhoError(400, "invalid_owner", "The owner is a person's e-mail.")
        now = _now()
        with self._lock:
            if self._db.execute("SELECT 1 FROM agents WHERE id = ?", (agent_id,)).fetchone():
                raise IhoError(409, "agent_exists", f"Agent {agent_id} already exists.")
            token, link = self._new_token(agent_id)
            self._db.execute(
                "INSERT INTO agents (id, name, owner_email, description, token_hash, status, created_at, created_by, "
                "updated_at) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?)",
                (agent_id, name.strip(), owner, (description or "").strip() or None, _hash(token), now, created_by, now))
        return self.get(agent_id), link

    def rotate(self, agent_id: str) -> str:
        """A new token for the agent; the old one stops working now. Returns the link that reveals it."""
        self.get(agent_id)
        with self._lock:
            token, link = self._new_token(agent_id)
            self._db.execute("UPDATE agents SET token_hash = ?, updated_at = ? WHERE id = ?",
                             (_hash(token), _now(), agent_id))
        return link

    def set_status(self, agent_id: str, status: str) -> Agent:
        if status not in ("active", "paused"):
            raise IhoError(400, "invalid_status", "status is active or paused.")
        self.get(agent_id)
        with self._lock:
            self._db.execute("UPDATE agents SET status = ?, updated_at = ? WHERE id = ?", (status, _now(), agent_id))
        return self.get(agent_id)

    def find(self, agent_id: str) -> Agent | None:
        with self._lock:
            row = self._db.execute(f"SELECT {_COLUMNS} FROM agents WHERE id = ?", (agent_id,)).fetchone()
        return Agent(*row) if row else None

    def get(self, agent_id: str) -> Agent:
        agent = self.find((agent_id or "").strip().lower())
        if agent is None:
            raise IhoError(404, "agent_not_found", f"No agent {agent_id!r}.")
        return agent

    def list(self, owner_email: str | None = None) -> list[Agent]:
        sql, args = f"SELECT {_COLUMNS} FROM agents", ()
        if owner_email is not None:
            sql, args = sql + " WHERE owner_email = ?", (owner_email,)
        with self._lock:
            rows = self._db.execute(sql + " ORDER BY id", args).fetchall()
        return [Agent(*r) for r in rows]

    def reveal(self, link: str) -> tuple[str, str] | None:
        """(agent_id, token) once, while the link is fresh; then the plain token is gone from the server."""
        with self._lock:
            row = self._db.execute("SELECT agent_id, token, expires_at FROM agent_token_links WHERE link_hash = ?",
                                   (_hash(link),)).fetchone()
            if row is None:
                return None
            self._db.execute("DELETE FROM agent_token_links WHERE link_hash = ?", (_hash(link),))
        return (row[0], row[1]) if row[2] >= time.time() else None

    def revoke_all(self) -> list[Agent]:
        """Revoke every agent token still usable and pause its agent; the agents this call revoked.

        A revoked agent keeps its record, brain and history, but no token of it signs in again, not even
        after resume: only a new token from agent_rotate_token would. Single-use token links go too.
        Idempotent: a token already revoked is left alone.
        """
        now = _now()
        with self._lock:
            ids = [r[0] for r in self._db.execute(
                f"SELECT id FROM agents WHERE token_hash NOT LIKE '{REVOKED_PREFIX}%' ORDER BY id").fetchall()]
            for agent_id in ids:
                self._db.execute("UPDATE agents SET token_hash = ?, status = 'paused', updated_at = ? WHERE id = ?",
                                 (REVOKED_PREFIX + secrets.token_hex(16), now, agent_id))
            self._db.execute("DELETE FROM agent_token_links")
        return [self.get(agent_id) for agent_id in ids]

    def access_token(self, token: str) -> AccessToken | None:
        """The AccessToken of an active agent's token; None for anything else."""
        if not token.startswith(TOKEN_PREFIX):
            return None
        with self._lock:
            row = self._db.execute("SELECT id FROM agents WHERE token_hash = ? AND status = 'active'",
                                   (_hash(token),)).fetchone()
        if row is None:
            return None
        return AccessToken(token=token, client_id=AGENT_CLIENT_PREFIX + row[0], scopes=[], subject=agent_email(row[0]))


class AgentTokenVerifier(TokenVerifier):
    """Agent tokens first (by their prefix), everything else to the verifier of the auth mode.

    Without an agent store (registered agents off) every agent token is refused.
    """

    def __init__(self, agents: AgentStore | None, people: TokenVerifier):
        self._agents, self._people = agents, people

    async def verify_token(self, token: str) -> AccessToken | None:
        if token.startswith(TOKEN_PREFIX):
            return self._agents.access_token(token) if self._agents is not None else None
        return await self._people.verify_token(token)
