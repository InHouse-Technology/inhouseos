"""Desistida com motivo (LAB-238) e expiracao depois de 45 dias sem movimento (LAB-239)."""
import json
import sqlite3
from datetime import date, timedelta

import pytest

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.expiry import run_expiry
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db")
    yield tracker
    tracker.engine.dispose()


def run(tracker, tool, args, actor=ANA):
    return tracker.run(tool, args, actor)


def action(tracker, title, actor=ANA, **extra):
    return run(tracker, "tracker_create_action", {"waiting_on_email": "bia@example.com", "title": title, **extra}, actor)


def age(tracker, action_id, days, *, moved=True):
    """Leva a acao `days` dias para tras: pedido, bump e (moved) ultimo movimento."""
    old = (date.today() - timedelta(days=days)).isoformat()
    with tracker.engine.begin() as db:
        db.exec_driver_sql("UPDATE actions SET asked_at = ?, last_bump_at = ? WHERE id = ?", (old, old, action_id))
        if moved:
            db.exec_driver_sql("UPDATE actions SET moved_at = ? WHERE id = ?", (old, action_id))


def events(tracker, action_id, kind):
    with tracker.engine.connect() as db:
        rows = db.exec_driver_sql("SELECT payload, actor_id FROM events WHERE entity_id = ? AND kind = ? "
                                  "AND entity_type = 'action' ORDER BY id", (action_id, kind)).all()
    return [(json.loads(p) if p else None, actor) for p, actor in rows]


def test_wontfix_requires_a_reason_and_perdeu_sentido_requires_evidence(tracker):
    a = action(tracker, "Revisar contrato")
    with pytest.raises(IhoError, match="reason"):
        run(tracker, "tracker_close_action", {"action_id": a["id"], "status": "wontfix", "evidence": "nao vou"})
    with pytest.raises(IhoError, match="evidence"):
        run(tracker, "tracker_close_action", {"action_id": a["id"], "status": "wontfix", "reason": "perdeu_sentido"})
    with pytest.raises(IhoError, match="reason so vale com status wontfix"):
        run(tracker, "tracker_close_action", {"action_id": a["id"], "evidence": "feito", "reason": "desistencia"})
    # expirada e so do sistema
    with pytest.raises(IhoError):
        run(tracker, "tracker_close_action", {"action_id": a["id"], "status": "wontfix", "reason": "expirada",
                                              "evidence": "parado"})
    # done continua exigindo evidencia
    with pytest.raises(IhoError, match="evidence"):
        run(tracker, "tracker_close_action", {"action_id": a["id"]})

    lost = run(tracker, "tracker_close_action", {"action_id": a["id"], "status": "wontfix", "reason": "perdeu_sentido",
                                                 "evidence": "o fornecedor saiu; contrato cancelado"})
    assert (lost["status"], lost["closed_reason"]) == ("wontfix", "perdeu_sentido")
    assert events(tracker, a["id"], "closed")[0][0]["reason"] == "perdeu_sentido"

    reopened = run(tracker, "tracker_reopen_action", {"action_id": a["id"], "reason": "voltou"})
    assert reopened["closed_reason"] is None and reopened["status"] == "open"
    assert events(tracker, a["id"], "reopened")[0][0]["previous_reason"] == "perdeu_sentido"

    # desistencia: a propria pessoa desistindo, sem evidencia
    gave_up = run(tracker, "tracker_close_action", {"action_id": a["id"], "status": "wontfix", "reason": "desistencia"}, BIA)
    assert (gave_up["closed_reason"], gave_up["closed_evidence"]) == ("desistencia", None)


def test_old_wontfix_without_reason_survives_the_migration(tmp_path):
    path = tmp_path / "tracker.db"
    t = Tracker(path)
    a = action(t, "Antiga")
    t.engine.dispose()
    with sqlite3.connect(path) as db:  # base de antes do motivo e da expiracao
        db.execute("UPDATE actions SET status = 'wontfix', closed_evidence = 'desisti' WHERE id = ?", (a["id"],))
        db.execute("ALTER TABLE actions DROP COLUMN closed_reason")
        db.execute("ALTER TABLE actions DROP COLUMN moved_at")
        db.execute("UPDATE events SET at = '2026-01-10 12:00:00' WHERE entity_id = ?", (a["id"],))
    t = Tracker(path)
    old = run(t, "tracker_list_actions", {"status": "wontfix"})[ "items"][0]
    assert old["closed_reason"] is None
    # o ultimo movimento das que ja existiam sai do historico
    assert old["moved_at"] == "2026-01-10"
    t.engine.dispose()


def test_movement_resets_the_expiry_clock(tracker):
    a = action(tracker, "Mandar proposta")
    assert a["moved_at"] == date.today().isoformat() and a["expires_in"] == 45
    age(tracker, a["id"], 40)
    listed = run(tracker, "tracker_list_actions", {})["items"][0]
    assert listed["expires_in"] == 5
    # nota conta como movimento; cobranca registrada (nudged) nao
    run(tracker, "tracker_record_event", {"entity_type": "action", "entity_id": a["id"], "kind": "nudged"})
    assert run(tracker, "tracker_list_actions", {})["items"][0]["expires_in"] == 5
    run(tracker, "tracker_record_event", {"entity_type": "action", "entity_id": a["id"], "kind": "note",
                                          "payload": {"text": "mandei o rascunho"}})
    assert run(tracker, "tracker_list_actions", {})["items"][0]["expires_in"] == 45
    # edicao tambem
    age(tracker, a["id"], 40)
    run(tracker, "tracker_update_action", {"action_id": a["id"], "sev": 3})
    assert run(tracker, "tracker_list_actions", {})["items"][0]["expires_in"] == 45


