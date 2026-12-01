"""Offboarding: cutting a person's access the moment they leave (LAB-63).

`Offboarding.deactivate(email)` is the one server-side primitive; the admin tools call it and so can any
later caller (the iht gateway, LAB-84). It, in order:

  1. records the deactivation durably (table `deactivations`, same SQLite file), so it survives restarts and
     applies in every auth mode, dev included;
  2. revokes every OAuth grant of that subject (all access and refresh tokens at once) and any unused
     authorization code;
  3. kills the person's unused single-use brain links;
  4. pauses the agents the person owns (an agent works for a person; without the person it stops);
  5. marks the person inactive in the tracker (`Person.active = False`).

Enforcement does not depend on step 2: token verification and the OAuth callback ask `is_deactivated`
on every call, so a token that slipped through (or was minted by a race) still fails with 401.

The private brain leaves the serving directory and is deleted 30 days after deactivation.

Out of scope here: asking the upstream provider on refresh whether the account still exists.
"""
from __future__ import annotations

import fcntl
import os
import shutil
import sqlite3
import threading
from dataclasses import dataclass
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mcp.server.auth.provider import AccessToken, TokenVerifier

from iho.agents import is_agent_email
from iho.errors import IhoError
from iho.git_tokens import GitTokens
from iho.gitstore import GitStore

if TYPE_CHECKING:
    from iho.agents import AgentStore
    from iho.links import LinkStore
    from iho.oauth import OAuthProvider
    from iho.tracker.service import Tracker

SCHEMA = """
CREATE TABLE IF NOT EXISTS deactivations (
    email           TEXT PRIMARY KEY,
    deactivated_at  TEXT NOT NULL,
    deactivated_by  TEXT NOT NULL,
    reason          TEXT
);
CREATE TABLE IF NOT EXISTS brain_retirements (
    email TEXT PRIMARY KEY,
    retired_at TEXT NOT NULL
);
INSERT OR IGNORE INTO brain_retirements SELECT email, deactivated_at FROM deactivations;
"""
RETENTION = timedelta(days=30)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def normalize(email: str) -> str:
    return (email or "").strip().lower()


@dataclass(frozen=True)
class Deactivation:
    email: str
    deactivated_at: str
    deactivated_by: str
    reason: str | None

    def public(self) -> dict[str, Any]:
        return {"email": self.email, "deactivated_at": self.deactivated_at,
                "deactivated_by": self.deactivated_by, "reason": self.reason}


class Deactivations:
    """Who is deactivated. Small, durable, read on every authenticated call."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript(SCHEMA)

    def is_deactivated(self, email: str | None) -> bool:
        if not email:
            return False
        with self._lock:
            return self._db.execute("SELECT 1 FROM deactivations WHERE email = ?",
                                    (normalize(email),)).fetchone() is not None

    def add(self, email: str, by: str, reason: str | None, *, at: datetime | None = None) -> bool:
        """True when newly deactivated; False when it already was (the original record is kept)."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                email = normalize(email)
                stamp = at.astimezone(UTC).isoformat() if at is not None else _now()
                cur = self._db.execute("INSERT OR IGNORE INTO deactivations VALUES (?, ?, ?, ?)",
                                       (email, stamp, normalize(by), reason))
                if cur.rowcount:
                    self._db.execute("INSERT OR REPLACE INTO brain_retirements VALUES (?, ?)", (email, stamp))
                self._db.commit()
                return cur.rowcount == 1
            except BaseException:
                self._db.rollback()
                raise

    def remove(self, email: str) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM deactivations WHERE email = ?", (normalize(email),))
        return cur.rowcount == 1

    def get(self, email: str) -> Deactivation | None:
        with self._lock:
            row = self._db.execute("SELECT email, deactivated_at, deactivated_by, reason FROM deactivations"
                                   " WHERE email = ?", (normalize(email),)).fetchone()
        return Deactivation(*row) if row else None

    def last_retired_at(self, email: str) -> datetime | None:
        with self._lock:
            row = self._db.execute("SELECT retired_at FROM brain_retirements WHERE email=?",
                                   (normalize(email),)).fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def list(self) -> list[Deactivation]:
        with self._lock:
            rows = self._db.execute("SELECT email, deactivated_at, deactivated_by, reason FROM deactivations"
                                    " ORDER BY deactivated_at DESC, email").fetchall()
        return [Deactivation(*r) for r in rows]


class ActivePeopleVerifier(TokenVerifier):
    """Wraps the verifier of a person's token (dev mode): a deactivated subject is refused whatever the token."""

    def __init__(self, deactivations: Deactivations, inner: TokenVerifier):
        self._deactivations, self._inner = deactivations, inner

    async def verify_token(self, token: str) -> AccessToken | None:
        access = await self._inner.verify_token(token)
        if access is not None and self._deactivations.is_deactivated(access.subject):
            return None
        return access


