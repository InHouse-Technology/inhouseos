"""Personal-agent ownership at the company write boundary and the in-process MCP tools."""
from __future__ import annotations

import json

import pytest
import yaml
from mcp.server.auth.provider import AccessToken, TokenVerifier
from starlette.testclient import TestClient

from iho.actor import Actor
from iho.brains import Brains
from iho.config import Settings
from iho.errors import IhoError
from iho.gitstore import GitStore
from iho.links import LinkStore
from iho.personal_agents import PersonalAgents, parse
from iho.server import create_application

OWNER = "owner@example.com"
ADMIN = "admin@example.com"
OTHER = "other@example.com"
WRITER = "writer@example.com"
REF = f"{OWNER}/weekly-report"
PATH = f"personal-agents/{REF}.md"
META = {"name": "Weekly report", "description": "Summarizes the week's work.",
        "inputs": [{"name": "week", "description": "Week to summarize."}],
        "tools": ["brain_search"], "limits": "Only the owner's accessible work.",
        "approval": "Owner reviews before sharing."}
BODY = "# Report\n\nCollect the week's work and draft a report.\n"


def definition(meta=None):
    return "---\n" + yaml.safe_dump(META if meta is None else meta) + "---\n\n" + BODY


class People(TokenVerifier):
    async def verify_token(self, token):
        email = {"owner": OWNER, "admin": ADMIN, "other": OTHER, "writer": WRITER,
                 "outsider": "outsider@elsewhere.com"}.get(token)
        return AccessToken(token=token, subject=email, client_id="test", scopes=[]) if email else None


class API:
    def __init__(self, client):
        self.client = client

    def call(self, role, tool, **args):
        response = self.client.post("/mcp", headers={"Authorization": f"Bearer {role}",
            "Accept": "application/json, text/event-stream"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": args}})
        assert response.status_code == 200, response.text
        result = response.json()["result"]
        if result.get("isError"):
            return {"error": result["content"][0]["text"].split(f"Error executing tool {tool}: ")[-1]}
        return json.loads(result["content"][0]["text"])


@pytest.fixture
def app(tmp_path):
    settings = Settings(_env_file=None, registered_agents=True, personal_agents=True, data_dir=tmp_path,
                        auth_mode="dev", dev_token="x" * 24,
                        dev_user=ADMIN, admin_emails=ADMIN, allowed_domains="example.com",
                        write_grant_paths="wiki/**/*.md,!personal-agents/**", write_grant_deletes=False)
    application = create_application(settings, token_verifier=People())
    brains = Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))
    with TestClient(application) as client:
        api = API(client)
        assert api.call("admin", "brain_bootstrap", brain="company")["created"]
        assert api.call("admin", "brain_grant", brain="company", kind="person", subject=WRITER,
                        access="write")["changed"]
        yield api, brains, PersonalAgents(brains)


def test_owner_publishes_lists_gets_updates_and_removes_without_a_grant(app):
    api, brains, book = app
    assert not brains.access.can_write(Actor(OWNER, "test"), "company")
    assert not book.exists(REF)
    saved = api.call("owner", "personal_agent_save", slug="weekly-report", text=definition())
    assert saved["committed"]
    assert book.exists(REF)
    listed = api.call("other", "personal_agent_list")
    assert listed == {"head": saved["head"], "warnings": [], "agents": [{
        "owner_email": OWNER, "slug": "weekly-report", "ref": REF, "name": META["name"],
        "description": META["description"], "inputs": [{**META["inputs"][0], "required": False}], "path": PATH}]}
    assert api.call("other", "personal_agent_list", owner_email=OTHER)["agents"] == []
    assert api.call("other", "personal_agent_list", owner_email=OWNER.upper())["agents"] == listed["agents"]
    got = api.call("other", "personal_agent_get", ref=REF)
    assert got == {**META, **listed["agents"][0], "text": BODY, "head": saved["head"]}
    updated = api.call("owner", "personal_agent_save", slug="weekly-report",
                       text=definition({**META, "owner": OWNER, "name": "New report"}), base_head=saved["head"])
    assert updated["committed"]
    assert api.call("other", "personal_agent_get", ref=REF)["name"] == "New report"
    conflict = api.call("owner", "personal_agent_save", slug="weekly-report", text=definition(),
                        base_head=saved["head"])
    assert conflict["conflict"] and not conflict["committed"]
    assert api.call("owner", "personal_agent_remove", ref=REF)["committed"]
    assert not book.exists(REF)
    assert api.call("other", "personal_agent_list")["agents"] == []


