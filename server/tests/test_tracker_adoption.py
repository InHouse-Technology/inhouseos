"""Adocao do pacote do dia: a meta e por semana, os dias uteis menos 1 (4 de 5; 3 de 4 com feriado)."""
from datetime import date

import pytest

from iho.tracker import adoption
from iho.tracker import db as tracker_db
from iho.tracker.models import Absence, DigestOpen, Person
from iho.tracker.service import Tracker

D = date.fromisoformat


@pytest.fixture
def db(tmp_path, monkeypatch):
    tracker = Tracker(tmp_path / "tracker.db")
    monkeypatch.setattr(adoption, "today_sp", lambda: D("2026-11-26"))  # quinta
    session = tracker_db.SessionLocal()
    yield session
    session.close()
    tracker.engine.dispose()


def person(db, opens=(), absences=(), email="ana@example.com"):
    p = Person(email=email)
    db.add(p)
    db.flush()
    db.add_all([DigestOpen(person_id=p.id, day=D(d)) for d in opens])
    db.add_all([Absence(person_id=p.id, day=D(d)) for d in absences])
    db.commit()
    return p


def test_a_normal_week_asks_four_of_five_and_today_is_not_a_miss_yet(db):
    p = person(db, ["2026-11-16", "2026-11-23", "2026-11-24"])
    a = adoption.compute(db, p, D("2026-11-26"))
    w = a.week
    assert (w.start, w.end, w.expected_days, w.target) == (D("2026-11-23"), D("2026-11-27"), 5, 4)
    assert (w.opened_days, w.missed, w.remaining_days) == (2, [D("2026-11-25")], 2)  # hoje e sexta ainda vem
    assert (w.met, w.on_track, a.target, a.on_track, a.enough_data) == (False, True, 4, True, True)
    assert adoption.summary_line(a) is None


def test_two_misses_lose_the_week_and_the_digest_says_so(db):
    p = person(db, ["2026-11-16", "2026-11-23"])
    a = adoption.compute(db, p, D("2026-11-26"))
    assert (a.week.missed, a.week.on_track, a.on_track) == ([D("2026-11-25"), D("2026-11-24")], False, False)
    assert adoption.summary_line(a) == "Pacote do dia nesta semana: 1 de 5 dias uteis; a meta de 4 ja nao da mais"


def test_a_holiday_week_asks_three_of_four_and_an_absence_lowers_the_goal(db):
    p = person(db, ["2026-11-16", "2026-11-17", "2026-11-19"])  # 20-11 e feriado
    lw = adoption.compute(db, p, D("2026-11-26")).last_week
    assert (lw.business_days, lw.expected_days, lw.target, lw.opened_days, lw.met) == (4, 4, 3, 3, True)

    away = person(db, ["2026-11-16", "2026-11-17"], absences=["2026-11-19"], email="bia@example.com")
    lw = adoption.compute(db, away, D("2026-11-26")).last_week
    assert (lw.absences, lw.expected_days, lw.target, lw.missed, lw.met) == (1, 3, 2, [D("2026-11-18")], True)


def test_a_week_starts_counting_at_the_first_open(db):
    p = person(db, ["2026-11-25"])  # comecou na quarta
    w = adoption.compute(db, p, D("2026-11-26")).week
    assert (w.business_days, w.expected_days, w.target, w.opened_days, w.remaining_days) == (3, 3, 2, 1, 2)
    assert adoption.compute(db, p, D("2026-11-26")).last_week is None


def test_last_week_below_the_goal_shows_only_on_the_first_business_day(db):
    p = person(db, ["2026-11-16", "2026-11-17"])
    monday = adoption.compute(db, p, D("2026-11-23"))
    assert monday.last_week.met is False
    assert adoption.summary_line(monday) == "Pacote do dia na semana passada: 2 de 4 dias uteis, abaixo da meta de 3"
    p2 = person(db, ["2026-11-16", "2026-11-17", "2026-11-23", "2026-11-24"], email="ciro@example.com")
    assert adoption.summary_line(adoption.compute(db, p2, D("2026-11-24"))) is None


