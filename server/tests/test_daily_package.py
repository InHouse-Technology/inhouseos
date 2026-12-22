"""The daily package (LAB-425): the server prepares what it knows before the conversation, a check-in rewrites
only what changed, an old package says it is old, only people who use InHouseOS get one, and the first answer of
the day (never a routine's, never an agent's) says it is ready."""
from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import date, datetime, timedelta

import httpx
import pytest
import uvicorn

from conftest import TOKEN, USER, _free_port, mcp_session
from iho import daily_package as dp
from iho import server as server_module
from iho.actor import Actor
from iho.brains import Brains, brain_repo
from iho.config import Settings
from iho.daily_package import PATH, DailyPackages, merge
from iho.gitstore import GitStore
from iho.links import LinkStore
from iho.server import INSTRUCTIONS_BUDGET, create_application, package_summary
from iho.sessions import Sessions
from iho.skillbook import SkillBook
from iho.tracker import db as tracker_db
from iho.tracker import reminder as reminder_module
from iho.tracker.models import DigestOpen, Person
from iho.tracker.service import Tracker
from iho.tracker.workdays import SP

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")
# the package is read as of a day a month ahead, so what was asked today is overdue by then
DAY = date.today() + timedelta(days=30)


def at(hour: int, minute: int = 0, day: date = DAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=SP)


def _settings(tmp_path, **extra) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24, dev_user=ANA.email,
                    public_url="https://os.example.com", **extra)


@pytest.fixture
def world(tmp_path):
    """A server's pieces without HTTP: brains (Ana's and the Playbook), the tracker and the preparer."""
    settings = _settings(tmp_path)
    settings.repos_dir.mkdir(parents=True)
    brains = Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))
    tracker = Tracker(settings.db_path)
    brains.bootstrap(ANA)
    clock = [0.0]
    packages = DailyPackages(settings, brains, Sessions(brains), language=lambda: "pt",
                             monotonic=lambda: clock[0], business_day=lambda _d: True)
    yield {"settings": settings, "brains": brains, "tracker": tracker, "packages": packages, "clock": clock}
    tracker.engine.dispose()


def run(tracker, name, actor=ANA, **args):
    return tracker.run(name, args, actor)


def package_text(world, day: date = DAY) -> str | None:
    _, files = world["brains"]._snapshot(brain_repo(ANA.email))
    data = files.get(PATH.format(day=day.isoformat()))
    return data.decode() if data is not None else None


def head(world) -> str:
    return world["brains"].git.head(brain_repo(ANA.email))


def section(text: str, title: str) -> str:
    return text.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0].strip()


def fill(world):
    t = world["tracker"]
    overdue = run(t, "tracker_create_action", waiting_on_email=ANA.email, title="Mandar o orçamento", sev=1)
    coming = run(t, "tracker_create_action", waiting_on_email=ANA.email, title="Revisar o contrato",
                 due_at=(DAY + timedelta(days=3)).isoformat())
    run(t, "tracker_create_action", waiting_on_email=BIA.email, title="Responder o fornecedor")
    plan = run(t, "tracker_create_action", waiting_on_email=ANA.email, title="Fechar o frete",
               due_at=(DAY + timedelta(days=40)).isoformat(),
               suggested_plan={"steps": [{"text": "Buscar a proposta", "who": "agente"},
                                         {"text": "Negociar o desconto", "who": "pessoa"}]})
    decision = run(t, "tracker_create_decision", question="Qual transportadora?", decider_email=ANA.email,
                   deadline=(date.today() + timedelta(days=5)).isoformat())
    return {"overdue": overdue["id"], "coming": coming["id"], "plan": plan["id"], "decision": decision["id"]}


# ------------------------------------------------------------------------------------------ prepare


def test_prepares_every_section_with_its_time(world):
    ids = fill(world)
    got = world["packages"].prepare(ANA.email, at(6, 40))
    assert got["autosave"] and set(dp.SECTIONS) <= set(got["rewritten"])
    text = package_text(world)
    assert f"title: Pacote do dia — {DAY.isoformat()}" in text and "visibility: private" in text
    assert "Preparado pelo servidor às 06:40 (America/Sao_Paulo)" in text
    assert text.count("_Servidor, 06:40._") == len(dp.SECTIONS)
    assert f"[OL-{ids['overdue']}](" in section(text, "Vencidas") and "venceu há" in section(text, "Vencidas")
    assert f'[OL-{ids["coming"]}](' in section(text, "Fila do dia")
    assert "Responder o fornecedor" in section(text, "Esperando outros")
    assert f"[D-{ids['decision']}](" in section(text, "Decisões paradas") and "você decide" in text
    assert "Revisar o contrato" in section(text, "Próximos dias")
    assert "1. Buscar a proposta (agente) 2. Negociar o desconto (você)" in section(text, "Planos sugeridos")
    assert "## Compass" in text and "## Sessões em andamento" in text
    # the routine's section is last and empty for now
    assert text.rstrip().endswith("Ainda não leu nada hoje._")
    assert got["counts"] == {"overdue": 1, "queue": 2, "waiting_others": 1, "stalled_decisions": 1, "coming": 1,
                             "plans": 1, "sessions": 0}


