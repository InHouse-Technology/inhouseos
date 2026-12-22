"""Skills served by the server: the catalog, company values filled in, the MCP tools and instructions."""
from __future__ import annotations

import asyncio
import json
import re
from collections import Counter

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from starlette.testclient import TestClient

from conftest import MANAGED, TOKEN, call, skill_docs
from iho.brains import template_files
from iho.config import Settings
from iho.errors import IhoError
from iho.skillbook import COMPANY_SETTINGS_PATH, SKILL_BUDGET, SkillBook, _fill
from iho.server import create_application
from iho.offboarding import Deactivations


def _settings(tmp_path, **overrides) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token=TOKEN,
                    dev_user="ana@example.com", **overrides)


@pytest.fixture
def book(tmp_path):
    return SkillBook(_settings(tmp_path, company_name="Acme", company_domain="Acme.com",
                               company_connectors="Slack, Gmail ,Google Calendar"))


def test_first_skills_ship_with_their_docs(book):
    assert {"bomdia", "fechar-pacote", "sweep", "setup-os", "setup-brain", "ingest", "lint"} <= set(book.skills)
    for name in book.skills:
        skill = book.get(name)
        assert skill["text"].startswith("# /")
        assert set(skill_docs(book, name)) >= {"tracker.md", "armadilhas.md"}
        # every support doc a skill names in its text comes along with it, whole or to fetch
        named = set(re.findall(r"`([a-z-]+\.md)`", skill["text"]))
        assert named <= set(skill_docs(book, name)), name


def test_company_values_come_from_settings_not_the_text(book):
    skill = book.get("bomdia")
    everything = skill["text"] + "".join(skill_docs(book, "bomdia").values())
    assert "{{" not in everything
    assert "Acme" in everything
    assert "Slack, Gmail, Google Calendar" in everything
    assert skill["company"]["domain"] == "acme.com"
    assert skill["company"]["account_domains"] == "acme.com"


def test_domain_defaults_to_the_allowed_domain(tmp_path):
    values = SkillBook(_settings(tmp_path, allowed_domains="example.org")).values
    assert values["domain"] == "example.org"
    assert values["company"] == "a empresa"


@pytest.mark.parametrize("name", ["setup-os", "setup-brain", "bomdia", "fechar-pacote", "sweep", "ingest", "lint",
                                  "sextou", "reuniao", "novo-projeto", "atualizar-projeto", "fechar-projeto"])
def test_connector_reads_require_company_domain_and_consent(book, name):
    skill = book.get(name)
    company = skill_docs(book, name)["company.md"]
    assert "`company.md`" in skill["text"]
    assert "**acme.com**" in company
    assert "`iho_whoami.domain` é o domínio da pessoa" in company
    assert "somente metadados de conta/workspace" in company
    assert "igualdade exata" in company
    assert "Mostre à pessoa qual workspace/conta e domínio" in company
    assert "Espere o ok antes da primeira leitura" in company
    assert "importar nunca é automático" in company
    assert "**Domínio diferente:** os rituais do InHouseOS não importam dele" in company
    assert "não um limite aos outros conectores da pessoa" in company
    assert "**Domínio ausente ou não verificável**" in company
    assert "Repita a conferência e a pergunta em cada ritual" in company


@pytest.mark.parametrize("name", ["setup-os", "setup-brain"])
def test_setup_checks_workspace_before_directory_or_access_probe(book, name):
    text = book.get(name)["text"]
    assert "compare" in text and "metadados" in text and "acme.com" in text
    assert "mostre qual workspace/domínio vê" in text
    assert "não ofereça importação" in " ".join(text.split())
    assert "Nunca importe automaticamente" in text


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_skill_data_is_free_of_the_origin_company(book, lang):
    banned = re.compile(r"estoca|metabase|\blinear\b|\bradar\b|_radar|gitea|hubspot|crm_|taemprod|plugin_root", re.I)
    texts = [str(book.list(lang=lang))] + [str(book.get(name, lang=lang)) for name in book.skills]
    hits = [m.group(0) for t in texts for m in banned.finditer(t)]
    assert hits == []


@pytest.mark.parametrize("name", ["bomdia", "/bomdia", "abrir-pacote", "/abrir-pacote", "Abrir pacote", "bom dia"])
def test_aliases_and_slash_commands_find_bomdia(book, name):
    assert book.get(name)["name"] == "bomdia"


def test_unknown_skill_lists_the_available_ones(book):
    with pytest.raises(IhoError) as err:
        book.get("not-a-skill")
    assert err.value.code == "skill_not_found"
    assert "bomdia" in err.value.message


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_instructions_name_every_trigger(tmp_path, lang):
    book = SkillBook(_settings(tmp_path, company_language=lang, personal_agents=True))
    text = book.instructions()
    assert "os_get_skill returns the current steps." in text
    names = [book.editions[lang][0][identity].name for identity in book.skills]
    assert book.triggers().split(", ") == names
    assert text.endswith(f"The rituals: {book.triggers()}.")
    # only the slash commands: no loose phrase per ritual, in either language
    for phrase in ('"abre o pacote"', '"qual a direção"', '"end the day"', '"week summary"'):
        assert phrase not in text
    assert '"' not in book.triggers()
    # rituals run only when asked: no greeting or goodbye starts one, and /morning is no longer advertised
    for greeting in ('"bom dia"', '"boa noite"', '"tchau"', '"good morning"', '"good night"', '"bye"', "/morning"):
        assert greeting not in text
    assert "a greeting alone is not a request" in text


@pytest.mark.parametrize("lang, other", [("pt", "en"), ("en", "pt")])
def test_other_edition_names_are_listed_and_resolve(tmp_path, lang, other):
    book = SkillBook(_settings(tmp_path, company_language=lang, personal_agents=True))
    aliases = {s["name"]: s["aliases"] for s in book.list()["skills"]}
    for identity, skill in book.editions[lang][0].items():
        alternate = book.editions[other][0][identity].name
        if alternate != skill.name:
            assert alternate in aliases[skill.name]
            assert book.get(alternate)["name"] == skill.name


def test_mcp_serves_skills_and_tells_the_agent_when(server):
    base, _ = server

    async def run():
        async with httpx.AsyncClient(headers={"Authorization": f"Bearer {TOKEN}"}) as http:
            async with streamable_http_client(f"{base}/mcp", http_client=http) as (read, write, _):
                async with ClientSession(read, write) as session:
                    init = await session.initialize()
                    tools = {t.name: t for t in (await session.list_tools()).tools}
                    listed = await call(session, "os_list_skills")
                    got = await call(session, "os_get_skill", {"name": "abrir pacote"})
                    missing = await call(session, "os_get_skill", {"name": "nope"})
                    return init.instructions, tools, listed, got, missing

    instructions, tools, listed, got, missing = asyncio.run(run())
    assert "os_get_skill" in instructions and '"bom dia"' not in instructions
    assert tools["os_get_skill"].annotations.readOnlyHint is True
    assert {"bomdia", "fechar-pacote", "sweep", "setup-os", "setup-brain"} <= {s["name"] for s in listed["skills"]}
    assert all(s["when"] for s in listed["skills"])
    assert got["name"] == "bomdia" and "tracker_digest" in got["text"]
    assert any(d["name"] == "tracker.md" for d in got["docs"] + got.get("docs_to_fetch", []))
    assert missing["error"].startswith("skill_not_found")


