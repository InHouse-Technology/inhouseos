"""Whether the person calling the connector still has today's daily brief (/bomdia) to open.

The plugin used to remind people from a SessionStart hook; a connector has no hooks, so the server says it
instead: while today's brief is unopened, tool results carry a short note for the model (iho.server). The brief
counts as opened when the person's own LLM calls tracker_digest (adoption.record_open).

Pending means: a business day in America/Sao_Paulo (national calendar plus EXTRA_HOLIDAYS), no absence
registered for the person today, the person is active and not adoption_exempt, and no DigestOpen today.
Someone with no tracker row yet has opened nothing, so they are reminded too. Weekends and holidays cost no
query; otherwise one query per person and day: "no reminder" holds for the rest of the day, "pending" is
asked again after PENDING_TTL seconds or as soon as that person calls tracker_digest.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import date, datetime

from sqlalchemy import exists
from sqlalchemy.orm import Session

from iho.tracker.models import Absence, DigestOpen, Person
from iho.tracker.workdays import SP, is_business_day

PENDING_TTL = 300.0


class DigestReminder:
    def __init__(self, session: Callable[[], Session], *, now: Callable[[], datetime] | None = None,
                 monotonic: Callable[[], float] = time.monotonic):
        self._session = session
        self._now = now or (lambda: datetime.now(SP))
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._day: date | None = None
        self._cache: dict[str, tuple[bool, float]] = {}  # email -> (pending, expires at; inf for the day)

    def today(self) -> date:
        return self._now().astimezone(SP).date()

    def pending(self, email: str) -> bool:
        email = email.strip().lower()
        day = self.today()
        if not is_business_day(day):
            return False
        with self._lock:
            if self._day != day:
                self._day, self._cache = day, {}
            cached = self._cache.get(email)
            if cached is not None and cached[1] > self._monotonic():
                return cached[0]
        pending = self._query(email, day)
        with self._lock:
            if self._day == day:
                self._cache[email] = (pending, self._monotonic() + PENDING_TTL if pending else float("inf"))
        return pending

    def forget(self, email: str) -> None:
        """The person just asked for a digest: look again on the next call."""
        with self._lock:
            self._cache.pop(email.strip().lower(), None)

    def _query(self, email: str, day: date) -> bool:
        db = self._session()
        try:
            row = (db.query(Person.active, Person.adoption_exempt,
                            exists().where(DigestOpen.person_id == Person.id, DigestOpen.day == day),
                            exists().where(Absence.person_id == Person.id, Absence.day == day))
                   .filter(Person.email == email).one_or_none())
        finally:
            db.close()
        if row is None:
            return True
        active, exempt, opened, absent = row
        return bool(active) and not exempt and not opened and not absent
