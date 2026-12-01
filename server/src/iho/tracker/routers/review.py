"""tracker_review: o bloco de revisao do /sextou (LAB-240).

Tres partes, para a pessoa olhar a propria capacidade, nao para cobrar:
1. retrato: quantas abertas ela deve, quantas atrasadas, quantas com mais de 30 dias, quantas expiram
   nas proximas 2 semanas;
2. itens para revisar em bloco: os com mais de 30 dias ou a expirar, cada um com tres saidas (ja foi,
   ainda vale, desisto), que o ritual oferece;
3. taxa das ultimas 8 semanas: desistidas e expiradas sobre o total fechado, como tendencia.

Na taxa: a expirada pesa 1 e a desistencia pesa DESISTENCIA_WEIGHT (a pessoa ao menos decidiu).
Ficam fora, do numerador e do total: perdeu_sentido (fica so contada), wontfix antigo sem motivo,
duplicate, not_mine e a expirada que quem devia nunca assumiu (a saida dela e o not_mine). Quem carrega
e waiting_on.

Quem ve: `me` (padrao), os numeros e os itens da propria pessoa; `time`, quem lidera, o resumo agregado
da arvore do organograma, sem itens e sem numero por pessoa (nao e ranking); `empresa`, C-level e admin,
o agregado da empresa e por area. Ninguem alem disso. A mesma regua da visao do time: destravar.
"""
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from iho.tracker import org
from iho.tracker.auth import Identity
from iho.tracker.expiry import expires_in
from iho.tracker.models import Action, Event, OrgPerson, Person
from iho.tracker.routers.common import actions_out, overdue_by
from iho.tracker.routers.team import resolve_team
from iho.tracker.schemas import ReviewAreaOut, ReviewOut, ReviewRateOut, ReviewSnapshotOut, ReviewWeekOut
from iho.tracker.workdays import SP

OLD_DAYS = 30  # "mais de 30 dias" do retrato e da revisao
EXPIRING_DAYS = 14  # "expiram nas proximas 2 semanas"
WEEKS = 8
DESISTENCIA_WEIGHT = 0.5
OUT_OF_RATE = ("duplicate", "not_mine")


def _snapshot(rows: list[Action], as_of: date) -> ReviewSnapshotOut:
    left = [expires_in(a, as_of) for a in rows]
    return ReviewSnapshotOut(
        open=len(rows),
        overdue=sum(1 for a in rows if overdue_by(a, as_of) > 0),
        older_30=sum(1 for a in rows if (as_of - a.asked_at).days > OLD_DAYS),
        expiring_14=sum(1 for x in left if x is not None and x <= EXPIRING_DAYS),
    )


def _to_review(a: Action, as_of: date) -> bool:
    left = expires_in(a, as_of)
    return (as_of - a.asked_at).days > OLD_DAYS or (left is not None and left <= EXPIRING_DAYS)


def _closed_day(a: Action) -> date:
    at = a.closed_at
    if at.tzinfo is None:  # SQLite devolve sem fuso; gravamos em UTC
        at = at.replace(tzinfo=timezone.utc)
    return at.astimezone(SP).date()


def _rate(r: ReviewRateOut) -> ReviewRateOut:
    counted = r.closed - r.perdeu_sentido - r.sem_motivo - r.expirada_nao_assumida - r.fora
    r.rate = round((r.expirada + DESISTENCIA_WEIGHT * r.desistencia) / counted, 3) if counted > 0 else None
    return r


def _add(r: ReviewRateOut, a: Action, unaccepted: set[int]) -> None:
    r.closed += 1
    if a.status in OUT_OF_RATE:
        r.fora += 1
    elif a.status == "done":
        r.done += 1
    elif a.status == "wontfix":
        reason = a.closed_reason
        if reason == "expirada" and a.id in unaccepted:
            r.expirada_nao_assumida += 1
        elif reason in ("desistencia", "expirada", "perdeu_sentido"):
            setattr(r, reason, getattr(r, reason) + 1)
        else:
            r.sem_motivo += 1


