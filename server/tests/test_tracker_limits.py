"""Tetos folgados da OL (LAB-432): so contra abuso, porque a LLM le contexto, links, pronto, plano e notas inteiros."""
import json

import pytest

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.schemas import (APPROVAL_NOTE_MAX, DONE_DEFINITION_MAX, EVENT_PAYLOAD_MAX, ITEM_CONTEXT_MAX,
                                 MAX_CONTEXT_LINKS, MAX_PLAN_STEPS, PLAN_STEP_MAX)
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")


@pytest.fixture
def tracker(tmp_path):
    t = Tracker(tmp_path / "tracker.db")
    yield t
    t.engine.dispose()


def test_the_ceilings_are_high():
    assert (ITEM_CONTEXT_MAX, MAX_CONTEXT_LINKS, MAX_PLAN_STEPS, PLAN_STEP_MAX) == (50_000, 100, 30, 1_000)
    assert (DONE_DEFINITION_MAX, EVENT_PAYLOAD_MAX, APPROVAL_NOTE_MAX) == (5_000, 50_000, 5_000)


def test_a_full_action_fits_and_is_read_whole(tracker):
    a = tracker.run("tracker_create_action", {
        "waiting_on_email": BIA.email, "title": "Rever o contrato da Movix",
        "context": "c" * ITEM_CONTEXT_MAX, "done_definition": "d" * DONE_DEFINITION_MAX,
        "context_links": [{"url": f"https://example.com/{i}"} for i in range(MAX_CONTEXT_LINKS)],
        "suggested_plan": {"steps": [{"text": f"{i} " + "p" * (PLAN_STEP_MAX - 4), "who": "pessoa"}
                                     for i in range(MAX_PLAN_STEPS)]}}, ANA)
    long_note = "n" * (EVENT_PAYLOAD_MAX - 100)
    tracker.run("tracker_record_event", {"entity_type": "action", "entity_id": a["id"], "kind": "note",
                                         "payload": {"text": long_note}}, BIA)
    md = tracker.run("tracker_get_action", {"action_id": a["id"]}, ANA)["briefing"]
    assert "c" * ITEM_CONTEXT_MAX in md and "d" * DONE_DEFINITION_MAX in md and long_note in md
    assert f"https://example.com/{MAX_CONTEXT_LINKS - 1}" in md and f"{MAX_PLAN_STEPS}. {MAX_PLAN_STEPS - 1} p" in md


@pytest.mark.parametrize("extra", [
    {"context": "c" * (ITEM_CONTEXT_MAX + 1)},
    {"done_definition": "d" * (DONE_DEFINITION_MAX + 1)},
    {"context_links": [{"url": f"https://example.com/{i}"} for i in range(MAX_CONTEXT_LINKS + 1)]},
    {"suggested_plan": {"steps": [{"text": "p", "who": "pessoa"}] * (MAX_PLAN_STEPS + 1)}},
    {"suggested_plan": {"steps": [{"text": "p" * (PLAN_STEP_MAX + 1), "who": "pessoa"}]}},
])
def test_above_a_ceiling_is_refused_and_nothing_is_written(tracker, extra):
    with pytest.raises(IhoError):
        tracker.run("tracker_create_action", {"waiting_on_email": BIA.email, "title": "Rever o contrato", **extra}, ANA)
    assert tracker.run("tracker_list_actions", {}, ANA)["items"] == []


def test_a_payload_above_the_ceiling_is_refused_with_its_size(tracker):
    a = tracker.run("tracker_create_action", {"waiting_on_email": BIA.email, "title": "Rever o contrato"}, ANA)
    payload = {"text": "n" * EVENT_PAYLOAD_MAX}
    with pytest.raises(IhoError) as err:
        tracker.run("tracker_record_event", {"entity_type": "action", "entity_id": a["id"], "kind": "note",
                                             "payload": payload}, BIA)
    assert str(EVENT_PAYLOAD_MAX) in err.value.message and str(len(json.dumps(payload))) in err.value.message
    assert tracker.run("tracker_list_actions", {}, ANA)["items"][0]["notes"] == []