class Offboarding:
    def __init__(self, deactivations: Deactivations, *, agents: AgentStore, links: LinkStore, tracker: Tracker,
                 provider: OAuthProvider | None = None, git_tokens: GitTokens | None = None,
                 git: GitStore | None = None):
        self.git_tokens = git_tokens or GitTokens(deactivations.db_path)
        self.deactivations, self.agents, self.links, self.tracker, self.provider = (
            deactivations, agents, links, tracker, provider)
        self.git = git
        self.retired = deactivations.db_path.parent / "retired-brains"

    @contextmanager
    def _lifecycle(self):
        path = self.deactivations.db_path.parent / ".brain-retention.lock"
        with os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR, 0o600), "r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _retire(self, record: Deactivation) -> None:
        from iho.brains import brain_repo

        if self.git is None:
            return
        try:
            repo = brain_repo(record.email)
        except IhoError as exc:
            if exc.code == "invalid_actor":
                return
            raise
        stamp = datetime.fromisoformat(record.deactivated_at).strftime("%Y%m%dT%H%M%S%fZ")
        retention_dir = self.retired / stamp
        with self.git._lock(repo):
            live = self.git.path(repo)
            self._move_brain(live, retention_dir / live.name)
            for aside in self.retired.parent.glob("replaced-*"):
                previous = GitStore(aside / self.git.root.name).path(repo)
                self._move_brain(previous, retention_dir / aside.name / live.name)

    def _move_brain(self, source: Path, target: Path) -> None:
        if source.exists():
            self.retired.mkdir(mode=0o700, exist_ok=True)
            target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            # A late write must not replace the original retired repository.
            if target.exists():
                shutil.rmtree(source)
            else:
                source.rename(target)

    def purge_due(self, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        with self._lifecycle():
            for record in self.deactivations.list():
                self._retire(record)
            for path in self.retired.glob("*"):
                try:
                    stamp = datetime.strptime(path.name, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
                except ValueError:
                    continue
                if now - stamp >= RETENTION:
                    shutil.rmtree(path)

    def is_deactivated(self, email: str | None) -> bool:
        return self.deactivations.is_deactivated(email)

    def _check_person(self, email: str) -> str:
        email = normalize(email)
        if "@" not in email:
            raise IhoError(400, "invalid_email", "A person's e-mail is required.")
        if is_agent_email(email):
            raise IhoError(400, "not_a_person", "That is an agent: use agent_pause.")
        return email

    def deactivate(self, email: str, *, by: str, reason: str | None = None,
                   at: datetime | None = None, allow_self: bool = False) -> dict[str, Any]:
        """Cut the person's access now. Safe to repeat: every step is redone, so a half-finished run is fixed."""
        email = self._check_person(email)
        if not allow_self and email == normalize(by):
            raise IhoError(409, "cannot_deactivate_self", "You cannot deactivate yourself; ask another admin.")
        with self._lifecycle():
            if at is not None:
                last = self.deactivations.last_retired_at(email)
                if last is not None and (last > at or
                                         (last == at and not self.deactivations.is_deactivated(email))):
                    return {"email": email, "already_processed": True}
            newly = self.deactivations.add(email, by, (reason or "").strip() or None, at=at)
            record = self.deactivations.get(email)
            self._retire(record)
        grants = self.provider.revoke_subject(email) if self.provider is not None else 0
        git_revoked = self.git_tokens.revoke_for(email)
        paused = []
        for agent in self.agents.list(owner_email=email):
            if agent.status == "active":
                self.agents.set_status(agent.id, "paused")
                paused.append(agent.id)
            grants += self.provider.revoke_subject(agent.email) if self.provider is not None else 0
            git_revoked += self.git_tokens.revoke_for(agent.email)
        links = self.links.revoke_for(email) + sum(self.links.revoke_for(a.email) for a in self.agents.list(email))
        self.tracker.set_person_active(email, False)
        return {"email": email, "deactivated": True, "already_deactivated": not newly,
                "deactivated_at": record.deactivated_at, "deactivated_by": record.deactivated_by,
                "reason": record.reason, "oauth_grants_revoked": grants, "links_revoked": links, "git_tokens_revoked": git_revoked,
                "agents_paused": paused, "tracker": "inactive",
                "brain_delete_at": (datetime.fromisoformat(record.deactivated_at) + RETENTION).isoformat()}

    def reactivate(self, email: str) -> dict[str, Any]:
        """Let the person sign in again. Their old tokens stay revoked (they log in anew) and their agents
        stay paused: the admin resumes the ones that should work again, and the result lists them."""
        email = self._check_person(email)
        with self._lifecycle():
            record = self.deactivations.get(email)
            if record is not None:
                self._retire(record)
            was = self.deactivations.remove(email)
        self.tracker.set_person_active(email, True)
        still_paused = [a.id for a in self.agents.list(owner_email=email) if a.status == "paused"]
        return {"email": email, "deactivated": False, "was_deactivated": was, "tracker": "active",
                "agents_still_paused": still_paused,
                "next": "Resume the agents that should work again with agent_resume." if still_paused else None}
