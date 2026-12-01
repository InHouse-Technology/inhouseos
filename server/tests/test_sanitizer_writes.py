"""Persistence and HTTP upload coverage without opening network sockets."""
import asyncio
import json

import pytest
from starlette.testclient import TestClient

from iho.config import Settings
from iho.gitstore import GitStore
from iho.server import create_application

REPO = "people/ana@example.com"
TOKEN = "test-token-012345678901234567890"


@pytest.fixture
def server(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, public_url="http://testserver",
                        dev_token=TOKEN, dev_user="ana@example.com", auth_mode="dev")
    with TestClient(create_application(settings)) as client:
        yield client, settings


def run(base, fn):
    return asyncio.run(fn(base))


async def call(client, name, args=None):
    response = client.post("/mcp", headers={"Authorization": f"Bearer {TOKEN}",
                            "Accept": "application/json, text/event-stream"},
                           json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                 "params": {"name": name, "arguments": args or {}}})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    text = result["content"][0]["text"]
    if result.get("isError"):
        return {"error": text.removeprefix(f"Error executing tool {name}: ")}
    return json.loads(text)


@pytest.mark.parametrize("encoding", ["text", "base64"])
def test_raw_push_append_edit_and_delete_are_sanitized(server, encoding):
    import base64

    base, settings = server
    async def go(s):
        await call(s, "brain_bootstrap")
        content = "CPF 529.982.247-25 e a@gmail.com"
        if encoding == "base64":
            content = base64.b64encode(content.encode()).decode()
        pushed = await call(s, "brain_push", {"message": "dump", "files": [
            {"path": "raw/chat/test.md", "content": content, "encoding": encoding},
            {"path": "wiki/test.md", "content": "a@gmail.com"},
        ]})
        appended = await call(s, "brain_append", {"path": "raw/chat/test.md", "text": "(11) 91234-5678", "message": "append"})
        edited = await call(s, "brain_edit", {"path": "raw/chat/test.md", "old": "CPF", "new": "4111111111111111", "message": "edit"})
        page = await call(s, "brain_read", {"path": "raw/chat/test.md"})
        wiki = await call(s, "brain_read", {"path": "wiki/test.md"})
        deleted = await call(s, "brain_push", {"message": "delete", "files": [{"path": "raw/chat/test.md", "delete": True}]})
        return pushed, appended, edited, page, wiki, deleted

    pushed, appended, edited, page, wiki, deleted = run(base, go)
    assert pushed["sanitization"]["cpf"] == pushed["sanitization"]["email-pessoal"] == 1
    assert appended["sanitization"]["telefone"] == 1
    assert edited["sanitization"]["cartao"] == 1
    assert page["content"] == "[cartao] [cpf] e [email-pessoal]\n[telefone]\n"
    assert wiki["content"] == "a@gmail.com"
    assert deleted["committed"]
    # All revisions written to the store are sanitized, not just the last snapshot.
    store = GitStore(settings.repos_dir)
    for result in (pushed, appended, edited):
        raw = store.files(REPO, result["head"])["raw/chat/test.md"].decode()
        for secret in ("529.982.247-25", "a@gmail.com", "(11) 91234-5678", "4111111111111111"):
            assert secret not in raw


def test_raw_upload_text_and_binary_rejection_are_atomic(server):
    base, settings = server
    async def link(s):
        await call(s, "brain_bootstrap")
        return await call(s, "brain_upload_link", {"message": "upload a@gmail.com"})

    uploaded = base.post(run(base, link)["url"], files=[("file", ("raw/email/x.md", b"a@gmail.com 529.982.247-25"))])
    assert uploaded.status_code == 200
    assert uploaded.json()["sanitization"]["cpf"] == 1
    store = GitStore(settings.repos_dir)
    head = store.head(REPO)
    assert store.files(REPO, head)["raw/email/x.md"] == b"[email-pessoal] [cpf]"
    for binary in (b"\xff\xfe", b"PDF\x00binary"):
        rejected = base.post(run(base, link)["url"], files=[
            ("file", ("wiki/should-not-exist.md", b"safe")),
            ("file", ("raw/file.bin", binary)),
        ])
        assert rejected.status_code == 400
        assert rejected.json()["error"]["code"] == "unsanitizable_file"
        assert store.head(REPO) == head


def test_raw_binary_push_rejected_and_wiki_binary_preserved(server):
    base, _ = server
    async def go(s):
        await call(s, "brain_bootstrap")
        file = {"path": "raw/x.bin", "content": "/w==", "encoding": "base64"}
        rejected = await call(s, "brain_push", {"message": "binary", "files": [file]})
        file["path"] = "wiki/x.bin"
        accepted = await call(s, "brain_push", {"message": "binary", "files": [file]})
        return rejected, accepted
    rejected, accepted = run(base, go)
    assert rejected["error"].startswith("unsanitizable_file")
    assert accepted["committed"]


