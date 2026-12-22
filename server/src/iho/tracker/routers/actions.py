from collections.abc import Callable
from datetime import date
from difflib import SequenceMatcher

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from iho.agents import is_agent_email
from iho.tracker.auth import Identity, current_identity, get_or_create_person
from iho.tracker.db import get_db
from iho.tracker.events import record
from iho.tracker.goals import clean_goal, same_goal
from iho.tracker.models import Action, Event, Person, Project, utcnow
from iho.tracker.radar import formerly_ids
from iho.tracker.routers.events import create_event, history
from iho.tracker.routers.common import (
    action_context_out,
    action_detail_out,
    action_out,
    actions_out,
    change,
    check_expect,
    context_change,
    effective_goal,
    fold,
    notes_by_action,
    overdue_by,
    resolve_person,
    resolve_project,
    sent_fields,
)
from iho.tracker.schemas import (
    MAX_CONTEXT_LINKS,
    ActionClose,
    ActionDetailOut,
    ActionIn,
    ActionOut,
    ActionBriefingOut,
    ActionPatch,
    ActionReopen,
    ActionWithContextOut,
    AgentApprovalIn,
    TimelineEntryOut,
    ContextLink,
    EventIn,
    EventOut,
    SuggestedPlanIn,
)
from iho.tracker.timeline import briefing, states, timeline
from iho.tracker.visibility import action_filter

router = APIRouter(prefix="/api/actions")


def _load(db: Session, action_id: int, ident: Identity) -> Action:
    q = db.query(Action).options(joinedload(Action.requester), joinedload(Action.waiting_on), joinedload(Action.project))
    f = action_filter(db, ident)
    if f is not None:
        q = q.filter(f)
    a = q.filter(Action.id == action_id).one_or_none()
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "acao nao existe ou nao e visivel para voce")
    return a


def _one(db: Session, a: Action, as_of: date) -> ActionOut:
    return action_out(a, as_of, notes_by_action(db, [a.id]).get(a.id), states(db, [a], as_of)[a.id])


def _external(v: str | None) -> str | None:
    v = (v or "").replace("\n", " ").strip()
    return v or None


def _own_goal(goal: str | None, project: Project | None) -> str | None:
    """O que fica gravado na OL: a meta trocada. Igual a primaria do projeto nao e troca: a OL herda."""
    goal = clean_goal(goal)
    return None if project and same_goal(goal, project.primary_goal) else goal


def _check_review(waiting_external: str | None, review_at: date | None) -> None:
    if review_at and not waiting_external:
        raise HTTPException(422, "review_at so vale para espera de terceiro (waiting_external)")


def get_personal_agent_exists(request: Request) -> Callable[[str], bool] | None:
    """The app supplies publication checks for every HTTP identity, including dependency overrides."""
    return getattr(request.app.state, "personal_agent_exists", None)


def _check_personal_agent(ref: str | None, waiting_on_email: str,
                          personal_agent_exists: Callable[[str], bool] | None, *, exists: bool = True) -> None:
    """exists=False: so confere o dono (update que nao mexe no campo nao falha porque o agente saiu do ar)."""
    if ref is None:
        return
    if ref.split("/", 1)[0] != waiting_on_email:
        raise HTTPException(400, {"code": "personal_agent_owner_mismatch",
                                  "message": "o e-mail de personal_agent deve ser waiting_on_email; "
                                             "ao reatribuir, troque ou limpe personal_agent no mesmo update"})
    if not exists:
        return
    if personal_agent_exists is None:
        raise HTTPException(400, {"code": "personal_agents_unavailable",
                                  "message": "personal_agent requer a verificacao de publicacao no Playbook; "
                                             "personal_agent_exists nao esta configurado no tracker"})
    if not personal_agent_exists(ref):
        raise HTTPException(400, {"code": "unknown_personal_agent",
                                  "message": f"agente pessoal {ref} nao esta publicado no Playbook"})