def test_the_server_never_counts_the_brief_as_opened(world):
    fill(world)
    world["packages"].prepare(ANA.email, at(6))
    db = tracker_db.SessionLocal()
    try:
        assert db.query(DigestOpen).count() == 0
    finally:
        db.close()


def test_sessions_in_progress_come_from_the_brain(world):
    sessions = Sessions(world["brains"])
    started = sessions.start(ANA, "Migrar o frete", next_step="falar com a Bia")
    sessions.start(ANA, "Conversa curta", state="done")
    world["packages"].prepare(ANA.email, at(6))
    lines = section(package_text(world), "Sessões em andamento")
    assert f"[s:{started['id']}](" in lines and "em andamento · próximo: falar com a Bia" in lines
    assert "Conversa curta" not in lines


def test_english_company_gets_english_headings(world):
    world["packages"].language = lambda: "en"
    world["packages"].prepare(ANA.email, at(6))
    text = package_text(world)
    assert "# Daily package" in text and "## Overdue" in text and "## Sources" in text and "_Server, 06:00._" in text


# ------------------------------------------------------------------------------------------ check-in


def test_a_check_in_rewrites_only_what_changed_and_keeps_the_routines_sources(world):
    ids = fill(world)
    p = world["packages"]
    p.prepare(ANA.email, at(6, 40))
    # the person's routine fills its section
    text = package_text(world)
    routine = "## Fontes\n\n### Slack — lida às 07:10\n\n- pedido do João (https://slack.example/p1)\n"
    world["brains"].commit(ANA, message="rotina", base_head=None,
                           items=[(PATH.format(day=DAY.isoformat()), (text.split("\n## Fontes\n")[0] + "\n" + routine).encode())])
    before = head(world)

    # nothing changed: no commit at all
    assert p.prepare(ANA.email, at(8))["rewritten"] == []
    assert head(world) == before

    # one action is done: only the sections it was in change, stamped with the check-in time
    run(world["tracker"], "tracker_close_action", action_id=ids["overdue"], status="done",
        evidence="enviado", expect_title_contains="orçamento")
    assert p.prepare(ANA.email, at(10))["rewritten"] == ["vencidas"]
    text = package_text(world)
    assert section(text, "Vencidas").startswith("_Servidor, 10:00._") and "_Nada._" in section(text, "Vencidas")
    assert section(text, "Fila do dia").startswith("_Servidor, 06:40._")
    assert "Preparado pelo servidor às 06:40" in text  # the first preparation stays in the header
    assert "### Slack — lida às 07:10\n\n- pedido do João (https://slack.example/p1)" in text
    assert text.index("\n## Compass") < text.index("\n## Fontes")


def test_merge_puts_a_missing_server_section_before_the_sources(world):
    old = "---\ntitle: x\n---\n\n# x\n\n## Fontes\n\n### E-mail — falhou às 07:00: sem conector\n"
    text, changed = merge(old, {"vencidas": ["- a"]}, day=DAY, at="08:00", lang="pt", settings=world["settings"])
    assert changed == list(dp.SECTIONS)
    assert text.index("\n## Vencidas") < text.index("\n## Fontes")
    assert "### E-mail — falhou às 07:00: sem conector" in text
    again, changed = merge(text, {"vencidas": ["- a"]}, day=DAY, at="10:00", lang="pt", settings=world["settings"])
    assert changed == [] and again == text


# ------------------------------------------------------------------------------------------ stale


def test_an_old_package_says_it_is_old(world):
    p = world["packages"]
    p.prepare(ANA.email, at(6))
    fresh = p.first_note(ANA.email, at(9))
    assert fresh["stale"] is False and fresh["prepared_at"] == fresh["checked_at"] == at(6)
    world["packages"].store._db.execute("UPDATE daily_packages SET announced = 0")
    late = p.first_note(ANA.email, at(15, 30))
    assert late["stale"] is True and late["age_hours"] == 9.5


def test_the_note_text_says_when_and_how_old(monkeypatch):
    summary = package_summary({"overdue": 2, "stalled_decisions": 1, "queue": 0}, True, "wiki/daily/x-pacote.md")
    assert summary == "2 overdue, 1 stalled decision(s) to decide; in wiki/daily/x-pacote.md"
    assert package_summary({}, False, "p").endswith("kept on the server, not in the brain (autosave off)")


