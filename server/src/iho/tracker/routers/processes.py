"""GET /api/processes/report: o que aconteceu com as acoes de cada processo do Playbook, para comparar com o
que a pagina do processo diz (o /processos faz a comparacao; aqui so os numeros).

Por processo e por passo, numa janela: acoes abertas e concluidas, mediana de dias ate fechar, quantas
estao abertas e vencidas agora, cobrancas por concluida, desistencias, desvios registrados
(process_deviation) e em quem as acoes se acumulam. A parte: as acoes recentes sem processo, por area,
com titulos de exemplo, onde estao os processos que existem na pratica e ninguem escreveu.

Ve o que quem chama ve: as acoes pelo filtro de visibilidade de sempre; os desvios, os que a pessoa
registrou ou que caem numa acao visivel (C-level e admins: todos)."""
import statistics
from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from iho.tracker.auth import Identity, current_identity
from iho.tracker.db import get_db
from iho.tracker.models import Action, Event, OrgPerson
from iho.tracker.routers.actions import get_process_slugs
from iho.tracker.routers.common import action_url, overdue_by
from iho.tracker.routers.suggestions import _aware
from iho.tracker.schemas import _process_ref
from iho.tracker.visibility import action_filter
from iho.tracker.workdays import SP

router = APIRouter()

GAVE_UP = ("desistencia", "expirada")  # perdeu_sentido nao e desistencia: o contexto mudou
TOP_PEOPLE = 3


def _closed_day(a: Action) -> date | None:
    return _aware(a.closed_at).astimezone(SP).date() if a.closed_at else None


def _median(xs: list[int]) -> float | None:
    return round(statistics.median(xs), 1) if xs else None


def _split(ref: str) -> tuple[str, int | None]:
    slug, _, step = ref.partition("#")
    return slug, int(step) if step.isdigit() else None


class _Bucket:
    """As acoes de um processo (ou de um passo) na janela."""

    def __init__(self) -> None:
        self.opened = self.done = self.open_now = self.overdue_now = self.gave_up = self.chases = 0
        self.days: list[int] = []
        self.people: dict[str, dict] = defaultdict(lambda: {"open": 0, "overdue": 0, "done": 0, "days": []})

    def add(self, a: Action, *, since: date, as_of: date, chases: int) -> None:
        who = self.people[a.waiting_on.email]
        if a.asked_at >= since:
            self.opened += 1
        if a.status == "open":
            self.open_now += 1
            who["open"] += 1
            if overdue_by(a, as_of) > 0:
                self.overdue_now += 1
                who["overdue"] += 1
            return
        closed = _closed_day(a)
        if closed is None or closed < since:
            return
        if a.status == "done":
            days = max((closed - a.asked_at).days, 0)
            self.done += 1
            self.days.append(days)
            self.chases += chases
            who["done"] += 1
            who["days"].append(days)
        elif a.status == "wontfix" and a.closed_reason in GAVE_UP:
            self.gave_up += 1

    def out(self, names: dict[str, str | None]) -> dict:
        top = sorted(self.people.items(), key=lambda kv: (-kv[1]["overdue"], -kv[1]["open"], -kv[1]["done"], kv[0]))
        return {
            "opened": self.opened, "done": self.done, "open_now": self.open_now, "overdue_now": self.overdue_now,
            "median_days_to_close": _median(self.days),
            "chases_per_done": round(self.chases / self.done, 1) if self.done else None,
            "gave_up": self.gave_up,
            "waiting_on_top": [{"email": e, "name": names.get(e), "open": p["open"], "overdue": p["overdue"],
                                "done": p["done"], "median_days_to_close": _median(p["days"])}
                               for e, p in top[:TOP_PEOPLE] if p["open"] or p["done"]],
        }


