"""Snapshots: export an instance, lose it, import it somewhere else, and get the same data back."""
from __future__ import annotations

import io
import json
import sqlite3
import subprocess
import tarfile
import tempfile
from pathlib import Path

import pytest

from iho import cli
from iho.actor import Actor
from iho.backup import BackupError, BackupScheduler, export_snapshot, import_snapshot
from iho.brains import Brains
from iho.config import Settings
from iho.gitstore import GitStore
from iho.links import LinkStore
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "t")


def settings_at(root: Path, **extra) -> Settings:
    s = Settings(_env_file=None, data_dir=root, auth_mode="dev", dev_token="x" * 24, dev_user="a@b.com", **extra)
    s.repos_dir.mkdir(parents=True, exist_ok=True)
    return s


def populate(s: Settings) -> None:
    git = GitStore(s.repos_dir)
    brains = Brains(s, git, LinkStore(s.db_path))
    brains.bootstrap(ANA)
    brains.push(ANA, "pages", [{"path": "wiki/topics/x.md", "content": "reunião de time\n"}], None)
    brains.append(ANA, "wiki/log.md", "## [2026-10-29] manual | teste", "log")
    git.create("people/bob@example.com")  # an empty repo travels too
    Tracker(s.db_path).run("tracker_create_action", {"waiting_on_email": "bia@example.com", "title": "Algo"}, ANA)


def log_of(git: GitStore, name: str) -> list[str]:
    return subprocess.run(["git", f"--git-dir={git.path(name)}", "log", "--format=%H %an %s"],
                          capture_output=True, text=True, check=True).stdout.splitlines()


def test_export_then_import_elsewhere_gives_the_same_instance(tmp_path):
    a = settings_at(tmp_path / "a")
    populate(a)
    snap = tmp_path / "out" / "move.tar.gz"
    manifest = export_snapshot(a, snap)
    assert snap.stat().st_mode & 0o777 == 0o600
    with tarfile.open(snap) as t:
        assert sorted(m.name for m in t if m.isfile()) == [
            "iho.db", "manifest.json", "repos/people/ana@example.com.bundle"]
    assert {r["name"] for r in manifest["repos"]} == {"people/ana@example.com", "people/bob@example.com"}

    b = settings_at(tmp_path / "b")
    import_snapshot(b, snap)
    ga, gb = GitStore(a.repos_dir), GitStore(b.repos_dir)
    assert gb.names() == ga.names()
    name = "people/ana@example.com"
    assert gb.head(name) == ga.head(name)
    assert gb.files(name, gb.head(name)) == ga.files(name, ga.head(name))
    assert log_of(gb, name) == log_of(ga, name)
    assert gb.exists("people/bob@example.com") and gb.head("people/bob@example.com") is None
    remotes = subprocess.run(["git", f"--git-dir={gb.path(name)}", "remote"], capture_output=True, text=True).stdout
    assert remotes.strip() == ""

    # the restored instance keeps working: tracker data is there and brains accept writes
    listed = Tracker(b.db_path).run("tracker_list_actions", {"requester": "ana@example.com"}, ANA)
    assert [x["title"] for x in listed["items"]] == ["Algo"]
    brains_b = Brains(b, gb, LinkStore(b.db_path))
    assert brains_b.append(ANA, "wiki/log.md", "depois do restore", "log")["committed"] is True


def test_import_refuses_existing_data_and_force_moves_it_aside(tmp_path):
    a = settings_at(tmp_path / "a")
    populate(a)
    snap = tmp_path / "snap.tar.gz"
    export_snapshot(a, snap)
    b = settings_at(tmp_path / "b")
    populate(b)
    with pytest.raises(BackupError):
        import_snapshot(b, snap)
    import_snapshot(b, snap, force=True)
    aside = [p for p in b.data_dir.iterdir() if p.name.startswith("replaced-")]
    assert len(aside) == 1 and (aside[0] / "iho.db").exists() and (aside[0] / "repos").is_dir()


def test_unknown_format_is_refused(tmp_path):
    bad = tmp_path / "bad.tar.gz"
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"format": "something-else"}))
    with tarfile.open(bad, "w:gz") as t:
        t.add(manifest, "manifest.json")
    with pytest.raises(BackupError):
        import_snapshot(settings_at(tmp_path / "b"), bad)


def test_snapshot_keeps_an_empty_memory_entry_for_older_servers(tmp_path):
    # Servers from before Company Memory was removed refuse a snapshot without this exact entry.
    a = settings_at(tmp_path / "a")
    populate(a)
    dest = tmp_path / "s.tar.gz"
    export_snapshot(a, dest)
    with tarfile.open(dest) as tar:
        manifest = json.load(tar.extractfile("manifest.json"))
        assert not any(name.startswith("memory/") for name in tar.getnames())
    memory = manifest["memory"]
    assert set(memory) == {"included", "format", "through_seq", "purge_generation", "files", "bytes"}
    assert memory["included"] is False and memory["files"] == [] and memory["bytes"] == 0
    restored = import_snapshot(settings_at(tmp_path / "b"), dest)
    assert "memory" not in restored