def test_expires_after_45_days_without_movement(tracker):
    mine = action(tracker, "Atualizar planilha", actor=BIA)  # bia pediu a si mesma: assumida
    assigned = action(tracker, "Revisar contrato")  # ana atribuiu; bia nunca mexeu
    taken = action(tracker, "Ligar para o cliente")
    run(tracker, "tracker_record_event", {"entity_type": "action", "entity_id": taken["id"], "kind": "note",
                                          "payload": {"text": "vou ligar"}}, BIA)
    due = action(tracker, "Entregar relatorio", due_at=(date.today() + timedelta(days=3)).isoformat())
    external = action(tracker, "Aprovacao da conta", waiting_external="TikTok",
                      review_at=(date.today() + timedelta(days=7)).isoformat())
    stale_external = action(tracker, "Retorno do fornecedor", waiting_external="Fornecedor X",
                            review_at=(date.today() - timedelta(days=1)).isoformat())
    for a in (mine, assigned, taken, due, external, stale_external):
        age(tracker, a["id"], 46)

    listed = {a["id"] for a in run(tracker, "tracker_list_actions", {}, BIA)["items"]}
    assert len(listed) == 6  # listing only reads: the server's periodic task is what expires
    assert run_expiry() == 4
    still_open = {a["id"] for a in run(tracker, "tracker_list_actions", {}, BIA)["items"]}
    assert still_open == {due["id"], external["id"]}  # prazo e reavaliacao no futuro nunca expiram

    expired = {a["id"]: a for a in run(tracker, "tracker_list_actions", {"status": "wontfix"}, BIA)["items"]}
    assert set(expired) == {mine["id"], assigned["id"], taken["id"], stale_external["id"]}
    assert all(a["closed_reason"] == "expirada" for a in expired.values())
    assert expired[mine["id"]]["closed_evidence"].startswith("expirou: 46 dias sem movimento")
    ev, actor = events(tracker, assigned["id"], "expired")[0]
    assert actor is None and ev["reason"] == "expirada" and ev["days"] == 46
    # quem carrega e waiting_on: a atribuida e nunca assumida nao pesa nela
    assert ev["accepted"] is False
    assert events(tracker, mine["id"], "expired")[0][0]["accepted"] is True
    assert events(tracker, taken["id"], "expired")[0][0]["accepted"] is True

    # reabrir uma expirada e o reopen de sempre, e zera o relogio
    back = run(tracker, "tracker_reopen_action", {"action_id": assigned["id"], "reason": "ainda vale"})
    assert back["status"] == "open" and back["expires_in"] == 45


def test_digest_warns_from_30_days_on(tracker):
    soon = action(tracker, "Fechar orcamento")
    later = action(tracker, "Revisar processo")
    other = run(tracker, "tracker_create_action", {"waiting_on_email": "caio@example.com", "title": "Do Caio"}, BIA)
    age(tracker, soon["id"], 38)
    age(tracker, later["id"], 20)
    age(tracker, other["id"], 38)
    d = run(tracker, "tracker_digest", {}, BIA)
    assert [(a["id"], a["expires_in"]) for a in d["expiring_soon"]] == [(soon["id"], 7)]
    assert any("expira" in s for s in d["signals"])


def test_digest_lists_stale_actions_for_the_cleanup(tracker):
    """Faxina: paradas de 14 a 29 dias, antes do aviso; a mais antiga primeiro; rodizio de 7 dias."""
    older = action(tracker, "Mapear fornecedores")
    newer = action(tracker, "Revisar politica")
    fresh = action(tracker, "Responder o Caio")
    warned = action(tracker, "Fechar orcamento")
    due = action(tracker, "Entregar relatorio", due_at=(date.today() + timedelta(days=10)).isoformat())
    external = action(tracker, "Aprovacao da conta", waiting_external="TikTok")
    other = run(tracker, "tracker_create_action", {"waiting_on_email": "caio@example.com", "title": "Do Caio"}, BIA)
    for a, days in ((older, 25), (newer, 14), (fresh, 13), (warned, 31), (due, 20), (external, 20), (other, 20)):
        age(tracker, a["id"], days)

    d = run(tracker, "tracker_digest", {}, BIA)
    assert [a["id"] for a in d["stale"]] == [older["id"], newer["id"]]
    assert [a["id"] for a in d["expiring_soon"]] == [warned["id"]]  # as listas nao se repetem
    assert any("parada(s) ha 14 dias" in s for s in d["signals"])

    # passou pela faxina: sai por 7 dias; outra regra nao tira
    run(tracker, "tracker_create_suggestion", {"kind": "close", "entity_type": "action", "entity_id": older["id"],
                                               "text": "ja foi: planilha enviada", "rule": "faxina:ja-foi"}, BIA)
    run(tracker, "tracker_create_suggestion", {"kind": "nudge", "entity_type": "action", "entity_id": newer["id"],
                                               "text": "cobrar", "rule": "sla:sev2"}, BIA)
    d = run(tracker, "tracker_digest", {}, BIA)
    assert [a["id"] for a in d["stale"]] == [newer["id"]]
    assert any("2 pendencia(s) sua(s) parada(s)" in s for s in d["signals"])  # o sinal conta todas