def test_prompts_serve_every_skill_with_the_same_rendering_and_auth(tmp_path):
    settings = _settings(tmp_path, company_name="Acme", public_url="https://os.example.com",
                         admin_emails="ana@example.com")
    with TestClient(create_application(settings)) as client:
        def rpc(method, params=None, token=TOKEN):
            return client.post("/mcp", headers={"Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})

        initial = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"}}).json()["result"]
        assert "prompts" in initial["capabilities"]
        def tool(name, arguments=None):
            result = rpc("tools/call", {"name": name, "arguments": arguments or {}}).json()["result"]
            assert not result.get("isError"), result
            return json.loads(result["content"][0]["text"])

        listed = tool("os_list_skills")["skills"]
        prompts = rpc("prompts/list").json()["result"]["prompts"]
        assert {p["name"] for p in prompts} == {
            name for s in listed for name in (s["name"], *s["aliases"])}
        for prompt in prompts:
            assert [a["name"] for a in prompt["arguments"]] == ["lang"]
            assert prompt["arguments"][0]["required"] is False
            skill = tool("os_get_skill", {"name": prompt["name"]})
            got = rpc("prompts/get", {"name": prompt["name"]}).json()["result"]
            assert prompt["description"] == got["description"] == skill["description"]
            assert len(got["messages"]) == 1
            message = got["messages"][0]
            assert message["role"] == "user" and message["content"]["type"] == "text"
            text = message["content"]["text"]
            assert text.startswith(f"Ritual do InHouseOS, rodado porque a pessoa pediu: {skill['name']}.\n")
            assert skill["text"] in text and "{{" not in text
            assert all(doc["text"] in text for doc in skill["docs"])
        assert "error" in rpc("prompts/get", {"name": "unknown"}).json()
        # /morning still works, as the English daily brief, but is never listed
        assert "morning" not in {p["name"] for p in prompts} and "goodmorning" in {p["name"] for p in prompts}
        old = rpc("prompts/get", {"name": "morning", "arguments": {"lang": "en"}}).json()["result"]
        assert old["messages"][0]["content"]["text"].startswith("InHouseOS ritual, run because the person asked for it: goodmorning.")
        who = tool("iho_whoami")
        assert who["via"] == "direct" and "door" not in who
        for method, params in (("prompts/list", {}), ("prompts/get", {"name": "setup-os"})):
            assert rpc(method, params, token="bad").status_code == 401
            assert client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method,
                                           "params": params}).status_code == 401
        Deactivations(settings.db_path).add("ana@example.com", "admin@example.com", "left")
        assert rpc("prompts/list").status_code == 401
        assert rpc("prompts/get", {"name": "setup-os"}).status_code == 401


def test_connector_rendering_does_not_change_shared_book(book):
    door = "https://custom-door.example/mcp"
    for name in ("setup-os", "setup-brain"):
        indirect = book.get(name, connector_url=door)
        direct = book.get(name)
        assert door in indirect["text"] and door in book.prompt(name, connector_url=door)
        assert book.values["connector_url"] in direct["text"]
        assert door not in direct["text"]
        assert indirect["company"]["connector_url"] == door


def _assert_parity(pt, en):
    # Translated titles keep the same level, order and explicit step numbers.
    headings = r"^(#{1,6}) (\d+\.)?"
    assert re.findall(headings, pt, re.M) == re.findall(headings, en, re.M)
    assert re.findall(r"^\s*(\d+)\. ", pt, re.M) == re.findall(r"^\s*(\d+)\. ", en, re.M)
    assert Counter(re.findall(r"\{\{\s*[a-z_]+\s*\}\}", pt)) == Counter(
        re.findall(r"\{\{\s*[a-z_]+\s*\}\}", en))
    tools = r"\b(?:brain|tracker|os|iho|iht|person)_[a-z_*]+"
    assert set(re.findall(tools, pt)) == set(re.findall(tools, en))


def test_every_edition_has_structural_parity_and_all_referenced_docs(book):
    pt_skills, pt_docs = book.editions["pt"]
    en_skills, en_docs = book.editions["en"]
    assert pt_skills.keys() == en_skills.keys()
    assert pt_docs.keys() == en_docs.keys()
    for identity, pt in pt_skills.items():
        en = en_skills[identity]
        assert pt.docs == en.docs
        _assert_parity(pt.body, en.body)
        _assert_parity(pt.description + "\n" + pt.when, en.description + "\n" + en.when)
        for lang in ("pt", "en"):
            skill = book.get(identity, lang=lang)
            docs = skill_docs(book, identity, lang=lang)
            texts = [skill["text"], *docs.values()]
            available = set(docs)
            for text in texts:
                assert set(re.findall(r"`([a-z-]+\.md)`", text)) - {"CLAUDE.md"} <= available
                assert "{{" not in text
    for name, pt in pt_docs.items():
        _assert_parity(pt, en_docs[name])


@pytest.mark.parametrize("lang,heading,fallback", [("pt", "Fonte com link", "sem link"),
                                                   ("en", "Source links", "no link")])
def test_rituals_refer_to_the_source_link_rule_once(book, lang, heading, fallback):
    brain = skill_docs(book, "bomdia", lang=lang)["brain.md"]
    section = brain.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]
    assert fallback in section
    for name in ("bomdia", "sweep", "fechar-pacote", "sextou", "reuniao"):
        assert book.get(name, lang=lang)["text"].count(heading) == 1, name


@pytest.mark.parametrize("lang,heading,drafts,label,line,notice", [
    ("pt", "Sessões", "Rascunho das sessões", "sessão de <nome> (privada)",
     "- [s:id][repo ou tema] texto curto", "uma sessão"),
    ("en", "Sessions", "Session drafts", "session of <name> (private)",
     "- [s:id][repo or topic] short text", "a session"),
])
def test_conversation_sessions_and_daily_drafts(book, lang, heading, drafts, label, line, notice):
    brain = skill_docs(book, "bomdia", lang=lang)["brain.md"]
    sessions, rest = brain.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)
    for term in ("brain_session_start", "brain_session_update", "brain_sessions", "done",
                 "context_links", label, "ol/OL-", "asked=true"):
        assert term in sessions
    assert rest.startswith(f"{drafts}\n")
    draft = rest.split("\n## ", 1)[0]
    assert line in draft and "raw/sessoes/threads/" in draft

    setup = book.get("setup-brain", lang=lang)["text"]
    notes = setup.split("raw/sessoes/AAAA-MM-DD.md", 1)[1].split("\n- ", 1)[0]
    assert notice in notes and "tags" in notes