def test_config_applies_to_all_write_paths(server):
    from iho.sanitizer import SanitizerPolicy

    base, settings = server
    settings.sanitizer = SanitizerPolicy(enabled_kinds={"email-pessoal"}, other_path_prefixes=["wiki"],
                                         extra_personal_domains={"mail.example"}, allowlisted_emails={"keep@gmail.com"})
    async def go(s):
        await call(s, "brain_bootstrap")
        await call(s, "brain_push", {"message": "policy", "files": [{"path": "raw/a.md", "content": "52998224725 a@mail.example keep@gmail.com"}]})
        await call(s, "brain_append", {"path": "wiki/a.md", "text": "a@gmail.com", "message": "policy"})
        await call(s, "brain_edit", {"path": "wiki/a.md", "old": "[email-pessoal]", "new": "a@mail.example", "message": "policy"})
        return await call(s, "brain_read", {"path": "raw/a.md"}), await call(s, "brain_upload_link", {"message": "policy"})
    raw, up = run(base, go)
    assert raw["content"] == "52998224725 [email-pessoal] keep@gmail.com"
    result = base.post(up["url"], files=[("file", ("wiki/a.md", b"a@mail.example keep@gmail.com"))])
    assert result.status_code == 200 and result.json()["sanitization"]["email-pessoal"] == 1
    store = GitStore(settings.repos_dir)
    assert store.files(REPO, store.head(REPO))["wiki/a.md"] == b"[email-pessoal] keep@gmail.com"


def test_bootstrap_and_whole_file_append_sanitization(tmp_path, monkeypatch):
    from iho.actor import Actor
    from iho.brains import Brains
    from iho.links import LinkStore

    settings = Settings(_env_file=None, data_dir=tmp_path, dev_token=TOKEN,
                        dev_user="ana@example.com", auth_mode="dev")
    store = GitStore(settings.repos_dir)
    brains = Brains(settings, store, LinkStore(settings.db_path))
    actor = Actor("ana@example.com", "test")
    monkeypatch.setattr("iho.brains.template_files", lambda: {"raw/source.md": b"a@gmail.com"})
    brains.bootstrap(actor)
    assert store.files(REPO, store.head(REPO))["raw/source.md"] == b"[email-pessoal]"
    # Simulate a legacy snapshot without bypassing the store's new guard.
    monkeypatch.setattr(brains, "_snapshot", lambda repo: (store.head(repo), {"raw/source.md": b"a@gmail.com"}))
    result = brains.append(actor, "raw/source.md", "extra", "append")
    assert result["sanitization"]["email-pessoal"] == 1
    assert store.files(REPO, store.head(REPO))["raw/source.md"] == b"[email-pessoal]\nextra\n"


def test_empty_kinds_keeps_raw_typed_and_rejects_binary(server):
    from iho.sanitizer import SanitizerPolicy

    base, settings = server
    settings.sanitizer = SanitizerPolicy(enabled_kinds=[])
    async def go(s):
        await call(s, "brain_bootstrap")
        written = await call(s, "brain_push", {"message": "policy", "files": [{"path": "raw/a.md", "content": "a@gmail.com"}]})
        rejected = await call(s, "brain_push", {"message": "policy", "files": [{"path": "raw/a.bin", "content": "/w==", "encoding": "base64"}]})
        return written, rejected
    written, rejected = run(base, go)
    assert written["committed"] and not any(written["sanitization"].values())
    assert rejected["error"].startswith("unsanitizable_file")
    store = GitStore(settings.repos_dir)
    assert store.files(REPO, store.head(REPO))["raw/a.md"] == b"a@gmail.com"


def test_search_debug_logs_do_not_contain_query_or_upload_payload(server, caplog):
    import logging

    base, _ = server
    async def go(s):
        await call(s, "brain_bootstrap")
        await call(s, "brain_search", {"query": "private query words a@gmail.com"})
        return await call(s, "brain_upload_link", {"message": "dump a@gmail.com"})
    with caplog.at_level(logging.DEBUG):
        up = run(base, go)
        response = base.post(up["url"], files=[("file", ("raw/x.md", b"529.982.247-25"))])
        assert response.status_code == 200
    assert "private query words" not in caplog.text
    assert "a@gmail.com" not in caplog.text
    assert "529.982.247-25" not in caplog.text
