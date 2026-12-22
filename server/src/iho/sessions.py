"""Append-only conversation threads in the caller's private brain."""
from __future__ import annotations

import math
import re
import secrets
import threading
from collections import Counter, OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import quote

import yaml
from pydantic import BaseModel, Field, NaiveDatetime

from iho.actor import Actor
from iho.brains import Brains
from iho.errors import IhoError
from iho.sanitizer import sanitize
from iho.snapshot import Files, fold

THREADS = "raw/sessoes/threads/"
STATES = {"active", "waiting", "done", "abandoned"}
# Where a tag's wiki page lives; the schema has no client folder, so a client is a topic or a project page.
WIKI = {"projeto": ("projects",), "pessoa": ("people",), "cliente": ("clients", "topics", "projects"),
        "tema": ("topics",)}
ALIASES = {"project": "projeto", "person": "pessoa", "client": "cliente", "topic": "tema"}
MIN_SCORE = math.log(2)  # one tag shared by at most half the history, or equivalent combined evidence
MAX_RELATED = 5


def is_thread(path: str) -> bool:
    return (path.startswith(THREADS) and path.endswith(".md") and "\\" not in path
            and all(part and not part.startswith(".") for part in path.split("/")))


def _line(value: str | None) -> str:
    return " ".join((value or "").replace("|", " ").split())


def client_name(raw: str | None) -> str | None:
    name = _line(raw)
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    for match, label in (("claudecode", "Claude Code"), ("claudecli", "Claude Code"), ("codex", "Codex"),
                         ("chatgpt", "ChatGPT"), ("claude", "Claude")):
        if match in key:
            return label
    return name or None


def _slug(title: str) -> str:
    return re.sub("[^a-z0-9]+", "-", fold(title).lower()).strip("-")[:40].rstrip("-") or "sessao"


def _new_id(existing: dict) -> str:
    for attempt in range(20):
        candidate = secrets.token_hex(2 if attempt < 5 else 3)
        if candidate not in existing:
            return candidate
    raise IhoError(409, "session_id_collision", "Could not allocate a unique session id.")


def normalize_tag(raw: str) -> str:
    prefix, sep, value = fold(_line(raw)).lower().partition("/")
    if not sep:
        prefix, value = "tema", prefix
    prefix = ALIASES.get(prefix.strip(), prefix.strip())
    value = re.sub(r"\s+", "-", value.strip())
    if not value or "," in value or (prefix not in WIKI and prefix not in ("ol", "issue", "repo")):
        raise IhoError(400, "invalid_session_tag", f"Invalid session tag: {raw!r}.")
    return f"{prefix}/{value.upper() if prefix in ('ol', 'issue') else value}"


def _tags(existing: Sequence[str], incoming: Sequence[str], files: Files) -> tuple[list[str], list[str], list[str]]:
    added, unknown, dropped = [], [], []
    counts = Counter(t.startswith("ol/") for t in existing)
    for tag in dict.fromkeys(incoming):
        if tag in existing:
            continue
        prefix, value = tag.split("/", 1)
        ol = prefix == "ol"
        if counts[ol] >= (10 if ol else 5):
            dropped.append(tag)
            continue
        counts[ol] += 1
        added.append(tag)
        if prefix in WIKI and not any(f"wiki/{folder}/{value}.md" in files for folder in WIKI[prefix]):
            unknown.append(tag)
    return added, unknown, dropped


@dataclass(frozen=True)
class Update:
    at: datetime
    state: str | None = None
    note: str = ""
    next_step: str = ""
    links: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()

    def line(self) -> str:
        parts = [f"- {self.at:%Y-%m-%d %H:%M}"]
        if self.tags:
            parts.append("tags: " + ", ".join(self.tags))
        else:
            parts.extend([self.state, self.note])
            if self.next_step:
                parts.append("next: " + self.next_step)
            if self.links:
                parts.append("links: " + ", ".join(self.links))
        return " | ".join(parts).rstrip() + "\n"

    @classmethod
    def parse(cls, line: str) -> Update:
        stamp, *parts = (p.strip() for p in line.split("|"))
        at = datetime.strptime(stamp, "- %Y-%m-%d %H:%M")
        if len(parts) == 1 and parts[0].startswith("tags: "):
            return cls(at, tags=tuple(t.strip() for t in parts[0][6:].split(",")))
        if len(parts) < 2 or parts[0] not in STATES:
            raise ValueError("Invalid session update")
        state, note, *extra = parts
        step, links = "", ()
        if extra and extra[0].startswith("next: "):
            step = extra.pop(0)[6:]
        if extra and extra[0].startswith("links: "):
            links = tuple(extra.pop(0)[7:].split(", "))
        if extra:
            raise ValueError("Invalid session fields")
        return cls(at, state, note, step, links)