@pytest.mark.parametrize("role", ["other", "admin", "writer"])
@pytest.mark.parametrize("existing", [False, True])
def test_nobody_else_can_publish_or_change_even_admins_and_writers(app, role, existing):
    api, brains, _ = app
    if existing:
        assert api.call("owner", "personal_agent_save", slug="weekly-report", text=definition())["committed"]
    head = brains.git.head("company")
    denied = api.call(role, "brain_push", brain="company", message="change agent", files=[
        {"path": PATH, "content": definition({**META, "name": "Changed"})}])
    assert denied["error"].startswith("personal_agent_owner_only:")
    assert brains.git.head("company") == head


def test_deletion_is_owner_or_admin_only(app):
    api, _, book = app
    api.call("owner", "personal_agent_save", slug="weekly-report", text=definition())
    for role in ("other", "writer"):
        assert api.call(role, "personal_agent_remove", ref=REF)["error"].startswith("personal_agent_owner_only:")
        assert api.call(role, "brain_push", brain="company", message="delete agent", files=[
            {"path": PATH, "delete": True}])["error"].startswith("personal_agent_owner_only:")
    assert api.call("admin", "personal_agent_remove", ref=REF)["committed"]
    assert not book.exists(REF)


def test_owner_push_and_writer_folder_ignore_only_their_own_grant_rules(app):
    api, brains, _ = app
    for role, email in (("owner", OWNER), ("writer", WRITER)):
        path = f"personal-agents/{email}/weekly-report.md"
        assert api.call(role, "brain_push", brain="company", message="publish agent", files=[
            {"path": path, "content": definition()}])["committed"]
        head = brains.git.head("company")
        denied = api.call(role, "brain_push", brain="company", message="mixed batch", files=[
            {"path": path, "content": definition({**META, "name": "Changed"})},
            {"path": "blocked/report.md", "content": "Blocked"}])
        assert "error" in denied
        assert brains.git.head("company") == head
        assert api.call(role, "brain_push", brain="company", message="delete own agent", files=[
            {"path": path, "delete": True}])["committed"]
    assert api.call("writer", "brain_push", brain="company", message="ordinary allowed", files=[
        {"path": "wiki/allowed.md", "content": "Allowed"}])["committed"]
    assert api.call("writer", "brain_push", brain="company", message="ordinary delete", files=[
        {"path": "wiki/allowed.md", "delete": True}])["error"].startswith("forbidden_delete:")


def test_upload_uses_the_same_owner_and_validation_rules(app):
    api, brains, _ = app
    for role, path, text, status, code in (
        ("admin", PATH, definition(), 403, "personal_agent_owner_only"),
        ("writer", PATH, definition(), 403, "personal_agent_owner_only"),
        ("writer", f"personal-agents/{WRITER}/report.md", "no frontmatter", 400, "invalid_personal_agent"),
        ("writer", f"personal-agents/{WRITER}/report.md", definition(), 200, None),
    ):
        head = brains.git.head("company")
        link = api.call(role, "brain_upload_link", brain="company", message="upload agent")
        response = api.client.post(link["url"], files=[("file", (path, text.encode()))])
        assert response.status_code == status, response.text
        if code:
            assert response.json()["error"]["code"] == code
            assert brains.git.head("company") == head
        else:
            assert response.json()["committed"]


@pytest.mark.parametrize("key", META)
def test_missing_required_frontmatter_is_refused(app, key):
    api, _, _ = app
    meta = {k: v for k, v in META.items() if k != key}
    result = api.call("owner", "personal_agent_save", slug="weekly-report", text=definition(meta))
    assert result["error"].startswith("invalid_personal_agent:") and key in result["error"]


