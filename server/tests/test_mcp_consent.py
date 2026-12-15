"""What the model reads through MCP asks before storing, runs rituals only when asked and describes, not judges.

Automatic notes need the person's own yes (autosave, in their brain); rituals start on a slash command or an explicit
request, never on a greeting; the hosted edition's disclosures reach the model without their markers; and event kinds
and suggestion outcomes have neutral names through MCP, mapped to the stored ones with no migration.
"""
from __future__ import annotations

import asyncio
import json
import re

import pytest

from conftest import MANAGED, call, mcp_session
from iho.actor import Actor
from iho.config import Settings
from iho.errors import IhoError
from iho.server import APPROVAL_IN_CHAT, APPROVAL_ON_SCREEN, server_instructions
from iho.skillbook import SkillBook
from iho.tracker.service import Tracker

GREETING = re.compile(r'"(bom dia|boa tarde|boa noite|tchau|oi|olá|good morning|good night|hi|hello|bye|finish|'
                      r"encerrar|it's friday)\"", re.I)


def _settings(tmp_path, **extra) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", auth_mode="iht", iht_issuer="https://iht.test",
                    oidc_client_id="c", oidc_client_secret="s", public_url="https://os.example.com",
                    personal_agents=True, **extra)


def _served(book: SkillBook) -> dict[str, str]:
    out = {}
    for lang, (skills, docs) in book.editions.items():
        for identity in skills:
            out[f"{lang}/{identity}"] = book.prompt(identity, lang=lang)
            out[f"{lang}/{identity}/list"] = json.dumps(book.list(lang=lang), ensure_ascii=False)
        out.update({f"{lang}/{d}": text for d, text in docs.items()})
    return out


# ------------------------------------------------------------------ F10: the hosted disclosures, without markers
def test_no_served_text_carries_the_private_markers_but_the_disclosures_stay(tmp_path):
    served = _served(SkillBook(_settings(tmp_path)))
    for name, text in served.items():
        assert "<!-- private -->" not in text and "<!-- /private -->" not in text, name
        assert "-->" not in text, name
    assert ("Termos de Uso, 8.3" in served["pt/setup-brain"]) == MANAGED
    assert ("Terms of Use, 8.3" in served["en/setup-brain"]) == MANAGED


# ------------------------------------------------------------------ F9: rituals only when asked
def test_no_ritual_starts_on_a_greeting(tmp_path):
    book = SkillBook(_settings(tmp_path))
    for lang, (skills, _) in book.editions.items():
        for identity, skill in skills.items():
            for field in (skill.description, skill.when):
                assert not GREETING.search(field), (lang, identity, GREETING.search(field).group(0))
    text = server_instructions(book.settings, book)
    assert not GREETING.search(text) and "/morning" not in text and "goodmorning" in text
    assert "a greeting alone is not a request" in text
    assert "Repeat every day" not in _served(book)["en/bomdia"] and "Repita a cada dia" not in _served(book)["pt/bomdia"]
    # /morning still answers, as the English daily brief, but nothing lists it
    assert book.get("morning", lang="en")["name"] == "goodmorning"
    assert "morning" not in json.dumps([s["aliases"] for s in book.list(lang="en")["skills"]])


def test_approvals_cover_only_this_connector(tmp_path):
    for text in (APPROVAL_ON_SCREEN, APPROVAL_IN_CHAT):
        assert text.startswith(" InHouseOS writes that affect others") and "messages" not in text and "PRs" not in text


def test_rituals_describe_instead_of_order(tmp_path):
    book = SkillBook(_settings(tmp_path))
    served = _served(book)
    for name, text in served.items():
        for order in ("without comment", "sem comentário", "rather than running it from memory",
                      "Before acting, read each", "Antes de agir, leia cada", "Follow this InHouseOS skill",
                      "Siga esta skill"):
            assert order not in text, (name, order)


# ------------------------------------------------------------------ F7: automatic notes need a yes
def test_instructions_note_on_their_own_only_with_autosave(tmp_path):
    settings = _settings(tmp_path)
    text = server_instructions(settings, SkillBook(settings))
    flat = " ".join(text.split())
    assert "written without asking only when iho_whoami shows autosave true" in flat
    assert "with null, only when the person says yes; with false, only when they ask" in flat
    # descriptions of what the tools find, not standing orders
    assert "brain_search finds what it holds" in flat
    assert "before answering" not in flat and "in conversations about" not in flat


