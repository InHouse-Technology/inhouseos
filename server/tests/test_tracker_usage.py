"""A tela de uso (/usage): adocao do pacote do dia e quem fez as acoes done, semana a semana."""
from datetime import timedelta

import pytest

from iho.actor import Actor
from iho.tracker import adoption, org
from iho.tracker import db as tracker_db
from iho.tracker.auth import Identity, get_or_create_person
from iho.tracker.models import DigestOpen
from iho.tracker.routers.usage import get_usage
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")  # lidera a bia
BIA = Actor("bia@example.com", "test")
DORA = Actor("dora@example.com", "test")  # C-level


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db")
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


def usage(actor, weeks=4):
    db = tracker_db.SessionLocal()
    try:
        ident = Identity(email=actor.email, via="web")
        org.apply(db, ident)
        ident.person = get_or_create_person(db, actor.email)
        db.commit()
        return get_usage(as_of=None, weeks=weeks, db=db, ident=ident)
    finally:
        db.close()


def done(tracker, title, waiting_on, executor=None, sev=2):
    a = run(tracker, "tracker_create_action", {"waiting_on_email": waiting_on, "title": title, "sev": sev,
                                               "allow_duplicate": True})
    run(tracker, "tracker_close_action", {"action_id": a["id"], "evidence": "https://x/1",
                                          **({"executor": executor} if executor else {})})
    return a


def opens(tracker, actor, days):
    db = tracker_db.SessionLocal()
    try:
        p = get_or_create_person(db, actor.email)
        db.add_all([DigestOpen(person_id=p.id, day=d) for d in days])
        db.commit()
    finally:
        db.close()


def test_usage_joins_adoption_and_who_did_it_per_week(tracker):
    today = adoption.today_sp()
    this_week = adoption.week_start(today)
    last_week = this_week - timedelta(days=7)
    opens(tracker, BIA, [last_week + timedelta(days=i) for i in range(5)])  # bateu a meta
    opens(tracker, ANA, [last_week - timedelta(days=7), last_week])  # um dia so: nao bateu
    done(tracker, "Mandar contrato", BIA.email, "assisted")
    done(tracker, "Revisar proposta", BIA.email, "human")
    done(tracker, "Abrir issue", ANA.email)  # sem executor
    run(tracker, "tracker_create_action", {"waiting_on_email": BIA.email, "title": "Aberta"})  # aberta nao conta

    got = usage(ANA)
    assert got["scope"] == "team" and [p["email"] for p in got["people"]] == ["ana@example.com", "bia@example.com"]
    assert len(got["weeks"]) == 4 and got["weeks"][-1]["start"] == this_week.isoformat()
    now = got["weeks"][-1]["execution"]
    assert (now["done"], now["human"], now["assisted"], now["unknown"]) == (3, 1, 1, 1)
    assert got["execution"]["ai_share"] == 0.5 and got["execution"]["coverage"] == 0.67
    prev = got["weeks"][-2]
    assert prev["adoption"]["people"] == 2 and prev["adoption"]["met"] == 1
    bia = next(p for p in got["people"] if p["email"] == BIA.email)
    assert bia["adoption"]["last_week"]["met"] is True and bia["adoption"]["last_week"]["opened_days"] == 5
    assert (bia["execution"]["done"], bia["execution"]["ai_share"]) == (2, 0.5)
    ana = next(p for p in got["people"] if p["email"] == ANA.email)
    assert ana["adoption"]["last_week"]["met"] is False and ana["execution"]["unknown"] == 1


def test_usage_sees_only_what_the_caller_sees(tracker):
    done(tracker, "Mandar contrato", BIA.email, "assisted")
    done(tracker, "Abrir issue", ANA.email, "human")
    mine = usage(BIA)  # sem reportes: so ela mesma
    assert mine["scope"] == "self" and [p["email"] for p in mine["people"]] == [BIA.email]
    assert mine["execution"]["done"] == 1 and mine["execution"]["assisted"] == 1
    everyone = usage(DORA)
    assert everyone["scope"] == "all" and everyone["execution"]["done"] == 2
