"""Importing an existing second brain during setup-brain: upload link, preview, apply."""
from __future__ import annotations

import asyncio
import io
import os
import subprocess
import zipfile
from pathlib import Path

import httpx

from conftest import call, mcp_session
from iho.importer import adapt_page, merge_log, missing_from_index

REPO = "people/ana@example.com"
PHONE = "(11) 98765-4321"
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def run(base, fn):
    return asyncio.run(mcp_session(base, fn))


def git(cwd: Path, *args: str, date: str | None = None) -> str:
    env = {**ENV, "GIT_AUTHOR_NAME": "Ana", "GIT_AUTHOR_EMAIL": "ana@example.com",
           "GIT_COMMITTER_NAME": "brain-sync", "GIT_COMMITTER_EMAIL": "sync@example.com"}
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True).stdout.decode()


def write(root: Path, files: dict[str, str]) -> None:
    for path, text in files.items():
        f = root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)


def legacy_brain(root: Path) -> Path:
    """A small LLM-wiki style brain with three commits; raw/ has a phone number from the start."""
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    write(root, {
        "CLAUDE.md": "# Second Brain — Ana\n\nRegra pessoal: não revisa PR.\n",
        "raw/slack/2026-09-01-pedido.md": f"Ana: me liga no {PHONE}\n",
        "wiki/log.md": "---\ntitle: Log\n---\n\n## [2026-09-01] setup | primeiro sweep\n",
        "wiki/index.md": "---\ntitle: Index\nvisibility: private\n---\n\n# Index\n\n## Pessoas\n- [[people/bia]]\n",
        ".env": "TOKEN=secret\n",
        ".obsidian/app.json": "{}\n",
    })
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", f"setup: brain (contato {PHONE})", date="2026-09-01T10:00:00+00:00")
    write(root, {
        "wiki/people/bia.md": "---\ntitle: Bia\nvisibility: private\n---\n\nBia toca o CRM.\n",
        "wiki/people/ciro.md": "# Ciro\n\nCiro cuida do WMS.\n",
        "wiki/topics/saude.md": "---\ntitle: Saúde\nsensitive: true\n---\n\nPessoal.\n",
        "tracker/export.json": "{\"OL-1\": 1}\n",
    })
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "sweep: pessoas", date="2026-09-10T10:00:00+00:00")
    write(root, {"wiki/log.md": "---\ntitle: Log\n---\n\n## [2026-09-01] setup | primeiro sweep\n"
                                "## [2026-09-10] sweep | 2 pessoas\n"})
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "log", date="2026-09-11T10:00:00+00:00")
    return root


def upload(base: str, url: str, name: str, data: bytes, html: bool = False) -> httpx.Response:
    headers = {"Accept": "text/html"} if html else {}
    return httpx.post(url, files={"file": (name, data)}, headers=headers, timeout=60)


def zip_folder(root: Path, include_git: bool = True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root.parent).as_posix()
            if p.is_file() and (include_git or "/.git/" not in f"/{rel}/"):
                z.write(p, rel)
    return buf.getvalue()


def brain_git(settings, *args: str) -> str:
    path = settings.repos_dir / f"{REPO}.git"
    return subprocess.run(["git", f"--git-dir={path}", *args], env=ENV, check=True,
                          capture_output=True).stdout.decode()


# ------------------------------------------------------------------ pure helpers
def test_adapt_page_adds_frontmatter_or_visibility_and_keeps_content():
    data, change = adapt_page("wiki/people/ciro.md", b"# Ciro\n\nTexto.\n", "2026-11-06")
    assert change == "added"
    text = data.decode()
    assert text.startswith('---\ntitle: "Ciro"\ncreated: 2026-11-06\nupdated: 2026-11-06\ntags: []\n'
                           "sources: [import]\nvisibility: private\n---\n\n# Ciro\n\nTexto.\n")
    data, change = adapt_page("wiki/t.md", b"---\ntitle: T\nsensitive: true\n---\nX\n", "2026-11-06")
    assert change == "visibility" and data == b"---\ntitle: T\nsensitive: true\nvisibility: private\n---\nX\n"
    same = b"---\ntitle: T\nvisibility: private\n---\nX\n"
    assert adapt_page("wiki/t.md", same, "2026-11-06") == (same, None)


