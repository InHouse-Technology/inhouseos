"""Offboarding (LAB-63): deactivating a person cuts every way in at once, and reactivating brings them back."""
from __future__ import annotations

import asyncio
import sqlite3
from datetime import UTC, datetime, timedelta

import httpx

from conftest import TOKEN, call, mcp_session
from iho.config import Settings
from iho.offboarding import Deactivations
from test_agents import AGENT, AGENT_EMAIL, fetch, mcp_status
from test_agents import register as register_agent
from test_oauth import REDIRECT, login, oauth_server, token  # noqa: F401  (oauth_server is a fixture)

ADMIN = "ana@example.com"  # the dev user of the `server` fixture and an admin


def run(base, fn, tok=TOKEN):
    return asyncio.run(mcp_session(base, fn, tok))


def deactivate(base, email="bob@example.com", reason=None):
    async def go(s):
        return await call(s, "person_deactivate", {"email": email, **({"reason": reason} if reason else {})})
    return run(base, go)


def test_departure_retires_private_brain_and_an_old_snapshot_cannot_restore_it(tmp_path):
    from iho.agents import AgentStore
    from iho.backup import export_snapshot, import_snapshot
    from iho.gitstore import GitStore
    from iho.links import LinkStore
    from iho.offboarding import Offboarding
    from iho.tracker.service import Tracker

    s = Settings(_env_file=None, data_dir=tmp_path / "data", auth_mode="dev",
                 dev_token=TOKEN, dev_user=ADMIN)
    s.data_dir.mkdir()
    git = GitStore(s.repos_dir)
    email = "bob@example.com"
    repo = f"people/{email}"
    for name in (repo, "company"):
        git.create(name)
        git.commit(name, items=[("wiki/index.md", b"content")], message="seed",
                   base_head=None, author_name="Bob", author_email=email)
    deactivations = Deactivations(s.db_path)
    service = Offboarding(deactivations, agents=AgentStore(s.db_path, s.link_ttl_seconds),
                          links=LinkStore(s.db_path), tracker=Tracker(s.db_path), git=git)
    old = tmp_path / "old.tar.gz"
    export_snapshot(s, old)
    left = datetime.now(UTC)
    service.deactivate(email, by=ADMIN, at=left)
    assert not git.exists(repo) and git.exists("company")
    assert deactivations.is_deactivated(email)
    retired = next(service.retired.glob(f"*/{email}.git"))
    service.purge_due(left + timedelta(days=29, hours=23))
    assert retired.is_dir()

    service.reactivate(email)
    assert service.deactivate(email, by=ADMIN, at=left)["already_processed"]
    import_snapshot(s, old, force=True)
    assert not git.exists(repo) and git.exists("company")
    assert not Deactivations(s.db_path).is_deactivated(email)
    service.purge_due(left + timedelta(days=30))
    assert not retired.exists()


# ------------------------------------------------------------ standalone: the whole picture
def login_tokens(base: str, who: str) -> tuple[str, dict]:
    client_id, back, verifier = login(base, who)
    r = token(base, grant_type="authorization_code", code=back["code"], redirect_uri=REDIRECT,
              client_id=client_id, code_verifier=verifier)
    assert r.status_code == 200, r.text
    return client_id, r.json()


def tools_list_status(base: str, access: str) -> int:
    return httpx.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                      headers={"Authorization": f"Bearer {access}",
                               "Accept": "application/json, text/event-stream"}).status_code


