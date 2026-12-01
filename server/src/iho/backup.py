"""Export, import and scheduled snapshots of an iho-server instance.

A snapshot is one .tar.gz with everything the instance keeps:

    manifest.json           format, version, when, which repos
    iho.db                  SQLite, copied with the online backup API (consistent while the server runs)
    repos/<name>.bundle     one git bundle per repo with every ref (consistent per repo)

It is how an instance moves (hosted ↔ own machine) and how it comes back after losing the volume.
Getting snapshots off the machine is the operator's tool (rclone, restic, the homelab backup):
IHO_BACKUP_DIR is the boundary, so the server holds no cloud credentials.
"""
from __future__ import annotations

import contextlib
import os
import re
import io
import json
import logging
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from iho import __version__
from iho.config import Settings
from iho.gitstore import GitStore
from iho.errors import IhoError
from iho.brain_access import legacy_shared_repo
from iho.offboarding import RETENTION, SCHEMA as DEACTIVATION_SCHEMA

logger = logging.getLogger("iho.backup")

FORMAT = "iho-snapshot/2"
COMPANY_EXPORT_FORMAT = "iho-company-export/1"
PREFIX = "iho-backup-"


class BackupError(Exception):
    pass


LEGACY_EMPTY_MEMORY = {"included": False, "format": None, "through_seq": None, "purge_generation": None,
                       "files": [], "bytes": 0}


def private_dir(path: Path) -> None:
    missing = []
    current = path
    while not current.exists():
        missing.append(current)
        current = current.parent
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    for directory in [path, *missing]:
        directory.chmod(0o700)


def sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _retirement_state(path):
    if not path.exists():
        return {}, {}
    with contextlib.closing(sqlite3.connect(path)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        deactivated = {row[0]: row for row in db.execute("SELECT * FROM deactivations")} if "deactivations" in tables else {}
        retired = dict(db.execute("SELECT email, retired_at FROM brain_retirements")) if "brain_retirements" in tables else {
            email: row[1] for email, row in deactivated.items()
        }
    return deactivated, retired


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mtime = int(time.time())
    info.mode = 0o600
    tar.addfile(info, io.BytesIO(data))


def _company_database(source: Path, dest: Path) -> set[str]:
    """Copy reviewed company tables into a NEW database, never private/free pages.

    Brain files/history and their search cache live in git/in process, not SQLite.
    Links and approvals can contain private brain text. Human authentication, unknown
    tables, triggers, views and indexes are deliberately not customer data exports.
    """
    from iho.tracker.models import Base

    tables = set(Base.metadata.tables) | {"brain_grants", "deactivations", "agents"}
    agent_repos = set()
    with contextlib.closing(sqlite3.connect(source)) as src, contextlib.closing(sqlite3.connect(dest)) as dst:
        src.execute("BEGIN")
        for name, sql in src.execute("SELECT name, sql FROM sqlite_master WHERE type='table'"):
            if name not in tables:
                continue
            quoted = '"' + name.replace('"', '""') + '"'
            dst.execute(sql)
            rows = src.execute(f"SELECT * FROM {quoted}")
            columns = [column[0] for column in rows.description]
            placeholders = ','.join('?' for _ in columns)
            for row in rows:
                if name == "brain_grants" and row[columns.index("repo")] != "company":
                    continue
                if name == "agents":
                    # BrainAccess.can_read explicitly permits admins to read
                    # registered collaborator brains, unlike human personal brains.
                    agent_repos.add("agents/" + row[columns.index("id")])
                dst.execute(f"INSERT INTO {quoted} VALUES ({placeholders})", row)
        dst.commit()
    return agent_repos


def export_snapshot(settings: Settings, dest: Path, *, company_export: bool = False) -> dict[str, Any]:
    """Write a full recovery snapshot, or explicit company-only data export, to `dest`."""
    started_at = datetime.now(UTC)
    git = GitStore(settings.repos_dir)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        work.chmod(0o700)
        estimated = settings.db_path.stat().st_size if settings.db_path.exists() else 0
        if shutil.disk_usage(dest.parent).free < estimated + 1_000_000:
            raise BackupError("Insufficient space for snapshot archive")
        logger.info("snapshot estimated uncompressed bytes=%d", estimated)
        db_copy = work / "iho.db"
        agent_repos: set[str] = set()
        if settings.db_path.exists():
            if company_export:
                agent_repos = _company_database(settings.db_path, db_copy)
            else:
                src = sqlite3.connect(settings.db_path)
                dst = sqlite3.connect(db_copy)
                with dst:
                    src.backup(dst)
                src.close()
                dst.close()
        deactivated, _ = _retirement_state(db_copy)
        repos: list[dict[str, Any]] = []
        for name in git.names():
            # shared/<name> brains from before LAB-265 are no longer readable, but they are company content.
            if company_export and not (name == "company" or legacy_shared_repo(name) or name in agent_repos):
                continue
            if name.startswith("people/") and name.removeprefix("people/") in deactivated:
                continue
            try:
                head = git.head(name)
                entry: dict[str, Any] = {"name": name, "head": head}
                if head is not None:
                    bundle = work / "repos" / f"{name}.bundle"
                    bundle.parent.mkdir(parents=True, exist_ok=True)
                    git._git(name, "bundle", "create", str(bundle), "--all")
                    entry["bundle"] = f"repos/{name}.bundle"
            except IhoError:
                if not git.exists(name):
                    continue  # Offboarding moved the repository while the snapshot was running.
                raise
            repos.append(entry)
        estimated = sum(p.stat().st_size for p in work.rglob("*") if p.is_file())
        if shutil.disk_usage(dest.parent).free < estimated + 1_000_000:
            raise BackupError("Insufficient space for snapshot archive")
        logger.info("snapshot archive input bytes=%d", estimated)
        manifest = {"format": COMPANY_EXPORT_FORMAT if company_export else FORMAT,
                    "version": __version__, "created_at": started_at.isoformat(),
                    # the image's commit, so a restore can pick a compatible release
                    "commit": os.environ.get("GIT_COMMIT_SHA") or None,
                    "db": "iho.db" if db_copy.exists() else None, "repos": repos,
                    # An empty memory entry so a server from before Company Memory was removed (which
                    # requires it) can still restore this snapshot. Drop once no such image is in use.
                    "memory": dict(LEGACY_EMPTY_MEMORY)}
        partial = dest.with_name(dest.name + ".partial")
        fd = os.open(partial, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
        os.close(fd)
        with tarfile.open(partial, "w:gz") as tar:
            _add_bytes(tar, "manifest.json", json.dumps(manifest, indent=2).encode())
            if db_copy.exists():
                tar.add(db_copy, "iho.db")
            for r in repos:
                if "bundle" in r:
                    tar.add(work / r["bundle"], r["bundle"])
        with partial.open("rb") as stream:
            os.fsync(stream.fileno())
        partial.chmod(0o600)
        partial.replace(dest)  # a reader never sees a half-written snapshot
        sync_dir(dest.parent)
    logger.info("export %s: %d repos archive_bytes=%d", dest, len(repos), dest.stat().st_size)
    return manifest


def _validate_archive(tar, work, settings):
    members = tar.getmembers()
    names = [m.name for m in members]
    if len(set(names)) != len(names) or any(not m.isfile() for m in members):
        raise BackupError("Snapshot must contain unique regular files only")
    if "manifest.json" not in names or tar.getmember("manifest.json").size > 10_000_000:
        raise BackupError("Missing or oversized manifest")
    try:
        manifest = json.load(tar.extractfile("manifest.json"))
    except (ValueError, TypeError):
        raise BackupError("Invalid manifest") from None
    if not isinstance(manifest, dict):
        raise BackupError("Invalid manifest")
    if manifest.get("format") not in {"iho-snapshot/1", FORMAT}:
        raise BackupError("Unknown snapshot format")
    if manifest.get("db") not in {None, "iho.db"} or not isinstance(manifest.get("repos"), list):
        raise BackupError("Invalid core manifest")
    allowed = {"manifest.json"}
    if manifest.get("db"):
        allowed.add("iho.db")
    repo_names = set()
    for repo in manifest["repos"]:
        if not isinstance(repo, dict) or "head" not in repo:
            raise BackupError("Invalid repo entry")
        if repo["head"] is not None and (not isinstance(repo["head"], str) or not re.fullmatch(r"[0-9a-f]{40}", repo["head"])):
            raise BackupError("Invalid repo head")
        name = repo.get("name", "")
        if (not isinstance(name, str) or not name or "\\" in name or name.startswith("/")
                or any(part in {"", ".", ".."} for part in name.split("/")) or name in repo_names):
            raise BackupError("Invalid repo path")
        repo_names.add(name)
        if "bundle" in repo:
            if repo["bundle"] != f"repos/{name}.bundle":
                raise BackupError("Invalid bundle path")
            allowed.add(repo["bundle"])
    # Snapshots from before Company Memory was removed may carry its journal (memory/) and a
    # "memory" manifest entry. Both are skipped, never extracted, so the rest still restores.
    legacy = {name for name in names if name.startswith("memory/")}
    if legacy:
        logger.warning("snapshot carries %d files of the removed Company Memory; skipped", len(legacy))
    if set(names) - legacy != allowed:
        raise BackupError("Archive files do not match manifest")
    archive_bytes = sum(m.size for m in members if m.name not in legacy)
    if shutil.disk_usage(work).free < archive_bytes * 5 + 1_000_000:
        raise BackupError("Insufficient space to restore and rebuild snapshot")
    for member in members:
        if member.name in legacy:
            continue
        dest = work / member.name
        private_dir(dest.parent)
        with tar.extractfile(member) as source, dest.open("wb") as output:
            dest.chmod(0o600)
            shutil.copyfileobj(source, output, 1024 * 1024)
    return manifest


def import_snapshot(settings: Settings, src: Path, *, force: bool = False) -> dict[str, Any]:
    """Offline restore. Validate everything before moving the live data aside."""
    try:
        return _import_locked(settings, src, force=force)
    except (tarfile.TarError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise BackupError("Invalid snapshot") from exc


def _import_locked(settings, src, *, force):
    git = GitStore(settings.repos_dir)
    has_data = settings.db_path.exists() or bool(git.names())
    if has_data and not force:
        raise BackupError(f"{settings.data_dir} already has data. Use --force to move it aside and restore.")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        work.chmod(0o700)
        with tarfile.open(src, "r:gz") as tar:
            manifest = _validate_archive(tar, work, settings)
        staged_db = work / "iho.db"
        deactivated, retired = _retirement_state(staged_db)
        current_deactivated, current_retired = _retirement_state(settings.db_path)
        for email, stamp in current_retired.items():
            if email not in retired or datetime.fromisoformat(stamp) >= datetime.fromisoformat(retired[email]):
                retired[email] = stamp
                if email in current_deactivated:
                    deactivated[email] = current_deactivated[email]
                else:
                    deactivated.pop(email, None)
        if retired:
            with contextlib.closing(sqlite3.connect(staged_db)) as db, db:
                db.executescript(DEACTIVATION_SCHEMA)
                db.execute("DELETE FROM deactivations")
                db.executemany("INSERT INTO deactivations VALUES (?, ?, ?, ?)", deactivated.values())
                db.executemany("INSERT OR REPLACE INTO brain_retirements VALUES (?, ?)", retired.items())
            manifest["db"] = "iho.db"
        try:
            created = datetime.fromisoformat(manifest["created_at"])
        except (KeyError, ValueError, TypeError):
            created = None
        if created is not None and (created.tzinfo is None or datetime.now(UTC) - created >= RETENTION):
            created = None
        retained_repos = []
        for repo in manifest["repos"]:
            if repo["name"].startswith("people/"):
                email = repo["name"].removeprefix("people/")
                if created is None or email in deactivated:
                    continue
                if email in retired and datetime.fromisoformat(retired[email]) >= created:
                    continue
            retained_repos.append(repo)
        manifest["repos"] = retained_repos
        manifest.pop("memory", None)
        staged_git = GitStore(work / "restored-repos")
        for r in manifest["repos"]:
            target = staged_git.path(r["name"])
            target.parent.mkdir(parents=True, exist_ok=True)
            if "bundle" not in r:
                if r["head"] is not None:
                    raise BackupError("Missing repo bundle")
                staged_git.create(r["name"])
            else:
                out = subprocess.run(["git", "clone", "--quiet", "--mirror", str(work / r["bundle"]), str(target)], capture_output=True, check=False)
                if out.returncode != 0:
                    raise BackupError("Could not restore repo")
                staged_git._git(r["name"], "remote", "remove", "origin", ok=(0, 2))
                if staged_git.head(r["name"]) != r["head"]:
                    raise BackupError("Restored repo head mismatch")
        if manifest.get("db"):
            try:
                with contextlib.closing(sqlite3.connect(work / "iho.db")) as db:
                    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise BackupError("Invalid core database")
            except sqlite3.Error:
                raise BackupError("Invalid core database") from None
        if has_data:
            aside = settings.data_dir / f"replaced-{datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ')}"
            private_dir(aside)
            for p in (settings.db_path, settings.db_path.with_name("iho.db-wal"),
                      settings.db_path.with_name("iho.db-shm"), settings.repos_dir):
                if p.exists():
                    shutil.move(str(p), aside / p.name)
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        settings.repos_dir.mkdir(parents=True, exist_ok=True)
        if manifest.get("db"):
            shutil.copyfile(work / "iho.db", settings.db_path)
        if (work / "restored-repos").exists():
            shutil.rmtree(settings.repos_dir)
            shutil.move(str(work / "restored-repos"), settings.repos_dir)
    return manifest


def prune(backup_dir: Path, keep: int) -> list[Path]:
    """Enforce both the snapshot count and the private data retention limit."""
    snaps = sorted(backup_dir.glob(f"{PREFIX}*.tar.gz"))
    cutoff = (datetime.now(UTC) - RETENTION).strftime("%Y%m%dT%H%M%S%fZ")
    old = sorted(set(snaps[:-keep] if keep > 0 else []) | {
        p for p in snaps
        if re.fullmatch(r"iho-backup-\d{8}T\d{12}Z\.tar\.gz", p.name)
        and p.name.removeprefix(PREFIX).removesuffix(".tar.gz") <= cutoff
    })
    for p in old:
        p.unlink(missing_ok=True)
    return old


class BackupScheduler:
    """A snapshot into IHO_BACKUP_DIR every IHO_BACKUP_EVERY_HOURS, keeping IHO_BACKUP_KEEP."""

    def __init__(self, settings: Settings):
        self.s = settings
        self.last: dict[str, Any] | None = None
        self._stop = threading.Event()

    @property
    def enabled(self) -> bool:
        return self.s.backup_dir is not None

    def run_once(self) -> Path:
        assert self.s.backup_dir is not None
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        dest = self.s.backup_dir / f"{PREFIX}{stamp}.tar.gz"
        started = time.monotonic()
        try:
            manifest = export_snapshot(self.s, dest)
            prune(self.s.backup_dir, self.s.backup_keep)
            self.last = {"ok": True, "at": manifest["created_at"], "file": dest.name,
                         "bytes": dest.stat().st_size, "seconds": round(time.monotonic() - started, 2)}
        except Exception as exc:  # a failed snapshot must not take the server down; /health shows it
            logger.exception("scheduled backup failed")
            self.last = {"ok": False, "at": datetime.now(UTC).isoformat(), "error": str(exc)}
            raise
        return dest

    def start(self) -> None:
        if not self.enabled:
            return

        def loop() -> None:
            while not self._stop.is_set():
                try:
                    self.run_once()
                except Exception:
                    pass
                self._stop.wait(self.s.backup_every_hours * 3600)

        threading.Thread(target=loop, name="iho-backup", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
