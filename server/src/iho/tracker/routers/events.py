from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, joinedload

from iho.tracker.auth import Identity, current_identity
from iho.tracker.db import get_db
from iho.tracker.events import record
from iho.tracker.models import Action, Event
from iho.tracker.schemas import APPROVAL_NOTE_MAX, EventIn, EventOut, PersonOut

router = APIRouter(prefix="/api/events")


def history(db: Session, entity_type: str, entity_id: int) -> list[EventOut]:
    """Historico de um item, do mais antigo ao mais novo. Quem chama ja checou que a pessoa
    ve o item (a mesma visibilidade do GET do item): ver o item e ver o historico dele."""
    q = db.query(Event).options(joinedload(Event.actor)).filter(
        Event.entity_type == entity_type, Event.entity_id == entity_id)
    return [_out(e) for e in q.order_by(Event.at, Event.id).all()]


def _out(e: Event) -> EventOut:
    return EventOut(id=e.id, at=e.at, actor=PersonOut.model_validate(e.actor) if e.actor else None,
                    entity_type=e.entity_type, entity_id=e.entity_id, kind=e.kind, payload=e.payload)


@router.get("", response_model=list[EventOut])
def list_events(
    entity_type: str | None = None,
    entity_id: int | None = None,
    kind: str | None = None,
    since: datetime | None = None,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
    ident: Identity = Depends(current_identity),
):
    q = db.query(Event).options(joinedload(Event.actor))
    if not ident.sees_everything:
        # sem visao total, so os proprios eventos; a leitura por entidade passa pelos endpoints de acao/decisao
        q = q.filter(Event.actor_id == ident.person.id)
    if entity_type:
        q = q.filter(Event.entity_type == entity_type)
    if entity_id is not None:
        q = q.filter(Event.entity_id == entity_id)
    if kind:
        q = q.filter(Event.kind == kind)
    if since:
        q = q.filter(Event.at >= since)
    return [_out(e) for e in q.order_by(Event.at.desc()).limit(limit).all()]


def agents_checker(request: Request) -> Callable[[str], bool] | None:
    """O checador de publicacao de agentes pessoais; None quando o plano Agents esta desligado."""
    return getattr(request.app.state, "personal_agent_exists", None)


def _owner(ref: str) -> str:
    return ref.split("/", 1)[0]


def _err(code: int, key: str, message: str) -> HTTPException:
    return HTTPException(code, {"code": key, "message": message})


RESULT_STATUSES = ("applied", "verify_failed", "context_changed", "error")


def _proposal_note(db: Session, action: Action, pid: object) -> tuple[Event, dict] | None:
    """A nota de proposta `pid` do agente desta acao, ou None."""
    ev = db.get(Event, pid) if isinstance(pid, int) and not isinstance(pid, bool) else None
    prop = (ev.payload or {}).get("proposal") if ev is not None and isinstance(ev.payload, dict) else None
    if (ev is None or ev.entity_type != "action" or ev.entity_id != action.id or ev.kind != "note"
            or not isinstance(prop, dict) or ev.payload.get("agent") != action.personal_agent):
        return None
    return ev, prop


def _action_payloads(db: Session, action: Action, kind: str) -> list[dict]:
    rows = db.query(Event.payload).filter(Event.entity_type == "action", Event.entity_id == action.id,
                                          Event.kind == kind).all()
    return [p for (p,) in rows if isinstance(p, dict)]


def _check_result(db: Session, action: Action, result: object) -> None:
    """O desfecho de um passo aprovado: so depois do ok do dono, uma vez por proposta. E o que conta no
    historico do agente (personal_agent_usage), entao o servidor confere o que da para conferir."""
    if not isinstance(result, dict) or result.get("status") not in RESULT_STATUSES:
        raise _err(422, "invalid_result", f"result.status e um de: {', '.join(RESULT_STATUSES)}")
    target = result.get("target_ref")
    if target is not None and (not isinstance(target, str) or not target.strip() or len(target) > 200):
        raise _err(422, "invalid_result", "result.target_ref e o id do registro no sistema de destino, ate 200 caracteres")
    pid = result.get("proposal_id")
    if _proposal_note(db, action, pid) is None:
        raise _err(404, "unknown_proposal", "result.proposal_id nao e uma proposta do agente desta acao")
    approved = any(p.get("proposal_id") == pid and p.get("decision") == "approved"
                   for p in _action_payloads(db, action, "agent_approval"))
    if not approved:
        raise _err(409, "not_approved", "result so depois do ok do dono a essa proposta")
    if any(isinstance(p.get("result"), dict) and p["result"].get("proposal_id") == pid
           for p in _action_payloads(db, action, "note")):
        raise _err(409, "already_reported", "o desfecho dessa proposta ja foi registrado")


