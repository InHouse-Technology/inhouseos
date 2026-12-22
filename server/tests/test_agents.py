"""Agents as collaborators (iha): own token, brain and queue; read by the owner; never decide."""
from __future__ import annotations

import asyncio
import sqlite3

import httpx

from conftest import call, mcp_session
from iho.agents import AgentStore

AGENT = "suporte-tech"
AGENT_EMAIL = "suporte-tech@agents.iho"


def run(base, fn, token=None):
    return asyncio.run(mcp_session(base, fn) if token is None else mcp_session(base, fn, token))


def fetch(link: str) -> httpx.Response:
    return httpx.get(link)


def register(base) -> tuple[dict, str]:
    async def go(s):
        return await call(s, "agent_register", {"agent_id": AGENT, "name": "Suporte Tech",
                                                "owner_email": "ana@example.com", "description": "Bugs de cliente"})
    reg = run(base, go)
    token = fetch(reg["token_link"]).text.strip()
    return reg, token


def mcp_status(base: str, token: str) -> int:
    body = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}
    r = httpx.post(f"{base}/mcp", json=body, headers={"Authorization": f"Bearer {token}",
                                                      "Accept": "application/json, text/event-stream"})
    return r.status_code


def test_register_gives_a_token_once_through_a_link(server):
    base, _ = server
    reg, token = register(base)
    assert reg["agent"]["email"] == AGENT_EMAIL and reg["agent"]["owner"] == "ana@example.com"
    assert token.startswith("iha_") and token not in str(reg)
    assert fetch(reg["token_link"]).status_code == 404  # single use

    async def again(s):
        return await call(s, "agent_register", {"agent_id": AGENT, "name": "Outro", "owner_email": "ana@example.com"})
    assert run(base, again)["error"].startswith("agent_exists")


def test_agent_has_own_queue_and_brain_and_never_decides(server):
    base, settings = server
    _, token = register(base)

    async def owner_delegates(s):
        return await call(s, "tracker_create_action", {"waiting_on_email": AGENT_EMAIL,
                                                       "done_definition": "Causa do bug documentada.",
                                                       "context_links": [{"url": "wiki/frete.md"}],
                                                       "title": "Investigar o bug do frete da loja X"})
    delegated = run(base, owner_delegates)

    async def as_agent(s):
        me = await call(s, "iho_whoami")
        queue = (await s.call_tool("os_show_queue", {})).structuredContent
        boot = await call(s, "brain_bootstrap")
        wrote = await call(s, "brain_append", {"path": "wiki/log.md", "text": "## [2026-11-01] bug do frete",
                                               "message": "log: bug do frete"})
        asked = await call(s, "tracker_create_action", {"waiting_on_email": "ana@example.com",
                                                        "title": "Aprovar o PR do fix do frete"})
        decide = await call(s, "tracker_decide", {"decision_id": 1, "outcome": "x"})
        approve = await call(s, "os_request_approval", {"summary": "Abrir PR"})
        answer = await call(s, "os_decide_approval", {"approval_id": 1, "decision": "approved", "nonce": "x"})
        register_ = await call(s, "agent_register", {"agent_id": "outro", "name": "Outro", "owner_email": "ana@example.com"})
        peek = await call(s, "brain_read", {"path": "wiki/log.md", "agent": AGENT})
        mine = await call(s, "agent_list")
        return me, queue, boot, wrote, asked, decide, approve, answer, register_, peek, mine

    me, queue, boot, wrote, asked, decide, approve, answer, register_, peek, mine = run(base, as_agent, token)
    assert me["kind"] == "agent" and me["owner"] == "ana@example.com" and me["email"] == AGENT_EMAIL
    assert [a["id"] for a in queue["on_you"]] == [delegated["id"]]
    assert queue["on_you"][0]["done_definition"] == "Causa do bug documentada."
    assert queue["on_you"][0]["context_links"][0]["url"] == "wiki/frete.md"
    assert boot["repo"] == f"agents/{AGENT}" and wrote["head"]
    assert asked["status"] == "open"
    assert decide["error"].startswith("agent_cannot_decide")
    assert approve["error"].startswith("agent_not_allowed") and answer["error"].startswith("agent_not_allowed")
    assert register_["error"].startswith("agent_not_allowed") and peek["error"].startswith("agent_not_allowed")
    assert [a["id"] for a in mine["items"]] == [AGENT]

    async def owner_reads(s):
        log = await call(s, "brain_read", {"path": "wiki/log.md", "agent": AGENT})
        hits = await call(s, "brain_search", {"query": "frete", "agent": AGENT})
        waiting = (await s.call_tool("os_show_queue", {})).structuredContent
        return log, hits, waiting

    log, hits, waiting = run(base, owner_reads)
    assert "bug do frete" in str(log) and "frete" in str(hits)
    assert "Aprovar o PR do fix do frete" in [a["title"] for a in waiting["on_you"]]

    db = sqlite3.connect(settings.db_path)
    name, exempt = db.execute("SELECT name, adoption_exempt FROM people WHERE email = ?", (AGENT_EMAIL,)).fetchone()
    manager, source = db.execute("SELECT manager_email, source FROM org_people WHERE email = ?", (AGENT_EMAIL,)).fetchone()
    requester = db.execute("SELECT p.email FROM actions a JOIN people p ON p.id = a.requester_id WHERE a.id = ?",
                           (asked["id"],)).fetchone()[0]
    assert name == "Suporte Tech (agente de ana@example.com)" and exempt == 1
    assert (manager, source) == ("ana@example.com", "iha")
    assert requester == AGENT_EMAIL


