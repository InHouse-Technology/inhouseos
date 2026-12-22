"""The daily package (LAB-425): the part of the daily brief the server already knows, ready before the
conversation.

Three layers. (1) This module, with no LLM: on business days, at IHO_DAILY_PACKAGE_HOUR and then every
IHO_DAILY_PACKAGE_CHECKIN_HOURS within IHO_BUSINESS_HOURS (IHO_COMPANY_TIMEZONE), it reads the tracker (overdue,
today's queue, what others owe the person, stalled decisions, coming due dates, suggested plans), the
person's sessions in progress and the Compass, and writes `wiki/daily/AAAA-MM-DD-pacote.md` in their brain.
Each section carries the time it last changed; a check-in rewrites only the sections that changed and commits
nothing when none did. (2) The person's own scheduled routine (the `preparar-pacote` ritual, fetched with
os_get_skill) reads every connector they have and fills `## Fontes`, one subsection per source with the time
it was read, or its failure. The server never touches that section. (3) The first answer of the day carries
a note that the package is ready (iho.server), with the time it was prepared and last checked, and a warning
when that is old; the daily brief reads the file and collects only what changed after.

Who gets one: people who used InHouseOS in the last ACTIVE_DAYS days (any tool call, or a daily brief opened),
with a brain, active in the tracker and not deactivated; never an agent. A small machine prepares only for
people who use it.

autosave false: the package is prepared and counted (the note says it is ready) but never written to the
brain, like every other automatic note; the daily brief collects as it always did.

Nothing leaves the company: the package goes only to the person's own private brain.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from iho.actor import Actor
from iho.brains import Brains, brain_repo
from iho.config import Settings
from iho.errors import IhoError
from iho.sessions import Sessions

logger = logging.getLogger("iho.audit")

PATH = "wiki/daily/{day}-pacote.md"
CLIENT_ID = "daily-package"
ACTIVE_DAYS = 7
MAX_LINES = 10  # per section; the rest is one line pointing to the tracker
COMING_DAYS = 7
SEEN_EVERY = 3600.0  # seconds between two records of the same person's use
ROUTINE_QUIET = 30 * 60.0  # seconds without the first-answer note after the routine fetched its steps
COMMIT_TRIES = 3

# Server sections, in order; `fontes` belongs to the person's routine.
SECTIONS = ("vencidas", "fila", "cobrar", "decisoes", "proximos", "planos", "sessoes", "compass")
SOURCES = "fontes"
TITLES = {
    "pt": {"vencidas": "Vencidas", "fila": "Fila do dia", "cobrar": "Esperando outros",
           "decisoes": "Decisões paradas", "proximos": "Próximos dias", "planos": "Planos sugeridos",
           "sessoes": "Sessões em andamento", "compass": "Compass", "fontes": "Fontes"},
    "en": {"vencidas": "Overdue", "fila": "Today's queue", "cobrar": "Waiting on others",
           "decisoes": "Stalled decisions", "proximos": "Coming days", "planos": "Suggested plans",
           "sessoes": "Sessions in progress", "compass": "Compass", "fontes": "Sources"},
}
TEXT = {
    "pt": {
        "title": "Pacote do dia — {day}",
        "intro": ("Preparado pelo servidor às {at} ({tz}), sem IA. Ele confere a cada {every} h, das {start} às "
                  "{end} em dia útil, e só reescreve a seção que mudou: a hora de cada seção é a da última "
                  "mudança. `## Fontes` é da sua rotina agendada: cada fonte com a hora em que foi lida, ou a "
                  "falha. O /bomdia lê daqui e busca só o que mudou depois."),
        "stamp": "_Servidor, {at}._",
        "nothing": "_Nada._",
        "more": "- … e mais {n} (`tracker_digest`).",
        "sources": "_Sua rotina agendada preenche esta seção (`os_get_skill` preparar-pacote). Ainda não leu nada hoje._",
        "late": "venceu há {n} dia(s)", "due": "prazo {d}", "deadline": "prazo {d}", "sev": "sev {n}",
        "waits": "com {who}", "state": {"active": "em andamento", "waiting": "esperando", "stalled": "parada"},
        "next": "próximo: {s}", "who": {"agente": "agente", "agente_com_ok": "agente com seu ok", "pessoa": "você"},
        "version": "Versão {v}", "last": "Última mudança: {s}", "no_compass": "_Sem Compass publicado._",
        "decide": "você decide", "asked": "você pediu",
    },
    "en": {
        "title": "Daily package — {day}",
        "intro": ("Prepared by the server at {at} ({tz}), with no AI. It checks every {every} h, {start} to {end} "
                  "on business days, and rewrites only the section that changed: each section's time is its last "
                  "change. `## Sources` belongs to your scheduled routine: each source with the time it was read, "
                  "or its failure. The daily brief reads from here and collects only what changed after."),
        "stamp": "_Server, {at}._",
        "nothing": "_Nothing._",
        "more": "- … and {n} more (`tracker_digest`).",
        "sources": "_Your scheduled routine fills this section (`os_get_skill` prepare-package). Nothing read yet today._",
        "late": "{n} day(s) overdue", "due": "due {d}", "deadline": "deadline {d}", "sev": "sev {n}",
        "waits": "with {who}", "state": {"active": "in progress", "waiting": "waiting", "stalled": "stalled"},
        "next": "next: {s}", "who": {"agente": "agent", "agente_com_ok": "agent with your ok", "pessoa": "you"},
        "version": "Version {v}", "last": "Last change: {s}", "no_compass": "_No Compass published._",
        "decide": "you decide", "asked": "you asked",
    },
}
_STAMP = re.compile(r"^_(?:Servidor|Server), \d\d:\d\d\._$")


def _line(text: str | None, limit: int = 120) -> str:
    flat = " ".join((text or "").replace("|", " ").split())
    return flat if len(flat) <= limit else flat[:limit - 1].rstrip() + "…"


def _capped(lines: list[str], t: dict[str, Any]) -> list[str]:
    if len(lines) > MAX_LINES:
        return [*lines[:MAX_LINES], t["more"].format(n=len(lines) - MAX_LINES)]
    return lines


@dataclass
class Content:
    """What the server knows for one person and day: the lines of each server section and the counts for the
    note."""
    sections: dict[str, list[str]]
    counts: dict[str, int]


def tracker_content(db, email: str, today: date, lang: str) -> tuple[dict[str, list[str]], dict[str, int]]:
    """The tracker sections, read only: nothing here counts as opening the daily brief."""
    from iho.tracker.models import Action, Decision, Person
    from iho.tracker.routers.common import actions_out, decision_out

    t = TEXT[lang]
    out: dict[str, list[str]] = {k: [] for k in ("vencidas", "fila", "cobrar", "decisoes", "proximos", "planos")}
    counts = dict.fromkeys(("overdue", "queue", "waiting_others", "stalled_decisions", "coming", "plans"), 0)
    person = db.query(Person).filter(Person.email == email).one_or_none()
    if person is None:
        return out, counts

    def ol(a) -> str:
        return f'[OL-{a.id}]({a.url}) "{_line(a.title)}"'

    owed = db.query(Action).filter(Action.status == "open", Action.waiting_on_id == person.id,
                                   Action.waiting_external.is_(None)).all()
    others = db.query(Action).filter(Action.status == "open", Action.requester_id == person.id,
                                     Action.waiting_on_id != person.id, Action.waiting_external.is_(None)).all()
    owed_out = actions_out(db, owed, today)
    overdue = sorted((a for a in owed_out if a.overdue_by > 0), key=lambda a: (a.sev, -a.overdue_by, a.id))
    queue = sorted((a for a in owed_out if a.overdue_by <= 0),
                   key=lambda a: (a.sev, a.due_at or date.max, a.asked_at, a.id))
    chase = sorted((a for a in actions_out(db, others, today) if a.overdue_by > 0),
                   key=lambda a: (-a.overdue_by, a.id))
    out["vencidas"] = _capped([f"- {ol(a)} · {t['sev'].format(n=a.sev)} · {t['late'].format(n=a.overdue_by)}"
                               for a in overdue], t)
    out["fila"] = _capped([f"- {ol(a)} · {t['sev'].format(n=a.sev)}"
                           + (f" · {t['due'].format(d=a.due_at.isoformat())}" if a.due_at else "") for a in queue], t)
    out["cobrar"] = _capped([f"- {ol(a)} · {t['waits'].format(who=_line(a.waiting_on.name or a.waiting_on.email, 60))}"
                             f" · {t['late'].format(n=a.overdue_by)}" for a in chase], t)

    decisions = db.query(Decision).filter(Decision.status == "open").filter(
        (Decision.decider_id == person.id) | (Decision.requester_id == person.id)).all()
    dec_out = [decision_out(d, today) for d in decisions]
    stalled = sorted((d for d in dec_out if d.deadline and d.deadline < today),
                     key=lambda d: (d.deadline, d.id))

    def dec(d) -> str:
        role = t["decide"] if d.decider.email == email else t["asked"]
        return (f'- [D-{d.id}]({d.url}) "{_line(d.question)}" · {role} · '
                f'{t["deadline"].format(d=d.deadline.isoformat())}')

    out["decisoes"] = _capped([dec(d) for d in stalled], t)

    horizon = today + timedelta(days=COMING_DAYS)
    coming = sorted([(a.due_at, f"- {ol(a)} · {t['due'].format(d=a.due_at.isoformat())}")
                     for a in owed_out if a.due_at and today <= a.due_at <= horizon and a.overdue_by <= 0]
                    + [(d.deadline, dec(d)) for d in dec_out
                       if d.decider.email == email and d.deadline and today <= d.deadline <= horizon])
    out["proximos"] = _capped([text for _, text in coming], t)

    plans = [a for a in sorted(owed_out, key=lambda a: (a.sev, a.id)) if a.suggested_plan]
    out["planos"] = _capped([f"- {ol(a)}: " + " ".join(
        f"{i}. {_line(s.text, 200)} ({t['who'].get(s.who, s.who)})" for i, s in enumerate(a.suggested_plan.steps, 1))
        for a in plans], t)
    counts.update(overdue=len(overdue), queue=len(queue), waiting_others=len(chase),
                  stalled_decisions=len([d for d in stalled if d.decider.email == email]),
                  coming=len(coming), plans=len(plans))
    return out, counts


def session_lines(items: list[dict], lang: str) -> list[str]:
    t = TEXT[lang]
    flat: list[dict] = []
    stack = list(reversed(items))
    while stack:
        item = stack.pop()
        flat.append(item)
        stack.extend(reversed(item.get("children") or []))
    lines = []
    for s in flat:
        if s.get("state") not in t["state"]:
            continue
        line = f"- [s:{s['id']}]({s['url']}) {_line(s['title'])} · {t['state'][s['state']]}"
        if s.get("next_step"):
            line += " · " + t["next"].format(s=_line(s["next_step"], 100))
        lines.append(line)
    return _capped(lines, t)


def compass_lines(compass: dict[str, Any] | None, lang: str) -> list[str]:
    t = TEXT[lang]
    text = (compass or {}).get("text") or ""
    if not text.strip():
        return [t["no_compass"]]
    version = re.search(r"^version:\s*(\S+)", text, re.M)
    lines = [f"- {t['version'].format(v=version[1].strip(chr(34) + chr(39)))} (`os_get_compass`)"] if version else []
    history = text.split("## Histórico", 1)
    if len(history) == 2:
        rows = [r.strip()[1:].strip() for r in history[1].split("\n## ", 1)[0].splitlines()
                if r.strip().startswith(("-", "*"))]
        if rows:
            lines.append("- " + t["last"].format(s=_line(rows[-1], 200)))
    return lines or ["- `os_get_compass`"]


# ------------------------------------------------------------------------------------------ the file


def _blocks(text: str) -> tuple[str, list[tuple[str, list[str]]]]:
    """(the part before the first `## `, [(heading, lines after it)])."""
    preamble, blocks = [], []
    for line in text.splitlines():
        if line.startswith("## "):
            blocks.append((line[3:].strip(), []))
        elif blocks:
            blocks[-1][1].append(line)
        else:
            preamble.append(line)
    return "\n".join(preamble).rstrip() + "\n", blocks


def _body(lines: list[str]) -> str:
    return "\n".join(line for line in lines if not _STAMP.match(line.strip())).strip()


def _key_of(heading: str) -> str | None:
    for titles in TITLES.values():
        for key, title in titles.items():
            if heading == title:
                return key
    return None


def render_block(key: str, lines: list[str], at: str, lang: str) -> tuple[str, list[str]]:
    t = TEXT[lang]
    body = lines or [t["nothing"]]
    if key == SOURCES:
        return TITLES[lang][key], ["", *body, ""]
    return TITLES[lang][key], [t["stamp"].format(at=at), "", *body, ""]


def merge(old: str | None, sections: dict[str, list[str]], *, day: date, at: str, lang: str,
          settings: Settings) -> tuple[str, list[str]]:
    """The file with the server sections that changed rewritten (stamped `at`) and every other block kept as
    it was, the routine's `## Fontes` included. Returns (text, keys rewritten); no key rewritten: no commit."""
    t = TEXT[lang]
    if old is None:
        start, end = settings.business_hours.split("-")
        preamble = "\n".join((
            "---", f"title: {t['title'].format(day=day.isoformat())}", "type: pacote", f"date: {day.isoformat()}",
            f"prepared_at: {day.isoformat()}T{at}", "visibility: private", "---", "",
            f"# {t['title'].format(day=day.isoformat())}", "",
            t["intro"].format(at=at, tz=settings.company_timezone, every=settings.daily_package_checkin_hours,
                              start=f"{start}:00", end=f"{end}:00"), "")) + "\n"
        blocks: list[tuple[str, list[str]]] = []
    else:
        preamble, blocks = _blocks(old)
    changed: list[str] = []
    keys = [_key_of(h) for h, _ in blocks]
    for key in SECTIONS:
        new = sections.get(key) or [t["nothing"]]
        if key in keys:
            i = keys.index(key)
            if _body(blocks[i][1]) == "\n".join(new).strip():
                continue
            blocks[i] = render_block(key, new, at, lang)
        else:
            # a new section goes before the routine's sources, so they stay last
            i = keys.index(SOURCES) if SOURCES in keys else len(blocks)
            blocks.insert(i, render_block(key, new, at, lang))
            keys.insert(i, key)
        changed.append(key)
    if SOURCES not in keys:
        blocks.append(render_block(SOURCES, [t["sources"]], at, lang))
        keys.append(SOURCES)
        changed.append(SOURCES)
    texts = [f"## {heading}\n\n" + "\n".join(lines).strip("\n") + "\n" for heading, lines in blocks]
    return "\n".join([preamble.rstrip() + "\n", *texts]), changed