def test_index_and_log_merge():
    files = {"wiki/people/a.md": b"", "wiki/people/b.md": b"", "wiki/daily/2026-11-01.md": b"",
             "wiki/people/_TEMPLATE.md": b"", "wiki/_templates/meeting.md": b"",
             "wiki/index.md": b"", "wiki/topics/x.md": b""}
    assert missing_from_index("- [[people/a]] [[x|X]]", files) == ["wiki/people/b.md"]
    out = merge_log(b"## [2026-09-01] a\n", b"# Log\n## [2026-11-06] setup | x\n", b"# Log\n", "## [2026-11-06] import")
    assert out.decode() == "## [2026-09-01] a\n## [2026-11-06] setup | x\n## [2026-11-06] import\n"


# ------------------------------------------------------------------ end to end
def test_bundle_import_preserves_history_and_adapts(server, tmp_path):
    base, settings = server
    src = legacy_brain(tmp_path / "ana-second-brain")
    git(src, "bundle", "create", str(tmp_path / "brain.bundle"), "--all")

    async def link(s):
        return await call(s, "brain_import_link")

    got = run(base, link)
    assert got["single_use"] and "/cli/import/" in got["url"]
    page = httpx.get(got["url"])
    assert page.status_code == 200 and 'type="file"' in page.text
    staged = upload(base, got["url"], "brain.bundle", (tmp_path / "brain.bundle").read_bytes()).json()
    assert staged["source"] == "bundle" and staged["history"] is True
    assert upload(base, got["url"], "brain.bundle", b"x").status_code == 404  # single use

    async def preview(s):
        return await call(s, "brain_import_preview")

    p = run(base, preview)
    assert p["history"]["commits"] == 3 and p["history"]["first"] == "2026-09-01"
    assert p["layout"] == "kept" and p["brain"]["exists"] is False
    assert p["skipped"]["by_reason"] == {"secret": 1, "tool_file": 1}
    assert p["sensitive_pages"]["paths"] == ["wiki/topics/saude.md"]
    assert p["frontmatter"]["added"] == 1 and p["frontmatter"]["visibility_added"] == 1
    # the template's short memory comes along and goes into the index too
    assert p["index_entries_added"]["sample"] == ["wiki/memory.md", "wiki/people/ciro.md", "wiki/topics/saude.md"]
    assert p["redactions_in_final_files"]["telefone"] == 1
    assert p["outside_structure"] == ["tracker/"]

    async def apply(s):
        return await call(s, "brain_import_apply", {"import_id": p["import_id"], "exclude": ["tracker/"],
                                                     "lang": "pt"})

    done = run(base, apply)
    assert done["committed"] and done["history_commits"] == 3

    # History: same messages, authors and dates; raw/ and messages redacted in every commit; nothing excluded.
    log = brain_git(settings, "log", "--format=%s|%ae|%aI", "main").splitlines()
    assert log[0].startswith("import: second brain existente (bundle, 3 commits)|ana@example.com|")
    # Git versions spell the UTC offset either +00:00 or Z in %aI.
    log = [line.removesuffix("+00:00") + "Z" if line.endswith("+00:00") else line for line in log]
    assert log[1:] == ["log|ana@example.com|2026-09-11T10:00:00Z",
                       "sweep: pessoas|ana@example.com|2026-09-10T10:00:00Z",
                       "setup: brain (contato [telefone])|ana@example.com|2026-09-01T10:00:00Z"]
    everything = brain_git(settings, "log", "-p", "--all", "--format=%B")
    assert "98765" not in everything and "TOKEN=secret" not in everything
    assert "tracker/" not in brain_git(settings, "log", "--all", "--name-only", "--format=")
    assert ".obsidian" not in brain_git(settings, "log", "--all", "--name-only", "--format=")

    async def reads(s):
        return {p: await call(s, "brain_read", {"path": p}) for p in
                ("wiki/people/ciro.md", "wiki/topics/saude.md", "wiki/index.md", "wiki/log.md",
                 "raw/slack/2026-09-01-pedido.md", "CLAUDE.md")}

    r = {k: v["content"] if "content" in v else v for k, v in run(base, reads).items()}
    text = {k: v if isinstance(v, str) else str(v) for k, v in r.items()}
    assert "visibility: private" in text["wiki/people/ciro.md"] and "Ciro cuida do WMS." in text["wiki/people/ciro.md"]
    assert "sensitive: true" in text["wiki/topics/saude.md"]
    assert "[[people/ciro]]" in text["wiki/index.md"] and "Importado em" in text["wiki/index.md"]
    assert "## [2026-09-10] sweep | 2 pessoas" in text["wiki/log.md"] and "import | bundle: 3 commits" in text["wiki/log.md"]
    assert "[telefone]" in text["raw/slack/2026-09-01-pedido.md"]
    assert "Regra pessoal" in text["CLAUDE.md"]

    async def again(s):
        return await call(s, "brain_import_preview")

    assert "import_missing" in run(base, again)["error"]