def test_pause_revokes_and_rotate_replaces_the_token(server):
    base, _ = server
    _, token = register(base)
    assert mcp_status(base, token) == 200

    async def pause(s):
        return await call(s, "agent_pause", {"agent_id": AGENT})
    assert run(base, pause)["status"] == "paused"
    assert mcp_status(base, token) == 401

    async def resume_and_rotate(s):
        await call(s, "agent_resume", {"agent_id": AGENT})
        return await call(s, "agent_rotate_token", {"agent_id": AGENT})
    rotated = run(base, resume_and_rotate)
    new = fetch(rotated["token_link"]).text.strip()
    assert mcp_status(base, token) == 401 and mcp_status(base, new) == 200
    assert mcp_status(base, "iha_guessed") == 401


def test_store_keeps_only_hashes_and_ids_are_checked(tmp_path):
    store = AgentStore(tmp_path / "iho.db")
    agent, link = store.register(agent_id="dores", name="Dores", owner_email="Ana@Example.com",
                                 description=None, created_by="ana@example.com")
    _, token = store.reveal(link)
    raw = (tmp_path / "iho.db").read_bytes()
    assert token.encode() not in raw and store.access_token(token).subject == "dores@agents.iho"
    assert agent.owner_email == "ana@example.com"
    for bad in ("X", "1abc", "a b", "agente-"):
        try:
            store.register(agent_id=bad, name="x", owner_email="ana@example.com", description=None, created_by="a")
        except Exception as exc:  # noqa: BLE001
            assert getattr(exc, "code", "") == "invalid_agent_id"
        else:
            raise AssertionError(f"accepted id {bad!r}")
    try:
        store.register(agent_id="eco", name="x", owner_email="dores@agents.iho", description=None, created_by="a")
    except Exception as exc:  # noqa: BLE001
        assert getattr(exc, "code", "") == "invalid_owner"
    else:
        raise AssertionError("an agent owned an agent")


def test_standalone_login_accepts_agent_tokens(tmp_path):
    from iho.config import Settings
    from iho.oauth import OAuthProvider

    settings = Settings(_env_file=None, registered_agents=True, data_dir=tmp_path, auth_mode="standalone", oidc_client_id="c",
                        oidc_client_secret="s", allowed_domains="example.com")
    store = AgentStore(tmp_path / "iho.db")
    _, link = store.register(agent_id="dores", name="Dores", owner_email="ana@example.com", description=None,
                             created_by="ana@example.com")
    _, token = store.reveal(link)
    provider = OAuthProvider(settings, tmp_path / "iho.db")
    provider.agents = store
    loaded = asyncio.run(provider.load_access_token(token))
    assert loaded.subject == "dores@agents.iho" and loaded.client_id == "agent:dores"
    store.set_status("dores", "paused")
    assert asyncio.run(provider.load_access_token(token)) is None


