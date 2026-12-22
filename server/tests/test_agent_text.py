"""Off the Agents plan the model reads no word about agents; on it, the same text as before (iho.agent_text)."""
from __future__ import annotations

import asyncio
import json
import re
from datetime import timedelta

import pytest

from iho.actor import Actor
from iho.agent_text import agents_text
from iho.config import Settings
from iho.server import DAILY_BRIEF_NOTICE, create_application
from iho.skillbook import SkillBook
from iho.tracker import db as tracker_db
from iho.tracker import org
from iho.tracker.auth import Identity, get_or_create_person
from iho.tracker.models import utcnow
from iho.tracker.routers import digest
from iho.tracker.service import Tracker

A, Z = "<!-- agents -->", "<!-- /agents -->"
# What only an instance with agents may say. "agent" alone stays: it also names the assistant itself.
AGENT_TEXT = re.compile(
    r"personal.agent|agentes? pessoa|agents_run|agent_approval|meus-agentes|novo-agente|my-agents|new-agent"
    r"|routine_last_run_at|tarefa agendada|scheduled task|rotina de agentes|agents routine|automated run"
    r"|execução automática|routine or an? agent|rotina ou agente|or (?:an )?agent\b|ou agente\b|pauses the agents"
    r"|paused agents|agents never write|agent brain|Agents can|Se for agente|For an agent|e de agentes|agentes`", re.I)


def test_markers_go_and_the_text_stays_with_agents_on():
    text = f"Antes.\n\n{A}\n## Agentes\n\nfaz algo.\n\n{Z}\nDepois, com{A} ou sem{Z} agente.\n"
    assert agents_text(text, True) == "Antes.\n\n## Agentes\n\nfaz algo.\n\nDepois, com ou sem agente.\n"
    assert agents_text(text, False) == "Antes.\n\nDepois, com agente.\n"
    # a piece of a line may run into the next one
    assert agents_text(f"a{A} b\n c{Z} d", False) == "a d"
    assert agents_text("nada marcado", False) == "nada marcado"
    for broken in (f"{A} sem fim", f"fim {Z} sem começo", f"{A}{A}{Z}{Z}"):
        with pytest.raises(ValueError, match="unbalanced"):
            agents_text(broken, True)


def _settings(tmp_path, **extra) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", auth_mode="dev", dev_token="x" * 24,
                    dev_user="ana@example.com", admin_emails="ana@example.com",
                    public_url="https://os.example.com", **extra)


def _served(book: SkillBook) -> dict[str, str]:
    """Every server skill and support doc, both editions, as os_get_skill serves it."""
    out = {}
    for lang, (skills, docs) in book.editions.items():
        for identity in skills:
            got = book.get(identity, lang=lang)
            out[f"{lang}/{identity}"] = "\n".join((got["description"], got["when"], got["text"]))
            for d in book.editions[lang][0][identity].docs:
                out[f"{lang}/{identity}/{d}"] = book.get(identity, lang=lang, doc=d)["text"]
        out.update({f"{lang}/{d}": text for d, text in docs.items()})
    return out


def test_skills_off_the_plan_say_nothing_about_agents(tmp_path):
    served = _served(SkillBook(_settings(tmp_path)))
    for name, text in served.items():
        assert "agents -->" not in text, name
        assert not AGENT_TEXT.search(text), (name, AGENT_TEXT.search(text).group(0))
    assert "## Visão do time" in served["pt/tracker.md"] and "### Posso fazer" in served["pt/bomdia"]


def test_skills_on_the_plan_keep_their_agent_text_without_markers(tmp_path):
    book = SkillBook(_settings(tmp_path, personal_agents=True))
    served = _served(book)
    assert not [n for n, t in served.items() if "agents -->" in t]
    assert "### Agentes pessoais" in served["pt/bomdia"] and "### Personal agents" in served["en/bomdia"]
    assert "## Agentes pessoais" in served["pt/tracker.md"]
    assert "2. **Sua fila** (abaixo).\n   Logo depois, **Agentes pessoais**" in served["pt/bomdia"]
    assert "Em execução\nautomática (rotina ou agente), não pergunta. Antes, leia" in served["pt/bomdia"]
    assert "13. **Agentes pessoais**" in served["pt/sextou"] and "13. **Personal agents**" in served["en/sextou"]
    assert "Logo depois, **Agentes pessoais**: uma linha" in served["pt/sextou"]
    assert {"pt/meus-agentes", "pt/novo-agente"} <= served.keys()



def _gaps(text: str) -> list[str]:
    """Numbered steps that skip a number (1, 2, 4): what a filter that drops an item leaves behind."""
    out, prev = [], None
    for line in text.splitlines():
        if line.startswith("#"):
            prev = None
        elif m := re.match(r"^(\d+)\. ", line):
            n = int(m.group(1))
            if prev is not None and n not in (1, prev + 1):
                out.append(f"{prev} -> {n}: {line[:50]}")
            prev = n
    return out


@pytest.mark.parametrize("on", [False, True])
def test_numbered_steps_read_in_order_with_or_without_agents(tmp_path, on):
    served = _served(SkillBook(_settings(tmp_path, personal_agents=on)))
    assert {name: g for name, text in served.items() if (g := _gaps(text))} == {}

def _surface(tmp_path, **extra) -> tuple[str, list]:
    app = create_application(_settings(tmp_path, **extra))
    mcp = app.state.mcp
    return mcp.instructions, asyncio.run(mcp.list_tools())


