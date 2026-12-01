"""Expiracao de acao parada (LAB-239).

Acao aberta sem nenhum movimento ha EXPIRY_DAYS dias e fechada pelo sistema como wontfix com motivo
`expirada` (LAB-238). Movimento e o que o `record` de eventos marca em `moved_at`: bump, nota, edicao
(titulo, sev, projeto, prazo, reatribuicao) e reabertura. A partir de WARN_DAYS sem movimento, a acao
avisa ("expira em N dias") no digest (`expiring_soon`) e nos rituais, para nada morrer sem a pessoa ver.

Nunca expira: acao com prazo (`due_at`) no futuro, e espera de terceiro com `review_at` no futuro.

Quem carrega a expiracao e `waiting_on`. A que foi atribuida por outra pessoa e nunca aceita (quem deve
nao criou, nao pediu e nunca mexeu nela) expira do mesmo jeito, mas nao pesa na taxa dela: a saida
dessa e o `not_mine`. O evento `expired` guarda isso em `accepted`.

Roda na tarefa periodica do servidor (run_expiry, a cada minuto), nunca numa leitura: as ferramentas que
listam (digest, lista de acoes, visao do time, revisao) so leem. Reabrir uma expirada e `tracker_reopen_action`, como qualquer fechada.
"""
from datetime import date, timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from iho.tracker.events import record
from iho.tracker.models import Action, Event, utcnow

EXPIRY_DAYS = 45
WARN_DAYS = 30


def last_moved(a: Action) -> date:
    return a.moved_at or a.last_bump_at


def exempt(a: Action, today: date) -> bool:
    """Prazo combinado no futuro, ou espera de terceiro com reavaliacao no futuro: nao expira."""
    if a.due_at and a.due_at > today:
        return True
    return bool(a.waiting_external and a.review_at and a.review_at > today)


def expires_in(a: Action, today: date) -> int | None:
    """Dias ate expirar; None quando fechada ou isenta."""
    if a.status != "open" or exempt(a, today):
        return None
    return EXPIRY_DAYS - (today - last_moved(a)).days


def expiring_soon(a: Action, today: date) -> bool:
    left = expires_in(a, today)
    return left is not None and left <= EXPIRY_DAYS - WARN_DAYS


# Faxina: parada ha STALE_DAYS dias, antes do aviso de expiracao. O agente investiga a fonte e propoe o
# destino (ja foi, posso fazer, prazo novo, perdeu sentido) antes de a acao chegar ao aviso dos 30 dias.
STALE_DAYS = 14


def stale(a: Action, today: date) -> bool:
    """Sem movimento ha STALE_DAYS dias ou mais e ainda fora do aviso de expiracao; isenta nao entra."""
    left = expires_in(a, today)
    return left is not None and EXPIRY_DAYS - WARN_DAYS < left <= EXPIRY_DAYS - STALE_DAYS


def accepted(db: Session, a: Action) -> bool:
    """Quem deve assumiu a acao: criou, pediu, ou ja mexeu nela (qualquer evento dela na acao)."""
    if a.waiting_on_id in (a.requester_id, a.created_by_id):
        return True
    return db.query(Event.id).filter(Event.entity_type == "action", Event.entity_id == a.id,
                                     Event.actor_id == a.waiting_on_id).first() is not None


def expire_stale(db: Session, today: date | None = None) -> int:
    """Fecha como wontfix/expirada as acoes abertas sem movimento ha EXPIRY_DAYS dias. Devolve quantas."""
    today = today or date.today()
    cutoff = today - timedelta(days=EXPIRY_DAYS)
    rows = db.query(Action).filter(
        Action.status == "open",
        or_(Action.moved_at <= cutoff, (Action.moved_at.is_(None)) & (Action.last_bump_at <= cutoff)),
    ).all()
    n = 0
    for a in rows:
        if exempt(a, today):
            continue
        moved = last_moved(a)
        days = (today - moved).days
        a.status = "wontfix"
        a.closed_reason = "expirada"
        a.closed_at = utcnow()
        a.closed_evidence = f"expirou: {days} dias sem movimento desde {moved.isoformat()}"
        record(db, actor_id=None, entity_type="action", entity_id=a.id, kind="expired",
               payload={"status": "wontfix", "reason": "expirada", "last_moved_at": moved.isoformat(),
                        "days": days, "open_days": (today - a.asked_at).days, "accepted": accepted(db, a)})
        n += 1
    if n:
        db.commit()
    return n


def run_expiry() -> int:
    """A tarefa periodica do servidor: expira as acoes paradas numa sessao propria."""
    from iho.tracker import db as tracker_db
    db = tracker_db.SessionLocal()
    try:
        return expire_stale(db)
    finally:
        db.close()