@pytest.mark.parametrize("lang,rule,queue,offers", [
    ("pt", "Plano sugerido", "**Plano**: as 3 primeiras da fila sem `suggested_plan`", "passo `pessoa` nunca vira oferta"),
    ("en", "Suggested plan", "**Plan**: the first 3 queue items without `suggested_plan`", "a `pessoa` step is never an offer"),
])
def test_suggested_plan_is_taught_at_creation_and_used_by_the_brief(book, lang, rule, queue, offers):
    # LAB-424: the plan is born with the action (tracker.md) and the brief fills only the first of the queue
    tracker = skill_docs(book, "bomdia", lang=lang)["tracker.md"]
    taught = tracker.split(f"- **{rule}.**", 1)[1].split("\n- **", 1)[0]
    for term in ("suggested_plan", "`agente`", "`agente_com_ok`", "`pessoa`", "session_id", "tracker_update_action"):
        assert term in taught, term
    assert "| `suggested_plan` |" in tracker
    brief = book.get("bomdia", lang=lang)["text"]
    assert queue in brief and offers in brief and "`agente_com_ok`" in brief


def test_brain_schema_distinguishes_session_files_from_draft_lines():
    schema = template_files()["BRAIN.md"].decode()
    assert "raw/sessoes/threads/YYYY-MM/" in schema
    assert "- [s:id][repo or topic] short factual text" in schema


@pytest.mark.parametrize("identity,english,names", [
    ("bomdia", "goodmorning", ["bomdia", "/bomdia", "bom dia", "abrir-pacote", "Abrir pacote", "goodmorning",
                               "/goodmorning", "morning", "/daily-brief", "daily brief", "open package", "/open-package"]),
    ("fechar-pacote", "wrap-up", ["fechar-pacote", "fechar pacote", "boanoite", "boa noite",
                                "fechar o dia", "wrap-up", "/wrap-up", "close-package", "close package"]),
    ("sweep", "sweep", ["sweep", "varredura"]),
    ("ingest", "ingest", ["ingest", "ingerir"]),
    ("lint", "lint", ["lint", "revisar brain"]),
    ("setup-os", "setup-os", ["setup-os", "configurar empresa"]),
    ("setup-brain", "setup-brain", ["setup-brain", "setup", "configurar meu brain"]),
    ("sextou", "weekly", ["sextou", "/sextou", "fechar a semana", "weekly", "/weekly", "close the week"]),
    ("reuniao", "meeting", ["reuniao", "/reuniao", "pre-leitura", "meeting", "prepare meeting", "pre-read"]),
    ("promover", "promote", ["promover", "promove", "promote", "/promote", "share with company"]),
    ("compass", "compass", ["compass", "/compass", "direcao", "direction"]),
    ("novo-projeto", "new-project", ["novo-projeto", "novo projeto", "kickoff", "new project", "project kickoff"]),
    ("atualizar-projeto", "project-update", ["atualizar-projeto", "report de projetos", "project update",
                                             "project-report", "update-project"]),
    ("fechar-projeto", "close-project", ["fechar-projeto", "encerrar projeto", "close project", "end-project"]),
])
def test_names_resolve_both_ways_in_both_editions(book, identity, english, names):
    for name in names:
        assert book.get(name, lang="pt")["name"] == identity
        assert book.get(name, lang="en")["name"] == english
    for lang, expected in (("pt", identity), ("en", english)):
        row = next(s for s in book.list(lang=lang)["skills"] if s["name"] == expected)
        assert {identity, english} <= {row["name"], *row["aliases"]}


def _save_company_settings(book, data):
    if not book.git.exists("company"):
        book.git.create("company")
    return book.git.commit("company", items=[(COMPANY_SETTINGS_PATH, data)], message="company language",
                           author_name="Admin", author_email="admin@example.com",
                           base_head=book.git.head("company"))


def _connector_policy():
    return {"status": "confirmado", "updated": "2026-11-03", "by": "admin@example.com",
            "items": [
                {"category": "email", "connector": "Gmail", "required": True,
                 "how": "Claude → Settings → Connectors", "help": "IT",
                 "exceptions": [{"who": "operations", "reason": "no email needed"},
                                {"who": "ana@example.com", "reason": "approved exception"}]},
                {"category": "notes", "connector": "Granola", "required": False,
                 "how": "Enable Granola", "help": "Support", "exceptions": []},
            ]}


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_account_domains_render_from_current_settings_in_skills_docs_and_prompts(book, lang):
    policy = _connector_policy()
    policy["account_domains"] = ["acme.io", "mail.acme.com", "acme.io"]
    _save_company_settings(book, json.dumps({"connectors": policy}).encode())
    skill = book.get("setup-brain", lang=lang)
    expected = "acme.io, mail.acme.com"
    assert skill["company"]["domain"] == "acme.com"
    assert skill["company"]["account_domains"] == expected
    assert book.fill("{{account_domains}}", lang=lang) == expected
    assert expected in skill["text"]
    assert expected in skill_docs(book, "setup-brain", lang=lang)["company.md"]
    assert expected in book.prompt("setup-brain", lang=lang)
    assert SkillBook(book.settings).get("sweep", lang=lang)["company"]["account_domains"] == expected
    policy["account_domains"] = ["acme.net"]
    _save_company_settings(book, json.dumps({"connectors": policy}).encode())
    assert book.fill("{{account_domains}}", lang=lang) == "acme.net"
    assert book.get("bomdia", lang=lang)["company"]["account_domains"] == "acme.net"


@pytest.mark.parametrize("domains", [
    None, [], "acme.io", {}, [None, 1, True, [], {}],
    ["Acme.io", " acme.io", "acme.io ", "https://acme.io", "a@acme.io", "*.acme.io",
     "acme.io/path", "acme.io:443", "localhost", "127.0.0.1", "acme.io.",
     "-acme.io", "acme-.io", "ac_me.io", "acme..io", "ação.com", "a" * 64 + ".com",
     ".".join(["a" * 63] * 4) + ".com", "acme.io\n"],
])
def test_invalid_account_domains_fall_back_without_changing_connector_requirements(book, domains):
    policy = _connector_policy()
    policy["account_domains"] = domains
    _save_company_settings(book, json.dumps({"connectors": policy}).encode())
    for lang in ("pt", "en"):
        assert book.fill("{{account_domains}}", lang=lang) == "acme.com"
        values = book.get("setup-brain", lang=lang)["company"]
        assert values["account_domains"] == values["domain"] == "acme.com"
        assert "Gmail" in values["required_connectors"]


@pytest.mark.parametrize("policy", [None, [], "invalid", {}, {"items": []}])
def test_absent_account_domains_fall_back_to_company_domain(book, policy):
    _save_company_settings(book, json.dumps({"connectors": policy}).encode())
    assert book.fill("{{account_domains}}") == "acme.com"
    assert book.get("ingest")["company"]["account_domains"] == "acme.com"


