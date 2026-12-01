"""Company search gaps only: weekly aggregates, no caller or request metadata."""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime, timedelta

from iho.config import Settings
from iho.errors import IhoError
from iho.sanitizer import SanitizerPolicy, sanitize

logger = logging.getLogger("iho.search_log")

# Deliberately broad: missing a gap is preferable to retaining sensitive intent.
_SENSITIVE = re.compile(
    r"\b(?:hr|rh|human resources|recursos humanos|people ops|1\s*[:/-]\s*1|1on1|"
    r"one[ -]on[ -]one|one to one|compensation|compensacao|remuner\w*|salari\w*|"
    r"salary|salaries|pay\w*|wages?|bonus|benefits?|beneficios?|"
    r"health\w*|saude|medic\w*|mental|diagnos\w*|doenc\w*|disease\w*|"
    r"tratamento|treatment|terapia|therapy|gravidez|pregnan\w*|"
    r"personal life|vida pessoal|famil\w*|divorc\w*|casamento|marriage|"
    r"dismiss\w*|demiss\w*|desligamento\w*|rescis\w*|fired|firing|layoffs?|"
    r"termination|assedi\w*|harass\w*|discrimin\w*|disciplin\w*|"
    r"performance review|performance improvement|avaliacao de desempenho)\b")
_BOOL_FILTERS = {"regex", "case_sensitive", "files_only", "include_superseded"}
_INT_FILTERS = {"context": (0, 5), "max_results": (1, 200)}


def _today() -> date:
    return datetime.now(UTC).date()


def _week(day: date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def _filters(filters: dict | None) -> str:
    # Never persist paths, authors, entities, sources, cursors, dates or unknown values.
    safe = {}
    for key, value in (filters or {}).items():
        if key in _BOOL_FILTERS and type(value) is bool:
            safe[key] = value
        elif key in _INT_FILTERS and type(value) is int:
            low, high = _INT_FILTERS[key]
            if low <= value <= high:
                safe[key] = value
    return json.dumps(safe, sort_keys=True, separators=(",", ":"))


def _path(settings: Settings):
    return settings.data_dir / "search-log" / "gaps.sqlite3"


@contextmanager
def _db(settings: Settings):
    path = _path(settings)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.parent.chmod(0o700)
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    os.close(fd)
    path.chmod(0o600)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("""CREATE TABLE IF NOT EXISTS gaps (
            week TEXT NOT NULL, surface TEXT NOT NULL CHECK(surface IN ('brain','memory')),
            term TEXT NOT NULL, filters TEXT NOT NULL,
            result_count INTEGER NOT NULL CHECK(result_count=0), count INTEGER NOT NULL,
            PRIMARY KEY(week,surface,term,filters)) WITHOUT ROWID""")
        # Only week precision exists; expire the entire boundary week early.
        cutoff = _today() - timedelta(days=settings.search_log_retention_days)
        first_week = cutoff if cutoff.weekday() == 0 else cutoff + timedelta(days=7 - cutoff.weekday())
        db.execute("DELETE FROM gaps WHERE week < ?", (_week(first_week),))
        yield db


def record(settings: Settings, surface: str, query: str, filters: dict | None, result_count: int) -> None:
    """Call only after an authorized Playbook search. Positive results leave no record."""
    if not settings.search_log_enabled or result_count != 0 or surface != "brain":
        return
    # Use the existing sanitizer with all kinds enabled and no local exemptions.
    clean = sanitize(query, SanitizerPolicy(extra_personal_domains=settings.sanitizer.extra_personal_domains))
    folded = "".join(c for c in unicodedata.normalize("NFKD", clean.text.casefold())
                     if not unicodedata.combining(c))
    if (any(clean.counts.values()) or _SENSITIVE.search(folded) or "@" in clean.text
            or not clean.text.strip() or len(clean.text) > 240
            or any(unicodedata.category(c).startswith("C") for c in clean.text)):
        return
    today = _today()
    if today - timedelta(days=today.weekday()) < today - timedelta(days=settings.search_log_retention_days):
        return
    try:
        with _db(settings) as db:
            db.execute("""INSERT INTO gaps VALUES (?,?,?,?,0,1)
                ON CONFLICT(week,surface,term,filters) DO UPDATE SET count=count+1""",
                       (_week(today), surface, clean.text.strip(), _filters(filters)))
    except (OSError, sqlite3.Error):
        logger.warning("search gap storage unavailable")


def search_gaps(settings: Settings, weeks: int = 8) -> dict:
    """The MCP caller must enforce the existing company admin rule before calling."""
    if not settings.search_log_enabled:
        return {"enabled": False}
    if not 1 <= weeks <= 53:
        raise IhoError(400, "invalid_weeks", "Choose 1 to 53 weeks, including the current ISO week.")
    if not _path(settings).exists():
        return {"enabled": True, "gaps": []}
    try:
        with _db(settings) as db:
            rows = db.execute("""SELECT week,surface,term,SUM(count) FROM gaps
                WHERE week >= ? GROUP BY week,surface,term ORDER BY week DESC,SUM(count) DESC,term""",
                              (_week(_today() - timedelta(weeks=weeks - 1)),)).fetchall()
        return {"enabled": True, "gaps": [dict(week=w, surface=s, term=t, count=n) for w, s, t, n in rows]}
    except (OSError, sqlite3.Error):
        raise IhoError(503, "search_log_unavailable", "Search gap storage unavailable.") from None