def test_tools_and_instructions_off_the_plan_say_nothing_about_agents(tmp_path):
    instructions, tools = _surface(tmp_path)
    assert not AGENT_TEXT.search(instructions) and "agents -->" not in instructions
    assert "Act only for the signed-in person (iho_whoami)." in instructions
    by_name = {t.name: t for t in tools}
    for tool in tools:
        text = json.dumps({"description": tool.description, "schema": tool.inputSchema}, ensure_ascii=False)
        assert "agents -->" not in text, tool.name
        assert not AGENT_TEXT.search(text), (tool.name, AGENT_TEXT.search(text).group(0))
    for name in ("brain_list", "brain_read", "brain_search"):
        assert "agent" not in by_name[name].inputSchema["properties"], name
    for name in ("tracker_create_action", "tracker_update_action", "tracker_list_actions"):
        assert "personal_agent" not in by_name[name].inputSchema["properties"], name
    executor = json.dumps(by_name["tracker_close_action"].inputSchema["properties"]["executor"])
    assert '"human", "assisted"]' in executor and "agente pessoal" not in executor
    kind = by_name["tracker_record_event"].inputSchema["properties"]["kind"]["pattern"]
    assert kind == "^(follow_up_sent|follow_up_unanswered|process_step_changed|decision_not_shared|note)$"
    assert "human (the person did it" in by_name["tracker_close_action"].description
    assert not AGENT_TEXT.search(agents_text(DAILY_BRIEF_NOTICE, False))


def test_tools_and_instructions_on_the_plan_keep_the_agent_text(tmp_path):
    instructions, tools = _surface(tmp_path, personal_agents=True)
    assert "Act only for the signed-in person or agent (iho_whoami)." in instructions
    assert "Automated runs skip it." in instructions and "Personal agent requests" not in instructions
    by_name = {t.name: t for t in tools}
    assert "personal_agent field is set to its ref" in by_name["personal_agent_list"].description
    assert "personal_agent_usage" in by_name and "agent" in by_name["brain_read"].inputSchema["properties"]
    assert "personal_agent" in by_name["tracker_create_action"].inputSchema["properties"]
    assert "agents_run" in by_name["tracker_record_event"].inputSchema["properties"]["kind"]["pattern"]
    assert "agent" in by_name["tracker_close_action"].inputSchema["properties"]["executor"]["anyOf"][0]["enum"]
    assert "A personal agent run notes in the agent's name" in by_name["tracker_record_event"].description
    assert "(a person or an agent)" in by_name["iho_whoami"].description
    for tool in tools:
        assert "agents -->" not in json.dumps([tool.description, tool.inputSchema]), tool.name


# ------------------------------------------------------------------ tracker_digest for someone else
ORG = b"""| email | name | area | manager_email | team_code |
|---|---|---|---|---|
| bia@example.com | Bia | Vendas |  | V1 |
| ciro@example.com | Ciro | Vendas | bia@example.com | V2 |
"""
BIA, CIRO = Actor("bia@example.com", "test"), Actor("ciro@example.com", "test")


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db", org_source=lambda: ("head-1", ORG))
    yield tracker
    tracker.engine.dispose()


def _web_digest(person: str, viewer: str):
    """What GET /api/digest?person= gives the board's "ver como": the same router, signed in on the web."""
    db = tracker_db.SessionLocal()
    try:
        ident = Identity(email=viewer, via="web")
        org.apply(db, ident)
        ident.person = get_or_create_person(db, viewer)
        return digest.digest(person=person, as_of=None, since=None, db=db, ident=ident).model_dump(mode="json")
    finally:
        db.close()


def test_the_mcp_digest_of_someone_else_has_their_items_but_no_score(tracker):
    asked = tracker.run("tracker_create_action", {"waiting_on_email": "ciro@example.com",
                                                   "title": "Mandar a proposta"}, BIA)
    tracker.run("tracker_record_event", {"entity_type": "action", "entity_id": asked["id"],
                                         "kind": "follow_up_unanswered"}, BIA)
    since = (utcnow() - timedelta(days=2)).isoformat()

    # the board, for the manager: everything, adoption and the signals that score Ciro included
    web = _web_digest("ciro@example.com", "bia@example.com")
    assert web["adoption"] is not None
    assert "Pacote do dia nunca aberto por esta pessoa." in web["signals"]
    assert any("cobranca(s) sem acao" in s for s in web["signals"])

    # the MCP, for the same manager: Ciro's work items, no adoption, no signal that scores him
    mcp = tracker.run("tracker_digest", {"person": "ciro@example.com", "since": since}, BIA)
    assert mcp["person"]["email"] == "ciro@example.com" and mcp["adoption"] is None
    assert [a["id"] for a in mcp["assigned_to_me"]] == [asked["id"]]
    assert not [s for s in mcp["signals"] if "Pacote do dia" in s or "cobranca" in s]
    assert "Pacote do dia" not in json.dumps(mcp)

    # asking for someone else does not open their brief, and their own call still shows them everything
    own = tracker.run("tracker_digest", {"since": since}, CIRO)
    assert own["adoption"] is not None and own["adoption"]["first_open"] is not None
    assert any("cobranca(s) sem acao" in s for s in own["signals"])
    same = tracker.run("tracker_digest", {"person": "CIRO@example.com", "since": since}, CIRO)
    assert same["adoption"] is not None