def _check_done_definition(waiting_on_email: str, personal_agent: str | None, done_definition: str | None) -> None:
    if (personal_agent or is_agent_email(waiting_on_email)) and not done_definition:
        raise HTTPException(400, {"code": "done_definition_required",
                                  "message": "Falta a definição de pronto (done_definition) para atribuir a OL a um agente. "
                                             "Proponha o que precisa ser verdade para concluir a ação e peça confirmação à pessoa."})


def _context_links(current: list[dict] | None, add: list[ContextLink] | None,
                   remove: list[str] | None = None) -> list[dict]:
    """URL exata identifica o link. Repetir uma adicao sem rotulo preserva o anterior."""
    links = {link["url"]: link for link in current or []}
    for url in remove or []:
        links.pop(url, None)
    for link in add or []:
        if link.label is not None or link.url not in links:
            links[link.url] = link.model_dump()
    if len(links) > MAX_CONTEXT_LINKS:
        raise HTTPException(422, f"A OL pode ter no máximo {MAX_CONTEXT_LINKS} links de contexto.")
    return list(links.values())


def _plan(body: SuggestedPlanIn | None, by: str) -> dict | None:
    """O plano como fica na acao: os passos, quem fez (quem chamou) e quando. Sugestao, nao ordem (LAB-424)."""
    if body is None:
        return None
    return {"steps": [step.model_dump() for step in body.steps], "made_at": utcnow().isoformat(),
            "made_by": by.lower(), "session_id": body.session_id}


def get_process_slugs(request: Request) -> Callable[[], frozenset[str]] | None:
    """The app supplies the Playbook's processes (Brains.process_slugs), like the agents' check."""
    return getattr(request.app.state, "process_slugs", None)


def _check_process(ref: str | None, process_slugs: Callable[[], frozenset[str]] | None) -> None:
    """O processo tem de existir no Playbook (wiki/processes/<slug>.md, em uso). O passo nao se confere: e texto."""
    if ref is None:
        return
    if process_slugs is None:
        raise HTTPException(400, {"code": "processes_unavailable",
                                  "message": "process requer a leitura dos processos do Playbook, que nao esta "
                                             "configurada no tracker"})
    slugs = process_slugs()
    slug = ref.split("#", 1)[0]
    if slug not in slugs:
        known = ", ".join(sorted(slugs)[:40]) or "nenhum"
        raise HTTPException(400, {"code": "unknown_process",
                                  "message": f"processo {slug} nao existe no Playbook (wiki/processes/{slug}.md) ou esta "
                                             f"descontinuado. Processos em uso: {known}"})


DUPLICATE_RATIO = 0.8  # titulo parecido o bastante para perguntar antes de criar
DUPLICATE_SHOWN = 5


def similar_open(db: Session, waiting_on_id: int, title: str) -> list[Action]:
    """Pendencias abertas da mesma pessoa com titulo parecido (sem caixa nem acento). E o caso do
    rollout de 08-10: o mesmo pedido registrado pela LLM de duas pessoas (quem pediu e quem deve,
    ou dois colegas que pediram a mesma coisa), e cada um virou uma acao."""
    t = fold(title)
    rows = db.query(Action).options(joinedload(Action.requester)).filter(
        Action.status == "open", Action.waiting_on_id == waiting_on_id).all()
    scored = [(SequenceMatcher(None, t, fold(a.title)).ratio(), a) for a in rows]
    return [a for r, a in sorted(scored, key=lambda x: -x[0]) if r >= DUPLICATE_RATIO][:DUPLICATE_SHOWN]


def _duplicate_message(found: list[Action]) -> str:
    items = "; ".join(f"OL-{a.id:04d} \"{a.title}\" (pedida por {a.requester.email}, desde {a.asked_at.isoformat()})"
                      for a in found)
    return (f"possivel duplicata: ja existe pendencia aberta parecida para a mesma pessoa: {items}. Nada foi gravado. "
            "Se e o mesmo pedido, use a existente (tracker_record_event note, ou tracker_update_action). "
            "Se e outro pedido, chame de novo com allow_duplicate=true e um titulo que diferencie os dois.")