def _rates(db: Session, closed: list[Action], as_of: date) -> tuple[list[ReviewWeekOut], ReviewRateOut]:
    monday = as_of - timedelta(days=as_of.weekday())
    starts = [monday - timedelta(weeks=i) for i in range(WEEKS - 1, -1, -1)]
    weeks = {s: ReviewWeekOut(week_start=s) for s in starts}
    expired_ids = [a.id for a in closed if a.closed_reason == "expirada"]
    unaccepted = {e.entity_id for e in db.query(Event).filter(
        Event.entity_type == "action", Event.kind == "expired", Event.entity_id.in_(expired_ids or [-1])).all()
        if isinstance(e.payload, dict) and e.payload.get("accepted") is False}
    total = ReviewRateOut()
    for a in closed:
        day = _closed_day(a)
        start = day - timedelta(days=day.weekday())
        if start in weeks and day <= as_of:
            _add(weeks[start], a, unaccepted)
            _add(total, a, unaccepted)
    return [_rate(w) for w in weeks.values()], _rate(total)


def _actions(db: Session, people_ids: list[int], as_of: date) -> tuple[list[Action], list[Action]]:
    """(abertas que devem, fechadas nas ultimas WEEKS semanas) de quem esta em people_ids."""
    ids = people_ids or [-1]
    opts = (joinedload(Action.requester), joinedload(Action.waiting_on), joinedload(Action.project))
    open_rows = (db.query(Action).options(*opts).filter(Action.status == "open", Action.waiting_on_id.in_(ids))
                 .order_by(Action.asked_at).all())
    # folga de um dia para o fuso; o corte exato por semana (America/Sao_Paulo) fica em _rates
    since = datetime.combine(as_of - timedelta(days=as_of.weekday() + 1, weeks=WEEKS - 1), datetime.min.time())
    closed = db.query(Action).filter(Action.status != "open", Action.waiting_on_id.in_(ids),
                                     Action.closed_at.isnot(None), Action.closed_at >= since).all()
    return open_rows, closed


def build_review(db: Session, ident: Identity, scope: str = "me", as_of: date | None = None) -> ReviewOut:
    as_of = as_of or date.today()
    if scope == "me":
        open_rows, closed = _actions(db, [ident.person.id], as_of)
        weeks, total = _rates(db, closed, as_of)
        review = sorted((a for a in open_rows if _to_review(a, as_of)),
                        key=lambda a: (expires_in(a, as_of) if expires_in(a, as_of) is not None else 10**6, a.asked_at))
        return ReviewOut(scope="me", as_of=as_of, snapshot=_snapshot(open_rows, as_of),
                         to_review=actions_out(db, review, as_of), weeks=weeks, total=total,
                         desistencia_weight=DESISTENCIA_WEIGHT)

    if scope == "time":
        _g, members, _see_all = resolve_team(db, ident, None, "arvore", False)  # 403 sem reportes
        emails = list(members)
    elif scope == "empresa":
        if not (ident.sees_everything or org.is_c_level(db, ident.email)):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "o agregado da empresa e so para C-level e admin")
        emails = [p.email for p in db.query(Person).filter(Person.active.is_(True))]
    else:
        raise HTTPException(422, "scope e me, time ou empresa")

    people = db.query(Person).filter(Person.email.in_(emails or ["-"]), Person.active.is_(True)).all()
    open_rows, closed = _actions(db, [p.id for p in people], as_of)
    weeks, total = _rates(db, closed, as_of)
    out = ReviewOut(scope=scope, as_of=as_of, people=len(people), snapshot=_snapshot(open_rows, as_of),
                    weeks=weeks, total=total, desistencia_weight=DESISTENCIA_WEIGHT)
    if scope == "empresa":
        areas = {o.email: o.area for o in db.query(OrgPerson).filter(OrgPerson.email.in_(emails or ["-"]))}
        by_area: dict[str, list[int]] = {}
        for p in people:
            by_area.setdefault(areas.get(p.email) or "(sem área)", []).append(p.id)
        for area, ids in sorted(by_area.items()):
            ids_set = set(ids)
            a_open = [a for a in open_rows if a.waiting_on_id in ids_set]
            _w, a_total = _rates(db, [a for a in closed if a.waiting_on_id in ids_set], as_of)
            out.by_area.append(ReviewAreaOut(area=area, people=len(ids), snapshot=_snapshot(a_open, as_of), total=a_total))
    return out
