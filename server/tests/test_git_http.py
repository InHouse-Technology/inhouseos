"""Git transport: in-process ASGI policy tests and a real git client over HTTP."""
import asyncio
import base64
import json
import logging
import os
import sqlite3
import subprocess

import pytest
from starlette.testclient import TestClient

from conftest import TOKEN, call, mcp_session
from iho.config import Settings
from iho.git_http import GitHTTP, _packet
from iho.git_tokens import GitTokens
from iho.gitstore import GitStore
from iho.sanitizer import SanitizerPolicy
from iho.server import create_application

EMAIL = "ana@example.com"
REPO = "people/" + EMAIL
WHO = {"author_name": "Ana", "author_email": EMAIL}


def git(*args, cwd=None, data=None, check=True):
    return subprocess.run(["git", *map(str, args)], cwd=cwd, input=data, capture_output=True, check=check,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_GLOBAL": os.devnull,
                               "GIT_CONFIG_NOSYSTEM": "1"}, timeout=30)


def tool(client, name, args=None, token=TOKEN):
    r = client.post("/mcp", headers={"Authorization": "Bearer " + token,
                    "Accept": "application/json, text/event-stream"}, json={"jsonrpc": "2.0", "id": 1,
                    "method": "tools/call", "params": {"name": name, "arguments": args or {}}})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    assert not result.get("isError"), result
    return json.loads(result["content"][0]["text"])


@pytest.fixture
def transport(tmp_path):
    s = Settings(_env_file=None, registered_agents=True, data_dir=tmp_path / "data", dev_user=EMAIL, dev_token=TOKEN,
                 admin_emails=EMAIL, public_url="http://testserver")
    app = create_application(s)
    store = GitStore(s.repos_dir)
    with TestClient(app) as client:
        tool(client, "brain_bootstrap")
        issued = tool(client, "brain_git_token")
        local = tmp_path / "local"
        git("clone", store.path(REPO), local)
        git("config", "user.name", "Ana", cwd=local)
        git("config", "user.email", EMAIL, cwd=local)
        yield client, s, store, issued, local


def change(local, path, content):
    dest = local / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    git("add", "--all", cwd=local)
    git("commit", "-qm", "local change", cwd=local)
    return git("rev-parse", "HEAD", cwd=local).stdout.strip().decode()


def push(client, local, token, old, new, ref="refs/heads/main", declared=None, caps="report-status"):
    revisions = (new + "\n" + ("^" + old + "\n" if old != "0" * 40 else "")).encode()
    pack = git("pack-objects", "--stdout", "--revs", cwd=local, data=revisions).stdout
    command = _packet(f"{old} {new} {ref}\0{caps}\n".encode()) + b"0000" + pack
    headers = {"Authorization": "Basic " + base64.b64encode(("ignored:" + token).encode()).decode(),
               "Content-Type": "application/x-git-receive-pack-request"}
    if declared:
        headers["Content-Length"] = str(declared)
    return client.post(f"/git/{EMAIL}.git/git-receive-pack", content=command, headers=headers)


def test_token_hash_expiry_scope_listing_and_revocation(transport, monkeypatch, caplog):
    client, s, _, issued, _ = transport
    caplog.set_level(logging.INFO, logger="iho.audit")
    other = tool(client, "brain_git_token", {"ttl_days": 1})
    assert other["scope"] == "git" and other["expires_at"] - other["created_at"] == 86400
    listing = tool(client, "brain_git_tokens")["items"]
    assert len(listing) == 2 and all("token" not in x and "token_hash" not in x for x in listing)
    db = sqlite3.connect(s.db_path)
    assert issued["token"] not in str(db.execute("SELECT * FROM git_tokens").fetchall())
    tokens = GitTokens(s.db_path)
    assert tokens.subject(issued["token"]) == EMAIL
    assert not tokens.revoke("someone@example.com", issued["id"])
    url = f"/git/{EMAIL}.git/info/refs?service=git-upload-pack"
    assert client.get(url, auth=("anything", issued["token"])).status_code == 200
    assert client.get(url, auth=(EMAIL, TOKEN)).status_code == 401  # OAuth/dev is not a git credential
    assert client.post("/mcp", headers={"Authorization": "Bearer " + issued["token"]}).status_code == 401
    assert tool(client, "brain_git_revoke", {"token_id": issued["id"]})["revoked"]
    assert client.get(url, auth=(EMAIL, issued["token"])).status_code == 401
    monkeypatch.setattr("iho.git_tokens.time.time", lambda: other["expires_at"])
    assert client.get(url, auth=(EMAIL, other["token"])).status_code == 401
    assert other["token"] not in caplog.text and issued["token"] not in caplog.text