def _formerly_ids(db: Session, ident: Identity, who: str) -> set[int]:
    """`formerly=me` ou e-mail (WMS-283). De outra pessoa, so lideranca dela (reportes) ou visao
    total, como o digest. O resultado ainda passa pelo action_filter de quem chama."""
    email = ident.email if who.strip().lower() == "me" else who.strip().lower()
    if email != ident.email and not (ident.sees_everything or (ident.is_leadership and email in ident.reports)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "formerly de outra pessoa so para lideranca dela")
    person = db.query(Person).filter(Person.email == email).one_or_none()
    return formerly_ids(db, person) if person else set()


@router.get("", response_model=list[ActionOut])
def list_actions(
    waiting_on: str | None = None,
    requester: str | None = None,
    project: str | None = None,
    status_: str = Query(default="open", alias="status"),
    overdue: bool = False,
    as_of: date | None = None,
    formerly: str | None = Query(default=None, description="me ou e-mail: acoes que ja tiveram a pessoa como requester/waiting_on e nao tem mais"),
    personal_agent: str | None = None,
    goal: str | None = Query(default=None, description="meta impactada (a da OL ou a herdada do projeto), sem caixa nem acento; "
                             "none: OLs sem meta"),
    process: str | None = Query(default=None, description="processo do Playbook: slug (o processo inteiro, todos os passos), "
                                "slug#passo (so o passo) ou none (OLs fora de processo)"),
    db: Session = Depends(get_db),
    ident: Identity = Depends(current_identity),
):
    as_of = as_of or date.today()
    q = db.query(Action).options(joinedload(Action.requester), joinedload(Action.waiting_on), joinedload(Action.project))
    f = action_filter(db, ident)
    if f is not None:
        q = q.filter(f)
    if status_ != "all":
        q = q.filter(Action.status == status_)
    if waiting_on:
        q = q.join(Person, Action.waiting_on_id == Person.id).filter(Person.email == waiting_on.lower())
    if requester:
        q = q.filter(Action.requester.has(Person.email == requester.lower()))
    if project:
        q = q.filter(Action.project.has(slug=project))
    if formerly:
        q = q.filter(Action.id.in_(_formerly_ids(db, ident, formerly) or {-1}))
    if personal_agent == "true":
        q = q.filter(Action.personal_agent.isnot(None))
    elif personal_agent is not None:
        q = q.filter(Action.personal_agent == personal_agent)
    if process is not None:
        ref = process.strip().lower()
        if ref == "none":
            q = q.filter(Action.process.is_(None))
        elif "#" in ref:
            q = q.filter(Action.process == ref)
        else:
            q = q.filter(or_(Action.process == ref, Action.process.like(f"{ref}#%")))
    rows = q.order_by(Action.sev, Action.asked_at).all()
    if overdue:
        rows = [a for a in rows if overdue_by(a, as_of) > 0]
    if goal is not None:
        # a herdada vem do projeto: filtra depois de carregar, como o atraso
        rows = [a for a in rows if (effective_goal(a) is None if goal.strip().lower() == "none"
                                    else same_goal(effective_goal(a), goal))]
    return actions_out(db, rows, as_of)


