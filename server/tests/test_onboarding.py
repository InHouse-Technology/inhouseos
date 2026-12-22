"""Onboarding contracts over the real authenticated MCP app, without opening sockets."""
from __future__ import annotations

import json

import pytest
from mcp.server.auth.provider import AccessToken, TokenVerifier
from starlette.testclient import TestClient

from iho.config import Settings
from iho.server import create_application


class People(TokenVerifier):
    async def verify_token(self, token):
        if token in {"admin", "member"}:
            return AccessToken(token=token, subject=f"{token}@example.com", client_id="test", scopes=[])
        return None


@pytest.fixture
def api(tmp_path, request):
    settings = Settings(_env_file=None, registered_agents=True, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24,
                        dev_user="admin@example.com", admin_emails="admin@example.com",
                        allowed_domains="example.com", read_default_lines=4,
                        company_language=getattr(request, "param", None))
    with TestClient(create_application(settings, token_verifier=People())) as client:
        def request(role, method, params):
            response = client.post("/mcp", headers={"Authorization": f"Bearer {role}",
                "Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            assert response.status_code == 200, response.text
            return response.json()["result"]

        def call(role, tool, **arguments):
            result = request(role, "tools/call", {"name": tool, "arguments": arguments})
            if result.get("isError"):
                return {"error": result["content"][0]["text"]}
            return json.loads(result["content"][0]["text"])

        yield call, request, client


def test_onboarding_skills_are_listed_and_served_over_mcp(api):
    call, request, _ = api
    catalog = call("member", "os_list_skills")
    assert {"setup-os", "setup-brain"} <= {s["name"] for s in catalog["skills"]}
    for name in ("setup-os", "setup-brain", "/setup"):
        skill = call("member", "os_get_skill", name=name)
        assert skill["name"] == ("setup-brain" if name == "/setup" else name)
        assert "company.md" in {d["name"] for d in skill["docs"] + skill.get("docs_to_fetch", [])}
        assert "sem terminal" in skill["text"]
    setup = call("member", "os_get_skill", name="setup-brain")["text"]
    assert setup.index('os_get_skill(name="sweep")') < setup.index('os_get_skill(name="abrir-pacote")')
    assert "tracker_digest" in setup and "exclusões" in setup
    company = call("admin", "os_get_skill", name="setup-os")["text"]
    assert company.index("## 1. Validar a direção") < company.index("## 2. Cargo e gestor")
    assert "os_set_compass" in company and "brain_push" in company
    tools = {t["name"]: t for t in request("member", "tools/list", {})["tools"]}
    assert tools["os_get_compass"]["annotations"]["readOnlyHint"] is True
    assert "base_head" in tools["os_set_compass"]["inputSchema"]["required"]


@pytest.mark.parametrize("api", ["en"], indirect=True)
def test_company_brain_starts_in_signup_language(api):
    call, _, _ = api
    assert call("admin", "os_get_skill", name="setup-os")["lang"] == "en"
    call("admin", "brain_bootstrap", brain="company")
    settings = call("admin", "brain_read", brain="company", path="wiki/settings.json")
    assert json.loads(settings["content"])["language"] == "en"
    org = call("admin", "brain_read", brain="company", path="wiki/org.md")
    assert "title: Org chart" in org["content"]


def test_company_language_and_overrides_through_tools_and_prompts(api):
    call, request, _ = api
    assert call("member", "os_get_skill", name="morning")["name"] == "bomdia"
    boot = call("admin", "brain_bootstrap", brain="company")
    files = [{"path": "wiki/settings.json", "content": '{"language":"en", "other":"keep"}'}]
    denied = call("member", "brain_push", brain="company", files=files,
                  message="choose language", base_head=boot["head"])
    assert "error" in denied
    assert call("member", "os_list_skills")["lang"] == "pt"
    saved = call("admin", "brain_push", brain="company", files=files,
                 message="choose language", base_head=boot["head"])
    assert saved["committed"] is True
    init = request("member", "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                            "clientInfo": {"name": "test", "version": "1"}})
    assert "goodmorning" in init["instructions"] and "bomdia" not in init["instructions"]
    catalog = call("member", "os_list_skills")
    assert catalog["lang"] == "en"
    assert {"goodmorning", "wrap-up"} <= {s["name"] for s in catalog["skills"]}
    assert call("member", "os_list_skills", lang="pt")["lang"] == "pt"
    assert call("member", "os_get_skill", name="bomdia")["name"] == "goodmorning"
    assert call("member", "os_get_skill", name="morning", lang="pt")["name"] == "bomdia"
    prompts = request("member", "prompts/list", {})["prompts"]
    assert {"bomdia", "abrir-pacote", "goodmorning", "daily-brief", "open-package",
            "fechar-pacote", "wrap-up", "close-package"} <= {p["name"] for p in prompts}
    assert "morning" not in {p["name"] for p in prompts}  # still works, never advertised
    for name in ("goodmorning", "bomdia", "abrir-pacote", "wrap-up", "fechar-pacote"):
        listed = next(p for p in prompts if p["name"] == name)
        assert listed["description"] == call("member", "os_get_skill", name=name)["description"]
        for lang in (None, "pt", "en"):
            arguments = {} if lang is None else {"lang": lang}
            skill = call("member", "os_get_skill", name=name, **arguments)
            got = request("member", "prompts/get", {"name": name, "arguments": arguments})
            assert got["description"] == skill["description"]
            text = got["messages"][0]["content"]["text"]
            assert skill["text"] in text
            assert all(doc["text"] in text for doc in skill["docs"])
    for name in ("os_get_skill", "os_list_skills"):
        args = {"name": "morning"} if name == "os_get_skill" else {}
        assert "error" in call("member", name, lang="fr", **args)
    # Overrides do not change the durable company setting.
    assert call("member", "os_get_skill", name="bomdia")["company"]["language"] == "en"
    assert '"other":"keep"' in call("member", "brain_read", brain="company", path="wiki/settings.json")["content"]


def test_empty_company_and_person_can_be_created_with_only_mcp(api):
    call, _, _ = api
    assert call("admin", "os_get_compass")["configured"] is False
    boot = call("admin", "brain_bootstrap", brain="company")
    assert boot["created"] is True
    seeded = call("admin", "brain_list", brain="company")
    assert {"wiki/org.md", "wiki/policies/connectors.md", "wiki/policies/privacy-exit.md",
            "wiki/rituals/pacote-do-dia.md", "wiki/rituals/fechamento.md", "wiki/rituals/semana.md",
            "wiki/rituals/preparacao-de-reuniao.md"} <= {e["path"] for e in seeded["entries"]}
    assert "status: sugestao" in call("member", "brain_read", brain="company", path="wiki/org.md")["content"]
    text = "# Compass\n\nVersão: 1\nPeríodo: 2026-11\nCritérios: sev1 primeiro\nDelegação: redigir\n"
    written = call("admin", "os_set_compass", text=text, base_head=boot["head"])
    assert written["committed"] is True
    paths = {
        "wiki/org.md": "| Nome | E-mail | Área | Função | manager_email |\n|---|---|---|---|---|\n| Admin | admin@example.com | Geral | Admin | |\n",
        "wiki/policies/connectors.md": "E-mail, agenda, chat, documentos, notas: a configurar\n",
        "wiki/policies/privacy-exit.md": "Admins não leem brains pessoais. Prazo de saída escolhido: 30 dias.\n",
        "wiki/policies/claude-access.md": "Team: admin disponibiliza; cada pessoa autentica.\n",
        "wiki/rituals/pacote-do-dia.md": "Sugestão: bomdia\n",
        "wiki/rituals/fechamento.md": "Sugestão: fechar-pacote\n",
        "wiki/rituals/semana.md": "Sugestão: revisar a semana\n",
        "wiki/rituals/preparacao-de-reuniao.md": "Sugestão: contexto e pré-leitura\n",
        "wiki/projects/index.md": "A definir\n",
        "wiki/decisions/index.md": "A definir\n",
        "wiki/owners.md": "Admin: mantenedor\n",
        "wiki/index.md": "# Empresa\n" + "[[org]] [[compass]]\n",
    }
    result = call("admin", "brain_push", brain="company", message="approved company setup",
                  base_head=written["head"], files=[{"path": p, "content": t} for p, t in paths.items()])
    assert result["committed"] is True
    repeated = call("admin", "brain_bootstrap", brain="company")
    assert repeated["created"] is False and repeated["head"] == result["head"]
    for path in paths:
        assert "error" not in call("member", "brain_read", brain="company", path=path)
    for tool in ("tracker_list_projects", "tracker_list_actions", "tracker_list_decisions"):
        assert "error" not in call("admin", tool)
    personal = call("member", "brain_bootstrap")
    assert personal["created"] is True
    assert "privacy" in call("member", "brain_read", path="BRAIN.md", limit=400)["content"].lower()
    # Simulate the empty-source sweep and first package's MCP writes, without claiming LLM execution.
    assert "error" not in call("member", "tracker_digest")
    saved = call("member", "brain_push", message="first package", base_head=personal["head"], files=[
        {"path": "wiki/people/member@example.com.md", "content": "# Pessoa\n## Fontes\nSem fontes externas\n"},
        {"path": "wiki/daily/2026-11-02.md", "content": "# Pacote do dia — 2026-11-02\nFila vazia\n"}])
    assert saved["committed"] is True
    assert "error" not in call("member", "brain_append", path="wiki/log.md", message="record setup",
                              text="## [2026-11-02] sweep | 0 fontes\n## [2026-11-02] bomdia | aberto")
    assert "error" not in call("member", "brain_read", path="wiki/daily/2026-11-02.md")
    assert "error" in call("admin", "brain_read", brain="people/member@example.com", path="BRAIN.md")


def test_compass_permissions_validation_conflict_and_full_read(api):
    call, _, _ = api
    boot = call("admin", "brain_bootstrap", brain="company")
    args = dict(text="# Compass\n" + "regra\n" * 8, base_head=boot["head"])
    assert "admin_only" in call("member", "os_set_compass", **args)["error"]
    assert "admin_only" in call("member", "brain_push", brain="company", message="try policy",
                               files=[{"path": "wiki/policies/connectors.md", "content": "bad"}])["error"]
    for invalid in ({"text": ""}, {"text": " \n"}, {"text": "á" * 30001}, {"base_head": ""}, {"base_head": " "},
                    {"base_head": "bad"}, {"base_head": None}, {"text": "á" * 30_001}):
        assert "error" in call("admin", "os_set_compass", **{**args, **invalid})
    assert "error" in call("admin", "os_set_compass", text="text")
    assert call("admin", "os_get_compass")["configured"] is False  # invalid writes did not create a page
    good = call("admin", "os_set_compass", **args)
    first = call("member", "os_get_compass")
    # The Compass is returned whole, even when ordinary brain reads default to 4 lines.
    assert first["text"] == args["text"] and first["configured"] is True
    conflict = call("admin", "os_set_compass", **{**args, "text": "stale overwrite"})
    assert conflict["conflict"] and not conflict["committed"]
    assert call("member", "os_get_compass")["head"] == good["head"]


def test_compass_does_not_inherit_agent_owner_admin_or_removed_access(api):
    call, _, client = api
    boot = call("admin", "brain_bootstrap", brain="company")
    args = dict(text="# Compass\nApproved direction", base_head=boot["head"])
    assert call("admin", "os_set_compass", **args)["committed"]
    registered = call("admin", "agent_register", agent_id="helper", name="Helper",
                      owner_email="admin@example.com")
    token = client.get(registered["token_link"]).text.strip()
    assert call(token, "iho_whoami")["compass_editor"] is False
    assert "admin_only" in call(token, "os_set_compass", **args)["error"]
    assert "error" not in call(token, "os_get_compass")
    call("admin", "person_deactivate", email="member@example.com")
    for tool, arguments in (("os_get_compass", {}), ("os_set_compass", args)):
        response = client.post("/mcp", headers={"Authorization": "Bearer member",
            "Accept": "application/json, text/event-stream"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments}})
        assert response.status_code == 401


def test_compass_editor_publishes_mirrors_priority_and_can_remove_themself(api):
    call, _, _ = api
    assert call("admin", "iho_whoami")["compass_editor"] is True
    assert call("member", "iho_whoami")["compass_editor"] is False
    boot = call("admin", "brain_bootstrap", brain="company")
    text = '---\ntitle: Compass\neditors:\n  - " MEMBER@Example.com " # Chief of Staff\n---\n# Direction\n'
    # The submitted text cannot grant its own caller permission.
    assert "admin_only" in call("member", "os_set_compass", text=text, base_head=boot["head"])["error"]
    published = call("admin", "os_set_compass", text=text, base_head=boot["head"])
    assert published["committed"]
    assert call("member", "iho_whoami")["compass_editor"] is True
    project = call("admin", "tracker_create_project", slug="direction", name="Direction")
    assert project["owner"]["email"] == "admin@example.com"
    assert call("member", "tracker_update_project", slug="direction", priority=1)["priority"] == 1
    # Priority permission does not grant ownership, leadership, or general company writes.
    for changes in ({"name": "Changed"}, {"priority": 3, "status": "paused"}, {"priority": 3, "owner_email": "member@example.com"}):
        assert "error" in call("member", "tracker_update_project", slug="direction", **changes)
    assert "error" in call("member", "brain_push", brain="company", message="Other write",
                           files=[{"path": "wiki/other.md", "content": "Denied"}])
    assert "error" in call("member", "brain_upload_link", brain="company", message="Other write")
    updated = call("member", "os_set_compass", text=text + "Updated\n", base_head=published["head"])
    assert updated["committed"]
    conflict = call("member", "os_set_compass", text=text + "Stale\n", base_head=published["head"])
    assert conflict["conflict"] and not conflict["committed"]
    removed = call("member", "os_set_compass", text="---\neditors: []\n---\n# Direction\n", base_head=updated["head"])
    assert removed["committed"]
    assert call("member", "iho_whoami")["compass_editor"] is False
    assert "admin_only" in call("member", "os_set_compass", text=text, base_head=removed["head"])["error"]
    assert "error" in call("member", "tracker_update_project", slug="direction", priority=3)
    # Even a project owner who is a plain member cannot set priority, but can edit other fields.
    call("member", "tracker_create_project", slug="owned", name="Owned")
    assert "error" in call("member", "tracker_update_project", slug="owned", priority=1)
    assert call("member", "tracker_update_project", slug="owned", name="Renamed")["name"] == "Renamed"
    assert "error" in call("member", "tracker_create_project", slug="new-priority", name="New", priority=1)


@pytest.mark.parametrize("frontmatter", [
    "title: Compass", "editors: member@example.com", "editors: [member@example.com, not-an-email]",
    "editors:\n  - member@example.com\n  - 42", "editors:\n  - member@example.com\n  - email: other@example.com",
    "editors:\n  - true", "editors: [member@example.com, null]", "editors: [member@example.com, {}]",
    "editors: [member@example.com]\neditors: []", "editors: invalid\neditors: [member@example.com]",
    "editors: [member@example.com]\n  - invalid", "editors:\n - member@example.com\n  - other@example.com",
    "editors: [member@example.com", "editors: *people",
])
def test_compass_malformed_or_missing_editors_grants_nobody(api, frontmatter):
    call, _, _ = api
    boot = call("admin", "brain_bootstrap", brain="company")
    published = call("admin", "os_set_compass", text=f"---\n{frontmatter}\n---\n# Compass\n", base_head=boot["head"])
    assert published["committed"]
    assert call("member", "iho_whoami")["compass_editor"] is False
    refused = call("member", "os_set_compass", text="replacement", base_head=published["head"])
    assert "admin_only" in refused["error"]
    assert all(word in refused["error"] for word in ("admin", "C-level", "editor"))


@pytest.mark.parametrize("editors", [
    "editors: [member@example.com]", "editors: [' MEMBER@example.com ', other@example.com] # editors",
    "editors:\n- member@example.com", "editors: # editors\n  - member@example.com",
    '"editors": [member@example.com]', "editors: &people [member@example.com]",
])
def test_compass_editor_list_forms(api, editors):
    call, _, _ = api
    boot = call("admin", "brain_bootstrap", brain="company")
    published = call("admin", "os_set_compass", text=f"---\ntitle: Compass\n{editors}\nowner: admin@example.com\n---\nDirection", base_head=boot["head"])
    assert call("member", "iho_whoami")["compass_editor"] is True
    assert call("member", "os_set_compass", text="# Direction", base_head=published["head"])["committed"]


@pytest.mark.parametrize("text", [
    "# Compass\n---\neditors: [member@example.com]\n---",
    "---\neditors: [member@example.com]\n# No closing delimiter",
    "---\ntitle: Compass\n---\neditors: [member@example.com]",
])
def test_compass_editors_only_come_from_closed_leading_frontmatter(api, text):
    call, _, _ = api
    boot = call("admin", "brain_bootstrap", brain="company")
    assert call("admin", "os_set_compass", text=text, base_head=boot["head"])["committed"]
    assert call("member", "iho_whoami")["compass_editor"] is False


def test_company_template_is_suggested_and_bootstrap_preserves_edits(api):
    call, _, _ = api
    first = call("admin", "brain_bootstrap", brain="company")
    paths = {entry["path"] for entry in call("member", "brain_list", brain="company")["entries"]}
    assert {"wiki/org.md", "wiki/policies/connectors.md", "wiki/policies/privacy-exit.md",
            "wiki/rituals/pacote-do-dia.md", "wiki/rituals/fechamento.md",
            "wiki/rituals/semana.md", "wiki/rituals/preparacao-de-reuniao.md"} <= paths
    policy = call("member", "brain_read", brain="company", path="wiki/policies/connectors.md", limit=100)
    assert "status: sugestao" in policy["content"]
    changed = call("admin", "brain_push", brain="company", message="approved policy", base_head=first["head"],
                   files=[{"path": "wiki/policies/connectors.md", "content": "Confirmed by company"}])
    again = call("admin", "brain_bootstrap", brain="company")
    assert again["head"] == changed["head"] and again["created"] is False
    assert call("member", "brain_read", brain="company", path="wiki/policies/connectors.md")["content"] == "Confirmed by company"