def test_account_domains_drop_invalid_entries_independently_of_policy_items(book):
    _save_company_settings(book, json.dumps({"connectors": {
        "account_domains": ["acme.io", "BAD.COM", None, "bad/path", "mail.acme.com", "acme.io"],
        "items": "invalid",
    }}).encode())
    values = book.get("bomdia")["company"]
    assert values["account_domains"] == "acme.io, mail.acme.com"
    assert values["required_connectors"] == "ainda não definido — um admin executa setup-os"


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_setup_uses_proved_domain_without_assuming_the_admin_email_domain(book, lang):
    source = book.editions[lang][0]["setup-os"].body
    text = " ".join(book.get("setup-os", lang=lang)["text"].split())
    assert "{{public_mail_domains}}" in source
    assert "acme.com" in text and "gmail.com" in text
    if lang == "pt":
        assert "Use o domínio comprovado **acme.com** como padrão" in text
        assert "nem acrescente o domínio do admin por suposição" in text
    else:
        assert "Default to the proved domain **acme.com**" in text
        assert "or assume the admin’s email domain belongs to the company" in text
    assert '"account_domains":[' in source


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_account_domain_checks_and_external_people_ship_in_both_editions(book, lang):
    skills, docs = book.editions[lang]
    company = " ".join(docs["company.md"].split())
    assert "{{account_domains}}" in company
    assert ("Compare o domínio verificado do workspace/conta com {{account_domains}}" if lang == "pt"
            else "Compare the verified workspace/account domain with {{account_domains}}") in company
    for identity in ("setup-brain", "sweep", "bomdia", "ingest", "fechar-pacote"):
        assert "{{account_domains}}" in skills[identity].body
        assert "{{domain}}" not in skills[identity].body
    for identity in ("setup-brain", "bomdia"):
        text = " ".join(skills[identity].body.split())
        if lang == "pt":
            for rule in ("externa", "recomendações", "contas próprias", "Para internos"):
                assert rule in text
        else:
            for rule in ("external", "recommendations", "their own accounts", "For internal people"):
                assert rule in text
    setup = skills["setup-brain"].body
    assert ("sem bloquear setup nem cobrar no pacote" if lang == "pt"
            else "without blocking setup or brief reminders") in setup
    assert ("não mostre cobranças" if lang == "pt" else "show no reminders") in skills["bomdia"].body


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_connector_policy_renders_groups_exceptions_and_only_known_fields(book, lang):
    policy = _connector_policy()
    policy["unknown"] = "UNTRUSTED_POLICY_FIELD"
    policy["items"][0]["unknown"] = "UNTRUSTED_ITEM_FIELD"
    policy["items"][0]["exceptions"][0]["unknown"] = "UNTRUSTED_EXCEPTION_FIELD"
    config = {"language": "en", "other": {"keep": True}, "connectors": policy}
    raw = json.dumps(config).encode()
    _save_company_settings(book, raw)
    skill = book.get("setup-brain", lang=lang)
    required, recommended = (skill["company"][key] for key in
                             ("required_connectors", "recommended_connectors"))
    for value in ("Gmail (email)", "operations: no email needed",
                  "ana@example.com: approved exception", "Claude → Settings → Connectors", "IT"):
        assert value in required
    assert "Granola" not in required
    assert "Granola (notes)" in recommended and "Gmail" not in recommended
    assert ("exceptions: none" if lang == "en" else "exceções: nenhuma") in recommended
    assert "UNTRUSTED" not in str(skill)
    assert required in skill["text"] and recommended in skill["text"]
    assert required in book.fill("{{required_connectors}}", lang=lang)
    assert required in book.prompt("setup-brain", lang=lang)
    assert skill["company"]["connectors"] == "Slack, Gmail, Google Calendar"
    assert book.company_language() == ("en", True)
    assert book.git.read_file("company", book.git.head("company"), COMPANY_SETTINGS_PATH) == raw
    assert SkillBook(book.settings).get("setup-brain", lang=lang)["company"] == skill["company"]


@pytest.mark.parametrize("lang,undefined", [
    ("pt", "ainda não definido — um admin executa setup-os"),
    ("en", "not defined yet — an admin runs setup-os"),
])
@pytest.mark.parametrize("data", [None, b"{}", b'{"language":"en"}', b"not json", b"\xff", b"[]"])
def test_missing_or_unreadable_connector_policy_has_localized_fallback(book, lang, undefined, data):
    if data is not None:
        _save_company_settings(book, data)
    skill = book.get("setup-brain", lang=lang)
    assert skill["company"]["account_domains"] == skill["company"]["domain"] == "acme.com"
    for key in ("required_connectors", "recommended_connectors"):
        assert skill["company"][key] == undefined
        assert book.fill("{{" + key + "}}", lang=lang) == undefined
    assert undefined in skill["text"]
    assert skill["company"]["connectors"] == "Slack, Gmail, Google Calendar"


@pytest.mark.parametrize("path,value", [
    ((), None), ((), []), ((), "required"),
    (("status",), "sugestao"), (("status",), None),
    (("updated",), "2026-02-30"), (("updated",), 20261103),
    (("by",), "admin"), (("by",), []),
    (("items",), {}), (("items",), None), (("items",), [None]),
    (("items", 0, "category"), "unknown"), (("items", 0, "category"), []),
    (("items", 0, "connector"), ""), (("items", 0, "connector"), 5),
    (("items", 0, "required"), "true"), (("items", 0, "required"), 1),
    (("items", 0, "how"), None), (("items", 0, "help"), " "),
    (("items", 0, "exceptions"), {}), (("items", 0, "exceptions"), [None]),
    (("items", 0, "exceptions", 0, "who"), []),
    (("items", 0, "exceptions", 0, "reason"), ""),
])
def test_invalid_connector_policy_falls_back_as_a_whole_without_affecting_language(book, path, value):
    policy = _connector_policy()
    if path:
        target = policy
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
    else:
        policy = value
    _save_company_settings(book, json.dumps({"language": "en", "other": "keep", "connectors": policy}).encode())
    assert book.company_language() == ("en", True)
    skill = book.get("setup-brain")
    assert skill["lang"] == "en"
    for key in ("required_connectors", "recommended_connectors"):
        assert skill["company"][key] == "not defined yet — an admin runs setup-os"


def test_connector_policy_follows_current_head_and_distinguishes_empty_from_undefined(book):
    policy = _connector_policy()
    _save_company_settings(book, json.dumps({"language": "pt", "connectors": policy}).encode())
    assert "Gmail" in book.get("bomdia")["company"]["required_connectors"]
    policy["items"][0]["required"] = False
    _save_company_settings(book, json.dumps({"language": "pt", "connectors": policy}).encode())
    assert book.get("bomdia")["company"]["required_connectors"] == "nenhum definido"
    assert "Gmail" in book.get("bomdia")["company"]["recommended_connectors"]
    policy["items"] = []
    _save_company_settings(book, json.dumps({"language": "en", "connectors": policy}).encode())
    for key in ("required_connectors", "recommended_connectors"):
        assert book.get("bomdia")["company"][key] == "none defined"


