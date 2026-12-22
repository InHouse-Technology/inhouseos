"""What InHouseOS can do, taught to each person without waiting for them to ask (LAB-428).

Three parts. (1) The catalog, iho/catalog/features.yaml, versioned with the server: per item, the signal that
the person already uses it (rituals fetched, tools called, a tool argument, a folder in their brain, the daily
brief opened), the text in pt and en with a request to paste, and the date it went live. (2) The per-person
record, in the tracker's database next to the adoption numbers (tracker FeatureTip and the people columns
tips_since and tips_off_at): when each item was shown and through which channel, the first use seen and where,
and "not now"; plus "no tips" for the person. Nothing repeats, the next tip is always something neither shown
nor used, and the record counts how many tips became use (`summary`, in tracker_adoption_weeks). (3) Delivery:

- first weeks (FIRST_WEEKS_DAYS from the person's first tip): one tip every TIP_GAP_DAYS or so, on business days,
  in the note of the first answer of the day (iho.server), or as the last line of the daily brief when the day
  starts with it (channel pacote; the routine offer goes there first);
- after that, on Friday afternoons, up to WEEKLY_MAX items, news first, only to whom neither uses nor heard of
  them; the weekly ritual's "To learn" section takes the same list through os_features;
- os_features answers "what else can I do?" with the catalog, what the person does not use first, and the
  tracker's "O que dá para fazer" screen shows it with what was already shown.

Never for an agent nor a scheduled routine (iho.server keeps the notes out of them), never instead of the
request: the notes ask for one line after the answer. "No tips" stops the proactive part only.
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from importlib.resources import files as package_files
from typing import Any

import yaml

from iho.errors import IhoError

logger = logging.getLogger("iho.audit")

LANGS = ("pt", "en")
TEXT_KEYS = ("title", "what", "ask")
FIRST_WEEKS_DAYS = 21
TIP_GAP_DAYS = 2  # calendar days between two tips in the first weeks: a weekend makes it 3
WEEKLY_WEEKDAY = 4  # Friday
WEEKLY_HOUR = 15  # the Friday note waits until the afternoon, so the weekly ritual can bring it first
WEEKLY_MAX = 2
RITUAL_INSIDE = 30 * 60.0  # seconds: a ritual fetched this soon after a not_after ritual is part of it
# channels that teach without being asked: they set the pace of the next tip
PROACTIVE = ("nota", "pacote", "sextou")
CHANNELS = (*PROACTIVE, "tela", "pergunta")
SIGNAL_KEYS = {"rituals", "tools", "args", "brain", "digest", "not_after"}
ITEM_KEYS = {"id", "added", "requires", "signal", "offered_in", *LANGS}


@dataclass(frozen=True)
class Feature:
    id: str
    added: date
    order: int
    text: dict[str, dict[str, str]]
    requires: str | None = None
    rituals: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()
    args: tuple[tuple[str, str], ...] = ()
    brain: tuple[str, ...] = ()
    digest: bool = False
    not_after: tuple[str, ...] = ()
    offered_in: tuple[str, ...] = ()

    def line(self, lang: str) -> str:
        """The item as one line for a note: title, what it does, the request to paste and where the steps are."""
        t = self.text[lang]
        example = "Exemplo" if lang == "pt" else "Example"
        return f'{t["title"]}: {t["what"]} {example}: "{t["ask"]}".' + (f' {t["how"]}' if t.get("how") else "")


def _tuple(value: Any, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError(f"{where}: expected a list of names")
    return tuple(v.strip() for v in value)


def parse_catalog(raw: Any) -> list[Feature]:
    """The catalog's items, checked: unique ids, a date, a known requirement, a signal and both languages."""
    if not isinstance(raw, list) or not raw:
        raise ValueError("catalog: expected a list of items")
    out: list[Feature] = []
    for order, item in enumerate(raw):
        where = f"catalog item {order}"
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError(f"{where}: needs an id")
        where = f"catalog item {item['id']}"
        if unknown := set(item) - ITEM_KEYS:
            raise ValueError(f"{where}: unknown keys {sorted(unknown)}")
        added = item.get("added")
        if not isinstance(added, date):
            raise ValueError(f"{where}: added must be a date")
        if item.get("requires") not in (None, "agents", "daily_package"):
            raise ValueError(f"{where}: requires is agents or daily_package")
        signal = item.get("signal")
        if not isinstance(signal, dict) or not signal or set(signal) - SIGNAL_KEYS:
            raise ValueError(f"{where}: signal needs rituals, tools, args, brain or digest")
        args = signal.get("args") or {}
        if not isinstance(args, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in args.items()):
            raise ValueError(f"{where}: args maps a tool to one argument")
        text: dict[str, dict[str, str]] = {}
        for lang in LANGS:
            t = item.get(lang)
            if not isinstance(t, dict) or not all(isinstance(t.get(k), str) and t[k].strip() for k in TEXT_KEYS):
                raise ValueError(f"{where}: {lang} needs {', '.join(TEXT_KEYS)}")
            text[lang] = {k: " ".join(str(v).split()) for k, v in t.items()}
        feature = Feature(
            id=item["id"], added=added, order=order, text=text, requires=item.get("requires"),
            rituals=_tuple(signal.get("rituals"), where), tools=_tuple(signal.get("tools"), where),
            args=tuple(sorted(args.items())), brain=_tuple(signal.get("brain"), where),
            digest=bool(signal.get("digest")), not_after=_tuple(signal.get("not_after"), where),
            offered_in=_tuple(item.get("offered_in"), where))
        if not (feature.rituals or feature.tools or feature.args or feature.brain or feature.digest):
            raise ValueError(f"{where}: the signal names nothing")
        out.append(feature)
    ids = [f.id for f in out]
    if len(set(ids)) != len(ids):
        raise ValueError("catalog: repeated id")
    return out