def test_deactivate_cuts_tokens_refresh_login_links_agents_and_tracker(oauth_server, monkeypatch):
    base = oauth_server
    # ana (admin) and guest (a person who will leave); both sign in through the fake IdP
    from iho.tracker.config import settings as tracker_settings
    monkeypatch.setattr(tracker_settings, "admin_emails", "ana@example.com", raising=False)
    ana_client, ana = login_tokens(base, "ana")
    guest_client, guest = login_tokens(base, "guest")
    assert tools_list_status(base, guest["access_token"]) == 200

    async def guest_prepares(s):
        await call(s, "brain_bootstrap")
        download = await call(s, "brain_download_link")
        upload = await call(s, "brain_upload_link", {"message": "backup"})
        return download, upload

    download, upload = asyncio.run(mcp_session(base, guest_prepares, guest["access_token"]))

    async def ana_registers(s):
        return await call(s, "agent_register", {"agent_id": AGENT, "name": "Suporte Tech",
                                                "owner_email": "guest@outside.org"})
    asyncio.run(mcp_session(base, ana_registers, ana["access_token"]))

    async def as_non_admin(s):
        return await call(s, "person_deactivate", {"email": "ana@example.com"})
    assert asyncio.run(mcp_session(base, as_non_admin, guest["access_token"]))["error"].startswith("admin_only")

    async def ana_deactivates(s):
        return await call(s, "person_deactivate", {"email": "Guest@Outside.org", "reason": "left on 2026-11-01"})
    out = asyncio.run(mcp_session(base, ana_deactivates, ana["access_token"]))
    assert out["email"] == "guest@outside.org" and out["oauth_grants_revoked"] == 1
    assert out["links_revoked"] == 2 and out["agents_paused"] == [AGENT] and out["tracker"] == "inactive"
    assert (datetime.fromisoformat(out["brain_delete_at"]) -
            datetime.fromisoformat(out["deactivated_at"])) == timedelta(days=30)
    assert out["deactivated_by"] == "ana@example.com"

    # existing access token: 401 on the next /mcp call; refresh fails; the other person is unaffected
    assert tools_list_status(base, guest["access_token"]) == 401
    refreshed = token(base, grant_type="refresh_token", refresh_token=guest["refresh_token"], client_id=guest_client)
    assert refreshed.status_code == 400
    assert tools_list_status(base, ana["access_token"]) == 200

    # single-use links the person created stop working
    assert httpx.get(download["url"]).status_code == 404
    assert httpx.post(upload["url"], files={"file": ("a.md", b"x")}).status_code == 404

    async def ana_control(s):  # the same kind of link from someone still active works: the 404s above are the revocation
        await call(s, "brain_bootstrap")
        return await call(s, "brain_download_link")
    assert httpx.get(asyncio.run(mcp_session(base, ana_control, ana["access_token"]))["url"]).status_code == 200

    # new login refused in the callback, and the code never comes
    _, back, _ = login(base, "guest")
    assert back["error"] == "access_denied" and "deactivated" in back["error_description"] and "code" not in back

    # the tracker has the person inactive; the owned agent is paused (its token is dead)
    db = sqlite3.connect(tracker_db_path(base))
    assert db.execute("SELECT active FROM people WHERE email = ?", ("guest@outside.org",)).fetchone()[0] == 0
    assert db.execute("SELECT status FROM agents WHERE id = ?", (AGENT,)).fetchone()[0] == "paused"
    assert db.execute("SELECT COUNT(*) FROM oauth_tokens WHERE subject = ? AND revoked = 0",
                      ("guest@outside.org",)).fetchone()[0] == 0

    # reactivate: login works again, tracker active, the agent stays paused and is listed
    async def ana_reactivates(s):
        listed = await call(s, "person_list_deactivated")
        back_ = await call(s, "person_reactivate", {"email": "guest@outside.org"})
        again = await call(s, "person_list_deactivated")
        return listed, back_, again
    listed, back_, again = asyncio.run(mcp_session(base, ana_reactivates, ana["access_token"]))
    assert [d["email"] for d in listed["items"]] == ["guest@outside.org"] and listed["items"][0]["reason"]
    assert back_["agents_still_paused"] == [AGENT] and back_["tracker"] == "active" and again["count"] == 0
    _, fresh = login_tokens(base, "guest")
    assert tools_list_status(base, fresh["access_token"]) == 200
    assert db.execute("SELECT active FROM people WHERE email = ?", ("guest@outside.org",)).fetchone()[0] == 1
    assert tools_list_status(base, guest["access_token"]) == 401  # the old tokens stay revoked


def tracker_db_path(base: str):
    from iho.tracker import db as tracker_db
    return str(tracker_db.SessionLocal.kw["bind"].url.database)


def test_a_code_issued_before_the_deactivation_is_not_exchanged(oauth_server, monkeypatch):
    base = oauth_server
    from iho.tracker.config import settings as tracker_settings
    monkeypatch.setattr(tracker_settings, "admin_emails", "ana@example.com", raising=False)
    _, ana = login_tokens(base, "ana")
    client_id, back, verifier = login(base, "guest")  # a code in hand, not yet exchanged

    async def go(s):
        return await call(s, "person_deactivate", {"email": "guest@outside.org"})
    asyncio.run(mcp_session(base, go, ana["access_token"]))
    r = token(base, grant_type="authorization_code", code=back["code"], redirect_uri=REDIRECT,
              client_id=client_id, code_verifier=verifier)
    assert r.status_code == 400