@pytest.mark.parametrize("lang", ["pt", "en"])
@pytest.mark.parametrize("identity", ["setup-os", "setup-brain", "bomdia"])
def test_connector_requirements_ship_in_both_editions(book, lang, identity):
    source = book.editions[lang][0][identity].body
    for token in ("{{required_connectors}}", "{{recommended_connectors}}"):
        assert token in source
    text = " ".join(source.lower().split())
    if identity == "setup-os":
        # the example matches the rule above it: setup records every connector as recommended
        for token in ("wiki/settings.json", '"required":false', '"exceptions":', "head"):
            assert token in source
    else:
        if lang == "pt":
            assert "não declare onboarding concluído enquanto faltar conector obrigatório sem exceção" in text
            assert "recomendado" in text and "nunca bloque" in text
        else:
            assert "do not declare onboarding complete while a required connector is missing without an exception" in text
            assert "recommended" in text and "never block" in text
        for token in ("wiki/me/connectors.md", "wiki/org.md", "connected", "missing", "excepted", "`company.md`"):
            assert token in source
        # where to connect, for each client and not only Claude
        for token in (("Personalizar", "Conectores", "ChatGPT", "Codex", "Apps", "planos de equipe") if lang == "pt"
                      else ("Customize", "Connectors", "ChatGPT", "Codex", "Apps", "team plans")):
            assert token in source
    if identity == "bomdia":
        assert ("nunca trave o pacote" if lang == "pt" else "never block the brief") in text
        assert ("repita a cada dia" if lang == "pt" else "repeat every day") not in text


@pytest.mark.parametrize("data", [None, b"{}", b'{"language":"fr"}', b'{"language":null}',
                                 b"[]", b"not json", b"\xff"])
def test_missing_or_invalid_company_language_keeps_portuguese(book, data):
    if data is not None:
        _save_company_settings(book, data)
    assert book.company_language() == ("pt", False)
    assert book.list()["lang"] == "pt"
    assert book.get("morning")["name"] == "bomdia"
    assert book.get("morning")["company"]["language_configured"] is False
    assert book.get("bomdia", lang="en")["name"] == "goodmorning"


def test_company_language_is_live_durable_and_overridable(book):
    _save_company_settings(book, b'{"language":"en", "other":"keep"}')
    assert book.company_language() == ("en", True)
    assert book.list()["lang"] == "en"
    assert book.get("abrir-pacote")["name"] == "goodmorning"
    assert book.get("morning", lang="pt")["name"] == "bomdia"
    assert book.list(lang="pt")["lang"] == "pt"
    assert book.get("bomdia")["company"]["language"] == "en"
    assert book.prompt("bomdia").startswith("InHouseOS ritual, run because the person asked for it: goodmorning.")
    assert book.prompt("morning", lang="pt").startswith("Ritual do InHouseOS, rodado porque a pessoa pediu: bomdia.")
    # A new process sees the same setting; overrides never persist.
    assert SkillBook(book.settings).get("bomdia")["lang"] == "en"
    _save_company_settings(book, b'{"language":"pt"}')
    assert book.get("morning")["name"] == "bomdia"
    assert book.get("morning")["company"]["language_configured"] is True


@pytest.mark.parametrize("operation", ["get", "list", "prompt"])
def test_invalid_language_override_is_rejected(book, operation):
    with pytest.raises(IhoError, match="lang must be pt or en"):
        method = getattr(book, operation)
        method(lang="fr") if operation == "list" else method("bomdia", lang="fr")


def test_english_defaults_and_connector_rendering_are_localized(book, tmp_path):
    settings = _settings(tmp_path, company_connectors="")
    english = SkillBook(settings).get("setup-os", lang="en")
    assert english["company"]["company"] == "the company"
    assert english["company"]["domain"] == "(domain not configured)"
    assert english["company"]["connectors"] == "(none configured)"
    door = "https://custom-door.example/mcp"
    assert door in book.get("setup-os", lang="en", connector_url=door)["text"]
    assert door in book.prompt("setup-brain", lang="en", connector_url=door)
    assert door not in book.get("setup-os", lang="en")["text"]


@pytest.mark.parametrize("name", ["setup-os", "setup-brain", "morning", "wrap-up", "sweep", "ingest", "lint"])
def test_english_editions_keep_the_connector_boundary(book, name):
    skill = book.get(name, lang="en")
    company = skill_docs(book, name, lang="en")["company.md"]
    assert "`company.md`" in skill["text"]
    for rule in ("**acme.com**", "`iho_whoami.domain` is the person’s domain",
                 "only account/workspace metadata", "exact equality", "before the first read",
                 "importing is never automatic", "**Different domain:** the InHouseOS rituals do not import from it",
                 "not a limit on the person's other connectors",
                 "**Missing or unverifiable domain**", "Repeat the check and permission question in every ritual"):
        assert rule in company
    if name in {"setup-os", "setup-brain"}:
        assert "Never import automatically" in skill["text"]
        assert "workspace" in skill["text"]


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_company_setup_verifies_access_before_privacy_and_starts_personal_setup(book, lang):
    text = book.get("setup-os", lang=lang)["text"]
    assert text.index("`iho_whoami`") < text.index("## 1.") < text.index('os_get_skill(name="setup-brain")')
    if MANAGED:  # the managed edition checks iht_status first and links InHouse's terms in the welcome
        assert text.index("`iht_status`") < text.index("`iho_whoami`") < text.index("/privacidade")
        assert text.index("/privacidade") < text.index("## 1.")
    else:
        assert "iht_status" not in text and "inhouse.technology" not in text
    assert "language_configured=false" not in text and "privacy-exit.md" not in text
    # The welcome names the client the person is in (Claude, ChatGPT...), not a generic "LLM".
    placeholder = "<assistente>" if lang == "pt" else "<assistant>"
    assert text.count(placeholder) >= 3 and "ChatGPT" in text and "LLM" not in text

    personal = book.get("setup-brain", lang=lang)["text"]
    assert "privacy-exit.md" not in personal
    # privacy is explained before the brain exists (the managed copy also links the Terms there)
    privacy = "**Quem vê:**" if lang == "pt" else "**Who can see it:**"
    assert personal.index(privacy) < personal.index("brain_bootstrap")
    if not MANAGED:  # the shortcut packs come from InHouse's site: the public copy asks by name
        assert "/plugins/inhouse-" not in personal and "InHouseCloud" not in personal
        return
    assert personal.index("tracker_create_action") < personal.index("/plugins/inhouse-" + lang + ".zip")
    # The install steps travel with the link, so nobody has to find them on another page.
    shortcuts = personal[personal.index("/plugins/inhouse-" + lang + ".zip"):]
    for step in (("Configurações da organização", "opcional", "Personalização → Plugins")
                 if lang == "pt" else ("Organization settings", "optional", "Customize → Plugins")):
        assert step in shortcuts
    assert "Obrigatório" not in shortcuts and "Required" not in shortcuts


