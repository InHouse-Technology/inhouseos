"""The feature catalog and its tips (LAB-428): what the person already uses comes from what the server sees, one
tip every other business day in the first weeks (then up to two on Friday afternoons, news first), never
something shown, used or declined, "no tips" respected, and the record counts how many tips became use."""
from __future__ import annotations

import asyncio
import sqlite3
from datetime import date, datetime, timedelta

import pytest
import yaml

from conftest import mcp_session
from iho import features as features_module
from iho.features import FIRST_WEEKS_DAYS, Features, load_catalog, parse_catalog, summary
from iho.tracker import db as tracker_db
from iho.tracker.models import DigestOpen, FeatureTip, Person
from iho.tracker.service import Tracker
from iho.tracker.workdays import SP

ANA = "ana@example.com"
MONDAY = date(2027, 3, 1)


def at(day: date, hour: int = 9) -> datetime:
    return datetime(day.year, day.month, day.day, hour, 0, tzinfo=SP)


@pytest.fixture
def world(tmp_path):
    tracker = Tracker(tmp_path / "iho.db")
    brain_paths: set[tuple[str, str]] = set()
    clock = [1000.0]

    def make(**extra) -> Features:
        return Features(has_brain_path=lambda email, path: (email, path) in brain_paths, language=lambda: "pt",
                        agents=extra.get("agents", False), daily_package=extra.get("daily_package", True),
                        business_day=lambda d: d.weekday() < 5, monotonic=lambda: clock[0])

    yield {"make": make, "brain": brain_paths, "clock": clock}
    tracker.engine.dispose()


def rows(email: str = ANA) -> dict[str, FeatureTip]:
    db = tracker_db.SessionLocal()
    try:
        person = db.query(Person).filter(Person.email == email).one()
        return {r.item: r for r in db.query(FeatureTip).filter(FeatureTip.person_id == person.id)}
    finally:
        db.close()


def ids(items) -> list[str]:
    return [f.id for f in items]


# ------------------------------------------------------------------------------------------ the catalog


def test_the_catalog_has_the_initial_items_in_both_languages():
    items = load_catalog()
    assert ids(items) == ["bomdia", "agendar-pacote", "reuniao", "plano-sugerido", "sextou", "sessoes", "compass",
                          "novo-projeto", "agentes-pessoais"]
    for f in items:
        for lang in ("pt", "en"):
            assert f.text[lang]["title"] and f.text[lang]["what"] and f.text[lang]["ask"]
            assert "Estoca" not in str(f.text[lang])
        assert f.rituals or f.tools or f.args or f.brain or f.digest
    by_id = {f.id: f for f in items}
    assert by_id["agendar-pacote"].requires == "daily_package" and "setup-brain" in by_id["agendar-pacote"].offered_in
    assert by_id["agentes-pessoais"].requires == "agents"
    assert by_id["plano-sugerido"].args == (("tracker_create_action", "suggested_plan"),
                                            ("tracker_update_action", "suggested_plan"))


@pytest.mark.parametrize("change,error", [
    (lambda i: i.pop("added"), "added must be a date"),
    (lambda i: i.update(requires="gold"), "requires"),
    (lambda i: i.update(signal={}), "signal"),
    (lambda i: i["en"].pop("ask"), "en needs"),
    (lambda i: i.update(color="blue"), "unknown keys"),
])
def test_a_broken_item_is_refused(change, error):
    raw = yaml.safe_load((features_module.package_files("iho") / "catalog" / "features.yaml").read_text("utf-8"))
    change(raw[0])
    with pytest.raises(ValueError, match=error):
        parse_catalog(raw)
    with pytest.raises(ValueError, match="repeated id"):
        parse_catalog([raw[1], raw[1]])


def test_plans_off_leave_their_items_out(world):
    assert "agentes-pessoais" not in world["make"]().by_id
    assert "agentes-pessoais" in world["make"](agents=True).by_id
    assert "agendar-pacote" not in world["make"](daily_package=False).by_id


