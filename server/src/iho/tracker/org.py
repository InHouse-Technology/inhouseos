"""Organograma: quem responde para quem, para a visao do time e a visibilidade da lideranca.

Fonte unica: a tabela `wiki/org.md` do Playbook (iho/org_chart.py). Cada pessoa escreve a propria
linha; o gestor que ela indica so conta depois de confirmado por ele (ou escrito por um admin). C-level
so um admin escreve. O tracker guarda uma copia em org_people e a refaz quando o head do Playbook
muda (sync_from_brain, chamado a cada ferramenta). Agentes (source=iha) ficam: o gestor e o dono.

Direto = manager_email e o gestor. Arvore = todo mundo abaixo dele, por qualquer caminho.
"""
from __future__ import annotations

import logging

from sqlalchemy import func
from sqlalchemy.orm import Session

from iho import org_chart
from iho.tracker.models import OrgPerson, utcnow

logger = logging.getLogger(__name__)
_synced: dict[str, str] = {}  # banco -> head do Playbook refletido em org_people neste processo


def _aware(dt):
    from datetime import timezone
    if dt is not None and dt.tzinfo is None:  # SQLite devolve sem fuso; gravamos em UTC
        return dt.replace(tzinfo=timezone.utc)
    return dt


def sync_from_brain(db: Session, head: str | None, data: bytes | None, force: bool = False) -> None:
    """Refaz org_people a partir do wiki/org.md lido no `head`. Sem Playbook ou sem tabela, ninguem
    tem gestor nem C-level. Gestor pendente nao entra."""
    db_key, key = str(db.get_bind().url), head or ""
    if not force and _synced.get(db_key) == key:
        return
    people = org_chart.people(data)
    now = utcnow()
    db.query(OrgPerson).filter(OrgPerson.source != "iha").delete(synchronize_session=False)
    agents = {e for (e,) in db.query(OrgPerson.email)}
    for p in people:
        if p.email in agents:
            continue
        db.add(OrgPerson(email=p.email, name=p.name or None, area=p.area or None,
                         manager_email=p.manager_email if p.manager_confirmed else None,
                         c_level=p.c_level, source="brain", seen_at=now))
    db.commit()
    _synced[db_key] = key


def reset_cache() -> None:
    """Testes e restauracao: a proxima chamada relê o Playbook."""
    _synced.clear()


def apply(db: Session, ident) -> None:
    """Papeis e reportes de quem chama, pelo organograma: reportes diretos confirmados; `leadership`
    se tem algum; `c_level` se a linha dela diz. Claims de token e headers nao contam."""
    kids = children(db)
    ident.reports = set(kids.get(ident.email, []))
    ident.roles = ({"c_level"} if is_c_level(db, ident.email) else set()) | ({"leadership"} if ident.reports else set())


def children(db: Session) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for email, manager in db.query(OrgPerson.email, OrgPerson.manager_email).filter(OrgPerson.manager_email.isnot(None)):
        if email != manager:
            out.setdefault(manager, []).append(email)
    return out


def direct(db: Session, email: str, kids: dict[str, list[str]] | None = None) -> list[str]:
    kids = children(db) if kids is None else kids
    return sorted(kids.get(email, []))


def tree(db: Session, email: str, kids: dict[str, list[str]] | None = None) -> dict[str, str]:
    """Todo mundo abaixo de `email` -> o reporte direto por onde a pessoa entra (ela mesma, se direta)."""
    kids = children(db) if kids is None else kids
    out: dict[str, str] = {}
    queue = [(e, e) for e in kids.get(email, [])]
    while queue:
        e, via = queue.pop(0)
        if e in out or e == email:  # ciclo no organograma nao trava
            continue
        out[e] = via
        queue.extend((c, via) for c in kids.get(e, []))
    return out


def is_c_level(db: Session, email: str) -> bool:
    return bool(db.query(OrgPerson.c_level).filter(OrgPerson.email == email).scalar())


def info(db: Session) -> dict:
    seen = _aware(db.query(func.max(OrgPerson.seen_at)).filter(OrgPerson.source == "brain").scalar())
    return {"source": "brain" if seen else None, "synced_at": seen, "last_error": None}


def names(db: Session, emails: list[str]) -> dict[str, str | None]:
    return dict(db.query(OrgPerson.email, OrgPerson.name).filter(OrgPerson.email.in_(emails or ["-"])).all())