def test_snapshot_from_before_memory_was_removed_restores_without_it(tmp_path, caplog):
    a = settings_at(tmp_path / "a")
    populate(a)
    current = tmp_path / "current.tar.gz"
    export_snapshot(a, current)
    # The same snapshot as an older server wrote it: a "memory" manifest entry and memory/ files.
    legacy = tmp_path / "legacy.tar.gz"
    journal = b'{"seq":1,"op":"record"}\n'
    with tarfile.open(current) as src, tarfile.open(legacy, "w:gz") as dst:
        manifest = json.load(src.extractfile("manifest.json"))
        manifest["memory"] = {"included": True, "format": "iho-memory/1", "through_seq": 1, "purge_generation": 0,
                              "files": [{"path": "memory/purge.key", "bytes": 32, "sha256": "0" * 64},
                                        {"path": "memory/l0/slack/2026/10/2026-10-29.jsonl",
                                         "bytes": len(journal), "sha256": "0" * 64}],
                              "bytes": 32 + len(journal)}
        for member in src.getmembers():
            if member.name != "manifest.json":
                dst.addfile(member, src.extractfile(member))
        for name, data in (("manifest.json", json.dumps(manifest).encode()), ("memory/purge.key", b"k" * 32),
                           ("memory/l0/slack/2026/10/2026-10-29.jsonl", journal)):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            dst.addfile(info, io.BytesIO(data))

    b = settings_at(tmp_path / "b")
    with caplog.at_level("WARNING", logger="iho.backup"):
        restored = import_snapshot(b, legacy)
    assert "memory" not in restored
    assert "2 files of the removed Company Memory" in caplog.text
    assert not (b.data_dir / "memory").exists()
    name = "people/ana@example.com"
    assert GitStore(b.repos_dir).head(name) == GitStore(a.repos_dir).head(name)
    listed = Tracker(b.db_path).run("tracker_list_actions", {"requester": "ana@example.com"}, ANA)
    assert [x["title"] for x in listed["items"]] == ["Algo"]


def test_scheduler_writes_snapshots_and_keeps_the_newest(tmp_path):
    s = settings_at(tmp_path / "data", backup_dir=tmp_path / "backups", backup_keep=2)
    populate(s)
    sched = BackupScheduler(s)
    made = [sched.run_once() for _ in range(3)]
    kept = sorted(p.name for p in (tmp_path / "backups").glob("*.tar.gz"))
    assert kept == sorted(p.name for p in made[1:])
    assert sched.last["ok"] is True and sched.last["file"] == made[-1].name
    assert not list((tmp_path / "backups").glob("*.partial"))


