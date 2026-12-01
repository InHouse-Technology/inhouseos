"""Request-time brain authorization. Content caches never cache permission decisions.

Your second brain is yours alone; every member reads the Playbook; admins write it, and so does
a person holding a write grant (person/<email> or company/*). Creating the Playbook stays
ADMIN-only, and agents never write it. Grants exist only to say who else writes the Playbook.

Older instances could also have `shared/<name>` brains, access groups and read grants (LAB-72). Since
LAB-265 they grant nothing and nothing is deleted: `legacy_access` reports them at startup and in the
doctor, and company exports still carry the shared brains' content.
"""
from __future__ import annotations

import logging
import re
import sqlite3
import threading
from pathlib import Path

from iho.actor import Actor
from iho.agents import AgentStore
from iho.config import AuthMode, Settings
from iho.errors import IhoError
from iho.offboarding import Deactivations
from iho.people_auth import allowed_person

logger = logging.getLogger("iho.audit")
_NAME = re.compile(r"[a-z][a-z0-9-]{0,63}\Z")


def legacy_shared_repo(repo: str) -> bool:
    """A `shared/<name>` brain from before LAB-265: kept on disk and in company exports, never readable."""
    return repo.startswith("shared/") and bool(_NAME.fullmatch(repo[7:]))


class BrainAccess:
    def __init__(self, settings: Settings):
        self.s = settings
        self.deactivations = Deactivations(settings.db_path)
        self.agents = AgentStore(settings.db_path)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(settings.db_path, check_same_thread=False, isolation_level=None)
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS brain_grants (
                repo TEXT NOT NULL, kind TEXT NOT NULL, subject TEXT NOT NULL,
                PRIMARY KEY (repo, kind, subject)
            );
        """)
        columns = {row[1] for row in self._db.execute("PRAGMA table_info(brain_grants)")}
        if "access" not in columns:
            # Existing grants keep their meaning: read.
            self._db.execute("ALTER TABLE brain_grants ADD COLUMN access TEXT NOT NULL DEFAULT 'read'")

    def active(self, actor: Actor) -> bool:
        if self.deactivations.is_deactivated(actor.email):
            return False
        if actor.is_agent:
            agent = self.agents.find(actor.agent_id)
            return bool(agent and agent.status == "active"
                        and not self.deactivations.is_deactivated(agent.owner_email))
        return True  # authentication establishes identity; admission is checked below for shared content

    def member(self, actor: Actor) -> bool:
        if actor.is_agent:
            return self.active(actor)
        return (allowed_person(self.s, actor.email)
                or (self.s.auth_mode is AuthMode.DEV and actor.email == self.s.dev_user.strip().lower()))

    def is_admin(self, actor: Actor) -> bool:
        return self.active(actor) and not actor.is_agent and actor.email in self.s.admin_email_set

    def admin(self, actor: Actor) -> None:
        if not self.is_admin(actor):
            raise IhoError(403, "admin_only", "Only an active person admin can do this.")

    def can_write(self, actor: Actor, repo: str) -> bool:
        """ADMIN, or a person holding a write grant on the Playbook (person/<email> or company/*)."""
        if repo != "company" or not self.active(actor) or actor.is_agent:
            return False
        if actor.email in self.s.admin_email_set:
            return True
        if not self.member(actor):
            return False
        with self._lock:
            return self._db.execute("""
                SELECT 1 FROM brain_grants g WHERE g.repo = ? AND g.access = 'write' AND (
                    (g.kind = 'person' AND g.subject = ?) OR (g.kind = 'company' AND g.subject = '*'))
                LIMIT 1
            """, (repo, actor.email)).fetchone() is not None

    def can_read(self, actor: Actor, repo: str, own_repo: str) -> bool:
        if not self.active(actor):
            return False
        if repo == own_repo:
            return True
        if repo.startswith("agents/") and not actor.is_agent:
            agent = self.agents.find(repo[7:])
            return bool(agent and (agent.owner_email == actor.email or actor.email in self.s.admin_email_set))
        return repo == "company" and self.member(actor)

    def grants(self, actor: Actor) -> dict:
        self.admin(actor)
        with self._lock:
            rows = self._db.execute(
                "SELECT repo, kind, subject, access FROM brain_grants ORDER BY repo, kind, subject").fetchall()
        writers = [{"kind": k, "subject": s} for r, k, s, a in rows if _active_grant(r, k, s, a)]
        result: dict = {"brain": "company", "writers": writers}
        inactive = [{"brain": r, "kind": k, "subject": s, "access": a} for r, k, s, a in rows
                    if not _active_grant(r, k, s, a)]
        if inactive:
            # From before LAB-265 (shared brains, groups, read grants): they grant nothing now.
            result["inactive"] = inactive
        return result

    def change_grant(self, actor: Actor, repo: str, kind: str, subject: str, *, revoke: bool,
                     access: str | None = None) -> dict:
        """Grant lets one person (person/<email>) or every member (company/*) write the Playbook.
        Revoke removes the grant, including a grant left from before LAB-265 (which grants nothing)."""
        self.admin(actor)
        subject = subject.strip().lower()
        key = (repo, kind, subject)
        with self._lock:
            leftover = revoke and self._db.execute(
                "SELECT 1 FROM brain_grants WHERE repo = ? AND kind = ? AND subject = ?", key).fetchone()
        if not leftover:
            if access not in (None, "read", "write") or (access == "read" and not revoke):
                raise IhoError(400, "invalid_access", "Every member reads the Playbook; a grant only "
                                                      "lets someone write it (access=write).")
            if repo != "company":
                raise IhoError(400, "invalid_brain", "Grants are only for writing the Playbook "
                                                     "(brain=company).")
            if not _active_grant(repo, kind, subject, "write"):
                raise IhoError(400, "invalid_grant", "Use person/<email> or company/*.")
        with self._lock:
            if not revoke:
                cur = self._db.execute("""
                    INSERT INTO brain_grants (repo, kind, subject, access) VALUES (?, ?, ?, 'write')
                    ON CONFLICT (repo, kind, subject) DO UPDATE SET access = 'write'
                    WHERE brain_grants.access != 'write'
                """, key)
            else:
                cur = self._db.execute("DELETE FROM brain_grants WHERE repo = ? AND kind = ? AND subject = ?", key)
            row = self._db.execute("SELECT access FROM brain_grants WHERE repo = ? AND kind = ? AND subject = ?",
                                   key).fetchone()
        changed = cur.rowcount > 0
        if changed:
            logger.info("tool=brain_grant_change actor=%s repo=%s kind=%s subject=%s revoke=%s access=write",
                        actor.email, repo, kind, subject, revoke)
        return {"repo": repo, "kind": kind, "subject": subject, "revoked": revoke, "changed": changed,
                "access": row[0] if row else None}

    def leftovers(self) -> dict:
        with self._lock:
            return legacy_access(self._db, self.s.repos_dir)

    def warn_leftovers(self) -> bool:
        """At startup (LAB-265): one warning when shared brains, groups or read grants are still there."""
        return warn_legacy_access(self.leftovers())


def _active_grant(repo: str, kind: str, subject: str, access: str) -> bool:
    """The only grants that mean something: write on the Playbook, to a person or to everyone."""
    return repo == "company" and access == "write" and (
        (kind == "person" and "@" in subject and not any(c.isspace() for c in subject))
        or (kind == "company" and subject == "*"))


def legacy_access(db: sqlite3.Connection, repos_dir: Path) -> dict:
    """Read-only: what an instance kept from shared brains, groups and read grants (before LAB-265).
    None of it grants anything; it is reported so an admin can redo group write grants per person."""
    root = repos_dir / "shared"
    shared = sorted(f"shared/{p.name[:-4]}" for p in root.glob("*.git")
                    if (p / "HEAD").is_file()) if root.is_dir() else []
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    members: list[tuple[str, str]] = []
    grants: list[tuple[str, str, str, str]] = []
    if "brain_group_members" in tables:
        members = db.execute("SELECT name, email FROM brain_group_members ORDER BY name, email").fetchall()
    if "brain_grants" in tables:
        columns = {row[1] for row in db.execute("PRAGMA table_info(brain_grants)")}
        level = "access" if "access" in columns else "'read'"
        grants = db.execute(f"SELECT repo, kind, subject, {level} FROM brain_grants "
                            "ORDER BY repo, kind, subject").fetchall()
    inactive = [{"brain": r, "kind": k, "subject": s, "access": a} for r, k, s, a in grants
                if not _active_grant(r, k, s, a)]
    groups = sorted({g["subject"] for g in inactive
                     if g["kind"] == "group" and g["brain"] == "company" and g["access"] == "write"})
    return {"shared_brains": shared, "group_members": [{"group": g, "email": e} for g, e in members],
            "inactive_grants": inactive,
            # who had write through a group and now needs a person grant
            "group_writers": [{"group": g, "email": e} for g, e in members if g in groups]}


def warn_legacy_access(found: dict) -> bool:
    if not (found["shared_brains"] or found["group_members"] or found["inactive_grants"]):
        return False
    logger.warning(
        "brain access is now: own second brain, Playbook read by every member, Playbook written by "
        "admins and write grants (person or company/*). Kept from before, granting nothing now: "
        "shared brains %s; %d group memberships; inactive grants %s. Group write grants must be redone per "
        "person by an admin (brain_grant brain=company kind=person): %s. Nothing was deleted.",
        found["shared_brains"] or "none", len(found["group_members"]),
        [f"{g['brain']} {g['kind']}/{g['subject']} {g['access']}" for g in found["inactive_grants"]] or "none",
        [f"{g['group']}: {g['email']}" for g in found["group_writers"]] or "none")
    return True