def test_a_whole_week_away_asks_nothing(db):
    p = person(db, ["2026-11-16"], absences=["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"])
    a = adoption.compute(db, p, D("2026-11-26"))
    assert (a.week.expected_days, a.week.target, a.week.met, a.enough_data) == (0, 0, True, False)
    assert adoption.summary_line(a) is None


def test_days_without_a_reason_come_back_until_answered(db):
    from iho.tracker.models import Event

    p = person(db, ["2026-11-16", "2026-11-17", "2026-11-23"])  # faltou 18 e 19 (semana passada), 24 e 25
    a = adoption.compute(db, p, D("2026-11-26"))
    assert a.unexplained == [D("2026-11-25"), D("2026-11-24"), D("2026-11-19"), D("2026-11-18")]
    db.add(Event(actor_id=p.id, entity_type="person", entity_id=p.id, kind="digest_missed_reason",
                 payload={"day": "2026-11-24", "reason": "visita ao CD"}))
    db.commit()
    a = adoption.compute(db, p, D("2026-11-26"))
    assert a.unexplained == [D("2026-11-25"), D("2026-11-19"), D("2026-11-18")]
    assert a.reasons == [{"day": "2026-11-24", "reason": "visita ao CD"}]


def test_an_off_day_leaves_the_count_for_everyone(db, monkeypatch):
    from iho.tracker.config import settings

    monkeypatch.setattr(settings, "adoption_off_days", "2026-11-23")
    p = person(db, ["2026-11-16", "2026-11-24", "2026-11-25"])  # segunda 23 fora da conta
    w = adoption.compute(db, p, D("2026-11-26")).week
    assert (w.business_days, w.expected_days, w.target, w.missed, w.met) == (4, 4, 3, [], False)
    assert D("2026-11-23") not in adoption.compute(db, p, D("2026-11-26")).unexplained


def test_the_weeks_report_counts_people_per_week_and_area(db):
    from iho.tracker.models import Event, OrgPerson

    ana = person(db, ["2026-11-16", "2026-11-17", "2026-11-18", "2026-11-23", "2026-11-24", "2026-11-25"])
    bia = person(db, ["2026-11-16", "2026-11-23"], email="bia@example.com")
    gone = person(db, ["2026-11-16"], email="ex@example.com")
    gone.active = False
    db.add(OrgPerson(email="ana@example.com", name="Ana Lima", area="CX", source="brain"))
    db.add(Event(actor_id=bia.id, entity_type="person", entity_id=bia.id, kind="digest_missed_reason",
                 payload={"day": "2026-11-17", "reason": "visita ao CD"}))
    db.commit()
    r = adoption.weeks_report(db, [ana, bia, gone], D("2026-11-26"), weeks=2)
    last, this = r["weeks"]
    # semana de 16-11 (feriado 20): ana 3 de 4, bate; bia 1 de 4, faltou 3
    assert (last["start"], last["in_progress"], last["people"]) == (D("2026-11-16"), False, 2)
    assert (last["missed_1"], last["missed_3_plus"], last["met"], last["cannot_meet"]) == (1, 1, 1, 1)
    # semana corrente, ate quinta: ana sem falta (hoje ainda nao conta), bia faltou 24 e 25
    assert (this["in_progress"], this["missed_0"], this["missed_2"]) == (True, 1, 1)
    assert (this["can_still_meet"], this["cannot_meet"]) == (1, 1)
    assert [a["area"] for a in r["areas"]] == ["CX", "Sem área"]
    people = {x["email"]: x for x in r["people"]}
    assert set(people) == {"ana@example.com", "bia@example.com"}  # inativo fica de fora
    assert people["ana@example.com"]["name"] == "Ana Lima"
    bia_last = people["bia@example.com"]["weeks"][0]
    assert bia_last["missed"] == [D("2026-11-19"), D("2026-11-18"), D("2026-11-17")]
    assert bia_last["unexplained"] == [D("2026-11-19"), D("2026-11-18")]
