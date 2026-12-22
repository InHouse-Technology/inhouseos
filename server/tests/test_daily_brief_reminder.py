"""While today's daily brief (/bomdia) is unopened, the steps of another ritual the person asked for (the wrap-up,
the week, a meeting, a sweep) end with a note about it; no other tool result carries one."""
from __future__ import annotations

import asyncio
import json
from datetime import date, datetime

import httpx
import pytest

from conftest import TOKEN, mcp_session
from iho import server as server_module
from iho.config import Settings
from iho.skillbook import SkillBook
from iho.tracker import db as tracker_db
from iho.tracker import reminder as reminder_module
from iho.tracker.models import Absence, DigestOpen, Person
from iho.tracker.reminder import DigestReminder
from iho.tracker.service import Tracker
from iho.tracker.workdays import SP

THURSDAY = date(2026, 11, 26)
SATURDAY = date(2026, 11, 28)
CHRISTMAS = date(2026, 12, 25)  # a Friday


def at(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 9, 30, tzinfo=SP)


# ------------------------------------------------------------------------------------------ DigestReminder


@pytest.fixture
def people(tmp_path):
    """A tracker database with one person per case; returns a function to build a reminder for a day."""
    Tracker(tmp_path / "iho.db")
    db = tracker_db.SessionLocal()
    rows = {email: Person(email=email, active=active, adoption_exempt=exempt) for email, active, exempt in [
        ("aberto@example.com", True, False), ("fechado@example.com", True, False),
        ("isento@example.com", True, True), ("inativo@example.com", False, False),
        ("ferias@example.com", True, False)]}
    db.add_all(rows.values())
    db.flush()
    db.add(DigestOpen(person_id=rows["aberto@example.com"].id, day=THURSDAY, count=1))
    db.add(Absence(person_id=rows["ferias@example.com"].id, day=THURSDAY, reason="ferias"))
    db.commit()
    db.close()
    return lambda day: DigestReminder(tracker_db.SessionLocal, now=lambda: at(day))


def test_pending_only_for_an_active_person_who_has_not_opened_today(people):
    r = people(THURSDAY)
    assert r.pending("fechado@example.com")
    assert r.pending("Fechado@Example.com ")
    assert r.pending("nunca-usou@example.com")  # no tracker row yet: nothing opened
    assert not r.pending("aberto@example.com")
    assert not r.pending("isento@example.com")
    assert not r.pending("inativo@example.com")
    assert not r.pending("ferias@example.com")  # an absence registered for today


def test_no_reminder_on_weekends_or_holidays(people):
    for day in (SATURDAY, CHRISTMAS):
        r = people(day)
        assert not r.pending("fechado@example.com")
        assert not r.pending("nunca-usou@example.com")


def test_one_query_per_person_and_day_until_the_digest(people, monkeypatch):
    clock = [0.0]
    r = DigestReminder(tracker_db.SessionLocal, now=lambda: at(THURSDAY), monotonic=lambda: clock[0])
    asked = []
    query = r._query
    monkeypatch.setattr(r, "_query", lambda email, day: asked.append(email) or query(email, day))
    for _ in range(3):
        assert r.pending("fechado@example.com")
        assert not r.pending("aberto@example.com")
    assert asked == ["fechado@example.com", "aberto@example.com"]

    # the person opens the brief: the next call asks again
    db = tracker_db.SessionLocal()
    person = db.query(Person).filter(Person.email == "fechado@example.com").one()
    db.add(DigestOpen(person_id=person.id, day=THURSDAY, count=1))
    db.commit()
    db.close()
    assert r.pending("fechado@example.com")  # still cached
    r.forget("fechado@example.com")
    assert not r.pending("fechado@example.com")
    # opened holds for the rest of the day, whatever the clock
    clock[0] += 10 * reminder_module.PENDING_TTL
    assert not r.pending("fechado@example.com")
    assert asked == ["fechado@example.com", "aberto@example.com", "fechado@example.com"]


def test_pending_is_asked_again_after_its_ttl(people):
    clock = [0.0]
    r = DigestReminder(tracker_db.SessionLocal, now=lambda: at(THURSDAY), monotonic=lambda: clock[0])
    assert r.pending("fechado@example.com")
    db = tracker_db.SessionLocal()
    person = db.query(Person).filter(Person.email == "fechado@example.com").one()
    db.add(DigestOpen(person_id=person.id, day=THURSDAY, count=1))
    db.commit()
    db.close()
    assert r.pending("fechado@example.com")
    clock[0] += reminder_module.PENDING_TTL + 1
    assert not r.pending("fechado@example.com")


# ------------------------------------------------------------------------------------------ over /mcp


@pytest.fixture
def workday(monkeypatch):
    """Today counts as a business day, whatever the calendar says (the digest records the real today)."""
    monkeypatch.setattr(reminder_module, "is_business_day", lambda _day: True)


@pytest.fixture
def holiday(monkeypatch):
    monkeypatch.setattr(reminder_module, "is_business_day", lambda _day: False)


def notes(result) -> list[str]:
    return [part.text for part in result.content if (part.meta or {}).get("iho/notice") == "daily_brief"]


async def calls(session, *steps):
    return [await session.call_tool(name, args) for name, args in steps]


def run(base, *steps, token=TOKEN):
    return asyncio.run(mcp_session(base, lambda s: calls(s, *steps), token))


