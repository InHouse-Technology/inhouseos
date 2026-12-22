"""Agent notes (in the personal agent's name, with a proposal) and the owner's answer to a proposal."""
import pytest

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")
REF = "bia@example.com/preferencia"
PROPOSAL = {"summary": "Criar teste_3 = true na loja LCA", "tool": "apply_preference_change",
            "args": {"target_type": "store", "target_id": "61b3", "action": "create", "key": "teste_3", "value": "true"},
            "context": {"store": "LCA", "current_value": None}}


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db", personal_agent_exists=lambda ref: True)
    yield tracker
    tracker.engine.dispose()


def action(tracker, **extra):
    return tracker.run("tracker_create_action", {
        "waiting_on_email": BIA.email, "title": "Preferencia teste_3 na LCA", "personal_agent": REF,
        "done_definition": "teste_3 ativa na LCA.", **extra}, ANA)


def note(tracker, action_id, actor=BIA, **payload):
    return tracker.run("tracker_record_event", {"entity_type": "action", "entity_id": action_id, "kind": "note",
                                                "payload": {"text": "Previa feita", **payload}}, actor)


def answer(tracker, action_id, proposal_id, decision="approved", actor=BIA, **extra):
    return tracker.run("tracker_record_event", {
        "entity_type": "action", "entity_id": action_id, "kind": "agent_approval",
        "payload": {"proposal_id": proposal_id, "decision": decision, **extra}}, actor)


def notes(tracker, action_id):
    items = tracker.run("tracker_list_actions", {"personal_agent": REF}, BIA)["items"]
    return next(a for a in items if a["id"] == action_id)["notes"]


def test_agent_note_with_proposal_and_run_link(tracker):
    a = action(tracker)
    ev = note(tracker, a["id"], agent=REF, run_url="https://claude.ai/code/session_1", proposal=PROPOSAL)
    got = notes(tracker, a["id"])[0]
    assert got["id"] == ev["id"] and got["kind"] == "note" and got["by"] == BIA.email
    assert got["payload"]["agent"] == REF and got["payload"]["proposal"] == PROPOSAL
    assert got["payload"]["run_url"] == "https://claude.ai/code/session_1"


@pytest.mark.parametrize(("actor", "payload", "code"), [
    (ANA, {"agent": REF}, "not_agent_owner"),  # only the agent's owner writes in its name
    (BIA, {"agent": "bia@example.com/outro"}, "agent_mismatch"),
    (BIA, {"proposal": PROPOSAL}, "agent_required"),
    (BIA, {"run_url": "https://x"}, "agent_required"),
    (BIA, {"agent": REF, "run_url": "http://claude.ai/x"}, "invalid_run_url"),
    (BIA, {"agent": REF, "proposal": {"summary": "x"}}, "invalid_proposal"),
])
def test_agent_note_rules(tracker, actor, payload, code):
    a = action(tracker)
    with pytest.raises(IhoError) as exc:
        note(tracker, a["id"], actor=actor, **payload)
    assert exc.value.code == code


def test_plain_notes_are_unchanged(tracker):
    a = action(tracker)
    note(tracker, a["id"], actor=ANA)  # a person's note, no agent fields: as before
    assert notes(tracker, a["id"])[0]["payload"] == {"text": "Previa feita"}


def test_owner_answers_once_and_answer_comes_back_with_notes(tracker):
    a = action(tracker)
    prop = note(tracker, a["id"], agent=REF, proposal=PROPOSAL)
    ev = answer(tracker, a["id"], prop["id"], note="pode seguir", via="web", text="forjado")
    p = ev["payload"]
    assert ev["kind"] == "agent_approval" and p["decision"] == "approved" and p["proposal_id"] == prop["id"]
    assert p["via"] == "chat"  # the server decides the channel: MCP is chat, whatever the payload says
    assert p["text"].startswith("Aprovado pelo dono (pelo chat): Criar teste_3") and "pode seguir" in p["text"]
    latest = notes(tracker, a["id"])[0]
    assert latest["kind"] == "agent_approval" and latest["payload"]["proposal_id"] == prop["id"]
    with pytest.raises(IhoError) as exc:
        answer(tracker, a["id"], prop["id"], decision="rejected")
    assert (exc.value.status, exc.value.code) == (409, "already_decided")


@pytest.mark.parametrize(("who", "decision", "proposal", "code"), [
    (ANA, "approved", True, "not_agent_owner"),
    (BIA, "maybe", True, "invalid_decision"),
    (BIA, "approved", False, "unknown_proposal"),  # a note without a proposal is not answerable
])
def test_answer_rules(tracker, who, decision, proposal, code):
    a = action(tracker)
    target = note(tracker, a["id"], agent=REF, **({"proposal": PROPOSAL} if proposal else {}))
    with pytest.raises(IhoError) as exc:
        answer(tracker, a["id"], target["id"], decision=decision, actor=who)
    assert exc.value.code == code