GENERIC_RITUALS = ("sextou", "reuniao", "promover", "compass", "novo-projeto", "atualizar-projeto", "fechar-projeto")


@pytest.mark.parametrize("lang", ["pt", "en"])
@pytest.mark.parametrize("identity", GENERIC_RITUALS)
def test_generic_rituals_ship_in_both_editions_with_their_protocol_docs(book, lang, identity):
    skill = book.get(identity, lang=lang)
    docs = set(skill_docs(book, identity, lang=lang))
    assert {"brain.md", "company.md", "tracker.md", "compass.md", "armadilhas.md"} <= docs
    if identity in ("sextou", "reuniao", "novo-projeto", "atualizar-projeto", "fechar-projeto"):
        assert "projetos.md" in docs
    text = skill["text"]
    # only the morning brief opens the day: no other ritual calls tracker_digest
    assert "tracker_digest(" not in text
    # company values come from the instance, never from the origin company's text
    assert "{{" not in text and "Acme" in skill["description"] + text + str(skill["docs"])


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_meeting_transcript_check_precedes_ingest_and_batch_proposal(book, lang):
    pt = lang == "pt"
    text = book.get("reuniao", lang=lang)["text"]
    single, batch = text.split("## Depois, em lote" if pt else "## After, in a batch")
    after = single.split("## Depois" if pt else "## After")[1]
    check = "**Conferência na transcrição**" if pt else "**Transcript check**"
    assert after.index(check) < after.index('os_get_skill(name="ingest")')
    assert batch.index(check) < batch.index("3. **")
    # The timestamp must point to the reversal, not the initial dependency.
    example = "[09:28] ideia superada — esperar o laudo" if pt else "[09:28] superseded idea — wait for the report"
    assert after.index("09:12") < after.index(example)
    assert ("transcrição inteira por padrão" if pt else "whole transcript by default") in after


@pytest.mark.parametrize("lang", ["pt", "en"])
@pytest.mark.parametrize("identity", ["reuniao", "bomdia", "fechar-pacote", "sextou"])
def test_meeting_transcript_rules_reach_every_ritual(book, lang, identity):
    text = " ".join(book.get(identity, lang=lang)["text"].lower().split())
    warning = "**não conferida**" if lang == "pt" else "**unverified**"
    if identity == "reuniao":
        start = text.index("**conferência na transcrição**" if lang == "pt" else "**transcript check**")
        text = text[start:text.index('os_get_skill(name="ingest")')]
    else:
        call = re.search(r'os_get_skill\(name="(reuniao|meeting)"\)', text)
        assert call
        # Look at the batch instructions, not unrelated decisions or questions elsewhere.
        text = text[call.end():]
    text = text[:text.index(warning)]
    rules = (("decisão", "dependência/trava", "ação", "transcrição", "recapitulação", "último estado",
              "horário", "decidido", "só discutido", "ideia superada", "ol, projeto ou pessoa",
              "pergunt", "tempo") if lang == "pt" else
             ("decision", "dependency/blocker", "action", "transcript", "recap", "final state",
              "timestamp", "decided", "discussed only", "superseded idea", "ol, project or person",
              "ask", "time"))
    for rule in rules:
        assert rule in text


@pytest.mark.parametrize("lang", ["pt", "en"])
@pytest.mark.parametrize("identity", ["promover", "fechar-projeto"])
def test_company_brain_writes_go_through_guarded_pushes_and_fall_back_to_an_admin(book, lang, identity):
    text = " ".join(book.editions[lang][0][identity].body.split())
    promote = " ".join(book.editions[lang][0]["promover"].body.split())
    assert 'brain_push(brain="company"' in promote and "base_head" in promote
    assert "admin_only" in promote and "brain_grant" in promote
    assert "sensitive: true" in promote
    if identity != "promover":
        assert 'os_get_skill(name="promover")' in text or 'os_get_skill(name="promote")' in text
        assert "admin" in text


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_a_decision_reaches_the_playbook_only_as_a_rule_in_its_process_or_policy(book, lang):
    # LAB-266: the tracker keeps the decision, the Playbook keeps the rule, the Compass keeps direction.
    text = " ".join(book.editions[lang][0]["promover"].body.split())
    assert "wiki/decisions/AAAA-MM-DD" not in text and "`wiki/projects/<slug>.md` |" not in text
    assert "tracker_create_decision" in text and "tracker_decide(" in text
    assert "## Regras" in text and "D-NNNN" in text and "wiki/policies/<slug>.md" in text
    assert "compass_editor" in text and "/compass" in text
    assert "kind=decision_not_shared" in text
    assert "project=<slug>" in text


@pytest.mark.parametrize("lang", ["pt", "en"])
@pytest.mark.parametrize("identity", ["novo-projeto", "fechar-projeto", "atualizar-projeto"])
def test_project_kickoff_and_closing_live_in_the_tracker_and_old_pages_are_read_only(book, lang, identity):
    text = " ".join(book.editions[lang][0][identity].body.split())
    assert "kickoff_ref" in text  # only as the legacy link to an old page
    if identity == "novo-projeto":
        assert "tracker_create_project(slug, name, owner_email, members, kickoff," in text
        assert "brain_push" not in text and "projeto: kickoff de" not in text
    if identity == "fechar-projeto":
        assert "closing=" in text and "## Fechamento` em `wiki/projects" not in text
        assert "## Fechamento` section in `wiki/projects" not in text and "wiki/decisions/" not in text
        assert "wiki/processes/<slug>.md" in text


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_playbook_contract_and_template_no_longer_hold_decisions_or_projects(book, lang):
    from importlib.resources import files
    contract = book.editions[lang][1]["company.md"]
    projects = " ".join(book.editions[lang][1]["projetos.md"].split())
    assert "campo `kickoff`" in projects or "`kickoff` field" in projects
    assert "| wiki/projects/, wiki/processes/, wiki/decisions/ |" not in contract
    assert "wiki/decisions/" in contract and "kickoff_ref" in contract  # the read-only archive note
    folder = "company_template" if lang == "pt" else "company_template_en"
    index = (files("iho") / folder / "wiki" / "index.md").read_text("utf-8")
    assert "wiki/decisions" not in index and "wiki/projects" not in index and "## Regras" in index


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_compass_is_read_by_tool_and_published_by_compass_editors(book, lang):
    text = " ".join(book.editions[lang][0]["compass"].body.split())
    assert "os_get_compass" in text and "os_set_compass(text, base_head=" in text
    assert "iho_whoami" in text and "## Histórico" in text
    assert "tracker_update_project(slug, priority)" in text
    assert "compass_editor" in text and "editors:" in text and "C-level" in text


