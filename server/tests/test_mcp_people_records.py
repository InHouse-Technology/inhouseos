"""Through MCP, what the model reads names projects, not people who missed a duty; rules in the ritual texts are this
server's own behaviour, and offers wait for the person to ask (the seventh directory review, R4 and R5)."""
from __future__ import annotations

import asyncio
import json
from datetime import timedelta

import pytest

from conftest import MANAGED
from iho.actor import Actor
from iho.config import Settings
from iho.server import create_application
from iho.skillbook import SkillBook
from iho.tracker import db as tracker_db
from iho.tracker.auth import Identity, get_or_create_person
from iho.tracker.models import utcnow
from iho.tracker.routers import projects as projects_router
from iho.tracker.service import Tracker
from iho.tracker.tools import CATALOG

ANA = Actor("ana@example.com", "test")


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db")
    yield tracker
    tracker.engine.dispose()


def test_the_project_report_names_projects_not_people(tracker):
    tracker.run("tracker_create_project", {"slug": "frete", "name": "Frete", "owner_email": ANA.email}, ANA)
    tracker.run("tracker_post_project_update", {"slug": "frete", "farol": "at_risk", "summary": "Atrasou",
                                                "help_needed": "Decidir a transportadora"}, ANA)
    later = (utcnow() + timedelta(days=30)).isoformat()
    report = tracker.run("tracker_project_report", {"as_of": later, "since": (utcnow() - timedelta(days=1)).isoformat()}, ANA)
    assert report["missing"] == ["frete"] and report["late"] == ["frete"]
    assert report["help_needed"][0]["slug"] == "frete"
    text = json.dumps(report, ensure_ascii=False)
    assert ANA.email not in text and '"owner"' not in text and '"author"' not in text and "cycles_missed" not in text
    assert report["projects"][0]["status"]["state"] == "late"
    # the board on the web keeps the full view
    db = tracker_db.SessionLocal()
    try:
        Identity(email=ANA.email, person=get_or_create_person(db, ANA.email))
        full = projects_router.build_report(db, utcnow() + timedelta(days=30), None, None, False).model_dump()
    finally:
        db.close()
    assert full["projects"][0]["owner"]["email"] == ANA.email and full["projects"][0]["status"]["cycles_missed"] >= 1


def test_tracker_descriptions_are_the_assistants_log_and_counts():
    tools = {t["name"]: t["description"] for t in CATALOG}
    assert "expires as unanswered" in tools["tracker_create_suggestion"]
    assert "the assistant's own log of its suggestions, not a record about the person" in tools["tracker_create_suggestion"]
    assert "It names no one" in tools["tracker_project_report"] and "who has not posted" not in tools["tracker_project_report"]
    assert "give-up rate" not in json.dumps(tools)


def _settings(tmp_path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", auth_mode="dev", dev_token="x" * 24,
                    dev_user="ana@example.com", public_url="https://os.example.com")


def test_approval_and_brain_tools_describe_instead_of_ordering(tmp_path):
    mcp = create_application(_settings(tmp_path)).state.mcp
    tools = {t.name: " ".join(t.description.split()) for t in asyncio.run(mcp.list_tools())}
    assert "a tracker record or a Playbook change" in tools["os_request_approval"]
    assert "opening a PR" not in tools["os_request_approval"] and "sending a message" not in tools["os_request_approval"]
    assert "under the person's autosave choice" in tools["brain_edit"]


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_ritual_texts_limit_only_themselves_and_offer_on_request(tmp_path, lang):
    book = SkillBook(_settings(tmp_path))
    text = {name: " ".join(book.get(name, lang=lang)["text"].split())
            for name in ("bomdia", "setup-brain", "sextou", "setup-os", "compass")}
    docs = {d: " ".join(book.editions[lang][1][d].split()) for d in ("compass.md", "company.md", "tracker.md")}
    pt = lang == "pt"
    # the Compass "Never" list is what the rituals themselves do
    assert ("O que os próprios rituais do InHouseOS nunca fazem" if pt
            else "What the InHouseOS rituals themselves never do") in docs["compass.md"]
    assert ("conectores oficiais" if pt else "official connectors") not in docs["compass.md"]
    # another company's account: this server's rituals, not the person's other connectors
    assert ("mesmo se a pessoa disser" if pt else "even if the person says") not in docs["company.md"]
    # a missing connector is said once, at setup, not at the top of every brief
    assert ("no topo do pacote" if pt else "at the top\nof the brief") not in text["bomdia"]
    assert ("avisa no topo" if pt else "warns at the top") not in docs["company.md"]
    # the invitation and the shortcuts pack wait for the person to ask
    assert ("Se o admin pedir para convidar o time" if pt else "If the admin asks to invite the team") in text["setup-brain"]
    request = "Só quando a pessoa pedir atalhos" if pt else "Only when the person asks for shortcuts"
    assert (request in text["setup-brain"]) == MANAGED
    assert ("inhouse.technology/plugins/" in text["setup-brain"]) == MANAGED
    assert ("ofereça “Adicionar todos" if pt else "offer “Add all") not in text["setup-brain"]
    # no question about a day without a brief, no tool names hidden from the person
    assert ("Dia sem pacote e sem motivo" if pt else "A day without a brief and without a reason") not in text["sextou"]
    assert ("nomes de ferramentas" if pt else "tool names") not in text["setup-os"]
    assert "without comment" not in text["sextou"] and "give-up rate" not in docs["tracker.md"]


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_ritual_pages_and_meetings_follow_autosave(tmp_path, lang):
    book = SkillBook(_settings(tmp_path))
    pt = lang == "pt"
    bomdia = " ".join(book.get("bomdia", lang=lang)["text"].split())
    reuniao = " ".join(book.get("reuniao", lang=lang)["text"].split())
    brain = " ".join(book.editions[lang][1]["brain.md"].split())
    assert ("A página segue o `autosave`" if pt else "The page follows `autosave`") in bomdia
    assert ("sem esperar o ok" if pt else "without waiting for approval") not in bomdia
    assert ("sem o ok da página" if pt else "without the page approval") not in reuniao
    assert ("só com `autosave` `true`" if pt else "only with `autosave` `true`") in reuniao
    assert ("as páginas que os rituais escrevem" if pt else "the pages the rituals write") in brain
    assert ("toda conversa" if pt else "every conversation") not in brain
    assert ("diretivas" if pt else "directives") not in brain
    # the ritual preferences live in BRAIN.md, with CLAUDE.md read only as an older brain's fallback
    assert 'brain_read(path="BRAIN.md")' in brain and ("AGENTS.md` da\nraiz" not in brain)
