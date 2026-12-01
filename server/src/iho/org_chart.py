"""The org chart: one table in the Playbook's wiki/org.md, the only source of who reports to whom.

Each person writes their own row (org_set_me: name, title, area, manager), usually during setup-brain.
A manager they name starts `pendente` and counts nowhere until that manager confirms it
(org_confirm_report) or an admin writes the row; only confirmed links give a manager the team view and
the items of their reports in the tracker. `c_level` (sees everything in the tracker, may publish the
Compass) is written only by admins, never by org_set_me. Everything else in the file is kept as is.

Rows an admin wrote before `manager_status` existed have no value there and count as confirmed: only an
admin could write the file then.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

ORG = "wiki/org.md"
COLUMNS = ("email", "name", "title", "area", "manager_email", "manager_status", "c_level")
PENDING = "pendente"
CONFIRMED = "confirmado"
_PENDING_VALUES = {"pendente", "pending"}
_TRUE = {"sim", "yes", "true", "x", "1"}
_EMAIL = re.compile(r"[^@\s|]+@[^@\s|]+\.[^@\s|]+")
MAX_FIELD = 120

TEMPLATE = """---
title: Organograma
---

# Organograma

Cada pessoa informa o próprio cargo, área e liderança no setup-brain (org_set_me). A liderança
informada fica `pendente` até quem lidera confirmar (org_confirm_report) ou um admin escrever a linha;
só vínculo confirmado dá ao gestor a visão do time no tracker. `c_level` só um admin escreve.

"""


@dataclass(frozen=True)
class Person:
    email: str
    name: str
    title: str
    area: str
    manager_email: str | None
    manager_confirmed: bool
    c_level: bool


def email(value) -> str | None:
    v = str(value or "").strip().lower()
    return v if _EMAIL.fullmatch(v) else None


def _cells(line: str) -> list[str] | None:
    s = line.strip()
    if not s.startswith("|"):
        return None
    return [c.strip() for c in s.strip("|").split("|")]


def _is_rule(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{1,}:?", c) for c in cells if c) and any(cells)


def _find(lines: list[str]) -> tuple[int, int, list[str]] | None:
    """(header line, first line after the table, header cells) of the org table, or None."""
    for i, line in enumerate(lines):
        cells = _cells(line)
        if cells and "email" in cells and "manager_email" in cells:
            end = i + 1
            while end < len(lines) and _cells(lines[end]) is not None:
                end += 1
            return i, end, cells
    return None


def _rows(lines: list[str], found) -> list[dict[str, str]]:
    start, end, header = found
    rows = []
    for line in lines[start + 1:end]:
        cells = _cells(line)
        if cells is None or _is_rule(cells) or len(cells) != len(header):
            continue
        rows.append(dict(zip(header, cells)))
    return rows


def people(data: bytes | None) -> list[Person]:
    """The valid rows: one per email (the first wins), manager links to oneself dropped."""
    if not data:
        return []
    lines = data.decode("utf-8", errors="replace").splitlines()
    found = _find(lines)
    if not found:
        return []
    out: dict[str, Person] = {}
    for row in _rows(lines, found):
        who = email(row.get("email"))
        if not who or who in out:
            continue
        manager = email(row.get("manager_email"))
        if manager == who:
            manager = None
        out[who] = Person(who, row.get("name", ""), row.get("title", ""), row.get("area", ""), manager,
                          manager is not None and row.get("manager_status", "").strip().lower() not in _PENDING_VALUES,
                          row.get("c_level", "").strip().lower() in _TRUE)
    return list(out.values())


def _clean(value: str | None) -> str:
    value = " ".join(str(value or "").split()).replace("|", "/")
    if len(value) > MAX_FIELD:
        raise ValueError(f"Each field has at most {MAX_FIELD} characters.")
    return value


def _render(data: bytes | None, rows: list[dict[str, str]]) -> bytes:
    text = data.decode("utf-8") if data else TEMPLATE
    lines = text.splitlines()
    found = _find(lines)
    header = list(COLUMNS)
    if found:
        header += [c for c in found[2] if c and c not in COLUMNS]  # columns an admin added stay
    table = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    table += ["| " + " | ".join(row.get(c, "") for c in header) + " |" for row in rows]
    if found:
        start, end, _ = found
        lines[start:end] = table
    else:
        lines += [""] * (bool(lines) and lines[-1].strip() != "") + table
    return ("\n".join(lines) + "\n").encode("utf-8")


def _all_rows(data: bytes | None) -> list[dict[str, str]]:
    if not data:
        return []
    lines = data.decode("utf-8").splitlines()
    found = _find(lines)
    return _rows(lines, found) if found else []


def set_me(data: bytes | None, me: str, *, name: str | None, title: str, area: str | None,
           manager_email: str | None) -> tuple[bytes, dict[str, str]]:
    """The caller's own row with name, title, area and manager. A new or changed manager starts
    pending; an unchanged one keeps its status. c_level and other columns are kept."""
    me = email(me)
    if not me:
        raise ValueError("Invalid caller email.")
    manager = None
    if manager_email not in (None, ""):
        manager = email(manager_email)
        if not manager:
            raise ValueError("manager_email must be an email address.")
        if manager == me:
            raise ValueError("A person cannot be their own manager.")
    rows = _all_rows(data)
    row = next((r for r in rows if email(r.get("email")) == me), None)
    if row is None:
        row = {"email": me}
        rows.append(row)
    if name is not None and _clean(name):
        row["name"] = _clean(name)
    row["title"] = _clean(title)
    if area is not None:
        row["area"] = _clean(area)
    if manager != email(row.get("manager_email")):
        row["manager_email"] = manager or ""
        row["manager_status"] = PENDING if manager else ""
    elif not manager:
        row["manager_status"] = ""
    rows.sort(key=lambda r: (r.get("email") or "").lower())
    return _render(data, rows), {c: row.get(c, "") for c in COLUMNS}


def confirm(data: bytes | None, manager: str, report: str, accept: bool) -> tuple[bytes, dict[str, str]]:
    """The named manager answers a pending link: accept confirms it, refuse clears the manager."""
    manager, report = email(manager), email(report)
    rows = _all_rows(data)
    row = next((r for r in rows if email(r.get("email")) == report), None)
    if not row or not manager or email(row.get("manager_email")) != manager:
        raise LookupError("This person did not name you as their manager.")
    if accept:
        row["manager_status"] = CONFIRMED
    else:
        row["manager_email"], row["manager_status"] = "", ""
    return _render(data, rows), {c: row.get(c, "") for c in COLUMNS}


def pending_for(data: bytes | None, manager: str) -> list[Person]:
    manager = email(manager)
    return [p for p in people(data) if p.manager_email == manager and not p.manager_confirmed]
