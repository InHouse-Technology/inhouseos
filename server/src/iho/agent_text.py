"""Text shown to the model only on an instance that has what it describes.

Two kinds of text are marked, each with its own pair of markers:

- `<!-- agents -->` ... `<!-- /agents -->`: personal agents, their runs, the scheduled routine that runs
  them and the arguments only they use. On with the Agents plan (IHO_PERSONAL_AGENTS) or registered
  agents; off on most instances, and on the connector a directory reviews.
- `<!-- apps -->` ... `<!-- /apps -->`: InHouseCloud apps reaching the connector (app sections of the
  daily brief, the app's `<app>__<tool>` tools, the app-section skill). On only with
  IHO_APPS_IN_CONNECTOR; the connector does not serve app tools today.

Skills, support docs, tool descriptions and the server instructions mark that text: a whole block, each
marker on a line of its own, or a piece of a line (which may run on into the next one). On, the markers
go and the text stays exactly as written; off, the marked text goes with them. Either way the markers
themselves never reach the model.
"""
from __future__ import annotations

import re
from functools import lru_cache

TAGS = ("agents", "apps")
OPEN, CLOSE = "<!-- agents -->", "<!-- /agents -->"


@lru_cache(maxsize=None)
def _patterns(tag: str) -> tuple[re.Pattern[str], ...]:
    if tag not in TAGS:
        raise ValueError(f"unknown marker tag {tag!r}")
    block = rf"^[ \t]*<!-- {tag} -->[ \t]*\n.*?^[ \t]*<!-- /{tag} -->[ \t]*(?:\n|\Z)"
    return (
        re.compile(rf"<!-- (/?){tag} -->"),  # any marker
        # A block between two blank lines goes with one of them, so no paragraph gap doubles.
        re.compile(r"(?:(?<=\n\n)|\A)" + block + r"\n", re.S | re.M),
        re.compile(block, re.S | re.M),
        re.compile(rf"<!-- {tag} -->.*?<!-- /{tag} -->", re.S),  # a piece of a line
        re.compile(rf"^[ \t]*<!-- /?{tag} -->[ \t]*(?:\n|\Z)", re.M),  # a marker alone on its line
    )


def marked_text(text: str, tag: str, on: bool, where: str = "text") -> str:
    """The text as the model sees it: with `tag` on, without its markers; off, without what they mark."""
    if f"{tag} -->" not in text:
        return text
    mark, paragraph, block, span, mark_line = _patterns(tag)
    depth = 0
    for m in mark.finditer(text):
        depth += -1 if m.group(1) else 1
        if depth not in (0, 1):
            break
    if depth:
        raise ValueError(f"{where}: unbalanced <!-- {tag} --> markers")
    if on:
        return mark.sub("", mark_line.sub("", text))
    return span.sub("", block.sub("", paragraph.sub("", text)))


def agents_text(text: str, on: bool, where: str = "text") -> str:
    """Text about agents: with agents on, without the markers; off, without what they mark."""
    return marked_text(text, "agents", on, where)


def apps_text(text: str, on: bool, where: str = "text") -> str:
    """Text about InHouseCloud apps on the connector: on, without the markers; off, without what they mark."""
    return marked_text(text, "apps", on, where)


def model_text(text: str, *, agents: bool, apps: bool, where: str = "text") -> str:
    """Both gates, apps first (an apps passage may hold agents text, and the other way round)."""
    return agents_text(apps_text(text, apps, where), agents, where)
