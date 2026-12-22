"""The tracker inside iho-server: same database file as the server, tools on the server's /mcp.

Tables are created on start (create_all), then SQLite column migrations run for existing databases.
The Postgres migrations of the earlier project tracker are not carried over.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import create_engine, event, func

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker import db as tracker_db
from iho.tracker import org
from iho.tracker.config import settings as tracker_settings
from iho.tracker.auth import Identity, get_or_create_person
from iho.tracker.adoption import today_sp
from iho.tracker.events import record
from iho.tracker.models import Action, Base, Decision, Event, OrgPerson, Person, Project
from iho.tracker.tools import CATALOG, ProviderError, _dispatch, _dump, catalog, mcp_args, mcp_view, project_report_view

# Proposals in a row, approved and applied with no failure, before the usage hints at more autonomy.
AUTONOMY_STREAK = 20

logger = logging.getLogger("iho.audit")

NAMES = {t["name"] for t in CATALOG}
# an agent works for a person and never decides for anyone: no decisions, no governance of people
AGENT_REFUSED = {"tracker_decide", "tracker_reopen_decision", "tracker_update_person", "tracker_add_absence"}


def _sqlite_pragmas(dbapi_conn, _record) -> None:
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


class Tracker:
    def __init__(self, db_path: Path, *, can_write_compass: Callable[[Actor], bool] | None = None,
                 org_source: Callable[[], tuple[str | None, bytes | None]] | None = None,
                 personal_agent_exists: Callable[[str], bool] | None = None,
                 process_slugs: Callable[[], frozenset[str]] | None = None, language: str | None = None):
        self.can_write_compass = can_write_compass
        # os textos que o tracker monta (frase de estado, linha do tempo) no idioma da empresa; sem ele, pt
        tracker_settings.language = language or "pt"
        self.process_slugs = process_slugs
        self.org_source = org_source
        self.personal_agent_exists = personal_agent_exists
        self.engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        event.listen(self.engine, "connect", _sqlite_pragmas)
        Base.metadata.create_all(self.engine)
        tracker_db.migrate(self.engine)
        tracker_db.SessionLocal.configure(bind=self.engine)

    def catalog(self, personal_agents: bool = False) -> list[dict[str, Any]]:
        """The tools as the model reads them; agent text and arguments only with personal agents on."""
        return catalog(personal_agents)

    def run(self, name: str, args: dict[str, Any], actor: Actor) -> dict[str, Any]:
        if name not in NAMES:
            raise IhoError(404, "tool_not_found", f"Unknown tool: {name}")
        if actor.is_agent and name in AGENT_REFUSED:
            raise IhoError(403, "agent_cannot_decide",
                           f"An agent cannot call {name}: decisions and people belong to people. Ask the owner.")
        db = tracker_db.SessionLocal()
        try:
            # Roles and reports come only from the Playbook's org chart (wiki/org.md): confirmed
            # managers see their reports, c_level sees everything. Token claims do not count.
            if self.org_source is not None:
                org.sync_from_brain(db, *self.org_source())
            ident = Identity(email=actor.email, via="mcp",
                             compass_editor=(lambda: self.can_write_compass(actor)) if self.can_write_compass else None)
            org.apply(db, ident)
            ident.person = get_or_create_person(db, actor.email)
            db.commit()
            result = _dispatch(name, mcp_args(name, args or {}), db, ident,
                               personal_agent_exists=self.personal_agent_exists, process_slugs=self.process_slugs)
            data = mcp_view(_dump(result))
            if name == "tracker_project_report":
                data = project_report_view(data)
        except ProviderError as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
            raise IhoError(exc.status_code, detail.get("code", "error"), detail.get("message", "")) from exc
        except HTTPException as exc:  # router errors (400/403/404/409/422)
            if isinstance(exc.detail, dict):
                raise IhoError(exc.status_code, exc.detail["code"], exc.detail["message"]) from exc
            code = {403: "tool_access_denied", 404: "not_found", 409: "conflict", 422: "invalid_arguments"}.get(
                exc.status_code, "error")
            raise IhoError(exc.status_code, code, str(exc.detail)) from exc
        finally:
            db.close()
        logger.info("tool=%s actor=%s kind=%s", name, actor.email, actor.kind)
        return data if isinstance(data, dict) else {"items": data, "count": len(data)}

    def enroll_agent(self, email: str, name: str, owner_email: str) -> None:
        """The agent in the tracker: a person row named "<name> (agente de <owner>)", out of the adoption
        numbers, and in the org chart under its owner."""
        db = tracker_db.SessionLocal()
        try:
            get_or_create_person(db, owner_email)
            person = get_or_create_person(db, email)
            person.name = f"{name} (agente de {owner_email})"
            person.adoption_exempt = True
            org = db.query(OrgPerson).filter(OrgPerson.email == email).one_or_none()
            if org is None:
                org = OrgPerson(email=email)
                db.add(org)
            org.name, org.manager_email, org.area, org.source = person.name, owner_email, "Agentes", "iha"
            db.commit()
        finally:
            db.close()

    def personal_agent_usage(self, days: int) -> dict[str, dict[str, Any]]:
        """Per personal agent ref: requests asked in the last `days` days, open ones (any age) and the
        last request date. Counts only, never titles: the caller may not see every action."""
        since = today_sp() - timedelta(days=days)
        usage: dict[str, dict[str, Any]] = {}
        db = tracker_db.SessionLocal()
        try:
            rows = (db.query(Action.personal_agent, Action.status, Action.asked_at)
                    .filter(Action.personal_agent.isnot(None)).all())
        finally:
            db.close()
        for ref, status, asked_at in rows:
            entry = usage.setdefault(ref, {"requests": 0, "open": 0, "last_requested_at": None, "track_record": {}})
            if asked_at >= since:
                entry["requests"] += 1
            if status == "open":
                entry["open"] += 1
            if entry["last_requested_at"] is None or asked_at.isoformat() > entry["last_requested_at"]:
                entry["last_requested_at"] = asked_at.isoformat()
        for ref, record in self._agent_track_record(since).items():
            if ref in usage:
                usage[ref]["track_record"] = record
        return usage

    def agents_runs(self) -> dict[str, str]:
        """Per person email, when their "meus agentes" routine last ran (UTC, ISO)."""
        db = tracker_db.SessionLocal()
        try:
            rows = (db.query(Person.email, func.max(Event.at))
                    .join(Event, (Event.entity_type == "person") & (Event.entity_id == Person.id))
                    .filter(Event.kind == "agents_run").group_by(Person.email).all())
        finally:
            db.close()
        return {email: at.isoformat() for email, at in rows if at is not None}

    def _agent_track_record(self, since) -> dict[str, dict[str, dict[str, Any]]]:
        """Per agent ref and per write tool, what happened to the agent's proposals: counts for proposals
        made since `since`, plus clean_streak over all history (the latest decided proposals in a row that
        the owner approved and the agent applied and verified). A rejection, a failed check or an error
        ends the streak; a proposal still waiting, or whose context changed before applying, neither adds
        nor breaks. suggest_autonomy is clean_streak >= AUTONOMY_STREAK with no failure in the window: a
        hint for the owner, who decides. The counts come from the agent's own notes; the server checks
        that a result follows an approved proposal, not that the write happened."""
        db = tracker_db.SessionLocal()
        try:
            rows = (db.query(Event.id, Event.at, Event.kind, Event.payload)
                    .join(Action, (Event.entity_type == "action") & (Event.entity_id == Action.id))
                    .filter(Action.personal_agent.isnot(None), Event.kind.in_(("note", "agent_approval")))
                    .order_by(Event.id).all())
        finally:
            db.close()
        proposals: dict[int, dict[str, Any]] = {}
        decisions: dict[int, str] = {}
        results: dict[int, tuple[str, Any]] = {}
        for eid, at, kind, payload in rows:
            if not isinstance(payload, dict) or not isinstance(payload.get("agent"), str):
                continue
            prop, result = payload.get("proposal"), payload.get("result")
            if kind == "note" and isinstance(prop, dict) and isinstance(prop.get("tool"), str):
                proposals[eid] = {"ref": payload["agent"], "tool": prop["tool"].strip(), "at": at}
            if kind == "note" and isinstance(result, dict) and isinstance(result.get("proposal_id"), int):
                results.setdefault(result["proposal_id"], (result.get("status"), at))
            if kind == "agent_approval" and isinstance(payload.get("proposal_id"), int):
                decisions.setdefault(payload["proposal_id"], payload.get("decision"))
        out: dict[str, dict[str, dict[str, Any]]] = {}
        for pid in sorted(proposals, reverse=True):  # newest first, for the streak
            p = proposals[pid]
            rec = out.setdefault(p["ref"], {}).setdefault(p["tool"], {
                "proposals": 0, "approved": 0, "rejected": 0, "applied": 0, "verify_failed": 0,
                "context_changed": 0, "error": 0, "last_failure_at": None, "clean_streak": 0, "_open": True})
            decision = decisions.get(pid)
            status, result_at = results.get(pid, (None, None))
            if p["at"].date() >= since:
                rec["proposals"] += 1
                if decision in ("approved", "rejected"):
                    rec[decision] += 1
                if status in ("applied", "verify_failed", "context_changed", "error"):
                    rec[status] += 1
            failed = status in ("verify_failed", "error")
            if failed and (rec["last_failure_at"] is None or result_at.isoformat() > rec["last_failure_at"]):
                rec["last_failure_at"] = result_at.isoformat()
            if not rec["_open"] or decision is None or status == "context_changed":
                continue
            if decision == "approved" and status is None:
                continue  # approved, not applied yet
            if decision == "approved" and status == "applied":
                rec["clean_streak"] += 1
            else:
                rec["_open"] = False
        for tools in out.values():
            for rec in tools.values():
                rec.pop("_open")
                rec["suggest_autonomy"] = (rec["clean_streak"] >= AUTONOMY_STREAK
                                           and rec["verify_failed"] + rec["error"] == 0)
        return out

    def events_for(self, email: str, after_id: int | None, limit: int = 50) -> dict[str, Any]:
        """EXPERIMENT (tracker_wait): tracker events after `after_id` on items the person is a party to:
        actions they asked for or that wait on them, decisions they decide or asked for, projects they
        own. Party only, not reports or project members: a party always sees the item. With after_id
        None, no events and the current last id, to start from. last_event_id is the last event looked
        at, so the next call starts after it."""
        db = tracker_db.SessionLocal()
        try:
            last = db.query(Event.id).order_by(Event.id.desc()).limit(1).scalar() or 0
            if after_id is None:
                return {"last_event_id": last, "events": []}
            person = db.query(Person).filter(Person.email == email.strip().lower()).one_or_none()
            if person is None:
                return {"last_event_id": last, "events": []}
            me = person.id
            rows = (db.query(Event).filter(Event.id > after_id, Event.id <= last)
                    .order_by(Event.id).limit(500).all())
            seen = rows[-1].id if len(rows) == 500 else last
            out: list[dict[str, Any]] = []
            for ev in rows:
                label = None
                if ev.entity_type == "action" and ev.entity_id is not None:
                    a = db.get(Action, ev.entity_id)
                    if a is not None and me in (a.requester_id, a.waiting_on_id):
                        label = a.title
                elif ev.entity_type == "decision" and ev.entity_id is not None:
                    d = db.get(Decision, ev.entity_id)
                    if d is not None and me in (d.decider_id, d.requester_id):
                        label = d.question
                elif ev.entity_type == "project" and ev.entity_id is not None:
                    p = db.get(Project, ev.entity_id)
                    if p is not None and p.owner_id == me:
                        label = p.name
                if label is None:
                    continue
                actor = db.get(Person, ev.actor_id) if ev.actor_id else None
                out.append({"id": ev.id, "at": ev.at.isoformat(), "kind": ev.kind,
                            "entity_type": ev.entity_type, "entity_id": ev.entity_id, "label": label,
                            "by": actor.email if actor else None, "by_me": ev.actor_id == me})
                if len(out) >= limit:
                    seen = ev.id
                    break
            return {"last_event_id": seen, "events": out}
        finally:
            db.close()

    def set_person_active(self, email: str, active: bool) -> None:
        """Person.active: False when they left the company (out of adoption and the digest; items and history stay)."""
        db = tracker_db.SessionLocal()
        try:
            get_or_create_person(db, email).active = active
            db.commit()
        finally:
            db.close()