def test_own_repo_and_request_time_authorization(transport):
    client, s, _, issued, _ = transport
    auth = ("ignored", issued["token"])
    for email in ("someone@example.com", "missing@example.com", "helper@agents.iho", "../company"):
        assert client.get(f"/git/{email}.git/info/refs?service=git-upload-pack", auth=auth).status_code == 404
    assert client.get(f"/git/{EMAIL}.git/HEAD", auth=auth).status_code == 404
    from iho.offboarding import Deactivations
    d = Deactivations(s.db_path)
    d.add(EMAIL, "admin@example.com", "left")
    assert client.get(f"/git/{EMAIL}.git/info/refs?service=git-upload-pack", auth=auth).status_code == 403


def test_push_publishes_and_brain_list_sees_it(transport):
    client, _, store, issued, local = transport
    old = store.head(REPO)
    new = change(local, "raw/local.md", b"already [email-pessoal]\n")
    r = push(client, local, issued["token"], old, new)
    assert r.status_code == 200, r.text
    assert b"unpack ok" in r.content and b"ok refs/heads/main" in r.content
    assert store.head(REPO) == new
    assert "raw/local.md" in str(tool(client, "brain_list"))


@pytest.mark.parametrize("content", [b"a@gmail.com", b"529.982.247-25", b"\x00binary", b"\xff"])
def test_push_rejects_raw_without_importing_objects(transport, content):
    client, _, store, issued, local = transport
    old = store.head(REPO)
    new = change(local, "raw/unsafe.md", content)
    r = push(client, local, issued["token"], old, new)
    assert r.status_code == 200 and "sanitize first" in r.text and "ng refs/heads/main" in r.text
    assert store.head(REPO) == old
    assert git(f"--git-dir={store.path(REPO)}", "cat-file", "-e", new, check=False).returncode != 0


def test_all_intermediate_commits_and_configured_paths_checked(transport):
    client, s, store, issued, local = transport
    old = store.head(REPO)
    change(local, "wiki/meeting.md", b"a@gmail.com")
    new = change(local, "wiki/meeting.md", b"[email-pessoal]")
    s.sanitizer = SanitizerPolicy(other_path_prefixes=("wiki/",))
    assert b"ng refs/heads/main" in push(client, local, issued["token"], old, new).content
    assert store.head(REPO) == old


def test_concurrent_server_write_is_not_overwritten(transport, monkeypatch):
    client, _, store, issued, local = transport
    old = store.head(REPO)
    new = change(local, "wiki/local.md", b"safe")
    original = GitHTTP.validate
    def race(self, *args):
        original(self, *args)
        store.commit(REPO, items=[("wiki/winner.md", b"winner")], message="server wins", **WHO)
    monkeypatch.setattr(GitHTTP, "validate", race)
    r = push(client, local, issued["token"], old, new)
    assert r.status_code == 200 and b"Fetch and retry" in r.content
    assert store.head(REPO) != new and store.files(REPO, store.head(REPO))["wiki/winner.md"] == b"winner"


def test_revocation_during_validation_blocks_publication(transport, monkeypatch):
    client, s, store, issued, local = transport
    old = store.head(REPO)
    new = change(local, "wiki/local.md", b"safe")
    original = GitHTTP.validate
    def revoke(self, *args):
        original(self, *args)
        GitTokens(s.db_path).revoke_for(EMAIL)
    monkeypatch.setattr(GitHTTP, "validate", revoke)
    assert push(client, local, issued["token"], old, new).status_code == 401
    assert store.head(REPO) == old