# ------------------------------------------------------------------------------------------ who


def test_only_recent_users_with_a_brain_get_a_package(world):
    p, brains = world["packages"], world["brains"]
    now = at(6)
    for email in ("bia@example.com", "davi@example.com", "dani@example.com", "eva@example.com"):
        brains.bootstrap(Actor(email, "test"))
    p.store.seen(ANA.email, (now - timedelta(days=2)).timestamp())
    p.store.seen("bia@example.com", (now - timedelta(days=8)).timestamp())  # gone for more than a week
    p.store.seen("sem-brain@example.com", now.timestamp())  # no brain yet
    p.store.seen("bot@agents.iho", now.timestamp())  # an agent
    p.store.seen("dani@example.com", now.timestamp())  # left the company
    db = tracker_db.SessionLocal()
    davi = Person(email="davi@example.com")
    db.add_all([davi, Person(email="dani@example.com", active=False)])
    db.flush()
    db.add(DigestOpen(person_id=davi.id, day=now.date() - timedelta(days=3), count=1))  # opened a brief lately
    db.commit()
    db.close()
    assert p.active_people(now) == [ANA.email, "davi@example.com"]

    # the slot runs once, for them only
    assert p.tick(now) == 2 and p.tick(at(6, 30)) == 0
    assert package_text(world) is not None
    assert p.store.get("bia@example.com", DAY) is None and p.store.get("eva@example.com", DAY) is None


def test_slots_follow_the_settings(world, tmp_path):
    p = world["packages"]
    assert p.slots() == [6, 8, 10, 12, 14, 16, 18]
    assert p.due_slot(at(5, 59)) is None and p.due_slot(at(7, 30)) == 6 and p.due_slot(at(23)) == 18
    (tmp_path / "other").mkdir()
    settings = _settings(tmp_path / "other", daily_package_hour=5, daily_package_checkin_hours=3,
                         business_hours="9-17", company_timezone="America/Manaus")
    other = DailyPackages(settings, world["brains"], Sessions(world["brains"]), language=lambda: "pt",
                          business_day=lambda d: d.weekday() < 5)
    assert other.slots() == [5, 9, 12, 15] and str(other.zone) == "America/Manaus"
    saturday = DAY + timedelta(days=(5 - DAY.weekday()) % 7)
    assert other.due_slot(datetime(saturday.year, saturday.month, saturday.day, 10, tzinfo=other.zone)) is None
    for bad in ({"business_hours": "18-08"}, {"company_timezone": "Mars/Base"}, {"daily_package_hour": 24},
                {"daily_package_checkin_hours": 0}):
        with pytest.raises(ValueError):
            _settings(tmp_path / "bad", **bad)


def test_off_prepares_nothing(tmp_path):
    settings = _settings(tmp_path, daily_package=False)
    settings.repos_dir.mkdir(parents=True)
    brains = Brains(settings, GitStore(settings.repos_dir), LinkStore(settings.db_path))
    Tracker(settings.db_path)
    p = DailyPackages(settings, brains, Sessions(brains), language=lambda: "pt", business_day=lambda _d: True)
    p.store.seen(ANA.email, time.time())
    assert p.tick(at(6)) == 0


def test_autosave_off_prepares_without_writing(world):
    fill(world)
    world["brains"].set_autosave(ANA, False, DAY.isoformat())
    before = head(world)
    got = world["packages"].prepare(ANA.email, at(6))
    assert got["autosave"] is False and got["rewritten"] == [] and head(world) == before
    row = world["packages"].store.get(ANA.email, DAY)
    assert row["written"] is False and row["counts"]["overdue"] == 1


# ------------------------------------------------------------------------------------------ over /mcp


@pytest.fixture
def app_server(tmp_path, monkeypatch):
    """The server, with today as a business day; returns (base url, the preparer)."""
    monkeypatch.setattr(reminder_module, "is_business_day", lambda _day: True)
    port = _free_port()
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", public_url=f"http://127.0.0.1:{port}",
                        auth_mode="dev", dev_token=TOKEN, dev_user=USER, admin_emails=USER, registered_agents=True)
    app = create_application(settings)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not srv.started:
        if time.time() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", app.state.packages
    srv.should_exit = True
    thread.join(timeout=5)


def notes(result) -> list[str]:
    return [part.text for part in result.content if (part.meta or {}).get("iho/notice") == "daily_package"]


def calls(base, *steps, token=TOKEN):
    async def go(session):
        return [await session.call_tool(name, args) for name, args in steps]
    return asyncio.run(mcp_session(base, go, token))


