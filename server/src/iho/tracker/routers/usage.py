"""GET /api/usage: a tela de uso (/usage). Junta, semana a semana, a adocao do pacote do dia (quem abriu o
/bomdia) e quem fez as acoes done (a pessoa, o assistente na conversa ou o agente pessoal).

As pessoas sao as que quem chama ve na adocao (adoption.people_for): ela mesma; lideranca, os reportes;
C-level e admins, todo mundo ativo e fora da isencao. As acoes de cada uma sao as que ela devia (waiting_on),
dentro do que quem chama pode ver. So leitura."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session, joinedload

from iho.tracker import adoption
from iho.tracker.auth import Identity, current_identity
from iho.tracker.db import get_db
from iho.tracker.models import Action
from iho.tracker.routers.suggestions import _aware, execution_bucket
from iho.tracker.visibility import action_filter
from iho.tracker.workdays import SP

router = APIRouter()


def _closed_day(a: Action) -> date:
    return _aware(a.closed_at).astimezone(SP).date()


@router.get("/api/usage")
def get_usage(as_of: date | None = None, weeks: int = Query(default=8, ge=1, le=26),
              db: Session = Depends(get_db), ident: Identity = Depends(current_identity)) -> dict:
    as_of = as_of or adoption.today_sp()
    people = adoption.people_for(db, ident, None)
    report = adoption.weeks_report(db, people, as_of, weeks)
    starts = [w["start"] for w in report["weeks"]]

    done: list[Action] = []
    ids = [p.id for p in people]
    if ids:
        # um dia de folga na consulta (o banco guarda UTC sem fuso); o corte exato e pelo dia em Sao Paulo
        since = datetime.combine(starts[0] - timedelta(days=1), time.min)
        q = (db.query(Action).options(joinedload(Action.waiting_on))
             .filter(Action.status == "done", Action.waiting_on_id.in_(ids), Action.closed_at >= since))
        f = action_filter(db, ident)
        if f is not None:
            q = q.filter(f)
        end = starts[-1] + timedelta(days=7)
        done = [a for a in q.all() if starts[0] <= _closed_day(a) < end and _closed_day(a) <= as_of]
    by_week, by_person = defaultdict(list), defaultdict(list)
    for a in done:
        by_week[adoption.week_start(_closed_day(a))].append(a)
        by_person[a.waiting_on.email].append(a)

    rows = {r["email"]: r for r in report["people"]}
    out_people = []
    for p in sorted(people, key=lambda p: p.email):
        row = rows.get(p.email)
        closed_weeks = [w for w in (row["weeks"] if row else []) if w["start"] + timedelta(days=4) < as_of]
        last = closed_weeks[-1] if closed_weeks else None
        out_people.append({
            "email": p.email, "name": (row or {}).get("name") or p.name, "area": (row or {}).get("area"),
            "adoption": {"weeks_counted": len(closed_weeks), "weeks_met": sum(1 for w in closed_weeks if w["met"]),
                         "last_week": {k: last[k] for k in ("start", "opened_days", "expected_days", "target", "met")}
                         if last else None},
            "execution": execution_bucket(by_person.get(p.email, [])),
        })
    scope = "all" if ident.sees_everything else "team" if len(people) > 1 else "self"
    return jsonable_encoder({
        "as_of": as_of,
        "scope": scope,
        "goal": report["goal"],
        "weeks": [{"start": w["start"], "end": w["end"], "in_progress": w["in_progress"],
                   "adoption": {k: w[k] for k in ("people", "met", "can_still_meet", "cannot_meet")},
                   "execution": execution_bucket(by_week.get(w["start"], []))} for w in report["weeks"]],
        "execution": execution_bucket(done),
        "people": out_people,
    })