@pytest.mark.parametrize("limit", ["max_upload_bytes", "max_file_bytes", "max_files_per_upload"])
def test_push_limits_are_atomic(transport, limit):
    client, s, store, issued, local = transport
    old = store.head(REPO)
    change(local, "wiki/one.md", b"a" * 2000)
    new = change(local, "wiki/two.md", b"b" * 2000)
    if limit == "max_files_per_upload":
        git("reset", "--soft", old, cwd=local)
        git("commit", "-qm", "two files", cwd=local)
        new = git("rev-parse", "HEAD", cwd=local).stdout.strip().decode()
    setattr(s, limit, 1)
    assert push(client, local, issued["token"], old, new).status_code == 413
    assert store.head(REPO) == old


def test_other_refs_rejected(transport):
    client, _, store, issued, local = transport
    old = store.head(REPO)
    new = change(local, "wiki/local.md", b"safe")
    r = push(client, local, issued["token"], "0" * 40, new, ref="refs/heads/other")
    assert r.status_code == 200 and b"ng refs/heads/main" in r.content
    assert store.head(REPO) == old


def test_offboarding_permanently_revokes_person_and_owned_agent_tokens(transport):
    client, s, _, _, _ = transport
    tokens = GitTokens(s.db_path)
    person = tokens.create("bob@example.com")
    reg = tool(client, "agent_register", {"agent_id": "helper", "name": "Helper", "owner_email": "bob@example.com"})
    agent_bearer = client.get(reg["token_link"]).text.strip()
    agent_token = tool(client, "brain_git_token", token=agent_bearer)
    assert agent_token["email"] == "helper@agents.iho"
    result = tool(client, "person_deactivate", {"email": "bob@example.com"})
    assert result["git_tokens_revoked"] == 2
    tool(client, "person_reactivate", {"email": "bob@example.com"})
    tool(client, "agent_resume", {"agent_id": "helper"})
    assert tokens.subject(person["token"]) is None and tokens.subject(agent_token["token"]) is None


def test_agent_token_own_brain_pause_and_resume(transport):
    client, _, _, _, _ = transport
    reg = tool(client, "agent_register", {"agent_id": "helper", "name": "Helper", "owner_email": EMAIL})
    bearer = client.get(reg["token_link"]).text.strip()
    tool(client, "brain_bootstrap", token=bearer)
    issued = tool(client, "brain_git_token", token=bearer)
    url = "/git/helper@agents.iho.git/info/refs?service=git-upload-pack"
    assert client.get(url, auth=("git", issued["token"])).status_code == 200
    assert client.get(f"/git/{EMAIL}.git/info/refs?service=git-upload-pack", auth=("git", issued["token"])).status_code == 404
    tool(client, "agent_pause", {"agent_id": "helper"})
    tool(client, "agent_resume", {"agent_id": "helper"})
    assert client.get(url, auth=("git", issued["token"])).status_code == 401


def test_real_git_clone_fetch_push_over_http(server, tmp_path):
    # Uses the existing uvicorn fixture. Keep runnable outside sandboxes that deny bind() with EPERM.
    base, _ = server
    async def prepare(session):
        await call(session, "brain_bootstrap")
        return await call(session, "brain_git_token")
    issued = asyncio.run(mcp_session(base, prepare))
    credential = base64.b64encode(("git:" + issued["token"]).encode()).decode()
    config = ["-c", "credential.helper=", "-c", "http.extraHeader=Authorization: Basic " + credential]
    local = tmp_path / "clone"
    git(*config, "clone", issued["url"], local)
    git("config", "user.name", "Ana", cwd=local)
    git("config", "user.email", EMAIL, cwd=local)
    change(local, "raw/from-git.md", b"sanitized [cpf]\n")
    git(*config, "push", "origin", "main", cwd=local)
    async def inspect(session):
        listing = await call(session, "brain_list")
        await call(session, "brain_append", {"path": "wiki/remote.md", "text": "from MCP", "message": "server write"})
        return listing
    assert "raw/from-git.md" in str(asyncio.run(mcp_session(base, inspect)))
    git(*config, "pull", "--ff-only", cwd=local)
    assert (local / "wiki/remote.md").read_text() == "from MCP\n"
    change(local, "raw/rejected.md", b"a@gmail.com")
    rejected = git(*config, "push", "origin", "main", cwd=local, check=False)
    assert rejected.returncode != 0 and b"sanitize first" in rejected.stderr