def test_the_first_answer_of_the_day_carries_the_note_once(app_server):
    base, packages = app_server
    [created] = calls(base, ("brain_bootstrap", {}))
    assert notes(created) == []  # nothing prepared yet
    packages.prepare("ana@example.com")
    first, second, ritual = calls(base, ("iho_whoami", {}), ("tracker_list_actions", {}),
                                  ("os_get_skill", {"name": "sextou"}))
    [note] = notes(first)
    assert "ana@example.com's daily package for today is ready (prepared at" in note and "/bomdia" in note
    assert "may be out of date" not in note and "mention it once" in note
    assert f"wiki/daily/{date.today().isoformat()}-pacote.md" in note
    assert "and so does an agent" in note  # this server has registered agents
    # the answer is untouched: the note is one more block at the end
    assert json.loads(first.content[0].text)["email"] == "ana@example.com" and first.content[-1].text == note
    assert notes(second) == [] and notes(ritual) == []
    # the other ritual still carries the old reminder, since the brief is unopened
    assert any((p.meta or {}).get("iho/notice") == "daily_brief" for p in ritual.content)


def test_never_on_the_routines_calls(app_server):
    base, packages = app_server
    calls(base, ("brain_bootstrap", {}))
    packages.prepare("ana@example.com")
    steps, read, whoami = calls(base, ("os_get_skill", {"name": "preparar-pacote"}),
                                ("brain_read", {"path": "wiki/index.md"}), ("iho_whoami", {}))
    assert not steps.isError
    assert notes(steps) == [] and notes(read) == [] and notes(whoami) == []
    assert "## Fontes" in json.loads(steps.content[0].text)["text"]
    # the routine is over: the person's own first answer gets it
    packages._monotonic = lambda: time.monotonic() + dp.ROUTINE_QUIET + 1
    [later] = calls(base, ("iho_whoami", {}))
    assert len(notes(later)) == 1


def test_never_for_an_agent_and_never_after_the_brief_opens(app_server):
    base, packages = app_server

    async def register(s):
        await s.call_tool("brain_bootstrap", {})
        return await s.call_tool("agent_register", {"agent_id": "suporte-tech", "name": "Suporte Tech",
                                                    "owner_email": "ana@example.com", "description": "Bugs"})

    reg = asyncio.run(mcp_session(base, register))
    packages.prepare("ana@example.com")
    token = httpx.get(json.loads(reg.content[0].text)["token_link"]).text.strip()
    agent_calls = calls(base, ("iho_whoami", {}), ("tracker_list_actions", {}), token=token)
    assert all(notes(r) == [] for r in agent_calls)
    # the brief opened first: no note that day
    digest, whoami = calls(base, ("tracker_digest", {}), ("iho_whoami", {}))
    assert notes(digest) == [] and notes(whoami) == []


def test_opening_the_brief_ritual_is_not_where_the_note_goes(app_server):
    base, packages = app_server
    calls(base, ("brain_bootstrap", {}))
    packages.prepare("ana@example.com")
    brief, whoami = calls(base, ("os_get_skill", {"name": "bomdia"}), ("iho_whoami", {}))
    assert notes(brief) == [] and len(notes(whoami)) == 1


def test_every_call_counts_as_use(app_server):
    base, packages = app_server
    calls(base, ("brain_bootstrap", {}))
    assert "ana@example.com" in packages.active_people()


# ------------------------------------------------------------------------------------------ texts


def test_the_routine_ritual_ships_in_both_languages_and_reads_every_connector(tmp_path):
    book = SkillBook(_settings(tmp_path))
    pt = book.get("preparar-pacote", lang="pt")
    en = book.get("prepare-package", lang="en")
    assert pt["name"] == "preparar-pacote" and en["name"] == "prepare-package"
    assert "não só chat e e-mail" in pt["text"] and "not only chat\n   and email" in en["text"]
    assert "falhou às HH:MM" in pt["text"] and "failed at HH:MM" in en["text"]
    assert "nada sai da empresa" in pt["text"] and "nothing leaves the company" in en["text"]
    for brief, lang in ((book.get("bomdia", lang="pt"), "pt"), (book.get("bomdia", lang="en"), "en")):
        assert "AAAA-MM-DD-pacote.md" in brief["text"], lang


def test_instructions_budget_is_unchanged_and_names_the_routine(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="iht", iht_issuer="https://iht.test",
                        personal_agents=True, company_name="x" * 40, company_domain="acme.com")
    assert INSTRUCTIONS_BUDGET == 2000
    for screens in (True, False):
        text = server_module.server_instructions(settings, SkillBook(settings), screens=screens)
        assert len(text) <= INSTRUCTIONS_BUDGET and "preparar-pacote" in text
