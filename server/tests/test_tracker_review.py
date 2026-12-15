"""O bloco de revisao do /sextou (LAB-240): retrato, itens antigos e a taxa de desistencia e expiracao."""
from datetime import date, datetime, timedelta, timezone

import pytest

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.expiry import run_expiry
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")  # lidera bia e ciro
BIA = Actor("bia@example.com", "test")
CIRO = Actor("ciro@example.com", "test")
DORA = Actor("dora@example.com", "test")  # C-level


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db")
    with tracker.engine.begin() as db:
        for email, manager, area, c_level in (("ana@example.com", "dora@example.com", "Operações", 0),
                                              ("bia@example.com", "ana@example.com", "Operações", 0),
                                              ("ciro@example.com", "ana@example.com", "Operações", 0),
                                              ("dora@example.com", None, "Diretoria", 1),
                                              ("eva@example.com", "dora@example.com", "Vendas", 0)):
            db.exec_driver_sql("INSERT INTO org_people (email, area, manager_email, c_level, source, seen_at) "
                               "VALUES (?, ?, ?, ?, 'brain', CURRENT_TIMESTAMP)", (email, area, manager, c_level))
    yield tracker
    tracker.engine.dispose()


def run(tracker, tool, args, actor):
    return tracker.run(tool, args, actor)


def owed(tracker, title, by=BIA, to="bia@example.com", **extra):
    return run(tracker, "tracker_create_action", {"waiting_on_email": to, "title": title, **extra}, by)


def set_dates(tracker, action_id, *, asked=None, moved=None, closed=None):
    with tracker.engine.begin() as db:
        if asked is not None:
            d = (date.today() - timedelta(days=asked)).isoformat()
            db.exec_driver_sql("UPDATE actions SET asked_at = ?, last_bump_at = ? WHERE id = ?", (d, d, action_id))
        if moved is not None:
            db.exec_driver_sql("UPDATE actions SET moved_at = ? WHERE id = ?",
                               ((date.today() - timedelta(days=moved)).isoformat(), action_id))
        if closed is not None:
            at = datetime.now(timezone.utc) - timedelta(weeks=closed)
            db.exec_driver_sql("UPDATE actions SET closed_at = ? WHERE id = ?", (at.strftime("%Y-%m-%d %H:%M:%S.%f"), action_id))


def close(tracker, a, actor=BIA, **args):
    return run(tracker, "tracker_close_action", {"action_id": a["id"], **args}, actor)


def test_snapshot_items_to_review_and_the_rate(tracker):
    fresh = owed(tracker, "Revisar planilha")
    old = owed(tracker, "Conciliar notas de setembro")
    set_dates(tracker, old["id"], asked=40, moved=10)
    about = owed(tracker, "Atualizar o contrato")
    set_dates(tracker, about["id"], asked=35, moved=35)  # expira em 10 dias
    late = owed(tracker, "Mandar o relatorio", due_at=(date.today() - timedelta(days=2)).isoformat())
    waits = owed(tracker, "Do Ciro", to="ciro@example.com")  # bia espera: nao e dela

    done = owed(tracker, "Pronta")
    close(tracker, done, evidence="entregue na thread")
    gave_up = owed(tracker, "Desisti")
    close(tracker, gave_up, status="wontfix", reason="desistencia")
    lost = owed(tracker, "Perdeu o sentido")
    close(tracker, lost, status="wontfix", reason="perdeu_sentido", evidence="o cliente cancelou")
    dup = owed(tracker, "Duplicada")
    close(tracker, dup, status="duplicate", duplicate_of=fresh["id"], evidence="mesmo pedido")
    stale = owed(tracker, "Esquecida")  # bia criou: assumida
    set_dates(tracker, stale["id"], asked=50, moved=50)
    assigned = owed(tracker, "Atribuida e nunca vista", by=ANA)  # ana atribuiu, bia nunca mexeu
    set_dates(tracker, assigned["id"], asked=50, moved=50)
    previous = owed(tracker, "Semana passada")
    close(tracker, previous, evidence="feito")
    set_dates(tracker, previous["id"], closed=1)
    too_old = owed(tracker, "Ha 3 meses")
    close(tracker, too_old, evidence="feito")
    set_dates(tracker, too_old["id"], closed=12)
    run_expiry()  # the server's periodic task

    r = run(tracker, "tracker_review", {}, BIA)
    assert r["scope"] == "me"
    assert r["snapshot"] == {"open": 4, "overdue": 1, "older_30": 2, "expiring_14": 1}
    assert [a["id"] for a in r["to_review"]] == [about["id"], old["id"]]  # a que expira antes primeiro
    assert {fresh["id"], late["id"], waits["id"]}.isdisjoint(a["id"] for a in r["to_review"])

    assert len(r["weeks"]) == 8 and r["weeks"][-1]["week_start"] <= date.today().isoformat()
    this_week, last_week = r["weeks"][-1], r["weeks"][-2]
    assert (last_week["closed"], last_week["done"]) == (1, 1)
    assert {k: this_week[k] for k in ("closed", "done", "desistencia", "expirada", "perdeu_sentido",
                                      "expirada_nao_assumida", "fora")} == {
        "closed": 6, "done": 1, "desistencia": 1, "expirada": 1, "perdeu_sentido": 1,
        "expirada_nao_assumida": 1, "fora": 1}
    # through MCP the counts come without the weighted rate; the web page still computes it:
    # (1 expirada + 0.5 * 1 desistencia) / (6 - perdeu_sentido - nao_assumida - duplicate) = 1.5 / 3
    assert "rate" not in str(r) and "desistencia_weight" not in r and r["total"]["closed"] == 7
    from iho.tracker.routers.review import _rate
    from iho.tracker.schemas import ReviewRateOut
    fields = {k: this_week[k] for k in ReviewRateOut.model_fields if k in this_week}
    assert _rate(ReviewRateOut(**fields)).rate == 0.5


def test_who_sees_what(tracker):
    a = owed(tracker, "Da Bia")
    set_dates(tracker, a["id"], asked=40, moved=5)
    owed(tracker, "Do Ciro", by=CIRO, to="ciro@example.com")
    owed(tracker, "Da Eva", by=DORA, to="eva@example.com")

    team = run(tracker, "tracker_review", {"scope": "time"}, ANA)
    assert team["people"] == 2 and team["snapshot"]["open"] == 2 and team["snapshot"]["older_30"] == 1
    assert team["to_review"] == [] and team["by_area"] == []  # agregado, sem itens nem numero por pessoa

    with pytest.raises(IhoError):
        run(tracker, "tracker_review", {"scope": "time"}, BIA)  # sem reportes
    with pytest.raises(IhoError):
        run(tracker, "tracker_review", {"scope": "empresa"}, ANA)  # lider nao ve a empresa

    company = run(tracker, "tracker_review", {"scope": "empresa"}, DORA)
    assert company["snapshot"]["open"] == 3
    areas = {x["area"]: x["snapshot"]["open"] for x in company["by_area"]}
    assert (areas["Operações"], areas["Vendas"], areas["Diretoria"]) == (2, 1, 0)
