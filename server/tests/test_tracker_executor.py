"""Quem fez o done (executor): human, assisted ou agent, e a metrica de execucao no tracker_metrics."""
import json
import sqlite3

import pytest

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")
DORA = Actor("dora@example.com", "test")  # C-level
REF = "bia@example.com/preferencia"
PROPOSAL = {"summary": "Criar teste_3 = true na loja LCA", "tool": "apply_preference_change",
            "args": {"target_type": "store", "target_id": "61b3", "action": "create", "key": "teste_3", "value": "true"},
            "context": {"store": "LCA", "current_value": None}}


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db", personal_agent_exists=lambda ref: True)
    with tracker.engine.begin() as db:
        for email, manager, c_level in (("ana@example.com", "dora@example.com", 0),
                                        ("bia@example.com", "ana@example.com", 0),
                                        ("dora@example.com", None, 1)):
            db.exec_driver_sql("INSERT INTO org_people (email, area, manager_email, c_level, source, seen_at) "
                               "VALUES (?, 'Operações', ?, ?, 'brain', CURRENT_TIMESTAMP)", (email, manager, c_level))
    yield tracker
    tracker.engine.dispose()


def run(tracker, tool, args, actor=ANA):
    return tracker.run(tool, args, actor)


def action(tracker, title, sev=2, **extra):
    return run(tracker, "tracker_create_action", {"waiting_on_email": BIA.email, "title": title, "sev": sev,
                                                   "allow_duplicate": True, **extra})


def close(tracker, action_id, actor=ANA, **extra):
    return run(tracker, "tracker_close_action", {"action_id": action_id, "evidence": "https://x/1", **extra}, actor)


def agent_applies(tracker, action_id):
    """O ciclo do agente pessoal: proposta, ok do dono e o passo aplicado."""
    def note(**payload):
        return run(tracker, "tracker_record_event", {"entity_type": "action", "entity_id": action_id, "kind": "note",
                                                     "payload": {"text": "rotina", "agent": REF, **payload}}, BIA)
    prop = note(proposal=PROPOSAL)
    run(tracker, "tracker_record_event", {"entity_type": "action", "entity_id": action_id, "kind": "agent_approval",
                                          "payload": {"proposal_id": prop["id"], "decision": "approved"}}, BIA)
    note(result={"proposal_id": prop["id"], "status": "applied"})


def closed_payloads(tracker, action_id, kind="closed"):
    with tracker.engine.connect() as db:
        rows = db.exec_driver_sql("SELECT payload FROM events WHERE entity_type = 'action' AND entity_id = ? "
                                  "AND kind = ? ORDER BY id", (action_id, kind)).all()
    return [json.loads(p) for (p,) in rows]


def test_done_records_who_did_it(tracker):
    by_person = action(tracker, "Mandar contrato")
    by_assistant = action(tracker, "Abrir issue do bug")
    silent = action(tracker, "Revisar proposta")
    assert close(tracker, by_person["id"], executor="human")["executor"] == "human"
    assert close(tracker, by_assistant["id"], executor="assisted")["executor"] == "assisted"
    assert close(tracker, silent["id"])["executor"] is None  # nao informado, nunca human por padrao
    assert closed_payloads(tracker, by_assistant["id"])[0]["executor"] == "assisted"
    assert "executor" not in closed_payloads(tracker, silent["id"])[0]


def test_executor_rules(tracker):
    a = action(tracker, "Ligar para o fornecedor")
    with pytest.raises(IhoError, match="executor so vale com status done"):
        close(tracker, a["id"], status="moved", executor="human")
    with pytest.raises(IhoError, match="assisted"):  # agent so o servidor deduz
        close(tracker, a["id"], executor="agent")
    with pytest.raises(IhoError):
        close(tracker, a["id"], executor="robo")
    assert run(tracker, "tracker_list_actions", {})["items"][0]["status"] == "open"  # nada gravado