@pytest.mark.parametrize("change", [
    {"unknown": "value"}, {"owner": OTHER}, {"owner": OWNER.upper()}, {"name": 12}, {"name": "x"},
    {"name": "x" * 81}, {"description": "x" * 301}, {"description": "two\nlines"},
    {"description": "trailing\n"}, {"description": False}, {"inputs": {}},
    {"inputs": [{"name": "bad-name", "description": "Input"}]},
    {"inputs": [{"name": "week", "description": "Input", "required": "yes"}]},
    {"inputs": [{"name": "week", "description": " "}]},
    {"inputs": [{"name": "week", "description": "Input", "extra": True}]},
    {"inputs": [META["inputs"][0], META["inputs"][0]]}, {"tools": []}, {"tools": [" "]},
    {"tools": [12]}, {"limits": " "}, {"approval": False},
])
def test_invalid_frontmatter_is_refused(app, change):
    api, brains, _ = app
    head = brains.git.head("company")
    result = api.call("owner", "personal_agent_save", slug="weekly-report", text=definition({**META, **change}))
    assert result["error"].startswith("invalid_personal_agent:")
    assert brains.git.head("company") == head


@pytest.mark.parametrize("text", ["# No frontmatter", "---\nname: Unclosed", "---\n[]\n---\nBody",
    definition().replace("name: Weekly report", "name: Weekly report\nname: Duplicate"),
    definition().replace("description: Week to summarize.", "description: Week to summarize.\n  description: Duplicate"),
    definition().split("---\n\n")[0] + "---\n\n"])
def test_missing_body_malformed_yaml_and_duplicate_keys_are_refused(app, text):
    api, _, _ = app
    assert api.call("owner", "personal_agent_save", slug="weekly-report", text=text)["error"].startswith(
        "invalid_personal_agent:")


@pytest.mark.parametrize("path", ["personal-agents", "personal-agents/readme.md",
    f"personal-agents/{OWNER}/extra/report.md", f"personal-agents/{OWNER}/report.txt",
    f"personal-agents/{OWNER}/Report.md", f"personal-agents/{OWNER}/1report.md",
    f"personal-agents/{OWNER}/bad_name.md", f"personal-agents/{OWNER}/{'a' * 65}.md",
    f"personal-agents/{OWNER.upper()}/report.md", "personal-agents/not-email/report.md"])
def test_bad_reserved_path_shapes_are_refused_even_for_admins(app, path):
    api, _, _ = app
    result = api.call("admin", "brain_push", brain="company", message="invalid shape", files=[
        {"path": path, "content": definition()}])
    assert result["error"].startswith("invalid_personal_agent:")


def test_invalid_history_is_hidden_and_warns_only_owner_and_admin(app, monkeypatch):
    api, brains, book = app
    brains.git.commit("company", message="legacy definitions", author_name="Legacy", author_email=ADMIN,
        items=[(PATH, b"invalid"), (f"personal-agents/{OTHER}/broken.md", b"invalid"),
               (f"personal-agents/{OWNER}/extra/report.md", b"invalid"),
               ("personal-agents/readme.md", b"invalid")])
    assert not book.exists(REF)
    assert not book.exists("../bad")
    cached = book._catalog()
    monkeypatch.setattr(book.brains.git, "files", lambda *args, **kwargs: pytest.fail("Reparsed the same head"))
    assert book._catalog() is cached
    for role, paths in (("owner", [PATH, f"personal-agents/{OWNER}/extra/report.md"]),
                        ("other", [f"personal-agents/{OTHER}/broken.md"]), ("writer", [])):
        listed = api.call(role, "personal_agent_list")
        assert listed["agents"] == []
        assert sorted(w["path"] for w in listed["warnings"]) == sorted(paths)
    assert len(api.call("admin", "personal_agent_list")["warnings"]) == 4
    missing = api.call("other", "personal_agent_get", ref=f"{OWNER}/missing")
    assert api.call("other", "personal_agent_get", ref=REF) == missing
    assert api.call("admin", "personal_agent_remove", ref=REF)["committed"]