@router.post("", response_model=ActionWithContextOut, status_code=201)
def create_action(body: ActionIn, db: Session = Depends(get_db), ident: Identity = Depends(current_identity),
                  personal_agent_exists: Callable[[str], bool] | None = Depends(get_personal_agent_exists),
                  process_slugs: Callable[[], frozenset[str]] | None = Depends(get_process_slugs)):
    today = date.today()
    requester = resolve_person(db, body.requester_email, ident.person)
    waiting_on = get_or_create_person(db, body.waiting_on_email)
    _check_personal_agent(body.personal_agent, waiting_on.email, personal_agent_exists)
    _check_done_definition(waiting_on.email, body.personal_agent, body.done_definition)
    _check_process(body.process, process_slugs)
    project = resolve_project(db, body.project)
    external = _external(body.waiting_external)
    _check_review(external, body.review_at)
    title = body.title.replace("\n", " ").strip()
    if not body.allow_duplicate:
        found = similar_open(db, waiting_on.id, title)
        if found:
            raise HTTPException(status.HTTP_409_CONFLICT, _duplicate_message(found))
    a = Action(
        type=body.type,
        project=project,
        goal=_own_goal(body.goal, project),
        process=body.process,
        requester=requester,
        waiting_on=waiting_on,
        personal_agent=body.personal_agent,
        title=title,
        context=body.context or None,
        done_definition=body.done_definition or None,
        context_links=_context_links(None, body.context_links),
        suggested_plan=_plan(body.suggested_plan, ident.person.email),
        source=body.source,
        source_ref=body.source_ref,
        asked_at=body.asked_at or today,
        last_bump_at=body.asked_at or today,
        sev=body.sev,
        waiting_external=external,
        review_at=body.review_at,
        due_at=body.due_at,
        created_by_id=ident.person.id,
    )
    db.add(a)
    db.flush()
    payload = {"waiting_on": waiting_on.email, "sev": a.sev, "source": a.source}
    if body.allow_duplicate:
        payload["allow_duplicate"] = True
    if external:
        payload["waiting_external"] = external
    if a.due_at:
        payload["due_at"] = a.due_at.isoformat()
    if a.personal_agent:
        payload["personal_agent"] = a.personal_agent
    if a.goal:
        payload["goal"] = a.goal
    if a.process:
        payload["process"] = a.process
    for field in ("context", "done_definition", "context_links"):
        if value := getattr(a, field):
            payload[field] = len(value)  # so o tamanho: o conteudo fica na acao
    if a.suggested_plan:
        payload["suggested_plan"] = len(a.suggested_plan["steps"])
    record(db, actor_id=ident.person.id, entity_type="action", entity_id=a.id, kind="created", payload=payload)
    db.commit()
    a = _load(db, a.id, ident)
    return action_context_out(a, _one(db, a, today))


@router.get("/{action_id}", response_model=ActionDetailOut)
def get_action(action_id: int, db: Session = Depends(get_db), ident: Identity = Depends(current_identity)):
    """A pagina da acao: os campos, as notas e o contexto em Markdown e em HTML seguro."""
    a = _load(db, action_id, ident)
    return action_detail_out(a, _one(db, a, date.today()))


@router.get("/{action_id}/events", response_model=list[EventOut])
def action_events(action_id: int, db: Session = Depends(get_db), ident: Identity = Depends(current_identity)):
    """Historico da acao (created, bumped, updated com antes/depois, closed, reopened, nudged...).
    Mesma visibilidade do GET da acao: nao visivel da 404."""
    _load(db, action_id, ident)
    return history(db, "action", action_id)


@router.get("/{action_id}/briefing", response_model=ActionBriefingOut)
def get_briefing(action_id: int, as_of: date | None = None, db: Session = Depends(get_db),
                 ident: Identity = Depends(current_identity)):
    """A OL inteira como briefing (LAB-432): o que tracker_get_action devolve e o que a tela /ol/N le. Mesma
    visibilidade do GET da acao: nao visivel da 404."""
    return ActionBriefingOut(**briefing(db, _load(db, action_id, ident), as_of or date.today()))


@router.get("/{action_id}/timeline", response_model=list[TimelineEntryOut])
def action_timeline(action_id: int, db: Session = Depends(get_db), ident: Identity = Depends(current_identity)):
    """A linha do tempo inteira da acao, do mais antigo ao mais novo (LAB-432)."""
    return timeline(db, _load(db, action_id, ident))


@router.post("/{action_id}/agent-approval", response_model=EventOut, status_code=201)
def agent_approval(action_id: int, body: AgentApprovalIn, db: Session = Depends(get_db),
                   ident: Identity = Depends(current_identity),
                   personal_agent_exists: Callable[[str], bool] | None = Depends(get_personal_agent_exists)):
    """O dono responde a uma proposta do seu agente pessoal (o botao na tela da acao). As regras
    sao as do evento agent_approval: so o dono, uma resposta por proposta, acao aberta."""
    return create_event(EventIn(entity_type="action", entity_id=action_id, kind="agent_approval",
                                payload=body.model_dump()), db=db, ident=ident,
                        personal_agent_exists=personal_agent_exists)