# ------------------------------------------------------------------------------------------ signals


def test_rituals_tools_and_arguments_count_as_use(world):
    f = world["make"]()
    now = at(MONDAY)
    assert f.observe(ANA, "os_get_skill", {"name": "sextou"}, "sextou", now) == ["sextou"]
    assert f.observe(ANA, "tracker_create_project", {}, None, now) == ["novo-projeto"]
    # the plan counts only when the call sets it
    assert f.observe(ANA, "tracker_update_action", {"id": 3, "title": "x"}, None, now) == []
    assert f.observe(ANA, "tracker_update_action", {"id": 3, "suggested_plan": None}, None, now) == []
    assert f.observe(ANA, "tracker_update_action", {"id": 3, "suggested_plan": {"steps": [1]}}, None, now) == [
        "plano-sugerido"]
    got = rows()
    assert got["sextou"].used_via == "ritual:sextou" and got["novo-projeto"].used_via == "tool:tracker_create_project"
    assert got["plano-sugerido"].used_via == "tool:tracker_update_action.suggested_plan"
    # seen once per process: the same signal again touches nothing
    assert f.observe(ANA, "os_get_skill", {"name": "sextou"}, "sextou", now) == []


def test_a_meeting_ingested_by_the_brief_is_not_the_meeting_ritual(world):
    f = world["make"]()
    now = at(MONDAY)
    f.observe(ANA, "os_get_skill", {"name": "bomdia"}, "bomdia", now)
    world["clock"][0] += 10 * 60
    assert f.observe(ANA, "os_get_skill", {"name": "reuniao"}, "reuniao", now) == []
    world["clock"][0] += 60 * 60
    assert f.observe(ANA, "os_get_skill", {"name": "reuniao"}, "reuniao", now) == ["reuniao"]


def test_the_ritual_that_offers_an_item_counts_as_showing_it(world):
    f = world["make"]()
    f.observe(ANA, "os_get_skill", {"name": "setup-brain"}, "setup-brain", at(MONDAY))
    row = rows()["agendar-pacote"]
    assert row.shown_via == "setup-brain" and row.used_at is None
    # the routine fetching its steps is the routine's own signal
    assert f.observe(ANA, "os_get_skill", {"name": "preparar-pacote"}, "preparar-pacote", at(MONDAY)) == [
        "agendar-pacote"]


def test_what_the_data_already_shows_is_never_taught(world):
    f = world["make"]()
    db = tracker_db.SessionLocal()
    person = Person(email=ANA)
    db.add(person)
    db.flush()
    db.add(DigestOpen(person_id=person.id, day=MONDAY, count=1))
    db.commit()
    db.close()
    world["brain"].add((ANA, "wiki/weekly/"))
    items = {i["id"]: i for i in f.catalog(ANA, at(MONDAY))["items"]}
    assert items["bomdia"]["used"] and items["sextou"]["used"] and not items["reuniao"]["used"]
    assert rows()["bomdia"].used_via == "digest" and rows()["sextou"].used_via == "brain:wiki/weekly/"


# ------------------------------------------------------------------------------------------ the pace


def test_one_tip_every_other_business_day_in_the_first_weeks(world):
    f = world["make"]()
    got = []
    for n in range(8):
        day = MONDAY + timedelta(days=n)
        got.append((day.strftime("%a"), ids(f.tip(ANA, at(day)))))
        assert f.tip(ANA, at(day, 16)) == []  # one a day at most
    # Mon, Wed, Fri, then Mon: never on the weekend, never twice the same item
    assert got == [("Mon", ["bomdia"]), ("Tue", []), ("Wed", ["agendar-pacote"]), ("Thu", []), ("Fri", ["reuniao"]),
                   ("Sat", []), ("Sun", []), ("Mon", ["plano-sugerido"])]
    shown = rows()
    assert {k for k, r in shown.items() if r.shown_via == "nota"} == {"bomdia", "agendar-pacote", "reuniao",
                                                                       "plano-sugerido"}
    assert all(r.shown_count == 1 for r in shown.values())