# ------------------------------------------------------------ dev mode (the `server` fixture)
def test_dev_mode_deactivation_is_durable_and_refuses_the_dev_user(server):
    base, settings = server
    tool_out = deactivate(base, "bob@example.com", "left")
    assert tool_out["oauth_grants_revoked"] == 0 and tool_out["agents_paused"] == []
    db = sqlite3.connect(settings.db_path)
    assert db.execute("SELECT deactivated_by, reason FROM deactivations WHERE email = 'bob@example.com'").fetchone() == (
        "ana@example.com", "left")
    assert db.execute("SELECT active FROM people WHERE email = 'bob@example.com'").fetchone()[0] == 0
    # idempotent: the original record is kept
    again = deactivate(base, "bob@example.com", "other reason")
    assert again["already_deactivated"] is True and again["reason"] == "left"
    # durable: a fresh store on the same file still knows
    assert Deactivations(settings.db_path).is_deactivated("BOB@example.com")


def test_cannot_deactivate_yourself_an_agent_or_a_non_email(server):
    base, _ = server

    async def go(s):
        return (await call(s, "person_deactivate", {"email": ADMIN}),
                await call(s, "person_deactivate", {"email": AGENT_EMAIL}),
                await call(s, "person_deactivate", {"email": "nobody"}))
    me, agent, bad = run(base, go)
    assert me["error"].startswith("cannot_deactivate_self")
    assert agent["error"].startswith("not_a_person") and bad["error"].startswith("invalid_email")
    assert mcp_status(base, TOKEN) == 200


def test_deactivated_dev_user_is_refused(tmp_path):
    from conftest import USER
    from iho.server import create_application
    from starlette.testclient import TestClient

    settings = Settings(_env_file=None, registered_agents=True, data_dir=tmp_path / "data", auth_mode="dev", dev_token=TOKEN,
                        dev_user="carl@example.com", admin_emails=USER)
    app = create_application(settings)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json, text/event-stream"}
    with TestClient(app) as client:
        assert client.post("/mcp", json=body, headers=headers).status_code == 200
        Deactivations(settings.db_path).add("carl@example.com", USER, "left")
        assert client.post("/mcp", json=body, headers=headers).status_code == 401


def test_non_admin_is_refused_and_an_agent_cannot_deactivate(server):
    base, _ = server
    _, agent_token = register_agent(base)

    async def go(s):
        return (await call(s, "person_deactivate", {"email": "bob@example.com"}),
                await call(s, "person_reactivate", {"email": "bob@example.com"}),
                await call(s, "person_list_deactivated"))
    for result in run(base, go, agent_token):
        assert result["error"].startswith("agent_not_allowed")


def test_owned_agents_are_paused_and_cannot_be_resumed_or_created_while_the_owner_is_out(server):
    base, _ = server
    _, agent_token = register_agent(base)  # owner: ana@example.com is also the admin; use another owner below

    async def register_other(s):
        return await call(s, "agent_register", {"agent_id": "dores", "name": "Dores", "owner_email": "bob@example.com"})
    other = run(base, register_other)
    other_token = fetch(other["token_link"]).text.strip()
    assert mcp_status(base, other_token) == 200

    out = deactivate(base, "bob@example.com")
    assert out["agents_paused"] == ["dores"]
    assert mcp_status(base, other_token) == 401 and mcp_status(base, agent_token) == 200  # only bob's agent

    async def while_out(s):
        return (await call(s, "agent_resume", {"agent_id": "dores"}),
                await call(s, "agent_register", {"agent_id": "novo", "name": "Novo", "owner_email": "bob@example.com"}))
    resume, new = run(base, while_out)
    assert resume["error"].startswith("owner_deactivated") and new["error"].startswith("owner_deactivated")

    async def back(s):
        reactivated = await call(s, "person_reactivate", {"email": "bob@example.com"})
        resumed = await call(s, "agent_resume", {"agent_id": "dores"})
        return reactivated, resumed
    reactivated, resumed = run(base, back)
    assert reactivated["agents_still_paused"] == ["dores"] and resumed["status"] == "active"
    assert mcp_status(base, other_token) == 200