# ------------------------------------------------------------------------------------------ the store


class PackageStore:
    """Per person and day: when the package was prepared and last checked, its counts, whether it went to the
    brain and whether the first-answer note went out. Plus who used InHouseOS and when."""

    def __init__(self, db_path):
        self._db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        self._db.execute("""CREATE TABLE IF NOT EXISTS daily_packages (
            email TEXT NOT NULL, day TEXT NOT NULL, prepared_at TEXT NOT NULL, checked_at TEXT NOT NULL,
            counts TEXT NOT NULL, written INTEGER NOT NULL DEFAULT 0, announced INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (email, day))""")
        self._db.execute("CREATE TABLE IF NOT EXISTS people_seen (email TEXT PRIMARY KEY, seen_at INTEGER NOT NULL)")

    def seen(self, email: str, at: float) -> None:
        with self._lock:
            self._db.execute("INSERT INTO people_seen (email, seen_at) VALUES (?, ?) ON CONFLICT(email) "
                             "DO UPDATE SET seen_at = MAX(seen_at, excluded.seen_at)", (email, int(at)))

    def seen_since(self, at: float) -> set[str]:
        with self._lock:
            return {e for (e,) in self._db.execute("SELECT email FROM people_seen WHERE seen_at >= ?", (int(at),))}

    def save(self, email: str, day: date, now: datetime, counts: dict[str, int], written: bool) -> None:
        stamp = now.isoformat(timespec="minutes")
        with self._lock:
            self._db.execute(
                "INSERT INTO daily_packages (email, day, prepared_at, checked_at, counts, written) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(email, day) DO UPDATE SET checked_at = excluded.checked_at, "
                "counts = excluded.counts, written = MAX(written, excluded.written)",
                (email, day.isoformat(), stamp, stamp, json.dumps(counts), int(written)))

    def get(self, email: str, day: date) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT prepared_at, checked_at, counts, written, announced FROM daily_packages "
                                   "WHERE email = ? AND day = ?", (email, day.isoformat())).fetchone()
        if row is None:
            return None
        return {"prepared_at": datetime.fromisoformat(row[0]), "checked_at": datetime.fromisoformat(row[1]),
                "counts": json.loads(row[2]), "written": bool(row[3]), "announced": bool(row[4])}

    def announce(self, email: str, day: date) -> bool:
        """Mark today's note as given; True only for the call that marked it."""
        with self._lock:
            return self._db.execute("UPDATE daily_packages SET announced = 1 WHERE email = ? AND day = ? "
                                    "AND announced = 0", (email, day.isoformat())).rowcount == 1

    def prune(self, before: date) -> None:
        with self._lock:
            self._db.execute("DELETE FROM daily_packages WHERE day < ?", (before.isoformat(),))