def test_zip_with_dotgit_keeps_history_and_uncommitted_files(server, tmp_path):
    base, settings = server
    src = legacy_brain(tmp_path / "brain")
    git(src, "gc", "-q")  # packed objects and packed-refs
    write(src, {"wiki/topics/novo.md": "---\ntitle: Novo\nvisibility: private\n---\nainda sem commit\n"})
    # A hostile .git must not reach the server repo: config, hooks and alternates are ignored.
    write(src, {".git/objects/info/alternates": "/etc\n", ".git/hooks/post-checkout": "#!/bin/sh\nexit 1\n"})

    async def link(s):
        return await call(s, "brain_import_link")

    url = run(base, link)["url"]
    staged = upload(base, url, "brain.zip", zip_folder(src), html=True)
    assert staged.status_code == 200 and "Recebido" in staged.text

    async def go(s):
        p = await call(s, "brain_import_preview")
        return p, await call(s, "brain_import_apply", {"import_id": p["import_id"]})

    p, done = run(base, go)
    assert p["history"]["commits"] == 3 and done["committed"]
    assert "wiki/topics/novo.md" in brain_git(settings, "ls-tree", "-r", "--name-only", "main")
    assert len(brain_git(settings, "rev-list", "main").split()) == 4
    assert not (settings.repos_dir / f"{REPO}.git" / "objects/info/alternates").exists()


def test_import_into_existing_brain_merges_and_keeps_current_files(server, tmp_path):
    base, settings = server
    vault = tmp_path / "Vault"
    write(vault, {"Projetos/crm.md": "# CRM\n", "me/connectors.md": "outra versão\n", "Hoje.md": "nota\n"})
    data = zip_folder(vault)

    async def setup(s):
        boot = await call(s, "brain_bootstrap")
        await call(s, "brain_push", {"message": "setup", "files": [
            {"path": "wiki/me/connectors.md", "content": "| connector | status |\n"}]})
        await call(s, "brain_append", {"path": "wiki/log.md", "text": "## [2026-11-06] setup | conectores",
                                       "message": "log"})
        return boot, await call(s, "brain_import_link")

    boot, link = run(base, setup)
    assert upload(base, link["url"], "vault.zip", data).json()["history"] is False

    async def go(s):
        p = await call(s, "brain_import_preview")
        stale = await call(s, "brain_import_apply", {"import_id": p["import_id"], "base_head": boot["head"]})
        head = (await call(s, "brain_status"))["head"]
        done = await call(s, "brain_import_apply", {"import_id": p["import_id"], "base_head": head})
        return p, stale, head, done

    p, stale, head, done = run(base, go)
    assert p["layout"] == "moved_under_wiki" and p["brain"]["exists"]
    assert p["brain"]["conflicts_kept_current"] == ["wiki/me/connectors.md"]
    assert stale["committed"] is False and stale["conflict"]
    assert done["committed"] and done["history_commits"] == 0
    assert brain_git(settings, "log", "-1", "--format=%P", "main").split() == [head]
    tree = brain_git(settings, "ls-tree", "-r", "--name-only", "main").split()
    assert {"wiki/Projetos/crm.md", "wiki/Hoje.md", "BRAIN.md", "wiki/index.md"} <= set(tree)
    assert brain_git(settings, "show", "main:wiki/me/connectors.md") == "| connector | status |\n"
    log = brain_git(settings, "show", "main:wiki/log.md")
    assert "## [2026-11-06] setup | conectores" in log and "import | zip:" in log
    assert "[[Projetos/crm]]" in brain_git(settings, "show", "main:wiki/index.md")


def test_bad_uploads_are_refused(server, tmp_path):
    base, _ = server

    async def link(s):
        return await call(s, "brain_import_link")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil.md", "x")
        z.writestr("/abs.md", "x")
        z.writestr("ok/.env", "TOKEN=1")
        z.writestr("ok/nota.md", "# Nota\n")
    assert upload(base, run(base, link)["url"], "evil.zip", buf.getvalue()).json()["files"] == 1

    async def staged(s):
        return await call(s, "brain_import_preview")

    p = run(base, staged)
    assert p["skipped"]["by_reason"] == {"invalid_path": 2, "secret": 1} and p["files"]["total"] == 1
    bad = upload(base, run(base, link)["url"], "x.txt", b"hello")
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "import_format"
    assert httpx.get(f"{base}/cli/import/nope").status_code == 404