def test_a_person_login_cannot_carry_the_agent_domain(monkeypatch):
    import pytest
    from mcp.server.auth.provider import AccessToken
    from mcp.server.fastmcp.exceptions import ToolError

    import iho.actor as actor_mod

    forged = AccessToken(token="t", client_id="claude", scopes=[], subject="suporte-tech@agents.iho")
    monkeypatch.setattr(actor_mod, "get_access_token", lambda: forged)
    with pytest.raises(ToolError):
        actor_mod.current_actor()


def test_registered_agent_tools_are_off_unless_the_instance_turns_them_on(tmp_path):
    from iho.config import Settings
    from iho.server import create_application

    names = ("agent_register", "agent_list", "agent_pause", "agent_resume", "agent_rotate_token")

    def served(folder, **flag):
        settings = Settings(_env_file=None, data_dir=tmp_path / folder, auth_mode="dev", dev_token="x" * 24,
                            dev_user="admin@example.com", admin_emails="admin@example.com", **flag)
        app = create_application(settings)
        return {tool.name for tool in asyncio.run(app.state.mcp.list_tools())}

    off, on = served("off", personal_agents=True), served("on", registered_agents=True)
    assert not off & set(names) and "personal_agent_list" in off
    assert set(names) <= on


def test_revoke_all_ends_every_token_for_good(tmp_path):
    store = AgentStore(tmp_path / "iho.db")
    tokens = {}
    for agent_id in ("dores", "suporte"):
        _, link = store.register(agent_id=agent_id, name=agent_id, owner_email="ana@example.com", description=None,
                                 created_by="ana@example.com")
        tokens[agent_id] = store.reveal(link)[1]
    store.set_status("suporte", "paused")
    _, pending = store.register(agent_id="eco", name="Eco", owner_email="ana@example.com", description=None,
                                created_by="ana@example.com")

    revoked = store.revoke_all()
    assert [a.id for a in revoked] == ["dores", "eco", "suporte"]
    assert all(a.status == "paused" for a in store.list())
    assert store.reveal(pending) is None  # unrevealed links go too
    store.set_status("suporte", "active")
    assert all(store.access_token(t) is None for t in tokens.values())  # resume does not bring a token back
    assert store.revoke_all() == []  # idempotent

    fresh = store.reveal(store.rotate("suporte"))[1]
    assert store.access_token(fresh).subject == "suporte@agents.iho"


def test_with_registered_agents_off_old_tokens_are_refused_and_revoked(tmp_path):
    from iho.config import Settings
    from iho.server import create_application

    store = AgentStore(tmp_path / "iho.db")
    _, link = store.register(agent_id="dores", name="Dores", owner_email="ana@example.com", description=None,
                             created_by="ana@example.com")
    token = store.reveal(link)[1]
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24,
                        dev_user="admin@example.com", admin_emails="admin@example.com")
    create_application(settings)

    assert store.get("dores").status == "paused" and store.access_token(token) is None
    store.set_status("dores", "active")
    assert store.access_token(token) is None


def test_without_a_store_the_verifier_refuses_every_agent_token(tmp_path):
    from mcp.server.auth.provider import AccessToken

    from iho.agents import AgentTokenVerifier

    class People:
        async def verify_token(self, token):
            return AccessToken(token=token, client_id="claude", scopes=[], subject="ana@example.com")

    store = AgentStore(tmp_path / "iho.db")
    _, link = store.register(agent_id="dores", name="Dores", owner_email="ana@example.com", description=None,
                             created_by="ana@example.com")
    token = store.reveal(link)[1]
    assert asyncio.run(AgentTokenVerifier(store, People()).verify_token(token)).subject == "dores@agents.iho"
    off = AgentTokenVerifier(None, People())
    assert asyncio.run(off.verify_token(token)) is None
    assert asyncio.run(off.verify_token("person-token")).subject == "ana@example.com"
