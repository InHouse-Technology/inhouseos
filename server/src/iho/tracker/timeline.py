"""A OL lida por uma LLM (LAB-432): a linha do tempo unica, a frase de estado e o briefing.

O tracker e primeiro uma ferramenta para LLMs. Uma OL vive pouco, entao guardar a mais nao atrapalha; o que
atrapalha e a LLM ter de montar o estado a partir de campos parecidos (overdue_by, days_to_due, expires_in...)
e de tres estruturas diferentes para o que aconteceu (notas, historico de mudancas, bump).

- Linha do tempo: os eventos da acao que ja existem (append-only, sem migrar dado), em ordem, cada um com tipo,
  autor (pessoa, ou agente de qual pessoa), quando e um texto legivel. Tipo novo (as mensagens entre agentes da
  LAB-429) entra aqui como mais um tipo: TEXTS ganha uma entrada, e quem nao conhece o tipo usa o texto.
- Frase de estado: o estado numa linha ("atrasada 3 dias (desde 19/12); espera Bia desde 12/12; prazo sexta").
- Briefing: a OL inteira numa chamada (tracker_get_action e a tela /ol/N).

Os textos saem no idioma da empresa (tracker_settings.language: pt ou en).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from sqlalchemy.orm import Session, joinedload

from iho.agents import is_agent_email
from iho.tracker.config import settings
from iho.tracker.expiry import EXPIRY_DAYS, WARN_DAYS, expires_in
from iho.tracker.models import Action, Event, OrgPerson, Person
from iho.tracker.workdays import SP

# Tipo na linha do tempo: o nome neutro que o MCP ja usa para os eventos que a LLM registra; o resto, o do evento.
TYPE_OF_KIND = {"nudged": "follow_up_sent", "nudge_ignored": "follow_up_unanswered",
                "process_deviation": "process_step_changed"}

WEEKDAYS = {"pt": ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"),
            "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")}
MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def lang() -> str:
    return "en" if (settings.language or "").lower().startswith("en") else "pt"


def _t(pt: str, en: str) -> str:
    return en if lang() == "en" else pt


# ---------------------------------------------------------------- formatos
def _day(v: date | datetime | str | None) -> date | None:
    if v is None:
        return None
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v) if "T" in v else date.fromisoformat(v)
        except ValueError:
            return None
    if isinstance(v, datetime):
        if v.tzinfo is None:  # SQLite devolve sem fuso; gravamos em UTC
            v = v.replace(tzinfo=timezone.utc)
        return v.astimezone(SP).date()
    return v


def dm(v: date | datetime | str | None) -> str:
    d = _day(v)
    if d is None:
        return "—"
    return f"{MONTHS_EN[d.month - 1]} {d.day}" if lang() == "en" else f"{d.day:02d}/{d.month:02d}"


def when(d: date, as_of: date) -> str:
    """Data relativa curta: hoje, amanha, o dia da semana nos proximos 6 dias (com a data), ou a data."""
    n = (d - as_of).days
    if n == 0:
        return _t("hoje", "today")
    if n == 1:
        return _t(f"amanhã ({dm(d)})", f"tomorrow ({dm(d)})")
    if 1 < n <= 6:
        return f"{WEEKDAYS[lang()][d.weekday()]} ({dm(d)})"
    return dm(d)


def days(n: int) -> str:
    return _t("1 dia" if n == 1 else f"{n} dias", "1 day" if n == 1 else f"{n} days")


def who(p: Person | None) -> str:
    """Pessoa no texto: o nome, quando o tracker tem; senao o e-mail."""
    if p is None:
        return _t("o sistema", "the system")
    return p.name or p.email


def _email_name(db: Session, email: str | None) -> str:
    if not email:
        return "—"
    p = db.query(Person).filter(Person.email == str(email).lower()).one_or_none()
    return p.name if p is not None and p.name else str(email)


def oid(n: int | None) -> str:
    return f"OL-{int(n):04d}" if n else "—"


def _clip(text: Any, n: int = 300) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- autor
def author(db: Session, e: Event, owners: dict[str, str | None]) -> dict[str, Any] | None:
    """Quem fez: a pessoa; ou o agente e de quem ele e. Nota de agente pessoal: o dono registra em nome do agente
    (payload.agent). Agente registrado (@agents.iho) agindo com o proprio login: o dono vem do organograma."""
    if e.actor is None:
        return None
    p = e.payload if isinstance(e.payload, dict) else {}
    ref = p.get("agent") if e.kind == "note" and isinstance(p.get("agent"), str) else None
    if ref:
        return {"email": e.actor.email, "name": e.actor.name, "agent": ref}
    if is_agent_email(e.actor.email):
        if e.actor.email not in owners:
            org = db.query(OrgPerson).filter(OrgPerson.email == e.actor.email).one_or_none()
            owners[e.actor.email] = org.manager_email if org is not None else None
        return {"email": owners[e.actor.email], "name": None, "agent": e.actor.email}
    return {"email": e.actor.email, "name": e.actor.name, "agent": None}


# ---------------------------------------------------------------- textos por tipo
FIELD = {
    "pt": {"waiting_on": "quem deve", "requester": "quem pediu", "title": "título", "sev": "sev",
           "source": "fonte", "source_ref": "link da fonte", "due_at": "prazo", "personal_agent": "agente pessoal",
           "process": "processo", "goal": "meta", "project": "projeto", "waiting_external": "espera de fora",
           "review_at": "reavaliar em", "last_bump_at": "relógio do SLA", "context": "contexto",
           "done_definition": "pronto", "context_links": "links", "suggested_plan": "plano sugerido"},
    "en": {"waiting_on": "owner", "requester": "requester", "title": "title", "sev": "sev",
           "source": "source", "source_ref": "source link", "due_at": "due date", "personal_agent": "personal agent",
           "process": "process", "goal": "goal", "project": "project", "waiting_external": "external wait",
           "review_at": "review on", "last_bump_at": "SLA clock", "context": "context",
           "done_definition": "done definition", "context_links": "links", "suggested_plan": "suggested plan"},
}
SIZED = {"context": ("caracteres", "characters"), "done_definition": ("caracteres", "characters"),
         "context_links": ("links", "links")}
REASON = {"pt": {"desistencia": "desistência", "perdeu_sentido": "perdeu o sentido", "expirada": "expirou sem movimento"},
          "en": {"desistencia": "gave up", "perdeu_sentido": "no longer needed", "expirada": "expired without movement"}}
STATUS = {"pt": {"done": "feita", "wontfix": "desistida", "moved": "movida", "duplicate": "duplicada",
                 "not_mine": "não reconhecida por quem deve", "open": "aberta"},
          "en": {"done": "done", "wontfix": "given up", "moved": "moved", "duplicate": "duplicate",
                 "not_mine": "not recognized by its owner", "open": "open"}}
EXECUTOR = {"pt": {"human": "a pessoa fez", "assisted": "o assistente fez com a pessoa", "agent": "o agente pessoal fez"},
            "en": {"human": "the person did it", "assisted": "the assistant did it with the person",
                   "agent": "the personal agent did it"}}
PLAN_WHO = {"pt": {"agente": "agente", "agente_com_ok": "agente com ok", "pessoa": "pessoa"},
            "en": {"agente": "agent", "agente_com_ok": "agent with ok", "pessoa": "person"}}


def _value(db: Session, field: str, v: Any) -> str:
    if v is None or v == "":
        return "—"
    if field in ("waiting_on", "requester"):
        return _email_name(db, v)
    if field in ("due_at", "review_at", "last_bump_at"):
        return dm(v)
    if field == "suggested_plan" and isinstance(v, list):
        return "; ".join(f"{s.get('text')} ({PLAN_WHO[lang()].get(s.get('who'), s.get('who'))})"
                         for s in v if isinstance(s, dict))
    return _clip(v, 200)


def _changes(db: Session, changes: dict) -> str:
    parts = []
    for field, c in changes.items():
        label = FIELD[lang()].get(field, field)
        old, new = (c or {}).get("from"), (c or {}).get("to")
        if field in SIZED:
            unit = SIZED[field][0 if lang() == "pt" else 1]
            if not old:
                parts.append(_t(f"{label} incluído ({new} {unit})", f"{label} added ({new} {unit})"))
            elif not new:
                parts.append(_t(f"{label} apagado", f"{label} cleared"))
            else:
                parts.append(_t(f"{label} trocado ({old} → {new} {unit})", f"{label} replaced ({old} → {new} {unit})"))
        else:
            parts.append(f"{label}: {_value(db, field, old)} → {_value(db, field, new)}")
    return "; ".join(parts) + "."


def _created(db: Session, e: Event, p: dict, a: Action, ctx: dict) -> str:
    owner = _email_name(db, p.get("waiting_on")) if p.get("waiting_on") else who(a.waiting_on)
    s = _t(f"Abriu a OL: {owner} deve a {who(a.requester)}, sev{p.get('sev', a.sev)}",
           f"Opened the action: {owner} owes {who(a.requester)}, sev{p.get('sev', a.sev)}")
    if p.get("due_at"):
        s += _t(f", prazo {dm(p['due_at'])}", f", due {dm(p['due_at'])}")
    if p.get("waiting_external"):
        s += _t(f", esperando {p['waiting_external']}", f", waiting on {p['waiting_external']}")
    if p.get("suggested_plan"):
        n = p["suggested_plan"]
        s += _t(f", com plano sugerido ({n} {'passo' if n == 1 else 'passos'})",
                f", with a suggested plan ({n} {'step' if n == 1 else 'steps'})")
    return s + "."


def _note(db: Session, e: Event, p: dict, a: Action, ctx: dict) -> str:
    text = p.get("text") or p.get("entregue") or p.get("note")
    evidence = p.get("evidence") or p.get("evidencia")
    out = str(text).strip() if text is not None else ""
    if out and out[-1] not in ".!?…:)":
        out += "."
    if evidence:
        out += (" " if out else "") + _t(f"Evidência: {evidence}", f"Evidence: {evidence}")
    prop = p.get("proposal")
    if isinstance(prop, dict) and prop.get("summary"):
        out += (" " if out else "") + _t(f"Proposta ao dono (id {e.id}): {prop['summary']}",
                                         f"Proposal to the owner (id {e.id}): {prop['summary']}")
    res = p.get("result")
    if isinstance(res, dict) and res.get("status"):
        out += (" " if out else "") + _t(f"Resultado da proposta {res.get('proposal_id')}: {res['status']}.",
                                         f"Result of proposal {res.get('proposal_id')}: {res['status']}.")
    return out or _t("Nota sem texto.", "Note without text.")


def _closed(db: Session, e: Event, p: dict, a: Action, ctx: dict) -> str:
    st = p.get("status") or "done"
    s = _t("Fechou como ", "Closed as ") + STATUS[lang()].get(st, st)
    if p.get("reason"):
        s += f" ({REASON[lang()].get(p['reason'], p['reason'])})"
    if st == "duplicate" and p.get("duplicate_of"):
        s += _t(f" de {oid(p['duplicate_of'])}", f" of {oid(p['duplicate_of'])}")
    if p.get("executor"):
        s += f"; {EXECUTOR[lang()].get(p['executor'], p['executor'])}"
    s += "."
    if p.get("evidence"):
        s += _t(f" Evidência: {p['evidence']}", f" Evidence: {p['evidence']}")
    return s


def _reopened(db: Session, e: Event, p: dict, a: Action, ctx: dict) -> str:
    prev = STATUS[lang()].get(p.get("previous_status"), p.get("previous_status") or "—")
    s = _t(f"Reabriu (estava {prev}", f"Reopened (it was {prev}")
    if p.get("previous_evidence"):
        s += _t(f", com a evidência: {p['previous_evidence']}", f", with the evidence: {p['previous_evidence']}")
    s += ")."
    if p.get("reason"):
        s += _t(f" Motivo: {p['reason']}", f" Reason: {p['reason']}")
    return s


def _expired(db: Session, e: Event, p: dict, a: Action, ctx: dict) -> str:
    return _t(f"Expirou: {p.get('days', EXPIRY_DAYS)} dias sem movimento desde {dm(p.get('last_moved_at'))}; "
              "fechada como desistida.",
              f"Expired: {p.get('days', EXPIRY_DAYS)} days without movement since {dm(p.get('last_moved_at'))}; "
              "closed as given up.")


def _process(db: Session, e: Event, p: dict, a: Action, ctx: dict) -> str:
    s = _t(f"O trabalho seguiu outro caminho que o processo {p.get('process_ref') or '—'}.",
           f"The work went another way than the process {p.get('process_ref') or '—'}.")
    extra = p.get("text") or p.get("note") or p.get("reason")
    return s + (f" {extra}" if extra else "")


TEXTS: dict[str, Callable[[Session, Event, dict, Action, dict], str]] = {
    "created": _created,
    "note": _note,
    "bumped": lambda db, e, p, a, ctx: _t(f"Registrou que cobrou {_email_name(db, ctx.get('owner'))} (bump).",
                                          f"Recorded a follow-up with {_email_name(db, ctx.get('owner'))} (bump)."),
    "follow_up_sent": lambda db, e, p, a, ctx: _t(f"Mandou uma cobrança a {_email_name(db, ctx.get('owner'))}.",
                                                  f"Sent a follow-up to {_email_name(db, ctx.get('owner'))}.")
    + (f" {p['text']}" if p.get("text") else ""),
    "follow_up_unanswered": lambda db, e, p, a, ctx: _t(
        f"A cobrança a {_email_name(db, ctx.get('owner'))} ficou sem resposta.",
        f"The follow-up to {_email_name(db, ctx.get('owner'))} got no answer."),
    "updated": lambda db, e, p, a, ctx: _t("Mudou ", "Changed ") + _changes(db, p.get("changes") or {}),
    "closed": _closed,
    "reopened": _reopened,
    "expired": _expired,
    "agent_approval": lambda db, e, p, a, ctx: str(p.get("text") or ""),
    "process_step_changed": _process,
}


def _fallback(db: Session, e: Event, p: dict, a: Action, ctx: dict) -> str:
    """Tipo que este modulo nao conhece (ainda): o texto do payload, se houver, ou o tipo."""
    text = p.get("text") or p.get("note") or p.get("summary")
    return str(text) if text else str(TYPE_OF_KIND.get(e.kind, e.kind))


# ---------------------------------------------------------------- linha do tempo
def events_of(db: Session, ids: list[int], kinds: tuple[str, ...] | None = None) -> dict[int, list[Event]]:
    """Os eventos das acoes, do mais antigo ao mais novo, numa consulta so. Quem chama ja filtrou as acoes pela
    visibilidade: ver a acao e ver a linha do tempo dela."""
    if not ids:
        return {}
    q = db.query(Event).options(joinedload(Event.actor)).filter(Event.entity_type == "action", Event.entity_id.in_(ids))
    if kinds:
        q = q.filter(Event.kind.in_(kinds))
    out: dict[int, list[Event]] = {}
    for e in q.order_by(Event.at, Event.id).all():
        out.setdefault(e.entity_id, []).append(e)
    return out


def _local(at: datetime) -> datetime:
    """Quando, no fuso da empresa (o SQLite devolve sem fuso; gravamos em UTC)."""
    return (at.replace(tzinfo=timezone.utc) if at.tzinfo is None else at).astimezone(SP).replace(microsecond=0)


def entry(db: Session, e: Event, a: Action, owners: dict[str, str | None], ctx: dict) -> dict[str, Any]:
    p = e.payload if isinstance(e.payload, dict) else {}
    kind = TYPE_OF_KIND.get(e.kind, e.kind)
    text = TEXTS.get(kind, _fallback)(db, e, p, a, ctx)
    return {"id": e.id, "at": _local(e.at), "type": kind, "by": author(db, e, owners), "text": text, "data": p or None}


def timeline(db: Session, a: Action, events: list[Event] | None = None) -> list[dict[str, Any]]:
    """A linha do tempo inteira da acao, do mais antigo ao mais novo. ctx acompanha quem devia a cada momento,
    para a cobranca de antes de uma reatribuicao citar quem era cobrado entao."""
    rows = events if events is not None else events_of(db, [a.id]).get(a.id, [])
    owners: dict[str, str | None] = {}
    first = next((e.payload for e in rows if e.kind == "created" and isinstance(e.payload, dict)), None) or {}
    ctx: dict[str, Any] = {"owner": first.get("waiting_on") or (a.waiting_on.email if a.waiting_on else None)}
    out = []
    for e in rows:
        out.append(entry(db, e, a, owners, ctx))
        changed = ((e.payload or {}).get("changes") or {}).get("waiting_on") if e.kind == "updated" else None
        if isinstance(changed, dict) and changed.get("to"):
            ctx["owner"] = changed["to"]
    return out


# ---------------------------------------------------------------- estado e proximo passo
def owner_since(a: Action, events: list[Event]) -> date:
    """Desde quando quem deve hoje deve: a ultima reatribuicao para ela, ou o pedido."""
    for e in reversed(events):
        p = e.payload if isinstance(e.payload, dict) else {}
        if e.kind == "updated" and "waiting_on" in (p.get("changes") or {}):
            return _day(e.at) or a.asked_at
    return a.asked_at


def external_since(a: Action, events: list[Event]) -> date:
    """Desde quando a espera de fora vale: a ultima vez que waiting_external foi preenchido, ou o pedido."""
    for e in reversed(events):
        p = e.payload if isinstance(e.payload, dict) else {}
        ch = (p.get("changes") or {}).get("waiting_external") if e.kind == "updated" else None
        if ch and ch.get("to"):
            return _day(e.at) or a.asked_at
    return a.asked_at


def last_of(events: list[Event], kind: str) -> Event | None:
    return next((e for e in reversed(events) if e.kind == kind), None)


def state_line(a: Action, as_of: date, events: list[Event] | None = None) -> str:
    """O estado da OL numa frase, ja calculado: o que a LLM diria lendo overdue_by, due_at, waiting_external,
    review_at, expires_in e o historico."""
    from iho.tracker.routers.common import overdue_by  # aqui: common importa este modulo
    events = events or []
    if a.status != "open":
        closed = _day(a.closed_at)
        st = STATUS[lang()].get(a.status, a.status)
        s = f"{st} {_t('em', 'on')} {dm(closed)}" if closed else st
        if a.status == "wontfix" and a.closed_reason:
            s += f" ({REASON[lang()].get(a.closed_reason, a.closed_reason)})"
        if a.status == "duplicate" and a.duplicate_of_id:
            s += _t(f" de {oid(a.duplicate_of_id)}", f" of {oid(a.duplicate_of_id)}")
        if a.status == "not_mine":
            s += _t(f"; volta para {who(a.requester)}", f"; back to {who(a.requester)}")
        return s
    parts: list[str] = []
    if a.waiting_external:
        parts.append(_t(f"espera {a.waiting_external} desde {dm(external_since(a, events))}",
                        f"waiting on {a.waiting_external} since {dm(external_since(a, events))}"))
        parts.append(_t(f"acompanha {who(a.waiting_on)}", f"followed by {who(a.waiting_on)}"))
        if a.review_at and a.review_at < as_of:
            parts.append(_t(f"reavaliação vencida desde {dm(a.review_at)}", f"review overdue since {dm(a.review_at)}"))
        elif a.review_at:
            parts.append(_t(f"reavaliar {when(a.review_at, as_of)}", f"review {when(a.review_at, as_of)}"))
        else:
            parts.append(_t("sem data para reavaliar", "no review date"))
    else:
        late = overdue_by(a, as_of)
        if late > 0:
            since = as_of - timedelta(days=late - 1)  # o primeiro dia de atraso
            parts.append(_t(f"atrasada {days(late)} (desde {dm(since)})", f"overdue {days(late)} (since {dm(since)})"))
        self_note = a.waiting_on_id == a.requester_id
        since_owner = owner_since(a, events)
        parts.append(_t(f"{who(a.waiting_on)} anotou para si em {dm(since_owner)}",
                        f"{who(a.waiting_on)} noted it for themselves on {dm(since_owner)}") if self_note
                     else _t(f"espera {who(a.waiting_on)} desde {dm(since_owner)}",
                             f"waiting on {who(a.waiting_on)} since {dm(since_owner)}"))
        if a.due_at and a.due_at >= as_of:
            parts.append(_t(f"prazo {when(a.due_at, as_of)}", f"due {when(a.due_at, as_of)}"))
        elif a.due_at and a.last_bump_at > a.due_at and a.last_bump_at > a.asked_at:
            # cobrada (ou reaberta) depois do prazo: o SLA da sev voltou a contar dali, e e dele o atraso
            parts.append(_t(f"prazo era {dm(a.due_at)}; o SLA da sev{a.sev} voltou a contar em {dm(a.last_bump_at)}",
                            f"was due {dm(a.due_at)}; the sev{a.sev} SLA restarted on {dm(a.last_bump_at)}"))
        elif a.due_at:
            parts.append(_t(f"prazo era {dm(a.due_at)}", f"was due {dm(a.due_at)}"))
        elif late <= 0:
            limit = as_of + timedelta(days=-late)
            parts.append(_t(f"SLA da sev{a.sev} vence {when(limit, as_of)}", f"sev{a.sev} SLA ends {when(limit, as_of)}"))
    left = expires_in(a, as_of)
    if left is not None and left <= EXPIRY_DAYS - WARN_DAYS:
        parts.append(_t(f"expira em {days(max(left, 0))} sem movimento", f"expires in {days(max(left, 0))} without movement"))
    reopened = last_of(events, "reopened")
    if reopened is not None:
        parts.append(_t(f"reaberta em {dm(reopened.at)}", f"reopened on {dm(reopened.at)}"))
    return "; ".join(parts)


def _pending_proposal(events: list[Event]) -> Event | None:
    """A ultima proposta do agente ainda sem resposta do dono."""
    answered = {(e.payload or {}).get("proposal_id") for e in events if e.kind == "agent_approval"}
    for e in reversed(events):
        p = e.payload if isinstance(e.payload, dict) else {}
        if e.kind == "note" and isinstance(p.get("proposal"), dict) and e.id not in answered:
            return e
    return None


def next_step(a: Action, as_of: date, events: list[Event] | None = None) -> str:
    """O proximo passo esperado, em uma frase, deduzido dos campos e da linha do tempo. O plano sugerido fica de
    fora: o tracker nao sabe quais passos ja foram feitos (as notas dizem), e o briefing traz o plano inteiro."""
    from iho.tracker.routers.common import overdue_by
    events = events or []
    if a.status != "open":
        return _t("Nenhum: a OL está fechada. Se ainda vale, reabrir.", "None: the action is closed. Reopen it if it still matters.")
    prop = _pending_proposal(events)
    if prop is not None and a.personal_agent:
        owner = a.personal_agent.split("/", 1)[0]
        summary = (prop.payload or {}).get("proposal", {}).get("summary", "")
        return _t(f"{_email_name_from(a, owner)} aprovar ou recusar a proposta do agente (id {prop.id}): {summary}",
                  f"{_email_name_from(a, owner)} approves or rejects the agent's proposal (id {prop.id}): {summary}")
    goal = (a.done_definition or a.title).rstrip(". ")
    if a.waiting_external:
        if a.review_at and a.review_at <= as_of:
            s = _t(f"{who(a.waiting_on)} reavaliar a espera de {a.waiting_external} (era para {dm(a.review_at)}): "
                   "segue esperando, com data nova, ou muda o plano.",
                   f"{who(a.waiting_on)} reviews the wait on {a.waiting_external} (due {dm(a.review_at)}): keep "
                   "waiting with a new date, or change the plan.")
        else:
            s = _t(f"Esperar {a.waiting_external}; {who(a.waiting_on)} acompanha"
                   + (f" e reavalia {when(a.review_at, as_of)}." if a.review_at else ", sem data para reavaliar."),
                   f"Wait for {a.waiting_external}; {who(a.waiting_on)} follows up"
                   + (f" and reviews {when(a.review_at, as_of)}." if a.review_at else ", with no review date."))
    else:
        s = _t(f"{who(a.waiting_on)} entregar: {goal}.", f"{who(a.waiting_on)} delivers: {goal}.")
        if overdue_by(a, as_of) > 0 and a.waiting_on_id != a.requester_id:
            s += _t(f" Está atrasada: {who(a.requester)} cobra {who(a.waiting_on)}.",
                    f" It is overdue: {who(a.requester)} follows up with {who(a.waiting_on)}.")
    return s


def _email_name_from(a: Action, email: str) -> str:
    for p in (a.waiting_on, a.requester):
        if p is not None and p.email == email:
            return who(p)
    return email


def states(db: Session, rows: list[Action], as_of: date) -> dict[int, str]:
    """A frase de estado de cada acao da lista, com os eventos que ela usa numa consulta so."""
    evs = events_of(db, [a.id for a in rows], ("updated", "reopened"))
    return {a.id: state_line(a, as_of, evs.get(a.id, [])) for a in rows}


def briefing(db: Session, a: Action, as_of: date) -> dict[str, Any]:
    """A OL inteira como briefing: o que e, quem pediu, quem deve, ate quando, o pronto, o estado numa frase, o
    proximo passo, o plano, o contexto inteiro, todos os links e a linha do tempo inteira."""
    from iho.tracker.routers.common import action_url, effective_goal
    from iho.tracker.schemas import PersonOut
    events = events_of(db, [a.id]).get(a.id, [])
    return {
        "id": a.id,
        "ref": oid(a.id),
        "url": action_url(a.id),
        "title": a.title,
        "type": a.type,
        "status": a.status,
        "state": state_line(a, as_of, events),
        "next_step": next_step(a, as_of, events),
        "requester": PersonOut.model_validate(a.requester).model_dump(),
        "waiting_on": PersonOut.model_validate(a.waiting_on).model_dump(),
        "personal_agent": a.personal_agent,
        "waiting_external": a.waiting_external,
        "review_at": a.review_at,
        "asked_at": a.asked_at,
        "due_at": a.due_at,
        "sev": a.sev,
        "project": a.project.slug if a.project else None,
        "goal": effective_goal(a),
        "process": a.process,
        "source": a.source,
        "source_ref": a.source_ref,
        "done_definition": a.done_definition,
        "context": a.context,
        "context_links": a.context_links or [],
        "suggested_plan": a.suggested_plan,
        "closed_at": a.closed_at,
        "closed_evidence": a.closed_evidence,
        "closed_reason": a.closed_reason,
        "executor": a.executor,
        "duplicate_of": a.duplicate_of_id,
        "timeline": timeline(db, a, events),
    }


# ---------------------------------------------------------------- Markdown
def _person_md(p: dict) -> str:
    return f"{p['name']} <{p['email']}>" if p.get("name") else p["email"]


def markdown(b: dict[str, Any]) -> str:
    """O briefing como a LLM le (tracker_get_action): Markdown montado aqui. Na avaliacao da LAB-432 (evals/), o
    mesmo conteudo em Markdown teve mais acertos que em JSON e saiu ~40% menor: sem chaves repetidas a cada item
    da linha do tempo nem texto escapado. A tela le o JSON do mesmo briefing."""
    L = (lambda pt, en: en) if lang() == "en" else (lambda pt, en: pt)  # noqa: E731
    out = [f"# {b['ref']} · {b['title']}", "",
           f"**{L('Estado', 'State')}:** {b['state']}",
           f"**{L('Próximo passo', 'Next step')}:** {b['next_step']}", ""]
    rows = [(L("Status", "Status"), STATUS[lang()].get(b["status"], b["status"])),
            (L("Tipo", "Type"), L("compromisso (quem deve prometeu)", "commitment (the owner promised)")
             if b["type"] == "commitment" else L("pedido (quem pediu espera)", "request (the requester waits)")),
            (L("Quem pediu", "Requester"), _person_md(b["requester"])),
            (L("Quem deve", "Owner"), _person_md(b["waiting_on"])),
            (L("Pedido em", "Asked on"), _iso(b["asked_at"])),
            (L("Prazo", "Due"), _iso(b.get("due_at"))),
            ("Sev", b["sev"]),
            (L("Espera de fora", "External wait"), b.get("waiting_external")),
            (L("Reavaliar em", "Review on"), _iso(b.get("review_at"))),
            (L("Agente pessoal", "Personal agent"), b.get("personal_agent")),
            (L("Pronto", "Done when"), b.get("done_definition")),
            (L("Projeto", "Project"), b.get("project")),
            (L("Meta", "Goal"), b.get("goal")),
            (L("Processo", "Process"), b.get("process")),
            (L("Fonte", "Source"), " ".join(x for x in (b.get("source"), b.get("source_ref")) if x) or None),
            (L("Fechada em", "Closed on"), _iso(b.get("closed_at"))),
            (L("Evidência do fechamento", "Closing evidence"), b.get("closed_evidence")),
            (L("Duplicada de", "Duplicate of"), oid(b["duplicate_of"]) if b.get("duplicate_of") else None),
            ("Link", b.get("url"))]
    out += [f"- {k}: {v}" for k, v in rows if v not in (None, "")]
    if b.get("context"):
        out += ["", f"## {L('Contexto', 'Context')}", "", b["context"]]
    if b.get("context_links"):
        out += ["", "## Links", ""]
        out += [f"- {link.get('label') or link['url']}: {link['url']}" for link in b["context_links"]]
    plan = b.get("suggested_plan")
    if plan and plan.get("steps"):
        out += ["", f"## {L('Plano sugerido', 'Suggested plan')}", "",
                L(f"Sugestão de {plan.get('made_by')} em {dm(plan.get('made_at'))}; as notas dizem o que já foi feito.",
                  f"Suggested by {plan.get('made_by')} on {dm(plan.get('made_at'))}; the notes say what is already done."),
                ""]
        out += [f"{i}. {st['text']} ({PLAN_WHO[lang()].get(st['who'], st['who'])})" for i, st in enumerate(plan["steps"], 1)]
    out += ["", f"## {L('Linha do tempo', 'Timeline')}", ""]
    for e in b["timeline"]:
        by = e.get("by") or {}
        name = by.get("name") or by.get("email") or L("sistema", "system")
        if by.get("agent"):
            name = L(f"agente {by['agent']}, de {by.get('email') or '?'}", f"agent {by['agent']}, of {by.get('email') or '?'}")
        at = e["at"] if isinstance(e["at"], datetime) else datetime.fromisoformat(str(e["at"]))
        out.append(f"- {at.strftime('%Y-%m-%d %H:%M')} · {e['type']} · {name}: {e['text']}")
    return "\n".join(out) + "\n"


def _iso(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return _local(v).date().isoformat()
    return v.isoformat() if isinstance(v, date) else str(v)