def _check_agent_note(db: Session, action: Action, payload: dict, ident: Identity, agents_on: bool) -> None:
    """Nota de agente pessoal: so o dono do agente da acao registra, em nome desse agente."""
    ref = payload.get("agent")
    if ref is None:
        for k in ("proposal", "run_url", "result"):
            if k in payload:
                raise _err(422, "agent_required", f"payload.{k} so vale em nota de agente (payload.agent)")
        return
    if not agents_on:
        raise _err(400, "personal_agents_unavailable", "notas de agente pessoal exigem o plano Agents")
    if not isinstance(ref, str) or ref != action.personal_agent:
        raise _err(400, "agent_mismatch", "payload.agent deve ser o personal_agent da acao")
    if _owner(ref) != ident.email.lower():
        raise _err(403, "not_agent_owner", "so o dono do agente registra notas em nome dele")
    run_url = payload.get("run_url")
    if run_url is not None and (not isinstance(run_url, str) or not run_url.startswith("https://")
                                or len(run_url) > 500 or any(c.isspace() for c in run_url)):
        raise _err(422, "invalid_run_url", "run_url e um link https da execucao, sem espacos, ate 500 caracteres")
    if "result" in payload:
        _check_result(db, action, payload["result"])
    prop = payload.get("proposal")
    if prop is None:
        return
    if action.status != "open":
        raise _err(409, "action_not_open", "proposta so em acao aberta")
    ok = (isinstance(prop, dict) and isinstance(prop.get("summary"), str) and prop["summary"].strip()
          and isinstance(prop.get("tool"), str) and prop["tool"].strip()
          and isinstance(prop.get("args", {}), dict) and isinstance(prop.get("context", {}), dict))
    if not ok:
        raise _err(422, "invalid_proposal", "proposal precisa de summary e tool (texto), args e context (objetos)")


def _agent_approval(db: Session, action: Action, payload: dict, ident: Identity, agents_on: bool) -> dict:
    """O ok ou a recusa do dono a uma proposta de agente. via e texto sao do servidor:
    web e o botao na tela da acao (sessao do navegador), chat e qualquer outro caminho."""
    if not agents_on:
        raise _err(400, "personal_agents_unavailable", "aprovacao de agente exige o plano Agents")
    if not action.personal_agent:
        raise _err(400, "no_personal_agent", "a acao nao foi pedida a um agente pessoal")
    if _owner(action.personal_agent) != ident.email.lower():
        raise _err(403, "not_agent_owner", "so o dono do agente aprova as propostas dele")
    if action.status != "open":
        raise _err(409, "action_not_open", "a acao nao esta aberta")
    decision = payload.get("decision")
    if decision not in ("approved", "rejected"):
        raise _err(422, "invalid_decision", "decision e approved ou rejected")
    pid = payload.get("proposal_id")
    found = _proposal_note(db, action, pid)
    if found is None:
        raise _err(404, "unknown_proposal", "proposal_id nao e uma proposta do agente desta acao")
    prop = found[1]
    if any(p.get("proposal_id") == pid for p in _action_payloads(db, action, "agent_approval")):
        raise _err(409, "already_decided", "esta proposta ja foi respondida; o agente faz uma nova se precisar")
    note = payload.get("note")
    note = note.strip()[:APPROVAL_NOTE_MAX] if isinstance(note, str) and note.strip() else None
    via = "web" if ident.via == "web" else "chat"
    word = "Aprovado" if decision == "approved" else "Recusado"
    text = f"{word} pelo dono ({'na tela da OL' if via == 'web' else 'pelo chat'}): {prop['summary'].strip()}"
    out = {"text": text.rstrip(".") + (f". Comentário: {note}" if note else ""), "proposal_id": pid, "decision": decision,
           "via": via, "agent": action.personal_agent}
    if note:
        out["note"] = note
    return out


@router.post("", response_model=EventOut, status_code=201)
def create_event(body: EventIn, db: Session = Depends(get_db), ident: Identity = Depends(current_identity),
                 personal_agent_exists: Callable[[str], bool] | None = Depends(agents_checker)):
    """A LLM registra: cobrou (nudged), cobrou e nada aconteceu (nudge_ignored),
    processo nao seguido (process_deviation, payload.process_ref aponta para o Playbook),
    decisao mantida privada (decision_kept_private, sem conteudo), nota em acao (note, de pessoa ou
    de agente pessoal) e o ok do dono a uma proposta de agente (agent_approval). Tudo append-only."""
    payload = body.payload
    if body.entity_type == "action" and body.kind in ("note", "agent_approval"):
        if body.entity_id is None:
            raise HTTPException(422, f"{body.kind} em acao precisa de entity_id")
        from iho.tracker.routers.actions import _load  # import local: actions importa este modulo
        action = _load(db, body.entity_id, ident)  # 404 se a acao nao existe ou nao e visivel
        payload = dict(payload or {})
        agents_on = personal_agent_exists is not None
        if body.kind == "note":
            _check_agent_note(db, action, payload, ident, agents_on)
        else:
            payload = _agent_approval(db, action, payload, ident, agents_on)
    elif body.kind == "agent_approval":
        raise _err(422, "invalid_entity", "agent_approval so em acao")
    entity_id = body.entity_id
    if body.kind == "agents_run":  # the caller's own routine ran: always on the caller (routine_last_run_at)
        if body.entity_type != "person":
            raise _err(422, "invalid_entity", "agents_run so em person")
        entity_id, payload = ident.person.id, None
    e = record(db, actor_id=ident.person.id, entity_type=body.entity_type, entity_id=entity_id, kind=body.kind, payload=payload)
    db.commit()
    db.refresh(e)
    return _out(e)
