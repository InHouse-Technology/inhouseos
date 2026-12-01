"""Adocao do pacote do dia (/bomdia): quem abriu, em quantos dos seus dias uteis.

O tracker registra a abertura quando a LLM da pessoa chama o digest dela mesma pelo MCP
interno (via mcp/service). Abrir o quadro no navegador nao conta: o combinado e o pacote,
nao a tela. Dias uteis = calendario nacional (app.workdays) menos as ausencias registradas
da pessoa (ferias, folga). Quem esta inativo ou com adoption_exempt (supervisor de operacao)
sai das listas e nao recebe o sinal no digest.

A meta e por semana (segunda a sexta): abrir o pacote nos dias uteis da semana menos
ADOPTION_WEEK_MISSES, ou seja 4 de 5, e 3 de 4 numa semana com feriado. Cada dia de ausencia
sai da conta e a meta cai junto; com algum dia esperado, a meta e de pelo menos 1. Quem comecou
no meio da semana conta a partir da primeira abertura. O dia de hoje, enquanto nao foi aberto,
ainda nao e falta. O historico dos ultimos ADOPTION_WINDOW_DAYS dias uteis (dias sem pacote,
taxa) so informa. A mesma conta vale para a pessoa (no digest e no quadro) e para a lideranca
(tracker_adoption): ninguem ve um numero que a pessoa nao ve.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from iho.tracker.config import settings
from iho.tracker.models import Absence, DigestOpen, Event, OrgPerson, Person, utcnow
from iho.tracker.schemas import AdoptionOut, AdoptionWeekOut, PersonOut
from iho.tracker.workdays import SP, business_days, is_business_day, last_business_days


def today_sp() -> date:
    return datetime.now(SP).date()


def record_open(db: Session, person_id: int, now: datetime | None = None) -> DigestOpen:
    now = now or utcnow()
    day = now.astimezone(SP).date()
    row = db.query(DigestOpen).filter(DigestOpen.person_id == person_id, DigestOpen.day == day).one_or_none()
    if row is None:
        row = DigestOpen(person_id=person_id, day=day, first_at=now, count=1)
        db.add(row)
    else:
        row.count = (row.count or 0) + 1
    db.flush()
    return row


def off_days() -> frozenset[date]:
    """ADOPTION_OFF_DAYS: dias fora da conta da adocao para todo mundo (falha nossa, nao da pessoa)."""
    out = set()
    for raw in settings.adoption_off_days.split(","):
        if raw.strip():
            out.add(date.fromisoformat(raw.strip()))
    return frozenset(out)


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week(start: date, as_of: date, opens: set[date], absent: set[date], first_open: date | None) -> AdoptionWeekOut | None:
    """A semana que comeca em `start` vista em `as_of`; None antes da primeira abertura."""
    end = start + timedelta(days=4)
    if first_open is None or first_open > end:
        return None
    off = off_days()
    days = [d for d in business_days(start, end) if d >= first_open and d not in off]
    expected = [d for d in days if d not in absent]
    today = today_sp()

    def pending(d: date) -> bool:
        return d > as_of or (d == as_of and as_of >= today and d not in opens)

    opened = sum(1 for d in expected if d in opens)
    missed = sorted((d for d in expected if d not in opens and not pending(d)), reverse=True)
    remaining = sum(1 for d in expected if d not in opens and pending(d))
    target = max(len(expected) - settings.adoption_week_misses, 1) if expected else 0
    return AdoptionWeekOut(start=start, end=end, business_days=len(days), absences=len(days) - len(expected),
                           expected_days=len(expected), target=target, opened_days=opened, missed=missed,
                           remaining_days=remaining, met=opened >= target, on_track=opened + remaining >= target)


def compute(db: Session, person: Person, as_of: date | None = None, days: int | None = None) -> AdoptionOut:
    as_of = as_of or today_sp()
    days = days or settings.adoption_window_days

    opens = {r.day: r for r in db.query(DigestOpen).filter(DigestOpen.person_id == person.id).all()}
    first_open = min(opens) if opens else None
    last_open = max(opens) if opens else None

    # historico: so o dia de HOJE fica de fora enquanto nao foi aberto (o dia nao acabou); as_of no passado conta como falta
    end = None if (as_of >= today_sp() and is_business_day(as_of) and as_of not in opens) else as_of
    if end is None:
        prev = [d for d in last_business_days(as_of, 2) if d < as_of]
        end = prev[-1] if prev else as_of
    off = off_days()
    window = [d for d in last_business_days(end, days + len(off)) if d not in off][-days:]
    if first_open:
        window = [d for d in window if d >= first_open]
    else:
        window = []

    absent = {a.day for a in db.query(Absence).filter(Absence.person_id == person.id).all()}
    expected_days = [d for d in window if d not in absent]
    opened = [d for d in expected_days if d in opens]
    missed = [d for d in expected_days if d not in opens]
    rate = round(len(opened) / len(expected_days), 3) if expected_days else None

    this_week = week(week_start(as_of), as_of, set(opens), absent, first_open)
    last_week = week(week_start(as_of) - timedelta(days=7), as_of, set(opens), absent, first_open)

    reasons, explained = [], set()
    oldest = min([d for d in (window[0] if window else None, last_week.start if last_week else None,
                              this_week.start if this_week else None) if d], default=None)
    if oldest:
        evs = db.query(Event).filter(Event.kind == "digest_missed_reason", Event.entity_type == "person",
                                     Event.entity_id == person.id).order_by(Event.at.desc()).limit(50).all()
        for e in evs:
            p = e.payload or {}
            day = p.get("day")
            if day and oldest.isoformat() <= day <= as_of.isoformat():
                reasons.append({"day": day, "reason": str(p.get("reason", ""))[:200]})
                explained.add(day)
    # dias sem pacote desta semana e da anterior que ainda nao tem motivo: o bomdia pergunta no topo
    gone = {*(this_week.missed if this_week else []), *(last_week.missed if last_week else [])}
    unexplained = sorted((d for d in gone if d.isoformat() not in explained), reverse=True)

    return AdoptionOut(
        person=PersonOut.model_validate(person), as_of=as_of,
        window_start=window[0] if window else None, window_end=window[-1] if window else None,
        business_days=len(window), absences=len(window) - len(expected_days), expected_days=len(expected_days),
        opened_days=len(opened), rate=rate,
        target=this_week.target if this_week else None,
        on_track=this_week.on_track if this_week else first_open is not None,
        enough_data=bool(this_week and this_week.expected_days),
        first_open=first_open, last_open=last_open,
        missed=sorted(missed, reverse=True)[:10], reasons=reasons[:10],
        week=this_week, last_week=last_week, unexplained=unexplained,
    )


def weeks_report(db: Session, people: list[Person], as_of: date | None = None, weeks: int = 8) -> dict:
    """Semana a semana, quantas pessoas faltaram 0, 1, 2 ou 3+ dias e quantas bateram a meta, para a empresa
    (o que quem chama ve) e por area do organograma, mais a semana de cada pessoa. A semana corrente vem com
    in_progress: os dias que faltaram sao so os que ja passaram, e can_still_meet conta quem ainda pode bater."""
    as_of = as_of or today_sp()
    people = [p for p in people if p.active and not p.adoption_exempt]
    ids = [p.id for p in people] or [-1]
    opens: dict[int, set[date]] = {}
    for pid, day in db.query(DigestOpen.person_id, DigestOpen.day).filter(DigestOpen.person_id.in_(ids)):
        opens.setdefault(pid, set()).add(day)
    absent: dict[int, set[date]] = {}
    for pid, day in db.query(Absence.person_id, Absence.day).filter(Absence.person_id.in_(ids)):
        absent.setdefault(pid, set()).add(day)
    explained: dict[int, set[str]] = {}
    for e in db.query(Event).filter(Event.kind == "digest_missed_reason", Event.entity_type == "person",
                                    Event.entity_id.in_(ids)):
        if (e.payload or {}).get("day"):
            explained.setdefault(e.entity_id, set()).add(str(e.payload["day"]))
    org = {o.email.lower(): o for o in db.query(OrgPerson)}
    first = week_start(as_of)
    starts = [first - timedelta(days=7 * i) for i in range(max(1, weeks) - 1, -1, -1)]

    def empty(start: date) -> dict:
        end = start + timedelta(days=4)
        return {"start": start, "end": end, "in_progress": end >= as_of, "people": 0, "missed_0": 0, "missed_1": 0,
                "missed_2": 0, "missed_3_plus": 0, "met": 0, "can_still_meet": 0, "cannot_meet": 0}

    total = {s: empty(s) for s in starts}
    by_area: dict[str, dict[date, dict]] = {}
    rows = []
    for p in sorted(people, key=lambda p: p.email):
        o = org.get(p.email.lower())
        area = (o.area if o and o.area else None) or "Sem área"
        mine = opens.get(p.id, set())
        first_open = min(mine) if mine else None
        out = []
        for s in starts:
            w = week(s, as_of, mine, absent.get(p.id, set()), first_open)
            if w is None or not w.expected_days:
                continue
            missed = len(w.missed)
            for bucket in (total[s], by_area.setdefault(area, {x: empty(x) for x in starts})[s]):
                bucket["people"] += 1
                bucket[f"missed_{missed}" if missed < 3 else "missed_3_plus"] += 1
                bucket["met" if w.met else "can_still_meet" if w.on_track else "cannot_meet"] += 1
            out.append({"start": s, "expected_days": w.expected_days, "target": w.target, "opened_days": w.opened_days,
                        "missed": w.missed, "unexplained": [d for d in w.missed if d.isoformat() not in explained.get(p.id, set())],
                        "remaining_days": w.remaining_days, "met": w.met, "on_track": w.on_track})
        if out:
            rows.append({"email": p.email, "name": (o.name if o and o.name else None) or p.name, "area": area,
                         "weeks": out})
    return {
        "as_of": as_of,
        "goal": f"open the daily brief on the week's working days minus {settings.adoption_week_misses}",
        "off_days": sorted(off_days()),
        "weeks": [total[s] for s in starts],
        "areas": [{"area": a, "weeks": [w[s] for s in starts]} for a, w in sorted(by_area.items())],
        "people": rows,
    }


def summary_line(a: AdoptionOut) -> str | None:
    """O sinal do digest: so quando a meta da semana ja nao da mais, ou no primeiro dia util da semana se a anterior
    ficou abaixo. Sem sermao: o numero e a meta."""
    if a.person.adoption_exempt:
        return None
    if a.first_open is None:
        return "Pacote do dia nunca aberto por esta pessoa."
    w, lw = a.week, a.last_week
    if w and w.expected_days and not w.on_track:
        return (f"Pacote do dia nesta semana: {w.opened_days} de {w.expected_days} dias uteis; "
                f"a meta de {w.target} ja nao da mais")
    first_day = w is None or not [d for d in business_days(w.start, a.as_of) if d < a.as_of]
    if lw and lw.expected_days and not lw.met and first_day:
        return f"Pacote do dia na semana passada: {lw.opened_days} de {lw.expected_days} dias uteis, abaixo da meta de {lw.target}"
    return None


def people_for(db: Session, ident, person_email: str | None) -> list[Person]:
    """Quem a pessoa que chama pode ver: ela mesma sempre; reportes se lideranca; todos se ve tudo."""
    if person_email:
        email = person_email.strip().lower()
        if email != ident.email and not ident.sees_everything and email not in ident.reports:
            return []
        p = db.query(Person).filter(Person.email == email).one_or_none()
        return [p] if p else []
    if ident.sees_everything:
        return (db.query(Person).filter(Person.active.is_(True), Person.adoption_exempt.is_(False))
                .order_by(Person.email).all())
    emails = {ident.email, *ident.reports}
    people = db.query(Person).filter(Person.email.in_(emails)).order_by(Person.email).all()
    # reporte desativado ou fora da meta sai da lista; a propria pessoa sempre se ve
    return [p for p in people if p.email == ident.email or (p.active and not p.adoption_exempt)]