def test_no_note_before_the_person_has_a_brain(workday, server):
    # setup-os and setup-brain come first; setup-brain opens the first brief itself
    base, _ = server
    skill, created, later = run(base, ("os_get_skill", {"name": "fechar-pacote"}), ("brain_bootstrap", {}),
                                ("os_get_skill", {"name": "fechar-pacote"}))
    assert notes(skill) == []
    assert notes(later)  # with the brain, the brief waits to be opened


def test_only_another_ritual_carries_the_note_until_the_brief_is_opened(workday, server):
    base, _ = server
    _, whoami, created, listed, doc, brief, wrap_up, week, digest, after = run(
        base, ("brain_bootstrap", {}), ("iho_whoami", {}),
        ("tracker_create_action", {"waiting_on_email": "bia@example.com", "title": "Revisar contrato"}),
        ("os_list_skills", {}), ("os_get_skill", {"name": "fechar-pacote", "doc": "tracker.md"}),
        ("os_get_skill", {"name": "abrir pacote"}), ("os_get_skill", {"name": "wrap-up"}),
        ("os_get_skill", {"name": "sextou"}), ("tracker_digest", {}), ("os_get_skill", {"name": "reuniao"}))
    # no other tool result carries anything: not the brief, not a support doc, not a plain tool
    for result in (whoami, created, listed, doc, brief):
        assert not result.isError and notes(result) == []
    for result in (wrap_up, week):
        [note] = notes(result)
        assert "/bomdia" in note and "ana@example.com" in note and "the person decides" in note
        # the answer itself is untouched: the same JSON first, the note as one more block at the end
        assert len(result.content) == 2 and result.content[-1].text == note
        answer = json.loads(result.content[0].text)
        assert result.structuredContent in (None, answer)
    # once the brief is opened, no ritual carries it
    assert notes(digest) == [] and notes(after) == []


def test_the_note_rides_on_another_ritual_prompt_too(workday, server):
    base, _ = server

    async def flow(s):
        await s.call_tool("brain_bootstrap", {})
        return (await s.get_prompt("sextou"), await s.get_prompt("bomdia"), await s.get_prompt("compass"))

    week, brief, compass = asyncio.run(mcp_session(base, flow))
    assert len(week.messages) == 2 and "has not opened today's daily brief" in week.messages[-1].content.text
    # the brief carries no reminder about itself, and no tip right after /sextou taught the week's (iho.features)
    assert len(brief.messages) == 1
    assert len(compass.messages) == 1


def test_no_note_on_a_holiday(holiday, server):
    base, _ = server
    _, skill = run(base, ("brain_bootstrap", {}), ("os_get_skill", {"name": "sextou"}))
    assert notes(skill) == []


@pytest.mark.parametrize("row", [{"adoption_exempt": True}, {"active": False}])
def test_no_note_for_an_exempt_or_inactive_person(workday, server, row):
    base, _ = server
    db = tracker_db.SessionLocal()  # the server's tracker database
    db.add(Person(email="ana@example.com", **row))
    db.commit()
    db.close()
    _, skill, listed = run(base, ("brain_bootstrap", {}), ("os_get_skill", {"name": "sextou"}),
                           ("tracker_list_actions", {}))
    assert notes(skill) == [] and notes(listed) == []
    assert listed.structuredContent is not None


def test_no_note_for_an_agent(workday, server):
    base, _ = server

    async def register(s):
        await s.call_tool("brain_bootstrap", {})
        reg = await s.call_tool("agent_register", {"agent_id": "suporte-tech", "name": "Suporte Tech",
                                                   "owner_email": "ana@example.com", "description": "Bugs"})
        return reg, await s.call_tool("os_get_skill", {"name": "sextou"})

    reg, owner = asyncio.run(mcp_session(base, register))
    token = httpx.get(json.loads(reg.content[0].text)["token_link"]).text.strip()
    skill, listed = run(base, ("os_get_skill", {"name": "sextou"}), ("tracker_list_actions", {}), token=token)
    assert notes(skill) == [] and notes(listed) == [] and notes(reg) == []
    assert notes(owner)  # the owner herself still has her brief to open


def test_instructions_never_push_the_brief(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token=TOKEN, dev_user="ana@example.com")
    text = server_module.server_instructions(settings, SkillBook(settings))
    assert "suggest /bomdia" not in text and "once per work conversation" not in text
    assert "results end with a note" not in text


def test_with_notice_keeps_every_result_shape():
    from mcp.types import CallToolResult, TextContent
    note = TextContent(type="text", text="n", _meta={"iho/notice": "daily_brief"})
    text = TextContent(type="text", text="{}")
    assert server_module.with_notice({"a": 1}, note) == (
        [TextContent(type="text", text=json.dumps({"a": 1}, indent=2)), note], {"a": 1})
    assert server_module.with_notice(([text], {"b": 2}), note) == ([text, note], {"b": 2})
    assert server_module.with_notice([text], note) == [text, note]
    ok = server_module.with_notice(CallToolResult(content=[text], structuredContent={"c": 3}), note)
    assert ok.content == [text, note] and ok.structuredContent == {"c": 3}
    failed = CallToolResult(content=[text], isError=True)
    assert server_module.with_notice(failed, note) is failed