def test_registered_agents_outsiders_and_deactivated_owners_cannot_write(app):
    api, brains, _ = app
    agent, link = brains.access.agents.register(agent_id="reporter", name="Reporter", owner_email=OWNER,
                                               description=None, created_by=ADMIN)
    actor = Actor(agent.email, "agent:reporter")
    book = PersonalAgents(brains)
    _, token = brains.access.agents.reveal(link)
    assert api.call(token, "personal_agent_save", slug="report", text=definition())["error"].startswith(
        "personal_agent_owner_only:")
    for path in (PATH, f"personal-agents/{agent.email}/report.md"):
        with pytest.raises(IhoError) as exc:
            brains.commit(actor, brain="company", message="agent write", base_head=None,
                          items=[(path, definition().encode())])
        assert exc.value.status == 403 and exc.value.code == "personal_agent_owner_only"
    with pytest.raises(IhoError, match="active human owner"):
        book.save(actor, "report", definition())
    assert api.call("outsider", "personal_agent_save", slug="report", text=definition())["error"].startswith(
        "personal_agent_owner_only:")
    brains.access.deactivations.add(OWNER, ADMIN, "Deactivated")
    with pytest.raises(IhoError) as exc:
        book.save(Actor(OWNER, "test"), "report", definition())
    assert exc.value.code == "personal_agent_owner_only"


def test_validation_limits_and_empty_inputs(app):
    api, brains, book = app
    data = definition({**META, "inputs": []}).encode()
    assert parse(PATH, data, len(data))["inputs"] == []
    for content, limit in ((data, len(data) - 1), (b"\xff", 1000)):
        with pytest.raises(IhoError) as exc:
            parse(PATH, content, limit)
        assert exc.value.code == "invalid_personal_agent" and exc.value.status == 400
    brains.s.max_file_bytes = len(data) - 1
    with pytest.raises(IhoError) as exc:
        book.save(Actor(OWNER, "test"), "weekly-report", data.decode())
    assert exc.value.code == "invalid_personal_agent"
    assert api.call("owner", "brain_push", brain="company", message="oversized definition", files=[
        {"path": PATH, "content": data.decode()}])["error"].startswith("invalid_personal_agent:")


def test_tracker_action_asks_for_a_published_agent_only(app):
    api, _, _ = app
    assert api.call("owner", "personal_agent_save", slug="weekly-report", text=definition())["committed"]
    asked = api.call("writer", "tracker_create_action", waiting_on_email=OWNER, title="Report for week 45",
                     personal_agent=REF, done_definition="Report delivered.")
    assert asked["personal_agent"] == REF
    listed = api.call("owner", "tracker_list_actions", personal_agent=True)
    assert [a["id"] for a in listed["items"]] == [asked["id"]]
    assert api.call("writer", "tracker_create_action", waiting_on_email=OWNER, title="Another request",
                    personal_agent=f"{OWNER}/missing")["error"].startswith("unknown_personal_agent:")


# ---------------------------------------------------------------- the Agents plan (IHO_PERSONAL_AGENTS)
NAMES = {"personal_agent_list", "personal_agent_get", "personal_agent_save", "personal_agent_remove",
         "personal_agent_usage"}


def plan_app(tmp_path, on):
    settings = Settings(_env_file=None, personal_agents=on, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24,
                        dev_user=ADMIN, admin_emails=ADMIN, allowed_domains="example.com")
    return create_application(settings, token_verifier=People())


def test_tools_and_instructions_follow_the_plan(tmp_path):
    import asyncio

    for on in (False, True):
        app = plan_app(tmp_path / str(on), on)
        served = {tool.name for tool in asyncio.run(app.state.mcp.list_tools())}
        assert (NAMES <= served) if on else not (NAMES & served)
        assert "personal_agent_list" not in app.state.mcp.instructions
        assert "os_get_compass" in app.state.mcp.instructions
        # the personal agents rituals (plan: agents) are served only on the plan
        listed = {x["name"] for x in app.state.mcp.skillbook.list()["skills"]}
        assert ({"meus-agentes", "novo-agente"} <= listed) if on else not ({"meus-agentes", "novo-agente"} & listed)
        assert ("meus-agentes" in app.state.mcp.instructions) is on
        assert ("my-agents" in app.state.mcp.skillbook.prompt_names()) is on