def test_snapshot_is_consistent_while_the_database_is_open(tmp_path):
    a = settings_at(tmp_path / "a")
    populate(a)
    held = sqlite3.connect(a.db_path)  # another writer keeps the file open, as the server does
    held.execute("BEGIN IMMEDIATE")
    try:
        export_snapshot(a, tmp_path / "snap.tar.gz")
    finally:
        held.rollback()
        held.close()
    b = settings_at(tmp_path / "b")
    import_snapshot(b, tmp_path / "snap.tar.gz")
    with sqlite3.connect(b.db_path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_cli_export_and_import(tmp_path, monkeypatch, capsys):
    a = settings_at(tmp_path / "a")
    populate(a)
    monkeypatch.setattr(cli, "get_settings", lambda: a)
    assert cli.main(["export", str(tmp_path / "x.tar.gz")]) == 0
    b = settings_at(tmp_path / "b")
    monkeypatch.setattr(cli, "get_settings", lambda: b)
    assert cli.main(["import", str(tmp_path / "x.tar.gz")]) == 0
    assert cli.main(["import", str(tmp_path / "x.tar.gz")]) == 1  # data now there, no --force
    assert cli.main(["backup-now"]) == 2  # IHO_BACKUP_DIR not set
    assert GitStore(b.repos_dir).names() == GitStore(a.repos_dir).names()


def bundle_contents(path, work):
    """Grep archive payloads AND decompressed git objects, including old refs."""
    parts = []
    with tarfile.open(path) as archive:
        for member in archive:
            data = archive.extractfile(member).read()
            parts.append(data)
            if member.name.endswith('.bundle'):
                bundle = work / 'scan.bundle'
                bundle.write_bytes(data)
                repo = Path(tempfile.mkdtemp(dir=work)) / 'repo'
                subprocess.run(['git', 'clone', '--quiet', '--mirror', str(bundle), str(repo)], check=True)
                objects = subprocess.run(['git', f'--git-dir={repo}', 'cat-file', '--batch-all-objects', '--batch'],
                                         check=True, capture_output=True).stdout
                parts.append(objects)
    return b'\n'.join(parts)


def test_company_export_excludes_private_history_database_and_unknown_repos(tmp_path):
    from iho.apps import ApprovalStore
    from iho.agents import AgentStore
    from iho.offboarding import Deactivations
    from iho.brains import brain_repo
    s = settings_at(tmp_path / 'data')
    populate(s)
    git = GitStore(s.repos_dir)
    private = b'PERSONAL-BRAIN-NEVER-EXPORT-9471'
    company = b'COMPANY-BRAIN-KEEP-9471'
    AgentStore(s.db_path).register(agent_id='company-bot', name='Company automation', owner_email=ANA.email,
                                  description=None, created_by=ANA.email)
    for repo in (brain_repo(ANA.email), 'people/removed@example.com', 'unknown/legacy',
                 'shared/INVALID', 'agents/old', 'agents/company-bot', 'company', 'shared/finance'):
        if not git.exists(repo):
            git.create(repo)
        marker = company if repo in ('company', 'shared/finance', 'agents/company-bot') else private
        git.commit(repo, message='marker', items=[('wiki/marker.md', marker)] + (
            [('wiki/compass.md', b'COMPASS-KEEP'), ('CLAUDE.md', b'COMPANY-CONFIG-KEEP')] if repo == 'company' else []),
                   base_head=git.head(repo),
                   author_name='Test', author_email=ANA.email)
        if repo == brain_repo(ANA.email):
            git.commit(repo, message='remove secret from saved tree', items=[('wiki/marker.md', None)],
                       base_head=git.head(repo), author_name='Test', author_email=ANA.email)
    Deactivations(s.db_path).add('removed@example.com', ANA.email, 'left')
    ApprovalStore(s.db_path).request(ANA.email, 'private approval', private.decode())
    LinkStore(s.db_path).create(email=ANA.email, kind='upload', repo=brain_repo(ANA.email),
                               message=private.decode(), base_head=None, ttl_seconds=900)
    with sqlite3.connect(s.db_path) as db:
        db.execute('PRAGMA secure_delete=OFF')
        db.execute('CREATE TABLE unknown_index (content TEXT)')
        db.execute('INSERT INTO unknown_index VALUES (?)', (private.decode(),))
        db.execute('CREATE TABLE deleted_cache (content TEXT)')
        db.execute('INSERT INTO deleted_cache VALUES (?)', (private.decode() * 2000,))
        db.execute('DELETE FROM deleted_cache')
        db.execute("INSERT INTO brain_grants VALUES ('shared/finance', 'company', '*', 'read')")
        db.execute("INSERT INTO brain_grants VALUES ('company', 'company', '*', 'write')")
        db.execute("INSERT INTO brain_grants VALUES (?, 'person', ?, 'read')", (brain_repo(ANA.email), ANA.email))
    snap = tmp_path / 'company.tar.gz'
    manifest = export_snapshot(s, snap, company_export=True)
    assert manifest['format'] == 'iho-company-export/1'
    assert {r['name'] for r in manifest['repos']} == {'company', 'shared/finance', 'agents/company-bot'}
    contents = bundle_contents(snap, tmp_path)
    assert private not in contents
    assert company in contents
    assert b'COMPASS-KEEP' in contents and b'COMPANY-CONFIG-KEEP' in contents
    with tarfile.open(snap) as archive:
        assert set(archive.getnames()) == {'manifest.json', 'iho.db', 'repos/company.bundle', 'repos/shared/finance.bundle', 'repos/agents/company-bot.bundle'}
        copied = tmp_path / 'company.db'
        copied.write_bytes(archive.extractfile('iho.db').read())
    with sqlite3.connect(copied) as db:
        assert db.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        assert db.execute('SELECT title FROM actions').fetchall() == [('Algo',)]
        assert db.execute('SELECT repo FROM brain_grants').fetchall() == [('company',)]  # only grants that still mean something
    # The recovery snapshot keeps active personal brains and omits retired ones.
    backup = tmp_path / 'backup.tar.gz'
    full = export_snapshot(s, backup)
    assert 'people/removed@example.com' not in {r['name'] for r in full['repos']}
    assert private in bundle_contents(backup, tmp_path)
    restored = settings_at(tmp_path / 'restored')
    import_snapshot(restored, backup)
    assert not GitStore(restored.repos_dir).exists('people/removed@example.com')
    with pytest.raises(BackupError, match='Unknown snapshot format'):
        import_snapshot(settings_at(tmp_path / 'not-a-backup'), snap)


def test_cli_company_export_explicit_mode(tmp_path, monkeypatch):
    s = settings_at(tmp_path / 'data')
    populate(s)
    monkeypatch.setattr(cli, 'get_settings', lambda: s)
    dest = tmp_path / 'company.tar.gz'
    assert cli.main(['export', str(dest), '--company-export']) == 0
    with tarfile.open(dest) as archive:
        assert json.load(archive.extractfile('manifest.json'))['repos'] == []