class Session(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{4}([a-f0-9]{2})?$")
    title: str = Field(min_length=1)
    goal: str | None = None
    started: NaiveDatetime
    client: str | None = None
    parent: str | None = None
    tags: list[str] = []
    related: list[str] = []
    path: str = Field(exclude=True)
    updates: list[Update] = Field(exclude=True, min_length=1)

    @property
    def updated(self) -> datetime:
        return self.updates[-1].at

    @property
    def last(self) -> Update:
        return next(u for u in reversed(self.updates) if u.state)

    @property
    def all_tags(self) -> list[str]:
        return self.tags + [t for u in self.updates for t in u.tags]

    def state(self, now: datetime) -> str:
        state = self.last.state
        if state == "active" and now - self.updated >= timedelta(days=7):
            return "stalled"
        return state


def serialize(session: Session) -> str:
    fields = session.model_dump()
    fields["started"] = session.started.isoformat(timespec="minutes")
    header = yaml.safe_dump(fields, allow_unicode=True, sort_keys=False, default_flow_style=None, width=10**9)
    return "---\n" + header + "---\n\n" + "".join(u.line() for u in session.updates)


class _HeaderLoader(yaml.SafeLoader):
    # Keep unquoted ids such as 0012 and titles like "No" as strings.
    yaml_implicit_resolvers = {k: [(tag, rx) for tag, rx in rules if tag.endswith(":null")]
                               for k, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()}
    # Explicit YAML types in imported files must not invoke date or number constructors either.
    yaml_constructors = {tag: fn for tag, fn in yaml.SafeLoader.yaml_constructors.items()
                         if tag is None or tag.endswith((":str", ":null", ":seq", ":map"))}


def parse(path: str, data: bytes) -> Session:
    text = data.decode("utf-8")
    header, end, body = text[4:].partition("\n---\n")
    if not text.startswith("---\n") or not end:
        raise ValueError("Missing session header")
    fields = yaml.load(header, Loader=_HeaderLoader)
    if not isinstance(fields, dict):
        raise ValueError("Invalid session header")
    updates = [Update.parse(line) for line in body.splitlines() if line.strip()]
    if not updates or not updates[0].state:
        raise ValueError("Missing initial update")
    return Session.model_validate({**fields, "path": path, "updates": updates})


def _index(files: Files) -> dict[str, Session]:
    sessions = {}
    for path, data in files.items():
        if is_thread(path):
            try:
                session = parse(path, data)
            except (ValueError, TypeError, yaml.YAMLError, RecursionError, OverflowError):
                continue  # a broken import must not hide the rest of the brain
            sessions[session.id] = session
    ordered = sorted(sessions.values(), key=lambda s: (s.updated, s.path), reverse=True)
    return {s.id: s for s in ordered}


def related_sessions(index: dict[str, Session], tags: list[str], explicit: Sequence[str]) -> list[tuple[Session, float]]:
    first = list(dict.fromkeys(explicit))
    for ref in first:
        if ref not in index:
            raise IhoError(400, "invalid_related_session", f"Related session {ref!r} does not exist in this brain.")
    n = len(index)
    wanted = set(tags)
    shared = {s.id: wanted.intersection(s.all_tags) for s in index.values()}
    counts = Counter(tag for common in shared.values() for tag in common)
    weights = {tag: 0 if n >= 8 and df / n > 0.25 else math.log(n / df) for tag, df in counts.items()}
    scores = {}
    for ref, common in shared.items():
        score = math.fsum(weights[t] for t in common)
        if any(t.startswith(("issue/", "ol/")) for t in common):
            score += 1000  # an exact work item wins even when common
        if all(t.startswith("repo/") for t in common):
            score = 0
        scores[ref] = score
    inferred = (ref for ref, score in scores.items() if ref not in first and score >= MIN_SCORE)
    ranked = first + sorted(inferred, key=lambda ref: (scores[ref], index[ref].updated), reverse=True)
    return [(index[ref], round(scores[ref], 4)) for ref in ranked[:MAX_RELATED]]


def _check_state(state: str) -> None:
    if state not in STATES:
        raise IhoError(400, "invalid_session_state", "Session state must be active, waiting, done or abandoned.")


def _people_only(actor: Actor) -> None:
    if actor.is_agent:
        raise IhoError(400, "sessions_people_only", "Conversation sessions are available only to people, not agents.")


def _update(at: datetime, state: str, note: str | None, step: str | None, links: Sequence[str]) -> Update:
    _check_state(state)
    return Update(at, state, _line(note), _line(step), tuple(s for link in links if (s := _line(link))))


class Sessions:
    def __init__(self, brains: Brains, clock: Callable[[], datetime] = datetime.now):
        self.brains, self.clock = brains, clock
        self._cache: OrderedDict[tuple[str, str | None], dict[str, Session]] = OrderedDict()
        self._guard = threading.Lock()
        # Serialize id/path allocation and tag limits through append, without a lock per historical user.
        self._locks = [threading.Lock() for _ in range(64)]

    def _lock(self, actor: Actor):
        _people_only(actor)
        return self._locks[hash(actor.email) % len(self._locks)]

    def _clean(self, value: str | None) -> str:
        # Redact before YAML quoting and before deriving the filename.
        return sanitize(_line(value), self.brains.s.sanitizer).text

    def _tag(self, raw: str) -> str:
        prefix, value = normalize_tag(raw).split("/", 1)
        return f"{prefix}/{self._clean(value)}"

    def _load(self, actor: Actor, *, write: bool = False) -> tuple[dict[str, Session], Files]:
        repo = self.brains._existing(actor, write=write)
        head, files = self.brains._snapshot(repo)
        key = (repo, head)
        with self._guard:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key], files
        sessions = _index(files)
        with self._guard:
            self._cache[key] = sessions
            while len(self._cache) > 16:
                self._cache.popitem(last=False)
        return sessions, files

    def _summary(self, session: Session, now: datetime) -> dict:
        return {"id": session.id, "title": session.title, "state": session.state(now),
                "url": f"{self.brains.s.normalized_public_url}/b/me/{quote(session.path)}"}

    def _item(self, session: Session, now: datetime) -> dict:
        last = session.last
        return {**self._summary(session, now), "goal": session.goal, "path": session.path, "client": session.client,
                "started": session.started.isoformat(timespec="minutes"),
                "updated": session.updated.isoformat(timespec="minutes"),
                "tags": session.all_tags, "parent": session.parent, "children": [],
                "last_note": last.note or None, "next_step": last.next_step or None}

    def _append(self, actor: Actor, path: str, text: str, message: str) -> None:
        result = self.brains.append(actor, path, text, message)
        if not result["committed"]:
            raise IhoError(409, "session_conflict", "The brain changed while saving this session. Please retry.")

    def start(self, actor: Actor, title: str, *, goal: str | None = None, tags: Sequence[str] = (),
              parent: str | None = None, related: Sequence[str] = (), state: str = "active", note: str | None = None,
              next_step: str | None = None, links: Sequence[str] = (), asked: bool = False, new: bool = False,
              client: str | None = None) -> dict:
        with self._lock(actor):
            if not asked and self.brains.autosave(actor.email) is False:
                return {"written": False, "reason": "autosave_off"}
            index, files = self._load(actor, write=True)
            now = self.clock().replace(second=0, microsecond=0)
            title = self._clean(title)
            if not title:
                raise IhoError(400, "invalid_session_title", "A session needs a title.")
            if parent is not None and parent not in index and not re.fullmatch(r"rotina:[^\s:]+", parent):
                raise IhoError(400, "invalid_session_parent",
                               f"Parent {parent!r} is not a session in this brain or rotina:<name>.")
            slug = _slug(title)
            prefix = f"{THREADS}{now:%Y-%m}/{now:%Y-%m-%d}-"
            path = f"{prefix}{slug}.md"
            if path in files and not new:
                existing = next((s for s in index.values() if s.path == path), None)
                return {"written": False, "resumed": False,
                        "existing": self._item(existing, now) if existing else {"path": path},
                        "hint": "A session with this slug already exists today. new=true creates a separate session."}
            number = 2
            while path in files:
                suffix = f"-{number}"
                path = f"{prefix}{slug[:40 - len(suffix)].rstrip('-')}{suffix}.md"
                number += 1

            added, unknown, dropped = _tags([], [self._tag(t) for t in tags], files)
            matches = related_sessions(index, added, related)
            topics = set(added)
            today = [s for s in index.values() if s.started.date() == now.date() and topics.intersection(s.all_tags)]
            session = Session(id=_new_id(index), path=path, title=title, goal=self._clean(goal) or None, started=now,
                              client=client_name(self._clean(client)), parent=parent, tags=added,
                              related=[s.id for s, _ in matches], updates=[_update(now, state, note, next_step, links)])
            self._append(actor, path, serialize(session), f"sessao: {session.id} {title[:80]}")
            return {**self._summary(session, now), "written": True, "path": path, "tags": added,
                    "unknown_tags": unknown, "dropped_tags": dropped,
                    "related": [{**self._summary(s, now), "score": score} for s, score in matches],
                    "similar_today": [self._summary(s, now) for s in today[:3]]}

    def update(self, actor: Actor, id: str, *, state: str | None = None, note: str | None = None,
               next_step: str | None = None, links: Sequence[str] = (), tags: Sequence[str] = (),
               asked: bool = False) -> dict:
        with self._lock(actor):
            if not asked and self.brains.autosave(actor.email) is False:
                return {"written": False, "reason": "autosave_off"}
            index, files = self._load(actor, write=True)
            if id not in index:
                raise IhoError(404, "session_not_found", f"Session {id!r} does not exist in your brain.")
            session = index[id]
            now = self.clock().replace(second=0, microsecond=0)
            added, unknown, dropped = _tags(session.all_tags, [self._tag(t) for t in tags], files)
            current = session.last.state if state is None else state
            text = ""
            if state is not None or note or next_step or links or not tags:
                text = _update(now, current, note, next_step, links).line()
            if added:
                text += Update(now, tags=tuple(added)).line()
            if text:
                self._append(actor, session.path, text, f"sessao: {id} {current}")
            return {**self._summary(session, now), "written": bool(text), "path": session.path,
                    "state": current if text else session.state(now), "tags": session.all_tags + added,
                    "unknown_tags": unknown, "dropped_tags": dropped}

    def list(self, actor: Actor, *, tag: str | None = None, state: str | None = None,
             since: date | None = None, until: date | None = None, text: str | None = None,
             cursor: int | None = None, limit: int = 20) -> dict:
        with self._lock(actor):
            index, _ = self._load(actor)
        if state is not None and state != "stalled":
            _check_state(state)
        if tag:
            tag = self._tag(tag)
        query = fold(text or "").casefold()
        default = not (tag or state or since or until or query)
        now = self.clock()

        def matches(s: Session) -> bool:
            if default:
                return s.last.state in ("active", "waiting") or s.updated >= now - timedelta(days=30)
            if (tag and tag not in s.all_tags) or (state and state != s.state(now)):
                return False
            if (since and s.updated.date() < since) or (until and s.updated.date() > until):
                return False
            return not query or any(query in fold(field).casefold() for field in
                                    (s.title, s.goal or "", *(u.note for u in s.updates)))

        # Keep ancestors of matches, including a closed parent of an open conversation.
        visible = set()
        for s in index.values():
            if matches(s):
                while s.id not in visible:
                    visible.add(s.id)
                    if s.parent not in index:
                        break
                    s = index[s.parent]
        ordered = [s for s in index.values() if s.id in visible]
        items = {s.id: self._item(s, now) for s in ordered}
        roots = []
        for s in ordered:
            siblings = items[s.parent]["children"] if s.parent in items else roots
            siblings.append(items[s.id])
        start = cursor or 0
        end = start + limit
        return {"items": roots[start:end], "next_cursor": end if end < len(roots) else None}