@router.patch("/{action_id}", response_model=ActionWithContextOut)
def update_action(action_id: int, body: ActionPatch, db: Session = Depends(get_db), ident: Identity = Depends(current_identity),
                  personal_agent_exists: Callable[[str], bool] | None = Depends(get_personal_agent_exists),
                  process_slugs: Callable[[], frozenset[str]] | None = Depends(get_process_slugs)):
    """Edita no lugar: o id nao muda, a numeracao das visoes locais continua valendo e o
    historico mostra `updated` com antes/depois em vez de fechado+novo."""
    a = _load(db, action_id, ident)
    if a.status != "open":
        raise HTTPException(status.HTTP_409_CONFLICT, "acao fechada nao se edita; reabra antes")
    if ident.person.id not in (a.requester_id, a.waiting_on_id, a.created_by_id) and not ident.is_leadership:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "so quem pediu, quem deve, quem criou ou lideranca")
    data = sent_fields(body, required=("waiting_on_email", "requester_email", "sev", "title"))
    waiting_on_email = data.get("waiting_on_email", a.waiting_on.email).lower()
    personal_agent = data.get("personal_agent", a.personal_agent)
    done_definition = data.get("done_definition", a.done_definition) or None
    if "personal_agent" in data or "waiting_on_email" in data:
        _check_personal_agent(personal_agent, waiting_on_email, personal_agent_exists, exists="personal_agent" in data)
    # Acoes antigas sem pronto ainda aceitam edicoes alheias a delegacao.
    if {"personal_agent", "waiting_on_email", "done_definition"} & data.keys():
        _check_done_definition(waiting_on_email, personal_agent, done_definition)
    if "process" in data:
        _check_process(data["process"], process_slugs)
    changes: dict = {}
    if "waiting_on_email" in data:
        p = get_or_create_person(db, data["waiting_on_email"])
        if change(changes, "waiting_on", a.waiting_on.email, p.email):
            a.waiting_on = p
    if "requester_email" in data:
        p = get_or_create_person(db, data["requester_email"])
        if change(changes, "requester", a.requester.email, p.email):
            a.requester = p
    if "title" in data:
        title = data["title"].replace("\n", " ").strip()
        if not title:
            raise HTTPException(422, "title vazio")
        if change(changes, "title", a.title, title):
            a.title = title
    # contexto (LAB-270): quem edita o titulo edita o contexto; texto vazio apaga, null nao muda
    if data.get("context") is not None:
        context = data["context"] or None
        if context_change(changes, a.context, context):
            a.context = context
    if context_change(changes, a.done_definition, done_definition, "done_definition"):
        a.done_definition = done_definition
    if body.add_context_links or body.remove_context_links:
        links = _context_links(a.context_links, body.add_context_links, body.remove_context_links)
        if context_change(changes, a.context_links, links, "context_links"):
            a.context_links = links
    # o plano novo substitui o anterior; o historico guarda os passos dos dois, porque o antigo some da acao
    if "suggested_plan" in data:
        old_plan, new_plan = a.suggested_plan, data["suggested_plan"]
        old_key = (old_plan["steps"], old_plan.get("session_id")) if old_plan else None
        new_key = ([step.model_dump() for step in new_plan.steps], new_plan.session_id) if new_plan else None
        if old_key != new_key:
            changes["suggested_plan"] = {"from": old_plan["steps"] if old_plan else None,
                                         "to": new_key[0] if new_key else None}
            a.suggested_plan = _plan(new_plan, ident.person.email)
    if "project" in data:
        project = resolve_project(db, data["project"])
        if change(changes, "project", a.project.slug if a.project else None, project.slug if project else None):
            a.project = project
    for k in ("sev", "source", "source_ref", "due_at", "personal_agent", "process"):
        if k in data and change(changes, k, getattr(a, k), data[k]):
            setattr(a, k, data[k])
    # a meta trocada na OL. Vale depois de trocar de projeto: igual a primaria do projeto novo, a OL
    # volta a herdar (e acompanha se a meta do projeto mudar)
    if "goal" in data or "project" in data:
        own = _own_goal(data["goal"] if "goal" in data else a.goal, a.project)
        if change(changes, "goal", a.goal, own):
            a.goal = own
    # espera de terceiro. Voltar para espera interna reinicia o relogio do SLA hoje: durante a
    # espera de fora nao havia ninguem da empresa a cobrar, entao contar esse tempo como atraso
    # de quem acompanha seria mentira. Fica registrado no `updated` (last_bump_at from/to),
    # nao como bump, porque ninguem cobrou ninguem.
    external = _external(data["waiting_external"]) if "waiting_external" in data else a.waiting_external
    review_at = data["review_at"] if "review_at" in data else a.review_at
    if a.waiting_external and not external:
        if "review_at" not in data:
            review_at = None  # sem espera de fora nao ha o que reavaliar
        change(changes, "last_bump_at", a.last_bump_at, date.today())
        a.last_bump_at = date.today()
    _check_review(external, review_at)
    if change(changes, "waiting_external", a.waiting_external, external):
        a.waiting_external = external
    if change(changes, "review_at", a.review_at, review_at):
        a.review_at = review_at
    if changes:
        record(db, actor_id=ident.person.id, entity_type="action", entity_id=a.id, kind="updated", payload={"changes": changes})
        db.commit()
    # sem recarregar: quem reatribuiu para outra pessoa pode deixar de ver a acao
    return action_context_out(a, _one(db, a, date.today()))