def test_personal_agent_applied_is_derived_over_what_was_sent(tracker):
    a = action(tracker, "Preferencia teste_3 na LCA", personal_agent=REF, done_definition="Preferência ativa.")
    agent_applies(tracker, a["id"])
    got = close(tracker, a["id"], actor=BIA, executor="human")
    assert got["executor"] == "agent"
    # uma acao do mesmo agente sem passo aplicado nao vira agent
    b = action(tracker, "Preferencia teste_4 na LCA", personal_agent=REF, done_definition="Preferência ativa.")
    assert close(tracker, b["id"], actor=BIA)["executor"] is None


def test_reopen_clears_the_executor_and_the_old_applied_step(tracker):
    a = action(tracker, "Preferencia teste_3 na LCA", personal_agent=REF, done_definition="Preferência ativa.")
    agent_applies(tracker, a["id"])
    close(tracker, a["id"], actor=BIA)
    reopened = run(tracker, "tracker_reopen_action", {"action_id": a["id"], "reason": "faltou a outra loja"})
    assert reopened["executor"] is None
    assert closed_payloads(tracker, a["id"], "reopened")[0]["previous_executor"] == "agent"
    # o passo aplicado antes da reabertura nao conta para o novo fechamento
    assert close(tracker, a["id"], actor=BIA, executor="assisted")["executor"] == "assisted"


def test_metrics_execution(tracker):
    for title, sev, executor in (("Um", 1, "assisted"), ("Dois", 2, "human"), ("Tres", 3, "human"),
                                 ("Quatro", 2, None)):
        a = action(tracker, title, sev=sev)
        close(tracker, a["id"], **({"executor": executor} if executor else {}))
    action(tracker, "Aberta")  # aberta nao conta
    gone = action(tracker, "Desistida")
    close(tracker, gone["id"], status="wontfix", reason="desistencia")  # so done conta

    ex = run(tracker, "tracker_metrics", {}, DORA)["execution"]
    o = ex["overall"]
    assert (o["done"], o["human"], o["assisted"], o["agent"], o["unknown"]) == (4, 2, 1, 0, 1)
    assert o["coverage"] == 0.75
    assert o["ai_share"] == 0.33  # 1 de 3 informadas
    assert o["ai_share_weighted"] == 0.5  # sev 1 pesa 3; os human pesam 2 + 1
    assert o["median_days_ai"] == 0 and o["median_days_human"] == 0
    assert ex["by_person"] == {}  # through MCP there is no per-person breakdown, even for leadership
    assert any("amostra pequena" in r for r in ex["reading"])

    # quem nao e lideranca ve o proprio agregado, sem por pessoa
    mine = run(tracker, "tracker_metrics", {}, BIA)["execution"]
    assert mine["overall"]["done"] == 4 and mine["by_person"] == {}
    # through MCP another person's metrics are refused, even for leadership
    with pytest.raises(IhoError, match="metricas de outra pessoa"):
        run(tracker, "tracker_metrics", {"person": ANA.email}, DORA)


def test_migration_derives_only_what_it_can(tmp_path):
    path = tmp_path / "tracker.db"
    t = Tracker(path, personal_agent_exists=lambda ref: True)
    by_agent = action(t, "Preferencia teste_3 na LCA", personal_agent=REF, done_definition="Preferência ativa.")
    agent_applies(t, by_agent["id"])
    close(t, by_agent["id"], actor=BIA)
    by_person = action(t, "Mandar contrato")
    close(t, by_person["id"], executor="human")
    t.engine.dispose()
    with sqlite3.connect(path) as db:  # base de antes do executor
        db.execute("ALTER TABLE actions DROP COLUMN executor")
    t = Tracker(path, personal_agent_exists=lambda ref: True)
    got = {a["id"]: a["executor"] for a in run(t, "tracker_list_actions", {"status": "all"})["items"]}
    assert got == {by_agent["id"]: "agent", by_person["id"]: None}
    t.engine.dispose()