@pytest.mark.parametrize("lang,priority,outside", [
    ("pt", "Prioridade declarada", "Fora de ritual"),
    ("en", "A priority stated", "Outside the rituals"),
])
def test_stated_priorities_go_through_the_compass_before_personal_memory(book, lang, priority, outside):
    docs = skill_docs(book, "compass", lang=lang)
    rule = docs["compass.md"].split(f"**{priority}", 1)[1].split("\n\n", 1)[0]
    assert "os_get_compass" in rule and "iho_whoami" in rule
    assert "compass_editor" in rule and "/compass" in rule and "configured=false" in rule
    memory = docs["brain.md"].split(f"**{outside}**", 1)[1].split("\n\n", 1)[0]
    assert "compass.md" in memory and priority in memory


def test_weekly_and_meeting_templates_point_to_the_served_skills():
    from importlib.resources import files
    rituals = files("iho") / "company_template" / "wiki" / "rituals"
    assert 'os_get_skill(name="sextou")' in (rituals / "semana.md").read_text("utf-8")
    assert 'os_get_skill(name="reuniao")' in (rituals / "preparacao-de-reuniao.md").read_text("utf-8")


@pytest.mark.parametrize("lang", ["pt", "en"])
@pytest.mark.parametrize("identity", ["promover", "novo-projeto", "fechar-projeto", "reuniao"])
def test_company_brain_layout_from_its_root_claude_md_prevails(book, lang, identity):
    text = " ".join(book.editions[lang][0][identity].body.split())
    assert "`CLAUDE.md`" in text


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_no_skill_calls_the_tools_the_connector_retired(book, lang):
    # ihc_list_tools, ihc_call and iht_doctor are gone from the inhouse.technology connector: app tools reach a
    # session as <app>__<tool> or not at all.
    skills, docs = book.editions[lang]
    for name, text in [*((k, s.body) for k, s in skills.items()), *docs.items()]:
        for retired in ("ihc_list_tools", "ihc_call", "iht_doctor"):
            assert retired not in text, (lang, name, retired)


@pytest.mark.parametrize("lang,off", [("pt", "nenhum"), ("en", "none")])
def test_setup_brain_ends_with_the_tracker_board_link_when_its_screens_are_on(book, tmp_path, lang, off):
    assert book.get("setup-brain", lang=lang)["company"]["tracker_board"] == off
    assert book.fill("{{tracker_board}}", lang=lang) == off
    hosted = Settings(_env_file=None, data_dir=tmp_path / "hosted", auth_mode="iht",
                      iht_issuer="https://inhouse.technology", oidc_client_id="c", oidc_client_secret="s",
                      public_url="https://acme-os.inhouse.technology/", tracker_web=True)
    skill = SkillBook(hosted).get("setup-brain", lang=lang)
    assert skill["company"]["tracker_board"] == "https://acme-os.inhouse.technology/"
    last = skill["text"].rsplit("\n## ", 1)[1]
    assert "https://acme-os.inhouse.technology/" in last and "{{" not in last


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_agents_rituals_name_the_connector_by_its_tool_and_rituals_never_run_agents(tmp_path, lang):
    # A company may reach InHouseOS through a gateway connector with another name and URL, so the
    # routine finds it by the os_get_skill tool. /bomdia and /sextou show the agents' flow without
    # running them, and a blanket "go ahead" never approves a proposal.
    book = SkillBook(_settings(tmp_path, personal_agents=True, public_url="https://os.example.com"))
    url = "https://os.example.com/mcp"
    routine = book.get("meus-agentes", lang=lang, connector_url=url)["text"]
    create = book.get("novo-agente", lang=lang, connector_url=url)["text"]
    assert "`os_get_skill`" in routine and url in routine
    task_text = create.split("> ", 1)[1]
    assert "os_get_skill" in task_text and url not in task_text
    morning = book.get("bomdia", lang=lang)["text"]
    assert "kind=agent_approval" in morning and "routine_last_run_at" in morning
    assert ("sub-sess" not in morning) and ("novo-agente" if lang == "pt" else "new-agent") in morning
    weekly = book.get("sextou", lang=lang)["text"]
    assert "suggest_autonomy" in weekly and "personal_agent_save" in weekly
    assert "agente:novo" in weekly


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_setup_os_asks_only_period_priorities_and_tools(book, lang):
    # 2026-11-25: starting should take minutes and one team. The Compass asks for one or two priorities and
    # defaults weight, owner, criteria, delegation and editors; connectors are one question, all recommended.
    text = " ".join(book.get("setup-os", lang=lang)["text"].split())
    window = " ".join(book.get("setup-brain", lang=lang)["text"].split())
    if lang == "pt":
        assert "os um ou dois projetos ou prioridades mais importantes" in text and "Não pergunte o resto" in text
        assert "Não pergunte o que é obrigatório, como ativar, quem ajuda nem exceções" in text
        assert "(`required: false`)" in text and "cerca de 15 min" in text
        assert "A janela inicial são os últimos 7 dias, sem perguntar" in window
    else:
        assert "the one or two most important projects or priorities" in text and "Do not ask for the rest" in text
        assert "Do not ask what is required, how to activate, who helps or about exceptions" in text
        assert "(`required: false`)" in text and "about 15 min" in text
        assert "The initial window is the last 7 days, without asking" in window
    assert "up to five priorities with" not in text and "até cinco prioridades com pesos" not in text


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_tracker_items_keep_a_short_title_and_the_why_in_context(tmp_path, lang):
    # LAB-270: the title or question is one line to act on; the why lives in `context`.
    book = SkillBook(_settings(tmp_path, personal_agents=True, public_url="https://os.example.com"))
    skills, docs = book.editions[lang]
    tracker = " ".join(docs["tracker.md"].split())
    assert "| `context` |" in tracker and ("50.000" in tracker or "50,000" in tracker)
    assert "100" in tracker and "include_context=true" in tracker
    assert 'context: ""' in tracker  # an empty string clears it
    assert '"context": "..."' in tracker  # the offline replay keeps it
    # sensitive detail never goes in, not even in the context
    assert ("nem no context" in tracker) or ("not even the context" in tracker)
    # every skill or protocol doc that proposes a new item proposes its context too
    texts = {name: s.body for name, s in skills.items()}
    for name in ("meus-agentes", "novo-agente"):
        texts[name] = book.get(name, lang=lang)["text"]
    texts.update({name: docs[name] for name in ("brain.md", "projetos.md")})
    for name, text in texts.items():
        if "tracker_create_action" in text or "tracker_create_decision" in text:
            assert "`context`" in text or "context=" in text, name
    # rituals that review or follow up items fetch the context only for the few they discuss
    for name in ("bomdia", "sweep", "reuniao", "sextou", "fechar-pacote", "novo-projeto",
                 "lint", "meus-agentes"):
        assert "include_context=true" in book.get(name, lang=lang)["text"], name


# The size of a skill: whole docs within SKILL_BUDGET, the rest read one by one -----------------------------

def _every_plan(tmp_path) -> SkillBook:
    """A book that serves every skill: the Agents plan and the managed sign-in's apps (secao-de-app)."""
    return SkillBook(Settings(_env_file=None, data_dir=tmp_path / "all", auth_mode="iht",
                              iht_issuer="https://inhouse.technology", oidc_client_id="c", oidc_client_secret="s",
                              public_url="https://acme-os.inhouse.technology/", personal_agents=True,
                              apps_in_connector=True,
                              company_name="Acme", company_domain="acme.com"))