def test_used_declined_and_shown_items_are_skipped(world):
    f = world["make"]()
    f.observe(ANA, "tracker_digest", {}, None, at(MONDAY))  # uses the brief
    f.set_tips(ANA, at(MONDAY), not_now="agendar-pacote")
    f.catalog(ANA, at(MONDAY), "week")  # the week's To learn showed reuniao and plano-sugerido
    assert ids(f.tip(ANA, at(MONDAY + timedelta(days=2)))) == ["sextou"]


def test_no_tips_stops_them_and_tips_again_brings_them_back(world):
    f = world["make"]()
    assert f.set_tips(ANA, at(MONDAY), tips=False) == {"tips": False}
    assert f.tip(ANA, at(MONDAY)) == [] and f.tip(ANA, at(MONDAY), brief=True) == []
    week = f.catalog(ANA, at(MONDAY), "week")
    assert week["tips"] is False and week["items"] == []
    f.set_tips(ANA, at(MONDAY), tips=True)
    assert f.tip(ANA, at(MONDAY + timedelta(days=2)))
    # the catalog itself stays on request either way
    f.set_tips(ANA, at(MONDAY), tips=False)
    assert len(f.catalog(ANA, at(MONDAY))["items"]) == len(f.items)


def test_an_unknown_item_cannot_be_declined(world):
    with pytest.raises(Exception, match="No catalog item"):
        world["make"]().set_tips(ANA, at(MONDAY), not_now="teleporte")


def test_the_brief_offers_the_routine_first_whatever_the_pace(world):
    f = world["make"]()
    assert ids(f.tip(ANA, at(MONDAY))) == ["bomdia"]
    assert ids(f.tip(ANA, at(MONDAY, 10), brief=True)) == ["agendar-pacote"]
    assert rows()["agendar-pacote"].shown_via == "pacote"
    assert f.tip(ANA, at(MONDAY, 11), brief=True) == []  # the day already had its tip


def test_after_the_first_weeks_up_to_two_on_friday_afternoon_news_first(world):
    f = world["make"]()
    db = tracker_db.SessionLocal()
    db.add(Person(email=ANA, tips_since=MONDAY))
    db.commit()
    db.close()
    later = MONDAY + timedelta(days=FIRST_WEEKS_DAYS + 7)  # a Monday
    friday = later + timedelta(days=4)
    assert f.tip(ANA, at(later)) == [] and f.tip(ANA, at(friday, 10)) == []
    # added after the person's first tip: the routine and the plan (2026-12-22) are not news for a 2027 start,
    # so the order is the catalog's
    got = f.tip(ANA, at(friday, 15))
    assert len(got) == 2 and ids(got) == ["bomdia", "agendar-pacote"]
    assert f.tip(ANA, at(friday, 17)) == []


def test_news_come_first(world):
    f = world["make"]()
    db = tracker_db.SessionLocal()
    db.add(Person(email=ANA, tips_since=date(2026, 12, 1)))
    db.commit()
    db.close()
    week = f.catalog(ANA, at(MONDAY), "week")
    assert [i["id"] for i in week["items"]] == ["agendar-pacote", "plano-sugerido"]
    assert all(i["news"] for i in week["items"])
    assert {k: r.shown_via for k, r in rows().items()} == {"agendar-pacote": "sextou", "plano-sugerido": "sextou"}


# ------------------------------------------------------------------------------------------ on request