def test_upload_pack_response_is_readable_by_real_git(transport, tmp_path):
    client, _, store, issued, _ = transport
    head = store.head(REPO)
    auth = ("git", issued["token"])
    discovery = client.get(f"/git/{EMAIL}.git/info/refs?service=git-upload-pack", auth=auth)
    assert discovery.status_code == 200 and head.encode() in discovery.content
    body = _packet(f"want {head}\n".encode()) + b"0000" + _packet(b"done\n")
    response = client.post(f"/git/{EMAIL}.git/git-upload-pack", auth=auth, content=body,
                           headers={"Content-Type": "application/x-git-upload-pack-request"})
    assert response.status_code == 200 and response.content.startswith(b"0008NAK\nPACK")
    destination = tmp_path / "fetched.git"
    git("init", "--bare", destination)
    git(f"--git-dir={destination}", "index-pack", "--stdin", data=response.content[8:])
    assert git(f"--git-dir={destination}", "cat-file", "-t", head).stdout == b"commit\n"


@pytest.mark.parametrize("path", ["wiki/.env", "wiki/link"])
def test_git_cannot_bypass_path_and_file_mode_rules(transport, path):
    client, _, store, issued, local = transport
    old = store.head(REPO)
    if path.endswith("link"):
        (local / path).symlink_to("../raw")
        git("add", "--all", cwd=local)
        git("commit", "-qm", "symlink", cwd=local)
        new = git("rev-parse", "HEAD", cwd=local).stdout.strip().decode()
    else:
        new = change(local, path, b"secret")
    assert b"ng refs/heads/main" in push(client, local, issued["token"], old, new).content
    assert store.head(REPO) == old


def test_merge_cannot_hide_unsafe_side_branch(transport):
    client, _, store, issued, local = transport
    old = store.head(REPO)
    git("checkout", "-qb", "side", cwd=local)
    unsafe = change(local, "raw/side.md", b"a@gmail.com")
    git("checkout", "main", cwd=local)
    change(local, "wiki/main.md", b"safe")
    git("merge", "--no-ff", "-m", "merge side", "side", cwd=local)
    new = change(local, "raw/side.md", b"[email-pessoal]")
    assert b"ng refs/heads/main" in push(client, local, issued["token"], old, new).content
    assert store.head(REPO) == old
    assert git(f"--git-dir={store.path(REPO)}", "cat-file", "-e", unsafe, check=False).returncode != 0


def test_real_send_pack_displays_sideband_sanitizer_rejection_without_socket(transport):
    client, _, store, issued, local = transport
    old = store.head(REPO)
    change(local, "raw/rejected.md", b"a@gmail.com")
    new = git("rev-parse", "HEAD", cwd=local).stdout.strip().decode()
    advertisement = client.get(f"/git/{EMAIL}.git/info/refs?service=git-receive-pack",
                               auth=("git", issued["token"])).content
    # The HTTP service preamble is consumed by remote-curl before send-pack.
    advertisement = advertisement[int(advertisement[:4], 16) + 4:]
    rejection = push(client, local, issued["token"], old, new,
                     caps="report-status side-band-64k").content
    result = git("send-pack", "--stateless-rpc", "--helper-status", "unused-remote",
                 "refs/heads/main", cwd=local, data=advertisement + rejection, check=False)
    assert result.returncode != 0
    assert b"sanitize first" in result.stdout + result.stderr