@router.post("/{action_id}/bump", response_model=ActionOut)
def bump(action_id: int, db: Session = Depends(get_db), ident: Identity = Depends(current_identity)):
    a = _load(db, action_id, ident)
    if a.status != "open":
        raise HTTPException(status.HTTP_409_CONFLICT, "acao nao esta aberta")
    a.last_bump_at = date.today()
    record(db, actor_id=ident.person.id, entity_type="action", entity_id=a.id, kind="bumped")
    db.commit()
    return _one(db, a, date.today())


def agent_applied(db: Session, a: Action) -> bool:
    """O agente pessoal da acao aplicou um passo aprovado desde a ultima reabertura: a nota de agente com
    result.status=applied, que o servidor so aceita depois do ok do dono (routers/events.py)."""
    reopened = (db.query(Event.id).filter(Event.entity_type == "action", Event.entity_id == a.id,
                                          Event.kind == "reopened").order_by(Event.id.desc()).first())
    q = db.query(Event.payload).filter(Event.entity_type == "action", Event.entity_id == a.id, Event.kind == "note")
    if reopened:
        q = q.filter(Event.id > reopened[0])
    return any(isinstance(p, dict) and p.get("agent") and isinstance(p.get("result"), dict)
               and p["result"].get("status") == "applied" for (p,) in q.all())


def _executor(db: Session, a: Action, body: ActionClose) -> str | None:
    """Quem fez o done. O agente pessoal o servidor deduz e vale sobre o que veio; human e assisted so quem
    chama sabe (o token e o da pessoa nos dois casos). Sem informar, fica null: nao informado."""
    if body.status != "done":
        if body.executor:
            raise HTTPException(422, "executor so vale com status done")
        return None
    if agent_applied(db, a):
        return "agent"
    if body.executor == "agent":
        raise HTTPException(422, "executor agent e o agente pessoal que aplicou um passo aprovado nesta acao, e o "
                                 "servidor deduz sozinho. O assistente fazendo na conversa com a pessoa e assisted")
    return body.executor