def test_the_catalog_puts_what_is_unused_first_and_records_it_as_shown(world):
    f = world["make"]()
    f.observe(ANA, "os_get_skill", {"name": "sextou"}, "sextou", at(MONDAY))
    got = f.catalog(ANA, at(MONDAY))
    assert got["lang"] == "pt" and got["tips"] is True
    assert [i["id"] for i in got["items"]][-1] == "sextou" and got["items"][-1]["used"]
    first = got["items"][0]
    assert set(first) >= {"id", "title", "what", "ask", "added", "news", "used"} and "shown" not in first
    assert {r.shown_via for k, r in rows().items() if k != "sextou"} == {"pergunta"}
    assert rows()["sextou"].shown_at is None  # in use: never recorded as taught
    again = f.catalog(ANA, at(MONDAY), "screen")
    assert again["items"][0]["shown"]["via"] == "pergunta"  # what was shown, when and where


def test_the_summary_counts_tips_that_became_use(world):
    f = world["make"]()
    assert ids(f.tip(ANA, at(MONDAY))) == ["bomdia"]
    f.observe(ANA, "tracker_digest", {}, None, at(MONDAY, 12))
    f.observe("bia@example.com", "os_get_skill", {"name": "sextou"}, "sextou", at(MONDAY))
    f.set_tips("bia@example.com", at(MONDAY), tips=False, not_now="reuniao")
    db = tracker_db.SessionLocal()
    try:
        people = [p.id for p in db.query(Person)]
        got = summary(db, people)
    finally:
        db.close()
    assert got["items"]["bomdia"] == {"shown": 1, "used_after_shown": 1, "used_unshown": 0, "not_now": 0}
    assert got["items"]["sextou"]["used_unshown"] == 1 and got["items"]["reuniao"]["not_now"] == 1
    assert got["shown"] == 1 and got["used_after_shown"] == 1 and got["tips_off"] == 1


# ------------------------------------------------------------------------------------------ the database


def test_an_older_database_gets_the_columns(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, email VARCHAR(255) UNIQUE, name VARCHAR(255), "
                     "slack_handle VARCHAR(100), active BOOLEAN, adoption_exempt BOOLEAN DEFAULT 0, created_at DATETIME)")
        conn.execute("INSERT INTO people (email, active) VALUES ('ana@example.com', 1)")
    tracker = Tracker(path)
    try:
        with sqlite3.connect(path) as conn:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(people)")}
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"tips_since", "tips_off_at"} <= cols and "feature_tips" in tables
    finally:
        tracker.engine.dispose()


# ------------------------------------------------------------------------------------------ through the server


@pytest.fixture
def workday(monkeypatch):
    """Today counts as a business day, whatever the calendar says."""
    from iho.tracker import reminder, workdays
    monkeypatch.setattr(workdays, "is_business_day", lambda _d: True)
    monkeypatch.setattr(reminder, "is_business_day", lambda _d: True)


def notes(result, kind: str = "feature_tip") -> list[str]:
    return [p.text for p in result.content if (p.meta or {}).get("iho/notice") == kind]


def run(base, *steps, token=None):
    from conftest import TOKEN

    async def calls(s):
        return [await s.call_tool(name, args) for name, args in steps]
    return asyncio.run(mcp_session(base, calls, token or TOKEN))


def test_the_first_answer_of_the_day_carries_one_tip_after_the_request(workday, server):
    base, _ = server
    created, listed, again = run(base, ("brain_bootstrap", {}), ("tracker_list_actions", {}),
                                 ("tracker_list_actions", {}))
    tip = notes(created) or notes(listed)
    assert len(tip) == 1 and "a tip for ana@example.com" in tip[0]
    assert "After answering the request" in tip[0] and "never before the answer nor instead of it" in tip[0]
    assert "Pacote do dia (/bomdia)" in tip[0] and 'Exemplo: "bom dia"' in tip[0]
    assert notes(again) == []  # once a day
    assert listed.structuredContent is not None or not listed.isError  # the result itself is untouched