@router.get("/api/processes/report")
def process_report(as_of: date | None = None, days: int = Query(default=90, ge=7, le=365),
                   process: str | None = None, examples: int = Query(default=20, ge=0, le=50),
                   db: Session = Depends(get_db), ident: Identity = Depends(current_identity),
                   process_slugs: Callable[[], frozenset[str]] | None = Depends(get_process_slugs)) -> dict:
    as_of = as_of or datetime.now(SP).date()
    since = as_of - timedelta(days=days)
    only = _process_ref(process).split("#", 1)[0] if process else None
    in_playbook = process_slugs() if process_slugs is not None else None
    # um dia de folga na consulta (o banco guarda UTC sem fuso); o corte exato e pelo dia em Sao Paulo
    cutoff = datetime.combine(since - timedelta(days=1), time.min)
    q = (db.query(Action).options(joinedload(Action.waiting_on))
         .filter(or_(Action.status == "open", Action.asked_at >= since, Action.closed_at >= cutoff)))
    f = action_filter(db, ident)
    if f is not None:
        q = q.filter(f)
    rows = q.all()
    chases = defaultdict(int)
    done_ids = [a.id for a in rows if a.status == "done"]
    if done_ids:
        for (entity_id,) in db.query(Event.entity_id).filter(Event.entity_type == "action", Event.entity_id.in_(done_ids),
                                                              Event.kind.in_(("bumped", "nudged"))):
            chases[entity_id] += 1
    names = {p.email.lower(): p.name for p in db.query(OrgPerson)}
    areas = {p.email.lower(): p.area for p in db.query(OrgPerson)}
    for a in rows:
        names.setdefault(a.waiting_on.email, a.waiting_on.name)

    procs: dict[str, _Bucket] = defaultdict(_Bucket)
    steps: dict[str, dict[int | None, _Bucket]] = defaultdict(lambda: defaultdict(_Bucket))
    loose: dict[str, list[Action]] = defaultdict(list)
    for a in rows:
        if a.process:
            slug, step = _split(a.process)
            if only and slug != only:
                continue
            for bucket in (procs[slug], steps[slug][step]):
                bucket.add(a, since=since, as_of=as_of, chases=chases[a.id])
        elif not only and a.asked_at >= since:
            loose[areas.get(a.waiting_on.email) or "Sem área"].append(a)

    deviations = _deviations(db, ident, cutoff, since, {a.id for a in rows} if f is not None else None)
    keys = set(procs) | {s for s in deviations if not only or s == only}
    out_procs = []
    for slug in sorted(keys):
        item = {"process": slug, "in_playbook": None if in_playbook is None else slug in in_playbook,
                **procs[slug].out(names), "deviations": deviations.get(slug, 0)}
        item["steps"] = [{"step": step, **b.out(names)}
                         for step, b in sorted(steps[slug].items(), key=lambda kv: (kv[0] is None, kv[0] or 0))]
        out_procs.append(item)

    unlinked = []
    for area, items in sorted(loose.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        items.sort(key=lambda a: a.asked_at, reverse=True)
        unlinked.append({"area": area, "opened": len(items),
                         "done": sum(1 for a in items if a.status == "done"),
                         "open_now": sum(1 for a in items if a.status == "open"),
                         "examples": [{"id": a.id, "title": a.title, "url": action_url(a.id), "status": a.status,
                                       "waiting_on": a.waiting_on.email, "asked_at": a.asked_at} for a in items[:examples]]})
    used = {p["process"] for p in out_procs if p["opened"] or p["done"] or p["open_now"]}
    return jsonable_encoder({
        "as_of": as_of, "since": since, "days": days,
        "scope": "all" if ident.sees_everything else "team" if ident.reports else "self",
        "playbook_checked": in_playbook is not None,
        "processes": out_procs,
        "playbook_without_actions": sorted(in_playbook - used) if in_playbook is not None and not only else [],
        "unlinked": unlinked,
    })


def _deviations(db: Session, ident: Identity, cutoff: datetime, since: date, visible: set[int] | None) -> dict[str, int]:
    """process_deviation por processo na janela. visible=None: quem chama ve todas as acoes."""
    out: dict[str, int] = defaultdict(int)
    for e in db.query(Event).filter(Event.kind == "process_deviation", Event.at >= cutoff):
        if _aware(e.at).astimezone(SP).date() < since:
            continue
        ref = (e.payload or {}).get("process_ref") if isinstance(e.payload, dict) else None
        if not isinstance(ref, str) or not ref.strip():
            continue
        if not (visible is None or e.actor_id == ident.person.id
                or (e.entity_type == "action" and e.entity_id in visible)):
            continue
        out[_process_ref(ref).split("#", 1)[0]] += 1
    return out