def test_brain_md_memory_and_setup_ask_before_storing(tmp_path):
    served = _served(SkillBook(_settings(tmp_path)))
    for lang, heading in (("pt", "## Anotações automáticas"), ("en", "## Automatic notes")):
        assert heading in served[f"{lang}/brain.md"]
        assert "brain_set_autosave" in served[f"{lang}/setup-brain"] and "brain_set_autosave" in served[f"{lang}/bomdia"]
    assert "sem pedir o ok o que a" not in served["pt/brain.md"]
    assert "produced without asking for approval" not in served["en/brain.md"]
    assert "direto, sem ok à parte." not in served["pt/bomdia"]
    assert "directly, no separate approval." not in served["en/bomdia"]


def test_the_answer_lives_in_the_person_brain_and_never_answered_counts_as_no(server):
    base, _ = server

    async def flow(s):
        steps = [await call(s, "brain_set_autosave", {"agree": True})]  # before the brain: refused
        steps.append(await call(s, "brain_bootstrap"))
        steps += [await call(s, "iho_whoami"), await call(s, "brain_status")]
        steps.append(await call(s, "brain_set_autosave", {"agree": True}))
        steps += [await call(s, "iho_whoami"), await call(s, "brain_status")]
        steps.append(await call(s, "brain_set_autosave", {"agree": False}))
        steps += [await call(s, "iho_whoami"), await call(s, "brain_read", {"path": "wiki/settings.json"})]
        return steps

    missing, _, who0, status0, yes, who1, status1, no, who2, saved = asyncio.run(mcp_session(base, flow))
    assert missing["error"].startswith("brain_missing")
    assert who0["autosave"] is None and status0["autosave"] is None
    assert yes["autosave"] is True and who1["autosave"] is True and status1["autosave"] is True
    assert no["autosave"] is False and who2["autosave"] is False
    stored = json.loads(saved["content"])
    assert stored["autosave"] is False and re.fullmatch(r"\d{4}-\d{2}-\d{2}", stored["autosave_answered"])


# ------------------------------------------------------------------ F8 and F11: the tracker through MCP
ANA = Actor("ana@example.com", "test")


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db")
    yield tracker
    tracker.engine.dispose()


def test_event_kinds_have_neutral_names_and_the_stored_ones_stay(tracker):
    tool = next(t for t in tracker.catalog() if t["name"] == "tracker_record_event")
    text = json.dumps(tool)
    for stored in ("nudged", "nudge_ignored", "process_deviation", "decision_kept_private", "digest_missed_reason"):
        assert stored not in text, stored
    a = tracker.run("tracker_create_action", {"waiting_on_email": "bia@example.com", "title": "Mandar proposta"}, ANA)
    for shown, stored in (("follow_up_sent", "nudged"), ("follow_up_unanswered", "nudge_ignored"),
                          ("process_step_changed", "process_deviation"), ("decision_not_shared", "decision_kept_private")):
        got = tracker.run("tracker_record_event", {"entity_type": "action", "entity_id": a["id"], "kind": shown}, ANA)
        assert got["kind"] == shown
        with tracker.engine.connect() as db:
            kind = db.exec_driver_sql("SELECT kind FROM events WHERE id = ?", (got["id"],)).scalar_one()
        assert kind == stored  # the reports and the web screens read the stored kind


def test_the_mcp_never_asks_why_a_day_had_no_brief(tracker):
    with pytest.raises(IhoError, match="not recorded through MCP"):
        tracker.run("tracker_record_event", {"entity_type": "person", "entity_id": 1, "kind": "digest_missed_reason",
                                             "payload": {"day": "2026-11-24", "reason": "x"}}, ANA)
    mine = tracker.run("tracker_adoption", {}, ANA)
    digest = tracker.run("tracker_digest", {}, ANA)
    for result in (mine, digest):
        assert "unexplained" not in json.dumps(result) and '"reasons"' not in json.dumps(result)
    adoption = next(t for t in tracker.catalog() if t["name"] == "tracker_adoption")
    assert "unexplained" not in adoption["description"]


def test_suggestion_outcomes_are_the_assistants_own_log(tracker):
    tool = next(t for t in tracker.catalog() if t["name"] == "tracker_suggestion_outcome")
    assert "own log" in tool["description"] and "not a judgment of the person" in tool["description"]