@router.post("/{action_id}/close", response_model=ActionOut)
def close(action_id: int, body: ActionClose, db: Session = Depends(get_db), ident: Identity = Depends(current_identity)):
    a = _load(db, action_id, ident)
    # antes do status: "o id 6 e outra acao" ajuda mais que "ja fechada"
    check_expect(body.expect_title_contains, a.title, kind="acao", entity_id=a.id, field="title")
    if a.status != "open":
        raise HTTPException(status.HTTP_409_CONFLICT, "acao ja fechada")
    # motivo do wontfix (LAB-238): obrigatorio nele, so nele. perdeu_sentido exige evidencia como o done, para
    # nao virar saida facil da taxa; desistencia e a propria pessoa dizendo que nao vai fazer, sem evidencia.
    if body.status == "wontfix" and not body.reason:
        raise HTTPException(422, "wontfix (Desistida) pede reason: desistencia (nao vou fazer) ou perdeu_sentido "
                                 "(o contexto mudou ou foi resolvido de outro jeito, com evidence)")
    if body.reason and body.status != "wontfix":
        raise HTTPException(422, "reason so vale com status wontfix")
    if not body.evidence and not (body.status == "wontfix" and body.reason == "desistencia"):
        raise HTTPException(422, "evidence e obrigatoria: o link ou a citacao que fecha"
                            + (" (perdeu_sentido diz o que mudou ou onde foi resolvido)" if body.reason else ""))
    payload = {"status": body.status, "evidence": body.evidence, "open_days": (date.today() - a.asked_at).days}
    if body.reason:
        payload["reason"] = body.reason
    if body.status == "duplicate":
        if not body.duplicate_of:
            raise HTTPException(422, "status duplicate pede duplicate_of: o id da acao que fica")
        if body.duplicate_of == a.id:
            raise HTTPException(422, "duplicate_of nao pode ser a propria acao")
        keep = _load(db, body.duplicate_of, ident)  # tem de existir e ser visivel para quem fecha
        a.duplicate_of_id = keep.id
        payload["duplicate_of"] = keep.id
    elif body.duplicate_of:
        raise HTTPException(422, "duplicate_of so vale com status duplicate")
    executor = _executor(db, a, body)
    if executor:
        payload["executor"] = executor
    if body.status == "not_mine" and ident.person.id != a.waiting_on_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "not_mine e a propria pessoa dizendo que nao reconhece a pendencia: "
                            "so quem deve (waiting_on) usa. Para corrigir quem deve, tracker_update_action")
    a.status = body.status
    a.closed_at = utcnow()
    a.closed_evidence = body.evidence
    a.closed_reason = body.reason
    a.executor = executor
    record(db, actor_id=ident.person.id, entity_type="action", entity_id=a.id, kind="closed", payload=payload)
    db.commit()
    return _one(db, a, date.today())


@router.post("/{action_id}/reopen", response_model=ActionOut)
def reopen(action_id: int, body: ActionReopen | None = None, db: Session = Depends(get_db), ident: Identity = Depends(current_identity)):
    """Volta a aberta. Como na decisao, o fechamento anterior fica no evento `reopened`
    (previous_status, previous_evidence) com o motivo. Corpo opcional (compativel)."""
    a = _load(db, action_id, ident)
    if a.status == "open":
        raise HTTPException(status.HTTP_409_CONFLICT, "acao ja aberta")
    reason = (body.reason or "").strip() if body else ""
    payload = {"previous_status": a.status, "previous_evidence": a.closed_evidence, "reason": reason or None}
    if a.closed_reason:
        payload["previous_reason"] = a.closed_reason
    if a.executor:
        payload["previous_executor"] = a.executor
    if a.duplicate_of_id:
        payload["previous_duplicate_of"] = a.duplicate_of_id
    a.duplicate_of_id = None
    a.status = "open"
    a.closed_at = None
    a.closed_evidence = None
    a.closed_reason = None
    a.executor = None
    a.last_bump_at = date.today()
    record(db, actor_id=ident.person.id, entity_type="action", entity_id=a.id, kind="reopened", payload=payload)
    db.commit()
    return _one(db, a, date.today())
