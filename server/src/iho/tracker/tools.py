"""Tracker tools: catalog and dispatch, from the earlier project tracker (0.16.2, app/internal_mcp.py).

In iho-server the tools are served by the server's own /mcp endpoint (iho.tracker.service), with the
caller from the server login. The HTTP routes, the actor JWT check and tracker_snapshot_link (only
the old local views used it) stay out.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from iho.tracker.auth import Identity
from iho.tracker.routers import actions, adoption, decisions, digest, events, people, processes, projects, review, suggestions, team
from iho.tracker.routers.common import with_context
from iho.tracker.schemas import (
    AbsenceIn,
    ActionClose,
    ActionIn,
    ActionPatch,
    ActionReopen,
    DecisionDecide,
    DecisionIn,
    DecisionPatch,
    DecisionReopen,
    EventIn,
    PersonOut,
    PersonPatch,
    ProjectIn,
    ProjectPatch,
    ProjectUpdateIn,
    SuggestionIn,
    SuggestionOutcome,
)

logger = logging.getLogger(__name__)


class ProviderError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(status_code, {"code": code, "message": message})


# ---------------------------------------------------------------- catalog
def _schema(model: type[BaseModel] | None, extra: dict[str, Any] | None = None,
            required: tuple[str, ...] = ()) -> dict[str, Any]:
    """`required`: campos de `extra` que o dispatch exige (ids, slug). Entram em `required`
    do schema para o cliente saber antes de chamar; o dispatch continua validando."""
    if model is None:
        base: dict[str, Any] = {"type": "object", "properties": {}, "additionalProperties": False}
    else:
        base = model.model_json_schema()
        base.pop("$defs", None)
        base.pop("title", None)
        base["additionalProperties"] = False
    if extra:
        base["properties"] = {**base.get("properties", {}), **extra}
    if required:
        base["required"] = [*required, *(r for r in base.get("required", []) if r not in required)]
    return base


# Overwrites fields in place (owner, dates, status): what it replaces only comes back with another edit.
DESTRUCTIVE = {"tracker_update_action", "tracker_update_project"}


def _tool(name: str, description: str, schema: dict[str, Any], *, read_only: bool) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": schema,
        "annotations": {"readOnlyHint": read_only, "destructiveHint": name in DESTRUCTIVE},
    }


DATE = {"type": "string", "format": "date", "description": "YYYY-MM-DD"}
OPT_STR = {"type": "string"}
INCLUDE_CONTEXT = {"type": "boolean", "description": "true: cada item leva context (Markdown, o porque, a origem e as opcoes); "
                   "padrao false, a lista leva so o titulo ou a pergunta"}
CATALOG: list[dict[str, Any]] = [
    _tool("tracker_digest", 'Everything the daily brief needs for one person: overdue items, commitments, items waiting on third parties (waiting_external, outside the SLA), decisions and signals. moved_away: actions reassigned to someone else since since. assigned_to_me: actions others opened for the person since since. bounced: actions the person opened that the assignee closed as not_mine since since. project_updates_due: projects the person owns whose cycle update is due or late, with deadline and last update. expiring_soon: actions the person owes with no movement for 30 days or more, which expire (close as wontfix, reason expirada) within 15 days; each action carries expires_in. stale: actions the person owes with no movement for 14 to 29 days, oldest first, up to 10; an action with a suggestion whose rule starts with faxina: in the last 7 days is left out. Each call records that the person opened their daily brief.',
          _schema(None, {"person": {**OPT_STR, "description": "e-mail; default: quem chama (lideranca pode ver reportes)"}, "as_of": DATE,
                         "since": {"type": "string", "format": "date-time", "description": "inicio da janela do moved_away (horario do ultimo bomdia); default: 24h antes"}}), read_only=True),
    _tool("tracker_list_actions", 'Lists the open actions visible to the caller. Each one carries notes: its latest progress notes (partial deliveries, context). formerly=me lists the actions where the caller used to be requester or waiting_on and no longer is, with the current owner. personal_agent filters by true (has a personal agent) or an exact email/slug ref. Each action carries goal, the goal it impacts: its own, or the project\'s primary goal when goal_inherited is true. goal filters by that goal (case and accents ignored); goal=none lists the actions with no goal. Each action carries process, the Playbook process it belongs to (slug, or slug#step); process filters by a whole process (slug), one step (slug#step) or none (actions outside any process). The server closes open actions with no movement for 45 days on its own schedule (wontfix, reason expirada), not when listing; expires_in is the days left (null when exempt: future due_at, or a third-party wait with a future review_at). Lists stay light: context (Markdown) comes only with include_context=true.',
          _schema(None, {"waiting_on": OPT_STR, "requester": OPT_STR, "project": OPT_STR, "status": {"type": "string", "enum": ["open", "done", "wontfix", "moved", "duplicate", "not_mine", "all"]}, "overdue": {"type": "boolean"}, "as_of": DATE,
                         "formerly": {**OPT_STR, "description": "me ou e-mail (de outra pessoa so lideranca)"},
                         "personal_agent": {"anyOf": [{"type": "boolean", "const": True}, {"type": "string"}],
                                            "description": "true: so acoes com agente pessoal; e-mail/slug: referencia exata"},
                         "goal": {**OPT_STR, "description": "meta impactada (a da acao ou a herdada do projeto); none: acoes sem meta"},
                         "process": {**OPT_STR, "description": "processo do Playbook: slug (todos os passos), slug#passo ou none (fora de processo)"},
                         "include_context": INCLUDE_CONTEXT}), read_only=True),
    _tool("tracker_create_action", 'Opens an action: a loop (the caller waits on someone) or a commitment. waiting_on_email is one person in the company who owns the follow-up. waiting_external marks a wait on a third party (supplier, customer, platform) with review_at; such items are outside the SLA. personal_agent requests work from a personal agent (lowercase owner email/slug); its owner must be waiting_on_email and the agent must exist. due_at is the agreed delivery date; with it, the item becomes overdue only after that date. goal is the goal the action impacts; without it, an action in a project inherits the project\'s primary goal. process is the Playbook process the action belongs to: the slug of its page under wiki/processes/ and, when known, the step (compras#2); the process must exist and be in use in the Playbook, and the step is not checked. When a similar open action already exists for the same person, nothing is written and the error lists the similar ones; allow_duplicate=true records it anyway. Keep the title short (one line, what the list and the daily brief show); put the why, the origin and the options in context (Markdown, up to 2000 characters), which only the item page and list with include_context show. context has the same visibility as the item: no sensitive content, which stays in the second brain.', _schema(ActionIn), read_only=False),
    _tool("tracker_update_action", 'Edits an open action in place, keeping its id: reassign it, or change severity, title, source or project. Only the fields sent change. waiting_external marks a third-party wait (no SLA); null returns it to an internal wait with the SLA counting from today. due_at changes the delivery date; null removes it and the severity SLA applies again. project (slug) sets or changes the project; null removes it. personal_agent sets the personal agent ref (owner email/slug); null removes it. Reassignment requires changing or clearing a divergent ref in the same update; the agent must exist. goal changes the goal the action impacts; null returns it to the project\'s primary goal. process sets or changes the Playbook process (slug or slug#step), which must exist; null takes the action out of it. context sets the context (whoever may edit the title may edit it); an empty string clears it, and null or a field left out leaves it as it is. Keep the title short (one line, what the list and the daily brief show); put the why, the origin and the options in context (Markdown, up to 2000 characters), which only the item page and list with include_context show. context has the same visibility as the item: no sensitive content, which stays in the second brain.',
          _schema(ActionPatch, {"action_id": {"type": "integer"}}, required=("action_id",)), read_only=False),
    _tool("tracker_bump_action", 'Records that the action was followed up today.', _schema(None, {"action_id": {"type": "integer"}}, required=("action_id",)), read_only=False),
    _tool("tracker_close_action", "Closes an action with evidence (a link or a quote of the answer). expect_title_contains is a distinctive part of the action's title; when the id points to another action, nothing is written and the error shows its real title. status duplicate takes duplicate_of, the action that stays. status not_mine is for the person the action waits on when they do not recognize it: it returns to the requester and shows as bounced in their digest. status wontfix (shown as Desistida, given up) requires reason: desistencia (the person will not do it; evidence optional) or perdeu_sentido (the context changed or it was solved another way; evidence required, and it stays out of the give-up rate). The system closes an action with no movement for 45 days as wontfix with reason expirada. executor (status done only) records who did the work: human (the person did it; the assistant at most records the evidence), assisted (the assistant produced the deliverable in this conversation with the person) or agent (a personal agent applied an approved step; the server derives it from the agent's applied note and records it on its own, over what was sent). Without executor the action stays as not reported.",
          _schema(ActionClose, {"action_id": {"type": "integer"}}, required=("action_id",)), read_only=False),
    _tool("tracker_reopen_action", 'Reopens a closed action. The previous closing and the reason stay in its history.',
          _schema(ActionReopen, {"action_id": {"type": "integer"}}, required=("action_id",)), read_only=False),
    _tool("tracker_list_decisions", 'Lists the pending decisions visible to the caller. Lists stay light: context (Markdown) comes only with include_context=true.',
          _schema(None, {"decider": OPT_STR, "project": OPT_STR, "status": {"type": "string", "enum": ["open", "decided", "dropped", "all"]}, "as_of": DATE,
                         "include_context": INCLUDE_CONTEXT}), read_only=True),
    _tool("tracker_create_decision", 'Records a pending decision with who decides and the deadline. Keep the question short (one line, what the list and the daily brief show); put the why, the origin and the options in context (Markdown, up to 2000 characters), which only the item page and list with include_context show. context has the same visibility as the item: no sensitive content, which stays in the second brain.', _schema(DecisionIn), read_only=False),
    _tool("tracker_update_decision", 'Edits an open decision in place, keeping its id: decider, requester, deadline, priority, question, visibility or project. Only the fields sent change; deadline null removes the deadline; project (slug) sets or changes the project, null removes it. context sets the context (whoever may edit the question may edit it); an empty string clears it, and null or a field left out leaves it as it is. Keep the question short (one line, what the list and the daily brief show); put the why, the origin and the options in context (Markdown, up to 2000 characters), which only the item page and list with include_context show. context has the same visibility as the item: no sensitive content, which stays in the second brain.',
          _schema(DecisionPatch, {"decision_id": {"type": "integer"}}, required=("decision_id",)), read_only=False),
    _tool("tracker_decide", 'Records the outcome of a decision (decided or dropped). expect_question_contains is a distinctive part of the question; when the id points to another decision, nothing is written and the error shows its real question.',
          _schema(DecisionDecide, {"decision_id": {"type": "integer"}}, required=("decision_id",)), read_only=False),
    _tool("tracker_reopen_decision", 'Returns a recorded decision to pending (decided on the wrong id, or open again). The previous outcome and the reason stay in its history.',
          _schema(DecisionReopen, {"decision_id": {"type": "integer"}}, required=("decision_id",)), read_only=False),
    _tool("tracker_list_projects", 'Lists projects with their owners, members, kickoff summary, full kickoff and closing (Markdown).', _schema(None, {"status": OPT_STR}), read_only=True),
    _tool("tracker_create_project", 'Creates a project whose slug matches the Compass. Setting priority requires an admin, C-level, or editor named in the Compass. Projects start with a weekly update cadence, Friday 18:00 (America/Sao_Paulo); update_frequency, update_weekday and update_time change it, and update_frequency null turns update reminders off. kickoff is the full kickoff in Markdown (problem, proposed solution, people and roles, risks, anything beyond the summary fields) and closing is the closing in Markdown; each holds up to 20000 characters. kickoff_ref is a legacy link to a project page outside the tracker. A project has one official primary goal (primary_goal) and secondary goals (goals); its actions inherit the primary goal. Without primary_goal, the first of goals becomes the primary.',
          _schema(ProjectIn), read_only=False),
    _tool("tracker_update_project", "Updates a project (its owner, leadership or an admin): name, owner, status, priority (admin, C-level, or editor named in the Compass), kickoff (objective, expected_results, kickoff, started_at, target_end_at, primary_goal and the secondary goals), closing or update cadence (update_frequency weekly, biweekly, monthly or null; update_weekday; update_time HH:MM). A new cadence applies from now on; earlier cycles do not become late. kickoff (the full kickoff) and closing (verdict on the problem, deliveries, indicator results, where the leftovers went, links to materials) are Markdown up to 20000 characters each; an empty string clears one, and null or a field left out leaves it as it is. kickoff_ref is a legacy link to a project page outside the tracker.",
          _schema(ProjectPatch, {"slug": {"type": "string"}}, required=("slug",)), read_only=False),
    _tool("tracker_post_project_update", "Posts a project's cycle update: status light (on_track, at_risk, blocked, done), what materially changed, help or decisions needed from leadership, focus until the next update, and the expected end date if it moved. Allowed for the owner, members, leadership and admins. Append-only: a correction is a new update. posted_at, author_email and source=notion are for imports (admins or C-level).",
          _schema(ProjectUpdateIn, {"slug": {"type": "string"}}, required=("slug",)), read_only=False),
    _tool("tracker_list_project_updates", "A project's update history, newest first.",
          _schema(None, {"slug": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 200, "description": "padrao 10"},
                         "since": {"type": "string", "format": "date-time"}}, required=("slug",)), read_only=True),
    _tool("tracker_project_report", 'Report of project updates for the projects meeting: each active project with its cycle state (ok, pending, due, late), the latest update, changes in status light and end date, who has not posted (missing, late) and who asked for help since since.',
          _schema(None, {"as_of": {"type": "string", "format": "date-time", "description": "padrao agora"},
                         "since": {"type": "string", "format": "date-time", "description": "inicio da janela dos pedidos de ajuda; padrao 7 dias antes"},
                         "max_priority": {"type": "integer", "minimum": 1, "maximum": 3, "description": "1 = so P1; 2 = P1 e P2"},
                         "include_off": {"type": "boolean", "description": "inclui projetos sem cadencia"}}), read_only=True),
    _tool("tracker_add_project_member", 'Adds a person to a project.', _schema(None, {"slug": {"type": "string"}, "email": {"type": "string", "format": "email"}}, required=("slug", "email")), read_only=False),
    _tool("tracker_remove_project_member", 'Removes a person from a project (the person, the owner, leadership or an admin). The owner cannot leave while they own the project.', _schema(None, {"slug": {"type": "string"}, "email": {"type": "string", "format": "email"}}, required=("slug", "email")), read_only=False),
    _tool("tracker_record_event", "Records an agent event: nudged, nudge_ignored, process_deviation, decision_kept_private, note (on an action: entity_type=action, entity_id, payload {text, evidence}; shown in that action's notes to everyone who sees it), digest_missed_reason (entity_type=person, entity_id, payload {day, reason}: why the daily brief was not opened that day) or agents_run (entity_type=person: the caller's meus-agentes routine ran now, shown as routine_last_run_at in personal_agent_usage). A personal agent run notes in the agent's name: payload.agent = the action's personal_agent (only its owner), run_url = https link to the run, and proposal {summary, tool, args, context} when the next step waits for the owner (context: what the run already resolved, so the next run need not redo it; args are the call's own arguments, without confirmation tokens or confirm flags, which the run adds when it applies), and result {proposal_id, status: applied|verify_failed|context_changed|error, target_ref} once it acts on an approved proposal (once per proposal; target_ref = the id the target system returned). Results feed the agent's track record in personal_agent_usage. agent_approval (entity_type=action, payload {proposal_id, decision: approved|rejected, note}) is the owner's answer to a proposal, only when the owner says so in the chat; it is recorded as via chat (the button on the action page records via web). Notes and approvals come back in the action's notes with their id and kind.", _schema(EventIn), read_only=False),
    _tool("tracker_adoption", 'Daily-brief adoption: on how many of their working days (minus absences) each person opened the digest through MCP. The goal is weekly: open it on the week\'s working days minus one (4 of 5; 3 of 4 in a week with a holiday). week is this week so far (target, opened_days, missed, remaining_days, met, on_track: can still meet it) and last_week the one before; unexplained lists the days without a brief in those two weeks that have no reason recorded yet; window, rate and missed cover the last `days` working days. Without person: the caller, plus their reports for leadership and everyone for C-level or admin. Each person sees only what their own board shows.',
          _schema(None, {"person": {**OPT_STR, "description": "e-mail; default: quem chama (+ reportes)"}, "as_of": DATE,
                         "days": {"type": "integer", "minimum": 5, "maximum": 120, "description": "historico em dias uteis (missed, rate); default 20. A meta vem em week e last_week"}}), read_only=True),
    _tool("tracker_adoption_weeks", 'Daily-brief adoption week by week, for a dashboard or a report: for each week (Monday to Friday) how many people missed 0, 1, 2 or 3+ days and how many met the weekly goal (working days minus one; holidays, absences and ADOPTION_OFF_DAYS leave the count), for everyone the caller can see and per org-chart area, plus each person\'s weeks with the days missed and which of them have no reason recorded. The current week has in_progress=true: missed counts only days already past, and can_still_meet counts who can still meet it. The people are the ones the caller sees in the per-person adoption view (leadership: their reports; C-level or admin: everyone active and not exempt).',
          _schema(None, {"weeks": {"type": "integer", "minimum": 1, "maximum": 26, "description": "semanas, a atual incluida; default 8"},
                         "as_of": DATE}), read_only=True),
    _tool("tracker_team_stuck", "For leaders: how long each open action of their team has been stuck, to help unblock it. Each item has the team member's side (deve: they owe it, espera: they wait on it), age_days, band (ate_7, de_8_a_30, mais_30), days_without_bump, whether it is overdue and why (overdue_reason: sla or due_at) and who can unblock it (unblocker). Third-party waits come apart in external and do not count as stuck. people has totals per person in alphabetical order. scope: arvore (default, everyone below the manager) or direto. gestor: another manager below the caller (C-level or admin: anyone); all=true: everyone (C-level or admin only).",
          _schema(None, {"gestor": {**OPT_STR, "description": "e-mail do gestor; default: quem chama"},
                         "scope": {"type": "string", "enum": ["arvore", "direto"]},
                         "all": {"type": "boolean", "description": "todo mundo (so C-level/admin)"},
                         "as_of": DATE,
                         "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "description": "itens travados; padrao 50"}}), read_only=True),
    _tool("tracker_review", "The weekly review of old items (the /sextou block), to help people see their own capacity, not to chase them. snapshot: open actions owed, overdue, asked more than 30 days ago (older_30) and expiring within 14 days (expiring_14). to_review (scope me only): the open actions the person owes that are older than 30 days or about to expire, the soonest to expire first; each has three ways out: already done (close with evidence), still valid (a new due_at, which counts as movement) or I give up (wontfix with reason desistencia or perdeu_sentido). weeks and total: over the last 8 weeks, actions closed by the person they waited on, and rate = (expirada + desistencia_weight * desistencia) / closed actions that count; perdeu_sentido, old wontfix without a reason (sem_motivo), expired actions the assignee never took on, duplicate and not_mine stay out. scope: me (default, the caller's own numbers and items); time (leaders: the aggregate of their org-chart tree, no items and no per-person numbers); empresa (C-level and admins: the company aggregate and by_area).",
          _schema(None, {"scope": {"type": "string", "enum": ["me", "time", "empresa"]}, "as_of": DATE}), read_only=True),
    _tool("tracker_add_absence", 'Records vacation, time off or leave; the working days from start to end leave the adoption count. Allowed for the person, their leadership, or C-level and admins.',
          _schema(AbsenceIn), read_only=False),
    _tool("tracker_update_person", 'Admins only. Deactivates or reactivates a person in the tracker (active=false: left the company) and sets adoption_exempt (for example an operations supervisor). Inactive or exempt people leave the adoption count and get no adoption signal in the digest; their actions and history stay.',
          _schema(PersonPatch, {"email": {"type": "string", "description": "e-mail da pessoa"}}, required=("email",)), read_only=False),
    _tool("tracker_create_suggestion", "Records what the agent suggested to a person and which Compass rule it followed. kind is specific (pre_read, external_review, adoption, pr, confirm_assignment, ...), other when none fits. With entity_type action or decision, the outcome of nudge, close, confirm_assignment, external_review and decide is inferred from the person's own events on that entity. Without an event or answer in 2 working days it expires as ignored.", _schema(SuggestionIn), read_only=False),
    _tool("tracker_suggestion_outcome", 'Records the outcome of a suggestion (followed, deviated or ignored), including correcting an inferred one.', _schema(SuggestionOutcome, {"suggestion_id": {"type": "integer"}}, required=("suggestion_id",)), read_only=False),
    _tool("tracker_process_report", "How the actions of each Playbook process went, to compare with what the process page says. For each process the caller\'s visible actions are linked to (process), and for each of its steps: opened and done within the window, median days from request to close, open and overdue now, follow-ups per done action, given up (desistencia or expirada), process_deviation events recorded, and waiting_on_top, the people the actions pile up on (overdue first). in_playbook is false when the process is no longer in use in the Playbook. playbook_without_actions lists the processes in use with no linked action in the window. unlinked groups the recent actions with no process by the area of whoever owes them, with recent titles as examples: recurring titles there are processes that exist in practice and are not written down. days is the window (default 90); process narrows to one process; examples caps the titles per area (default 20). Visibility is the tracker\'s: leaders see their team, C-level and admins everyone.",
          _schema(None, {"days": {"type": "integer", "minimum": 7, "maximum": 365, "description": "janela em dias; padrao 90"},
                         "process": {**OPT_STR, "description": "so este processo (slug)"},
                         "examples": {"type": "integer", "minimum": 0, "maximum": 50, "description": "titulos de exemplo por area nas acoes sem processo; padrao 20"},
                         "as_of": DATE}), read_only=True),
    _tool("tracker_metrics", 'Effectiveness: adherence by suggestion kind and person, crossed with results. expired = ignored with no event or answer; inferred = outcome taken from events. execution: the done actions visible to the caller by who did them (human, assisted, agent, unknown = not reported), with coverage (share that reports it), ai_share (assisted + agent over the reported ones, also weighted by severity) and median days from request to close; per person (the one the action waited on) for leadership. person, project and since filter both parts.',
          _schema(None, {"person": OPT_STR, "project": OPT_STR, "since": {"type": "string", "format": "date-time"}}), read_only=True),
]


# ---------------------------------------------------------------- execute
def _date(v: Any) -> date | None:
    return date.fromisoformat(v) if isinstance(v, str) and v else None


def _dt(v: Any) -> datetime | None:
    return datetime.fromisoformat(v) if isinstance(v, str) and v else None


def _model(cls: type[BaseModel], args: dict[str, Any], drop: tuple[str, ...] = ()) -> BaseModel:
    try:
        return cls.model_validate({k: v for k, v in args.items() if k not in drop})
    except ValidationError as exc:
        raise ProviderError(400, "invalid_arguments", str(exc.errors()[0].get("msg", "argumentos invalidos"))) from exc


def _int(args: dict[str, Any], key: str) -> int:
    # Cliente com o schema da tool sem tipos manda o id como texto ("53"): aceita so digitos.
    v = args.get(key)
    if isinstance(v, str) and v.strip().isdigit():
        v = int(v.strip())
    if not isinstance(v, int) or isinstance(v, bool):
        raise ProviderError(400, "invalid_arguments", f"{key} e obrigatorio e inteiro")
    return v


def _slug(args: dict[str, Any]) -> str:
    slug = args.get("slug")
    if not isinstance(slug, str) or not slug:
        raise ProviderError(400, "invalid_arguments", "slug e obrigatorio")
    return slug


def _flag(args: dict[str, Any], key: str) -> bool:
    return args.get(key) in (True, "true", "1")


def _dump(obj: Any) -> Any:
    if isinstance(obj, BaseModel):
        return obj.model_dump(mode="json")
    if isinstance(obj, list):
        return [_dump(o) for o in obj]
    return obj


def _dispatch(name: str, a: dict[str, Any], db: Session, ident: Identity, *,
              personal_agent_exists: Callable[[str], bool] | None = None,
              process_slugs: Callable[[], frozenset[str]] | None = None) -> Any:
    if name == "tracker_digest":
        return digest.digest(person=a.get("person"), as_of=_date(a.get("as_of")), since=_dt(a.get("since")), db=db, ident=ident)
    if name == "tracker_list_actions":
        rows = actions.list_actions(waiting_on=a.get("waiting_on"), requester=a.get("requester"), project=a.get("project"),
                                    status_=a.get("status", "open"), overdue=bool(a.get("overdue", False)),
                                    as_of=_date(a.get("as_of")), formerly=a.get("formerly"),
                                    personal_agent="true" if a.get("personal_agent") is True else a.get("personal_agent"),
                                    goal=a.get("goal"), process=a.get("process"),
                                    db=db, ident=ident)
        return with_context(db, rows) if _flag(a, "include_context") else rows
    if name == "tracker_create_action":
        return actions.create_action(_model(ActionIn, a), db=db, ident=ident,
                                     personal_agent_exists=personal_agent_exists, process_slugs=process_slugs)
    if name == "tracker_update_action":
        return actions.update_action(_int(a, "action_id"), _model(ActionPatch, a, drop=("action_id",)), db=db, ident=ident,
                                     personal_agent_exists=personal_agent_exists, process_slugs=process_slugs)
    if name == "tracker_bump_action":
        return actions.bump(_int(a, "action_id"), db=db, ident=ident)
    if name == "tracker_close_action":
        return actions.close(_int(a, "action_id"), _model(ActionClose, a, drop=("action_id",)), db=db, ident=ident)
    if name == "tracker_reopen_action":
        return actions.reopen(_int(a, "action_id"), _model(ActionReopen, a, drop=("action_id",)), db=db, ident=ident)
    if name == "tracker_list_decisions":
        rows = decisions.list_decisions(decider=a.get("decider"), project=a.get("project"), status_=a.get("status", "open"),
                                        as_of=_date(a.get("as_of")), db=db, ident=ident)
        return with_context(db, rows) if _flag(a, "include_context") else rows
    if name == "tracker_create_decision":
        return decisions.create_decision(_model(DecisionIn, a), db=db, ident=ident)
    if name == "tracker_update_decision":
        return decisions.update_decision(_int(a, "decision_id"), _model(DecisionPatch, a, drop=("decision_id",)), db=db, ident=ident)
    if name == "tracker_decide":
        return decisions.decide(_int(a, "decision_id"), _model(DecisionDecide, a, drop=("decision_id",)), db=db, ident=ident)
    if name == "tracker_reopen_decision":
        return decisions.reopen(_int(a, "decision_id"), _model(DecisionReopen, a, drop=("decision_id",)), db=db, ident=ident)
    if name == "tracker_list_projects":
        return projects.list_projects(status_=a.get("status"), db=db, _=ident)
    if name == "tracker_create_project":
        return projects.create_project(_model(ProjectIn, a), db=db, ident=ident)
    if name == "tracker_update_project":
        slug = a.get("slug")
        if not isinstance(slug, str) or not slug:
            raise ProviderError(400, "invalid_arguments", "slug e obrigatorio")
        return projects.patch_project(slug, _model(ProjectPatch, a, drop=("slug",)), db=db, ident=ident)
    if name == "tracker_post_project_update":
        return projects.post_update(_slug(a), _model(ProjectUpdateIn, a, drop=("slug",)), db=db, ident=ident)
    if name == "tracker_list_project_updates":
        limit = a.get("limit", 10)
        if isinstance(limit, str) and limit.strip().isdigit():
            limit = int(limit)
        return projects.list_updates(_slug(a), limit=limit if isinstance(limit, int) else 10, since=_dt(a.get("since")), db=db, _=ident)
    if name == "tracker_project_report":
        mp = a.get("max_priority")
        mp = int(mp) if isinstance(mp, str) and mp.isdigit() else mp
        return projects.build_report(db, _dt(a.get("as_of")), _dt(a.get("since")), mp if isinstance(mp, int) else None,
                                     bool(a.get("include_off", False)))
    if name == "tracker_add_project_member":
        slug, email = a.get("slug"), a.get("email")
        if not isinstance(slug, str) or not isinstance(email, str) or "@" not in email:
            raise ProviderError(400, "invalid_arguments", "slug e email sao obrigatorios")
        return projects.add_member(slug, email, db=db, ident=ident)
    if name == "tracker_remove_project_member":
        slug, email = a.get("slug"), a.get("email")
        if not isinstance(slug, str) or not isinstance(email, str) or "@" not in email:
            raise ProviderError(400, "invalid_arguments", "slug e email sao obrigatorios")
        return projects.remove_member(slug, email, db=db, ident=ident)
    if name == "tracker_record_event":
        return events.create_event(_model(EventIn, a), db=db, ident=ident, personal_agent_exists=personal_agent_exists)
    if name == "tracker_create_suggestion":
        return suggestions.create_suggestion(_model(SuggestionIn, a), db=db, ident=ident)
    if name == "tracker_suggestion_outcome":
        return suggestions.set_outcome(_int(a, "suggestion_id"), _model(SuggestionOutcome, a, drop=("suggestion_id",)), db=db, ident=ident)
    if name == "tracker_process_report":
        return processes.process_report(as_of=_date(a.get("as_of")), days=int(a.get("days") or 90), process=a.get("process"),
                                        examples=int(a.get("examples") if a.get("examples") is not None else 20),
                                        db=db, ident=ident, process_slugs=process_slugs)
    if name == "tracker_metrics":
        return suggestions.metrics(person=a.get("person"), project=a.get("project"), since=_dt(a.get("since")), db=db, ident=ident)
    if name == "tracker_adoption":
        return adoption.get_adoption(person=a.get("person"), as_of=_date(a.get("as_of")), days=a.get("days"), db=db, ident=ident)
    if name == "tracker_adoption_weeks":
        return adoption.get_adoption_weeks(as_of=_date(a.get("as_of")), weeks=int(a.get("weeks") or 8), db=db, ident=ident)
    if name == "tracker_team_stuck":
        limit = a.get("limit", 50)
        limit = int(limit) if isinstance(limit, str) and limit.strip().isdigit() else limit
        scope = a.get("scope") or "arvore"
        if scope not in ("arvore", "direto"):
            raise ProviderError(400, "invalid_arguments", "scope e arvore ou direto")
        return team.build(db, ident, a.get("gestor"), scope, a.get("all") in (True, "true", "1"), _date(a.get("as_of")),
                          max(1, min(limit, 1000)) if isinstance(limit, int) and not isinstance(limit, bool) else 50)
    if name == "tracker_review":
        return review.build_review(db, ident, a.get("scope") or "me", _date(a.get("as_of")))
    if name == "tracker_add_absence":
        return adoption.add_absence(_model(AbsenceIn, a), db=db, ident=ident)
    if name == "tracker_update_person":
        email = a.get("email")
        if not isinstance(email, str) or "@" not in email:
            raise ProviderError(400, "invalid_arguments", "email e obrigatorio")
        return PersonOut.model_validate(people.patch_person(email, _model(PersonPatch, a, drop=("email",)), db=db, ident=ident))
    raise ProviderError(404, "tool_not_found", "A ferramenta solicitada nao esta disponivel.")