def _size(skill) -> int:
    return (len(skill["text"]) + sum(len(x["text"]) for x in skill.get("company_sections", ()))
            + sum(len(d["text"]) for d in skill["docs"]))


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_no_skill_passes_the_budget_and_every_doc_is_whole_or_named(tmp_path, lang):
    book = _every_plan(tmp_path)
    assert {"secao-de-app", "meus-agentes", "bomdia", "setup-os"} <= set(book.skills)
    deferred = 0
    for identity, s in book.editions[lang][0].items():
        skill = book.get(identity, lang=lang)
        assert _size(skill) <= SKILL_BUDGET, identity
        to_fetch = skill.get("docs_to_fetch", [])
        # every listed doc comes once, whole or named, in the order the skill lists them
        assert sorted(d["name"] for d in skill["docs"] + to_fetch) == sorted(s.docs), identity
        assert [d["name"] for d in skill["docs"]] == [d for d in s.docs if d not in {x["name"] for x in to_fetch}]
        for d in to_fetch:
            fetched = book.get(identity, lang=lang, doc=d["name"])
            assert d["chars"] == len(fetched["text"]) and "{{" not in fetched["text"]
            # it was left out only because it did not fit
            assert _size(skill) + d["chars"] > SKILL_BUDGET
        if to_fetch:
            deferred += 1
            assert f'os_get_skill(name="{s.name}", doc=' in skill["next"] and "docs_to_fetch" in skill["next"]
            prompt = book.prompt(identity, lang=lang)
            assert "# docs_to_fetch" in prompt and all(f"- {d['name']} (" in prompt for d in to_fetch)
            # the skill's own text says to read them too, not only the server's note
            assert "`docs_to_fetch`" in skill["text"], identity
        else:
            assert "next" not in skill and "docs_to_fetch" not in skill
    assert deferred  # the big rituals (bomdia, sextou) do not carry their docs whole


@pytest.mark.parametrize("lang,other", [("pt", "en"), ("en", "pt")])
def test_doc_returns_one_support_doc_filled_in_the_language_asked(book, lang, other):
    tracker = book.get("bomdia", lang=lang, doc="tracker.md")
    assert set(tracker) == {"skill", "lang", "source", "doc", "text"}
    assert tracker["skill"] == book.get("bomdia", lang=lang)["name"] and tracker["lang"] == lang
    assert tracker["doc"] == "tracker.md" and tracker["source"] == "server"
    assert tracker["text"] == _fill(book.editions[lang][1]["tracker.md"], book.get("bomdia", lang=lang)["company"])
    assert "{{" not in tracker["text"] and "Acme" in tracker["text"]
    assert tracker["text"] != book.get("bomdia", lang=other, doc="tracker.md")["text"]
    # any name or alias of the skill, the doc with or without .md, any case
    assert book.get("/abrir-pacote", lang=lang, doc=" Tracker ")["text"] == tracker["text"]


@pytest.mark.parametrize("doc", ["nope.md", "projetos.md", "../tracker.md", "SKILL.md", ""])
def test_doc_not_listed_by_the_skill_is_not_found(book, doc):
    # projetos.md exists, but bomdia does not list it
    with pytest.raises(IhoError) as exc:
        book.get("bomdia", doc=doc)
    assert exc.value.status == 404 and exc.value.code == "doc_not_found"
    listed = exc.value.message.split("Its docs: ")[1]
    assert "tracker.md" in listed and "projetos.md" not in listed
    with pytest.raises(IhoError) as exc:
        book.get("nope", doc="tracker.md")
    assert exc.value.code == "skill_not_found"


def test_os_get_skill_doc_over_mcp(server):
    base, _ = server

    async def run():
        async with httpx.AsyncClient(headers={"Authorization": f"Bearer {TOKEN}"}) as http:
            async with streamable_http_client(f"{base}/mcp", http_client=http) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = {t.name: t for t in (await session.list_tools()).tools}
                    brief = await call(session, "os_get_skill", {"name": "bomdia"})
                    doc = await call(session, "os_get_skill", {"name": "bomdia", "doc": "tracker.md", "lang": "en"})
                    bad = await call(session, "os_get_skill", {"name": "bomdia", "doc": "nope.md"})
                    return tools, brief, doc, bad

    tools, brief, doc, bad = asyncio.run(run())
    assert "doc" in tools["os_get_skill"].inputSchema["properties"]
    assert "docs_to_fetch" in tools["os_get_skill"].description
    assert any(d["name"] == "tracker.md" for d in brief["docs_to_fetch"])
    assert len(json.dumps(brief, ensure_ascii=False)) < SKILL_BUDGET + 5_000
    assert doc["doc"] == "tracker.md" and doc["lang"] == "en" and "{{" not in doc["text"]
    assert bad["error"].startswith("doc_not_found")


# The short memory: wiki/memory.md, written by the rituals ------------------------------------------------

@pytest.mark.parametrize("lang,limit,ask", [("pt", "3.500", "lembre que eu prefiro X"),
                                            ("en", "3,500", "remember that I prefer X")])
def test_rituals_write_the_short_memory_and_lint_checks_it(book, lang, limit, ask):
    skills, docs = book.editions[lang]
    brain = " ".join(docs["brain.md"].split())
    assert "`wiki/memory.md`" in brain and (f"{limit} caracteres" in brain or f"{limit} characters" in brain)
    assert "`wiki/index.md`" in brain and "`wiki/overview.md`" in brain
    # the five sections, private, and nothing that should not go into every conversation
    assert "`updated: AAAA-MM-DD`" in brain and "`visibility: private`" in brain and "`sensitive: true`" in brain
    assert "`brain_push` com `base_head`" in brain or "`brain_push` with `base_head`" in brain
    # outside the rituals, only a direct request, and only the preferences section
    assert ask in brain and "`brain_edit`" in brain
    for identity in ("bomdia", "fechar-pacote", "sextou", "setup-brain", "lint"):
        body = " ".join(skills[identity].body.split())
        assert "`wiki/memory.md`" in body, identity
        assert "Memória curta" in body or "Short memory" in body, identity
    wrap_up = " ".join(skills["fechar-pacote"].body.split())
    assert "`raw/sessoes/`" in wrap_up and "`wiki/overview.md`" in wrap_up and "diff" in wrap_up
    # the morning brief reads it every day and rewrites it only when the wrap-up did not run
    morning = " ".join(skills["bomdia"].body.split())
    assert "`updated` anterior a ontem" in morning or "`updated` before yesterday" in morning
    assert "Em jogo agora" in morning or "At stake now" in morning
    assert "raw/sessoes/` de ontem e de hoje" in brain or "yesterday's and today's `raw/sessoes/`" in brain
    lint = " ".join(skills["lint"].body.split())
    assert limit in lint and "7" in lint and "`updated`" in lint and "`[[link]]`" in lint
