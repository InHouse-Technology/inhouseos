from datetime import date

from sqlalchemy.orm import Session

from iho.tracker.db import MOVEMENT_KINDS
from iho.tracker.models import Action, Event


def record(db: Session, *, actor_id: int | None, entity_type: str, entity_id: int | None, kind: str, payload: dict | None = None) -> Event:
    ev = Event(actor_id=actor_id, entity_type=entity_type, entity_id=entity_id, kind=kind, payload=payload)
    db.add(ev)
    # movimento na acao (bump, nota, edicao, reatribuicao, reabertura) zera a contagem da expiracao (LAB-239)
    if entity_type == "action" and kind in MOVEMENT_KINDS and entity_id is not None:
        action = db.get(Action, entity_id)
        if action is not None:
            action.moved_at = date.today()
    db.flush()
    return ev