def load_catalog() -> list[Feature]:
    return parse_catalog(yaml.safe_load((package_files("iho") / "catalog" / "features.yaml").read_text("utf-8")))


def _aware(at: datetime | None) -> datetime | None:
    """SQLite gives back naive datetimes: they were written in UTC."""
    if at is None:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


@dataclass
class _State:
    """One person's record, read once per decision."""
    person_id: int
    tips_since: date | None
    tips_off: bool
    rows: dict[str, Any] = field(default_factory=dict)


class Features:
    def __init__(self, *, has_brain_path: Callable[[str, str], bool], language: Callable[[], str],
                 agents: bool, daily_package: bool, session_factory: Callable[[], Any] | None = None,
                 business_day: Callable[[date], bool] | None = None, monotonic: Callable[[], float] = time.monotonic,
                 catalog: list[Feature] | None = None):
        from iho.tracker import db as tracker_db
        from iho.tracker.workdays import is_business_day

        allowed = {None, *(("agents",) if agents else ()), *(("daily_package",) if daily_package else ())}
        self.items = [f for f in (catalog if catalog is not None else load_catalog()) if f.requires in allowed]
        self.by_id = {f.id: f for f in self.items}
        self._has_brain_path = has_brain_path  # (email, path) -> whether their brain holds it
        self.language = language
        self._session = session_factory or tracker_db.SessionLocal
        self._business_day = business_day or is_business_day
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._known: set[tuple[str, str]] = set()  # (email, item) already recorded as used
        self._offered: set[tuple[str, str]] = set()  # (email, item) already recorded as shown by its ritual
        self._rituals: dict[tuple[str, str], float] = {}  # (email, ritual) -> monotonic of the last fetch

    def lang(self) -> str:
        lang = self.language()
        return lang if lang in LANGS else "pt"

    # ---------------------------------------------------------------- the record
    def _state(self, db, email: str) -> _State:
        from iho.tracker.auth import get_or_create_person
        from iho.tracker.models import FeatureTip

        person = get_or_create_person(db, email)
        rows = {r.item: r for r in db.query(FeatureTip).filter(FeatureTip.person_id == person.id)}
        return _State(person.id, person.tips_since, person.tips_off_at is not None, rows)

    def _row(self, db, state: _State, item: str):
        from iho.tracker.models import FeatureTip

        row = state.rows.get(item)
        if row is None:
            row = FeatureTip(person_id=state.person_id, item=item, shown_count=0)
            db.add(row)
            state.rows[item] = row
        return row

    def _mark_shown(self, db, state: _State, items: list[Feature], via: str, now: datetime) -> None:
        for f in items:
            row = self._row(db, state, f.id)
            if row.shown_at is None:
                row.shown_at, row.shown_via = now, via
            row.shown_count = (row.shown_count or 0) + 1

    def _with_data(self, db, email: str, state: _State, now: datetime) -> None:
        """Uses the server can still see in its data (the brief opened, a folder in the brain), recorded once:
        people who used a feature before the catalog existed are not taught it."""
        from iho.tracker.models import DigestOpen

        for f in self.items:
            row = state.rows.get(f.id)
            if row is not None and row.used_at is not None:
                continue
            via = None
            if f.digest and db.query(DigestOpen.id).filter(DigestOpen.person_id == state.person_id).first():
                via = "digest"
            for path in f.brain:
                if via is None and self._has_brain_path(email, path):
                    via = f"brain:{path}"
            if via is not None:
                row = self._row(db, state, f.id)
                row.used_at, row.used_via = now, via

    @staticmethod
    def _used(state: _State, item: str) -> bool:
        row = state.rows.get(item)
        return row is not None and row.used_at is not None

    def _open(self, state: _State) -> list[Feature]:
        """Neither used, nor shown, nor declined: what can still be taught, in catalog order."""
        out = []
        for f in self.items:
            row = state.rows.get(f.id)
            if row is None or (row.used_at is None and row.shown_at is None and row.declined_at is None):
                out.append(f)
        return out

    def _is_news(self, f: Feature, state: _State, today: date) -> bool:
        start = state.tips_since or today
        return f.added > start

    # ---------------------------------------------------------------- signals
    def observe(self, email: str, tool: str, arguments: dict[str, Any], ritual: str | None, now: datetime) -> list[str]:
        """Record what this call shows the person already uses (and the item a ritual offers as shown there).
        Cheap on every call: the database is touched only for a signal not seen before in this process."""
        email = email.strip().lower()
        mono = self._monotonic()
        used: list[str] = []
        offered: list[str] = []
        for f in self.items:
            hit = None
            if ritual and ritual in f.rituals:
                inside = any(self._rituals.get((email, r), -RITUAL_INSIDE) + RITUAL_INSIDE > mono for r in f.not_after)
                hit = None if inside else f"ritual:{ritual}"
            if hit is None and tool in f.tools:
                hit = f"tool:{tool}"
            if hit is None:
                for name, arg in f.args:
                    if tool == name and arguments.get(arg) not in (None, "", [], {}):
                        hit = f"tool:{tool}.{arg}"
            if hit is not None and (email, f.id) not in self._known:
                used.append((f.id, hit))
            if ritual and ritual in f.offered_in and (email, f.id) not in self._offered:
                offered.append(f.id)
        if ritual:
            with self._lock:
                self._rituals[(email, ritual)] = mono
        if not used and not offered:
            return []
        db = self._session()
        try:
            state = self._state(db, email)
            for item, via in used:
                row = self._row(db, state, item)
                if row.used_at is None:
                    row.used_at, row.used_via = now, via
            for item in offered:
                row = self._row(db, state, item)
                if row.shown_at is None:
                    row.shown_at, row.shown_via = now, ritual
                    row.shown_count = (row.shown_count or 0) + 1
            db.commit()
        finally:
            db.close()
        with self._lock:
            self._known.update((email, item) for item, _ in used)
            self._offered.update((email, item) for item in offered)
        return [item for item, _ in used]

    def inside(self, email: str, rituals: frozenset[str] | set[str]) -> bool:
        """Whether one of these rituals was fetched less than RITUAL_INSIDE ago: its next calls are part of it."""
        email = email.strip().lower()
        mono = self._monotonic()
        with self._lock:
            return any(self._rituals.get((email, r), -RITUAL_INSIDE) + RITUAL_INSIDE > mono for r in rituals)

    # ---------------------------------------------------------------- proactive
    def _pick(self, db, email: str, state: _State, now: datetime, *, brief: bool) -> list[Feature]:
        today = now.date()
        if state.tips_off:
            return []
        self._with_data(db, email, state, now)
        candidates = self._open(state)
        if brief and "agendar-pacote" in self.by_id and any(f.id == "agendar-pacote" for f in candidates):
            # the routine offer goes in the first brief that can carry it, whatever the pace
            return [self.by_id["agendar-pacote"]]
        if not candidates:
            return []
        proactive = [_aware(r.shown_at) for r in state.rows.values()
                     if r.shown_at is not None and (r.shown_via in PROACTIVE)]
        last = max(proactive, default=None)
        if last is not None and last.astimezone(now.tzinfo).date() == today:
            return []
        if state.tips_since is None:
            from iho.tracker.models import Person
            db.query(Person).filter(Person.id == state.person_id).update({"tips_since": today})
            state.tips_since = today
        if (today - state.tips_since).days < FIRST_WEEKS_DAYS:
            if not self._business_day(today):
                return []
            if last is not None and (today - last.astimezone(now.tzinfo).date()).days < TIP_GAP_DAYS:
                return []
            return candidates[:1]
        week_start = today - timedelta(days=today.weekday())
        if (today.weekday() != WEEKLY_WEEKDAY or now.hour < WEEKLY_HOUR
                or (last is not None and last.astimezone(now.tzinfo).date() >= week_start)):
            return []
        return self._news_first(candidates, state, today)[:WEEKLY_MAX]

    def _news_first(self, items: list[Feature], state: _State, today: date) -> list[Feature]:
        return sorted(items, key=lambda f: (not self._is_news(f, state, today), f.order))

    def tip(self, email: str, now: datetime, *, brief: bool = False) -> list[Feature]:
        """The tip (or, on a Friday after the first weeks, up to two items) for this answer, recorded as shown;
        empty when nothing is due. brief: the answer is the daily brief itself (channel pacote)."""
        email = email.strip().lower()
        with self._lock:  # one decision at a time: two first answers of the day never get two tips
            db = self._session()
            try:
                state = self._state(db, email)
                items = self._pick(db, email, state, now, brief=brief)
                self._mark_shown(db, state, items, "pacote" if brief else "nota", now)
                db.commit()
                return items
            finally:
                db.close()

    # ---------------------------------------------------------------- on request
    def catalog(self, email: str, now: datetime, purpose: str = "ask", limit: int | None = None) -> dict[str, Any]:
        """The catalog for this person, what they do not use first (news first among those). purpose:
        ask (they asked what else they can do), week (the weekly ritual's To learn: up to WEEKLY_MAX items
        neither used nor shown, empty with tips off) or screen (the tracker's screen). Recorded as shown."""
        email = email.strip().lower()
        lang = self.lang()
        today = now.date()
        with self._lock:
            db = self._session()
            try:
                state = self._state(db, email)
                self._with_data(db, email, state, now)
                if purpose == "week":
                    chosen = [] if state.tips_off else self._news_first(self._open(state), state, today)[:WEEKLY_MAX]
                    if chosen and state.tips_since is None:
                        from iho.tracker.models import Person
                        db.query(Person).filter(Person.id == state.person_id).update({"tips_since": today})
                    self._mark_shown(db, state, chosen, "sextou", now)
                    db.commit()
                    return {"lang": lang, "tips": not state.tips_off, "items": [self._out(f, state, today, lang)
                                                                                  for f in chosen]}
                unused = self._news_first([f for f in self.items if not self._used(state, f.id)], state, today)
                ordered = unused + [f for f in self.items if self._used(state, f.id)]
                if limit:
                    ordered = ordered[:limit]
                before = {f.id: self._out(f, state, today, lang) for f in ordered}
                fresh = [f for f in ordered if not self._used(state, f.id)
                         and (state.rows.get(f.id) is None or state.rows[f.id].shown_at is None)]
                self._mark_shown(db, state, fresh, "tela" if purpose == "screen" else "pergunta", now)
                db.commit()
                return {"lang": lang, "tips": not state.tips_off, "items": list(before.values())}
            finally:
                db.close()

    def _out(self, f: Feature, state: _State, today: date, lang: str) -> dict[str, Any]:
        row = state.rows.get(f.id)
        out: dict[str, Any] = {"id": f.id, **f.text[lang], "added": f.added.isoformat(),
                               "news": self._is_news(f, state, today), "used": self._used(state, f.id)}
        if row is not None and row.shown_at is not None:
            out["shown"] = {"at": _aware(row.shown_at).isoformat(timespec="minutes"), "via": row.shown_via}
        if row is not None and row.declined_at is not None:
            out["not_now"] = _aware(row.declined_at).date().isoformat()
        return out

    def set_tips(self, email: str, now: datetime, *, tips: bool | None = None, not_now: str | None = None) -> dict:
        """The person's own answer: no tips (or tips again), or not now for one item."""
        from iho.tracker.models import Person

        email = email.strip().lower()
        if not_now is not None and not_now not in self.by_id:
            raise IhoError(404, "feature_not_found", f"No catalog item {not_now!r}; os_features lists them.")
        with self._lock:
            db = self._session()
            try:
                state = self._state(db, email)
                if tips is not None:
                    db.query(Person).filter(Person.id == state.person_id).update(
                        {"tips_off_at": None if tips else now})
                    state.tips_off = not tips
                if not_now is not None:
                    self._row(db, state, not_now).declined_at = now
                db.commit()
            finally:
                db.close()
        logger.info("tool=os_tips actor=%s tips=%s not_now=%s", email, tips, not_now)
        return {"tips": not state.tips_off, **({"not_now": not_now} if not_now else {})}


def summary(db, person_ids: list[int]) -> dict[str, Any]:
    """For the adoption numbers (tracker_adoption_weeks): per catalog item with any record, how many of these
    people were shown it, how many of those used it after, how many used it without being shown and how many
    said not now; and how many turned tips off. Counts only, never a name."""
    from iho.tracker.models import FeatureTip, Person

    ids = person_ids or [-1]
    items: dict[str, dict[str, int]] = {}
    for r in db.query(FeatureTip).filter(FeatureTip.person_id.in_(ids)).order_by(FeatureTip.item):
        n = items.setdefault(r.item, {"shown": 0, "used_after_shown": 0, "used_unshown": 0, "not_now": 0})
        shown, used = _aware(r.shown_at), _aware(r.used_at)
        n["shown"] += shown is not None
        n["used_after_shown"] += bool(shown and used and used >= shown)
        n["used_unshown"] += bool(used and not shown)
        n["not_now"] += r.declined_at is not None
    off = db.query(Person.id).filter(Person.id.in_(ids), Person.tips_off_at.is_not(None)).count()
    return {"items": items, "shown": sum(n["shown"] for n in items.values()),
            "used_after_shown": sum(n["used_after_shown"] for n in items.values()), "tips_off": off}