def test_proposal_of_another_action_is_unknown(tracker):
    a, b = action(tracker), action(tracker, title="Outra preferencia", allow_duplicate=True)
    prop = note(tracker, a["id"], agent=REF, proposal=PROPOSAL)
    with pytest.raises(IhoError) as exc:
        answer(tracker, b["id"], prop["id"])
    assert exc.value.code == "unknown_proposal"


def test_without_the_agents_plan(tmp_path):
    tracker = Tracker(tmp_path / "t.db", personal_agent_exists=lambda ref: True)
    a = action(tracker)
    prop = note(tracker, a["id"], agent=REF, proposal=PROPOSAL)
    tracker.personal_agent_exists = None  # plan off
    try:
        with pytest.raises(IhoError) as exc:
            note(tracker, a["id"], agent=REF)
        assert exc.value.code == "personal_agents_unavailable"
        with pytest.raises(IhoError) as exc:
            answer(tracker, a["id"], prop["id"])
        assert exc.value.code == "personal_agents_unavailable"
        note(tracker, a["id"], actor=ANA)  # ordinary notes still work
    finally:
        tracker.engine.dispose()


# ---------------------------------------------------------------- results and the agent's track record
def cycle(tracker, decision="approved", status="applied"):
    """One proposal on a new action, the owner's answer and, when status is given, the run's result."""
    n = len(tracker.run("tracker_list_actions", {"personal_agent": REF, "status": "all"}, BIA)["items"])
    a = action(tracker, title=f"Preferencia teste_{n} na loja {n}", allow_duplicate=True)
    prop = note(tracker, a["id"], agent=REF, proposal=PROPOSAL)
    if decision:
        answer(tracker, a["id"], prop["id"], decision)
    if status:
        note(tracker, a["id"], agent=REF, result={"proposal_id": prop["id"], "status": status, "target_ref": "pref-1"})
    return a, prop


def test_result_comes_back_with_the_notes(tracker):
    a, prop = cycle(tracker)
    got = notes(tracker, a["id"])[0]["payload"]["result"]
    assert got == {"proposal_id": prop["id"], "status": "applied", "target_ref": "pref-1"}


@pytest.mark.parametrize(("decision", "result", "code"), [
    ("approved", {"status": "done"}, "invalid_result"),
    ("approved", {"status": "applied", "target_ref": ""}, "invalid_result"),
    ("approved", {"status": "applied", "proposal_id": 999}, "unknown_proposal"),
    (None, {"status": "applied"}, "not_approved"),  # the owner has not answered
    ("rejected", {"status": "applied"}, "not_approved"),
])
def test_result_rules(tracker, decision, result, code):
    a, prop = cycle(tracker, decision, status=None)
    with pytest.raises(IhoError) as exc:
        note(tracker, a["id"], agent=REF, result={"proposal_id": prop["id"], **result})
    assert exc.value.code == code


def test_result_needs_the_agent_and_comes_once(tracker):
    a, prop = cycle(tracker)
    for payload, code in (({"result": {"proposal_id": prop["id"], "status": "error"}}, "agent_required"),
                          ({"agent": REF, "result": {"proposal_id": prop["id"], "status": "error"}}, "already_reported")):
        with pytest.raises(IhoError) as exc:
            note(tracker, a["id"], **payload)
        assert exc.value.code == code


def record_of(tracker):
    return tracker.personal_agent_usage(30)[REF]["track_record"]["apply_preference_change"]


def test_track_record_counts_and_clean_streak(tracker):
    cycle(tracker)
    cycle(tracker, status="verify_failed")  # ends the streak counted from the newest
    cycle(tracker)
    cycle(tracker, status="context_changed")  # neither adds nor breaks
    cycle(tracker)
    cycle(tracker, status=None)  # approved, not applied yet: neither
    cycle(tracker, decision=None, status=None)  # waiting on the owner: neither
    rec = record_of(tracker)
    assert {k: rec[k] for k in ("proposals", "approved", "rejected", "applied", "verify_failed",
                                "context_changed", "error", "clean_streak", "suggest_autonomy")} == {
        "proposals": 7, "approved": 6, "rejected": 0, "applied": 3, "verify_failed": 1,
        "context_changed": 1, "error": 0, "clean_streak": 2, "suggest_autonomy": False}
    assert rec["last_failure_at"]
    cycle(tracker, decision="rejected", status=None)
    assert record_of(tracker)["clean_streak"] == 0 and record_of(tracker)["rejected"] == 1


def test_a_clean_streak_suggests_more_autonomy(tracker, monkeypatch):
    import iho.tracker.service as service

    monkeypatch.setattr(service, "AUTONOMY_STREAK", 3)
    for _ in range(3):
        cycle(tracker)
    assert record_of(tracker)["clean_streak"] == 3 and record_of(tracker)["suggest_autonomy"] is True
    assert tracker.personal_agent_usage(30)[REF]["requests"] == 3