def test_never_inside_a_routine_nor_for_an_agent_nor_with_no_tips(workday, server):
    base, settings = server
    routine, listed = run(base, ("brain_bootstrap", {}), ("os_get_skill", {"name": "preparar-pacote"}),
                          ("tracker_list_actions", {}))[1:]
    assert notes(routine) == [] and notes(listed) == []
    # the routine fetching its steps is its own signal
    assert rows()["agendar-pacote"].used_via == "ritual:preparar-pacote"


def test_no_tips_is_recorded_and_respected(workday, server):
    base, _ = server
    off, listed = run(base, ("brain_bootstrap", {}), ("os_tips", {"tips": False}), ("tracker_list_actions", {}))[1:]
    assert json_of(off) == {"tips": False}
    assert notes(off) == [] and notes(listed) == []
    catalog = json_of(run(base, ("os_features", {}))[0])
    assert catalog["tips"] is False and len(catalog["items"]) >= 8
    assert json_of(run(base, ("os_features", {"purpose": "week"}))[0])["items"] == []


def test_the_brief_ends_with_the_routine_offer(workday, server):
    base, _ = server
    brief = run(base, ("brain_bootstrap", {}), ("os_get_skill", {"name": "bomdia"}))[1]
    tip = notes(brief)
    assert len(tip) == 1 and "Make it the brief's last line" in tip[0]
    assert "agende a rotina do pacote do dia" in tip[0] and 'doc="agendar-pacote.md"' in tip[0]


def test_setup_brain_offers_the_routine_itself_and_keeps_tips_out(workday, server):
    base, _ = server
    steps = run(base, ("os_get_skill", {"name": "setup-brain"}), ("brain_bootstrap", {}),
                ("os_get_skill", {"name": "abrir-pacote"}), ("tracker_list_actions", {}))
    assert all(notes(s) == [] for s in steps)
    assert rows()["agendar-pacote"].shown_via == "setup-brain"


def test_os_features_lists_what_is_unused_first_and_only_reads(workday, server):
    base, _ = server

    async def flow(s):
        await s.call_tool("os_get_skill", {"name": "sextou"})
        return (await s.list_tools()).tools, await s.call_tool("os_features", {})

    tools, got = asyncio.run(mcp_session(base, flow))
    by_name = {t.name: t for t in tools}
    assert by_name["os_features"].annotations.readOnlyHint and not by_name["os_tips"].annotations.readOnlyHint
    items = json_of(got)["items"]
    assert items[-1]["id"] == "sextou" and items[-1]["used"]
    assert "agentes-pessoais" not in {i["id"] for i in items}  # no Agents plan on this server


def json_of(result) -> dict:
    import json
    return json.loads(result.content[0].text)


# ------------------------------------------------------------------------------------------ the rituals' text


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_the_routine_guide_and_the_weeks_to_learn(tmp_path, lang):
    from iho.config import Settings
    from iho.skillbook import SkillBook

    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24, dev_user=ANA,
                        daily_package_hour=5, company_timezone="America/Recife")
    book = SkillBook(settings)
    guide = book.get("setup-brain", lang=lang, doc="agendar-pacote.md")["text"]
    assert "{{" not in guide and "05:15" in guide and "America/Recife" in guide
    for client in ("Claude Code", "ChatGPT", "/schedule", "Scheduled → New task"):
        assert client in guide
    assert ("preparar-pacote" if lang == "pt" else "prepare-package") in guide
    assert 'os_tips(not_now="agendar-pacote")' in guide
    setup = book.get("setup-brain", lang=lang)
    assert "agendar-pacote.md" in setup["text"] and "os_tips" in setup["text"]
    assert 'os_features(purpose="week")' in book.get("sextou", lang=lang)["text"]
    # no package from the server: the guide and the offer say off
    off = SkillBook(Settings(_env_file=None, data_dir=tmp_path / "off", auth_mode="dev", dev_token="x" * 24,
                             dev_user=ANA, daily_package=False))
    assert ("desligado" if lang == "pt" else '"off"') in off.get("setup-brain", lang=lang, doc="agendar-pacote.md")["text"]