def test_off_the_plan_writes_are_refused_and_definitions_stay(tmp_path):
    with TestClient(plan_app(tmp_path, True)) as client:
        api = API(client)
        api.call("admin", "brain_bootstrap", brain="company")
        head = api.call("owner", "personal_agent_save", slug="weekly-report", text=definition())["head"]
    with TestClient(plan_app(tmp_path, False)) as client:
        api = API(client)
        assert "error" in api.call("owner", "personal_agent_list")  # not served
        refused = "personal_agents_unavailable"
        for role, files in (("owner", [{"path": PATH, "content": definition()}]),
                            ("owner", [{"path": f"personal-agents/{OWNER}/new-one.md", "content": definition()}]),
                            ("admin", [{"path": PATH, "delete": True}])):
            answer = api.call(role, "brain_push", brain="company", message="try", files=files, base_head=head)
            assert answer["error"].startswith(refused), answer
        link = api.call("admin", "brain_upload_link", brain="company", message="upload")
        upload = client.post(link["url"], files=[("file", (PATH, definition().encode()))])
        assert upload.status_code == 403 and upload.json()["error"]["code"] == refused
        # the rest of the company brain still takes writes, and the definition is untouched
        ok = api.call("admin", "brain_push", brain="company", message="still writable",
                      files=[{"path": "wiki/ok.md", "content": "ok"}])
        assert ok.get("committed"), ok
        read = api.call("owner", "brain_read", brain="company", path=PATH)
        assert "Weekly report" in json.dumps(read), read
        action = api.call("other", "tracker_create_action", waiting_on_email=OWNER, title="Report for week 12",
                          personal_agent=REF, done_definition="Report delivered.")
        assert action["error"].startswith(refused), action


def test_usage_counts_tracker_requests_admins_see_all_owners_their_own(tmp_path):
    with TestClient(plan_app(tmp_path, True)) as client:
        api = API(client)
        api.call("admin", "brain_bootstrap", brain="company")
        api.call("owner", "personal_agent_save", slug="weekly-report", text=definition())
        api.call("owner", "personal_agent_save", slug="idle", text=definition({**META, "name": "Idle one"}))
        first = api.call("other", "tracker_create_action", waiting_on_email=OWNER, title="Sales team weekly report",
                         personal_agent=REF, done_definition="Report delivered.")
        second = api.call("admin", "tracker_create_action", waiting_on_email=OWNER, title="Board deck numbers",
                        personal_agent=REF, done_definition="Report delivered.")
        assert "id" in second, second
        closed = api.call("owner", "tracker_close_action", action_id=first["id"], evidence="sent on Friday",
                          expect_title_contains="Sales team")
        assert "error" not in closed, closed
        usage = api.call("admin", "personal_agent_usage")
        assert usage["days"] == 30 and usage["invalid"] == 0
        assert [a["ref"] for a in usage["agents"]] == [REF, f"{OWNER}/idle"]
        busy, idle = usage["agents"]
        assert {k: busy[k] for k in ("owner_email", "name", "description", "tools", "requests", "open")} == {
            "owner_email": OWNER, "name": "Weekly report", "description": META["description"],
            "tools": ["brain_search"], "requests": 2, "open": 1}
        assert busy["last_requested_at"] and "text" not in busy and "title" not in busy
        assert (idle["requests"], idle["open"], idle["last_requested_at"]) == (0, 0, None)
        assert busy["track_record"] == {} and idle["track_record"] == {}
        assert [a["ref"] for a in api.call("other", "personal_agent_usage")["agents"]] == []  # only their own
        assert [a["ref"] for a in api.call("owner", "personal_agent_usage")["agents"]] == [REF, f"{OWNER}/idle"]


def test_the_routine_records_its_own_run(tmp_path):
    with TestClient(plan_app(tmp_path, True)) as client:
        api = API(client)
        api.call("admin", "brain_bootstrap", brain="company")
        api.call("owner", "personal_agent_save", slug="weekly-report", text=definition())
        usage = lambda: {a["ref"]: a["routine_last_run_at"] for a in api.call("admin", "personal_agent_usage")["agents"]}
        assert usage() == {REF: None}
        steps = api.call("owner", "os_get_skill", name="my-agents")  # either edition's name works
        assert steps["name"] == "meus-agentes" and "kind=agents_run" in steps["text"]
        assert usage() == {REF: None}  # reading the steps writes nothing
        api.call("owner", "tracker_record_event", entity_type="person", kind="agents_run", entity_id=999)
        first = usage()[REF]
        assert first
        api.call("other", "tracker_record_event", entity_type="person", kind="agents_run")  # theirs, not the owner's
        assert usage()[REF] == first
        assert "error" in api.call("owner", "tracker_record_event", entity_type="action", kind="agents_run")
    with TestClient(plan_app(tmp_path, False)) as client:
        assert API(client).call("owner", "os_get_skill", name="meus-agentes")["error"].startswith("skill_not_found")