# ------------------------------------------------------------------------------------------ the preparer


class DailyPackages:
    def __init__(self, settings: Settings, brains: Brains, sessions: Sessions, *,
                 language: Callable[[], str], tracker_session: Callable[[], Any] | None = None,
                 now: Callable[[], datetime] | None = None, monotonic: Callable[[], float] = time.monotonic,
                 business_day: Callable[[date], bool] | None = None):
        from iho.tracker import db as tracker_db
        from iho.tracker.workdays import is_business_day

        self.settings, self.brains, self.sessions = settings, brains, sessions
        self.language = language
        self.zone = ZoneInfo(settings.company_timezone)
        self._session = tracker_session or tracker_db.SessionLocal
        self._now = now or (lambda: datetime.now(self.zone))
        self._monotonic = monotonic
        self._business_day = business_day or is_business_day
        self.store = PackageStore(settings.db_path)
        self._lock = threading.Lock()
        self._seen: dict[str, float] = {}  # email -> monotonic of the last record
        self._quiet: dict[str, float] = {}  # email -> monotonic until which the routine runs
        self._last_slot: tuple[date, int] | None = None

    def now(self) -> datetime:
        return self._now().astimezone(self.zone)

    # ---------------------------------------------------------------- who
    def seen(self, email: str) -> None:
        """The person used InHouseOS now (one record an hour at most)."""
        email = email.strip().lower()
        mono = self._monotonic()
        with self._lock:
            if self._seen.get(email, -SEEN_EVERY) + SEEN_EVERY > mono:
                return
            self._seen[email] = mono
        self.store.seen(email, self.now().timestamp())

    def active_people(self, now: datetime | None = None) -> list[str]:
        """Who used InHouseOS in the last ACTIVE_DAYS days (a tool call, or a daily brief opened), with a
        brain, active in the tracker and not deactivated. Never an agent."""
        from iho.agents import is_agent_email
        from iho.tracker.models import DigestOpen, Person

        now = now or self.now()
        emails = self.store.seen_since((now - timedelta(days=ACTIVE_DAYS)).timestamp())
        db = self._session()
        try:
            emails |= {e for (e,) in db.query(Person.email).join(DigestOpen, DigestOpen.person_id == Person.id)
                       .filter(DigestOpen.day >= now.date() - timedelta(days=ACTIVE_DAYS)).distinct()}
            inactive = {e for (e,) in db.query(Person.email).filter(Person.active.is_(False))}
        finally:
            db.close()
        out = []
        for email in sorted(emails - inactive):
            if is_agent_email(email) or not self.brains.access.active(Actor(email=email, client_id=CLIENT_ID)):
                continue
            if self.brains.git.exists(brain_repo(email)):
                out.append(email)
        return out

    # ---------------------------------------------------------------- when
    def slots(self) -> list[int]:
        start, end = (int(h) for h in self.settings.business_hours.split("-"))
        return sorted({self.settings.daily_package_hour,
                       *range(start, end + 1, self.settings.daily_package_checkin_hours)})

    def due_slot(self, now: datetime) -> int | None:
        if not self._business_day(now.date()):
            return None
        past = [h for h in self.slots() if h <= now.hour]
        return past[-1] if past else None

    def tick(self, now: datetime | None = None) -> int:
        """The periodic task (each minute): run the slot that came due and has not run in this process. A
        restart runs the current slot again, which rewrites nothing that did not change."""
        if not self.settings.daily_package:
            return 0
        now = now or self.now()
        slot = self.due_slot(now)
        if slot is None or self._last_slot == (now.date(), slot):
            return 0
        self._last_slot = (now.date(), slot)
        done = 0
        for email in self.active_people(now):
            try:
                self.prepare(email, now)
                done += 1
            except Exception:
                logger.exception("daily_package failed actor=%s", email)
        self.store.prune(now.date() - timedelta(days=ACTIVE_DAYS))
        logger.info("daily_package slot=%02d:00 people=%d", slot, done)
        return done

    # ---------------------------------------------------------------- what
    def content(self, email: str, today: date, lang: str) -> Content:
        db = self._session()
        try:
            sections, counts = tracker_content(db, email, today, lang)
        finally:
            db.close()
        actor = Actor(email=email, client_id=CLIENT_ID)
        try:
            items = self.sessions.list(actor, limit=200)["items"]
        except IhoError:
            items = []
        sections["sessoes"] = session_lines(items, lang)
        try:
            compass = self.brains.get_compass(actor)  # as the person reads it: same access check
        except IhoError:
            compass = None
        sections["compass"] = compass_lines(compass, lang)
        counts["sessions"] = len([line for line in sections["sessoes"] if line.startswith("- [s:")])
        return Content(sections, counts)

    def prepare(self, email: str, now: datetime | None = None) -> dict:
        """Prepare (or check) one person's package for today. Writes only with autosave on and only the
        sections that changed; the store keeps the counts and times either way."""
        now = now or self.now()
        email = email.strip().lower()
        lang = self.language() if self.language() in TEXT else "pt"
        content = self.content(email, now.date(), lang)
        rewritten: list[str] = []
        autosave = self.brains.autosave(email)
        if autosave:
            rewritten = self._write(email, now, content, lang)
        self.store.save(email, now.date(), now, content.counts, bool(rewritten))
        return {"email": email, "autosave": autosave, "rewritten": rewritten, "counts": content.counts}

    def _write(self, email: str, now: datetime, content: Content, lang: str) -> list[str]:
        actor = Actor(email=email, client_id=CLIENT_ID)
        repo = brain_repo(email)
        path = PATH.format(day=now.date().isoformat())
        at = now.strftime("%H:%M")
        for _ in range(COMMIT_TRIES):
            head, files = self.brains._snapshot(repo)
            old = files.get(path)
            text, changed = merge(old.decode("utf-8") if old is not None else None, content.sections,
                                  day=now.date(), at=at, lang=lang, settings=self.settings)
            if not changed:
                return []
            message = (f"pacote: {'check-in' if old is not None else 'preparado'} {at} ({', '.join(changed)})")
            result = self.brains.commit(actor, message=message, base_head=head, items=[(path, text.encode("utf-8"))])
            if result.get("committed"):
                return changed
        raise IhoError(409, "package_conflict", "The brain kept changing while the package was written.")

    # ---------------------------------------------------------------- delivery
    def routine_started(self, email: str) -> None:
        """The person's routine fetched its steps: no first-answer note while it runs."""
        with self._lock:
            self._quiet[email.strip().lower()] = self._monotonic() + ROUTINE_QUIET

    def routine_running(self, email: str) -> bool:
        """Whether the person's routine fetched its steps less than ROUTINE_QUIET ago."""
        with self._lock:
            return self._quiet.get(email.strip().lower(), 0) > self._monotonic()

    def first_note(self, email: str, now: datetime | None = None) -> dict[str, Any] | None:
        """Today's package, the first time it is asked for (then never again today); None while the person's
        routine runs, when there is no package today, or when the note already went out."""
        email = email.strip().lower()
        with self._lock:
            if self._quiet.get(email, 0) > self._monotonic():
                return None
        now = now or self.now()
        row = self.store.get(email, now.date())
        if row is None or row["announced"] or not self.store.announce(email, now.date()):
            return None
        return {**row, **self.freshness(row["checked_at"], now)}

    def freshness(self, checked_at: datetime, now: datetime) -> dict[str, Any]:
        """Whether the last check is older than two check-in intervals: then the package may be out of date."""
        age = now - checked_at
        limit = timedelta(hours=2 * self.settings.daily_package_checkin_hours)
        return {"stale": age > limit, "age_hours": round(age.total_seconds() / 3600, 1)}
