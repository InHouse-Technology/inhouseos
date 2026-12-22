"""The brains in the browser (/b): read-only pages of the Playbook (repo `company`) and of your
own second brain.

On with IHO_TRACKER_WEB, behind the same login and session as the tracker's screens (iho.tracker.web).

Who reads what, by construction: the URL names one of two brains, `company` or `me`, never a repository.
`me` is the second brain of the signed-in person, taken from the session. There is no address for another
person's second brain or an agent's brain, and admins get no exception. Brains.browse_files
runs the same access check as brain_read on top of that.

What is shown: the Playbook's Markdown wherever it lives (a Playbook may keep the iho layout in
wiki/ next to older folders at the root), and wiki/ of your own brain. A direct link to your own
session Markdown is the only raw/ page. Hidden files and other sources stay out of the viewer.
Markdown is rendered here with raw HTML off, and every link is rewritten to a page of the same brain,
kept as an external http(s)/mailto link or a path on this server, or dropped. The screens' CSP allows no
inline script. Nothing is written from the browser.

Download: ?baixar=1 gives the whole repository as .tar.gz, raw/ included, the same package and the same
access as brain_download_link: `me` for its owner, `company` only for admins (the button is not shown to
anyone else).

Paths inside this module are repository paths (wiki/projects/x.md); URLs are relative to the brain's base
(/b/me/projects/x.md for the own brain, /b/company/wiki/processes/x.md for the company's).
"""
from __future__ import annotations

import json
import logging
import posixpath
import re
import threading
from datetime import date
from collections import OrderedDict
from dataclasses import dataclass, field
from html import escape
from typing import TYPE_CHECKING
from urllib.parse import quote, unquote

from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from markdown_it.rules_inline import StateInline
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response
from starlette.routing import Route

from iho import __version__
from iho.actor import Actor
from iho.errors import IhoError
from iho.sessions import is_thread
from iho.snapshot import _superseded_pages, fold, text_of

if TYPE_CHECKING:
    from iho.brains import Brains
    from iho.config import Settings
    from iho.tracker.web import TrackerWeb

logger = logging.getLogger("iho.brain_web")

# The only two brains this view knows, and the folder each one shows. Anything else is a 404, whoever asks.
BASES = {"company": "", "me": "wiki/"}
BRAINS = tuple(BASES)
MAX_PAGE_BYTES = 2_000_000
MAX_QUERY = 200
MAX_SEARCH_RESULTS = 200
INDEX_CACHE = 16

RAW = "\0raw"  # a link into raw/: shown as text, never followed (no path can equal it)
WIKILINK = re.compile(r"\[\[([^\[\]\n]+?)\]\]")
MDLINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
DATED = re.compile(r"^\d{4}-")
HEADING = re.compile(r"^#\s+(.+?)\s*#*\s*$")
COMPASS = "wiki/compass.md"
PLAYBOOK_MISSING = "O Playbook ainda não foi criado ou não está disponível para você."
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
MAX_GRAPH_NODES = 600
GRAPH_COLORS = 7  # colors for the 7 biggest folders; the rest share an eighth, "outros"
# a project's state in the tracker, as the Compass cards show it: (label, css class)
PROJECT_TAGS = {"done": ("Concluído", "done"), "paused": ("Pausado", "paused"), "on_track": ("No prazo", "ok"),
                "at_risk": ("Em risco", "risk"), "blocked": ("Travado", "blocked")}
WEIGHTS = {3: "o que a empresa precisa que aconteça neste período", 2: "importante, não urgente", 1: "manutenção"}


def shown(path: str, base: str) -> bool:
    """A file this view may show for a brain whose base is `base`: Markdown, outside raw/, nothing hidden."""
    parts = path.split("/")
    return (path.startswith(base) and path.endswith(".md") and parts[0] != "raw"
            and not any(p.startswith(".") for p in parts))


# ---------------------------------------------------------------- paths and links
def _norm(path: str) -> str | None:
    """A repository path with . and .. folded ('' is the root); None when it climbs out of the brain."""
    if path.startswith("/"):
        return None
    out = posixpath.normpath(path) if path else "."
    if out == ".":
        return ""
    if out == ".." or out.startswith("../"):
        return None
    return out


def _folders(pages: set[str], root: str) -> set[str]:
    out = {root}
    for p in pages:
        parts = p.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            out.add("/".join(parts[:i]))
    return out


@dataclass
class BrainIndex:
    base: str                                   # "" (the whole repository) or "wiki/"
    pages: dict[str, str | None]                # repository path → text (None: not UTF-8)
    names: set[str]
    titles: dict[str, str]
    folders: set[str]                           # repository folders with pages, and the root
    backlinks: dict[str, list[str]] = field(default_factory=dict)
    superseded: set[str] = field(default_factory=set)
    adjacency: dict[str, set[str]] = field(default_factory=dict)  # links either way, for the graph

    @property
    def root(self) -> str:
        return self.base.rstrip("/")

    def rel(self, path: str) -> str:
        """The part of a repository path that goes in the URL."""
        return "" if path == self.root else path[len(self.base):]


def url_of(brain: str, index: BrainIndex, path: str) -> str:
    rel = index.rel(path)
    folder = path in index.folders and rel
    return f"/b/{brain}/" + quote(rel, safe="/") + ("/" if folder else "")


def resolve_wikilink(target: str, here: str, index: BrainIndex) -> str | None:
    """[[target]] from the page `here` → a repository path, RAW, or None (broken).

    Tried from the brain root ([[raw/...]], [[wiki/processes/x]], [[pessoas/x]]), from wiki/ (a second
    brain's [[projects/x]]) and from the page's own folder."""
    t = target.split("|", 1)[0].split("#", 1)[0].strip().strip("/")
    if not t:
        return None
    if t == "raw" or t.startswith("raw/"):
        return RAW
    for cand in (t, "wiki/" + t, posixpath.join(posixpath.dirname(here), t)):
        c = _norm(cand)
        if not c:
            continue
        for x in (c, c + ".md"):
            if x in index.names:
                return x
    return None


def resolve_href(href: str, here: str, index: BrainIndex) -> str | None:
    """A relative Markdown link from the page `here` → a repository page or folder, RAW, or None."""
    path = unquote(href.split("#", 1)[0].split("?", 1)[0])
    if not path:
        return None
    joined = _norm(posixpath.join(posixpath.dirname(here), path))
    if joined is None:
        return None
    if joined == "raw" or joined.startswith("raw/"):
        return RAW
    if joined in index.names or joined in index.folders:
        return joined
    if joined + ".md" in index.names:
        return joined + ".md"
    return None


def split_frontmatter(text: str) -> tuple[list[str], str]:
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, min(len(lines), 200)):
            if lines[i].strip() == "---":
                return lines[1:i], "\n".join(lines[i + 1:])
    return [], text


def frontmatter_fields(lines: list[str]) -> list[tuple[str, list[str]]]:
    """Top-level `key: value` and `- item` lines, as text. Not a YAML loader: nothing is evaluated."""
    fields: list[tuple[str, list[str]]] = []
    for line in lines[:60]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m:
            fields.append((m.group(1), [m.group(2)] if m.group(2) else []))
        elif fields and (item := re.match(r"^\s+-\s+(.*)$", line)):
            fields[-1][1].append(item.group(1))
    return fields


def title_of(path: str, text: str | None) -> str:
    if text is not None:
        fm, body = split_frontmatter(text)
        for key, values in frontmatter_fields(fm):
            if key == "title" and values:
                return values[0].strip().strip("\"'")
        in_code = False
        for line in body.split("\n")[:80]:
            if line.startswith("```") or line.startswith("~~~"):
                in_code = not in_code
            elif not in_code and (m := HEADING.match(line)):
                return m.group(1)
    stem = posixpath.basename(path)
    return stem[:-3] if stem.endswith(".md") else stem


def snippet(line: str, here: str, index: BrainIndex) -> str:
    """A search hit as plain text: links become their label or the page's title, raw/ links "fonte"."""
    def wikilink(m: re.Match) -> str:
        target, bar, label = m.group(1).partition("|")
        if bar:
            return label.strip()
        rel = resolve_wikilink(target, here, index)
        if rel == RAW:
            return "fonte"
        return index.titles.get(rel, target.strip()) if rel else target.strip()

    text = WIKILINK.sub(wikilink, line)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}(?:#{1,6}|[-*+]|>)\s+", "", text)
    text = re.sub(r"\*\*|__|`", "", text)
    return text.strip()


def _cells(line: str) -> list[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") else inner
    return [c.strip() for c in re.split(r"(?<!\\)\|", inner)]


def parse_direction(body: str) -> tuple[list[dict[str, str]], int, int] | None:
    """The Compass's direction table (Peso/Weight, Projeto/Project, Slug, Dono/Owner, Por que agora/Why now):
    its rows and the line span it takes in `body`. None when there is no such table."""
    lines = body.split("\n")
    for i in range(len(lines) - 1):
        if not lines[i].lstrip().startswith("|") or not re.fullmatch(r"\s*\|?[\s:|-]+\|?\s*", lines[i + 1]):
            continue
        cols: dict[str, int] = {}
        for n, name in enumerate(fold(c).lower() for c in _cells(lines[i])):
            key = ("weight" if name.startswith(("peso", "weight")) else
                   "project" if name.startswith(("projeto", "project")) else
                   "slug" if "slug" in name else
                   "owner" if name.startswith(("dono", "owner", "responsavel")) else
                   "why" if name.startswith(("por que", "why")) else None)
            if key and key not in cols:
                cols[key] = n
        if "weight" not in cols or "project" not in cols:
            continue
        rows, end = [], i + 2
        while end < len(lines) and lines[end].lstrip().startswith("|"):
            cells = _cells(lines[end])
            row = {k: cells[n] if n < len(cells) else "" for k, n in cols.items()}
            if row["project"]:
                rows.append(row)
            end += 1
        return rows, i, end
    return None


# ---------------------------------------------------------------- index of one brain at one commit
def build_index(files: dict[str, bytes], base: str) -> BrainIndex:
    pages = {p: text_of(d) for p, d in files.items() if shown(p, base)}
    names = set(pages)
    index = BrainIndex(base=base, pages=pages, names=names, titles={p: title_of(p, t) for p, t in pages.items()},
                       folders=_folders(names, base.rstrip("/")))
    links: dict[str, set[str]] = {}
    for source, text in pages.items():
        if text is None:
            continue
        targets = {resolve_wikilink(m.group(1), source, index) for m in WIKILINK.finditer(text)}
        for m in MDLINK.finditer(text):
            href = m.group(1)
            if not SCHEME.match(href) and not href.startswith(("#", "/")):
                targets.add(resolve_href(href, source, index))
        for t in targets:
            if t and t != RAW and t != source and t in names:
                links.setdefault(t, set()).add(source)
    index.backlinks = {t: sorted(s, reverse=True) for t, s in links.items()}
    for target, sources in links.items():
        for source in sources:
            index.adjacency.setdefault(target, set()).add(source)
            index.adjacency.setdefault(source, set()).add(target)
    index.superseded = _superseded_pages({p: files[p] for p in pages})
    return index


def subfolders(index: BrainIndex, folder: str) -> list[str]:
    return sorted(f for f in index.folders if f != folder and posixpath.dirname(f) == folder)


def folder_pages(index: BrainIndex, folder: str) -> list[str]:
    """The pages directly in `folder`: index.md first, then by name (newest first when most are dated)."""
    pages = [p for p in index.pages if posixpath.dirname(p) == folder]
    dated = sum(1 for p in pages if DATED.match(posixpath.basename(p)))
    pages.sort(reverse=dated > len(pages) / 2)
    first = posixpath.join(folder, "index.md")
    if first in pages:
        pages.remove(first)
        pages.insert(0, first)
    return pages


def project_tag(state: tuple[str, str | None] | None) -> tuple[str, str]:
    """(label, class) for a Compass card from (status, last farol) in the tracker; None: not in the tracker."""
    if state is None:
        return "Fora do tracker", "none"
    status, farol = state
    if status == "done" or farol == "done":
        return PROJECT_TAGS["done"]
    if status == "paused":
        return PROJECT_TAGS["paused"]
    return PROJECT_TAGS.get(farol or "", ("Sem update", "none"))


def tracker_states(slugs: list[str]) -> dict[str, tuple[str, str | None]]:
    """slug → (status, farol of the last update) for the tracker projects among `slugs`. Every signed-in
    person already lists these (GET /api/projects); a tracker that cannot be read gives no tags."""
    from iho.tracker.db import SessionLocal
    from iho.tracker.models import Project
    from iho.tracker.project_updates import latest_updates
    if not slugs:
        return {}
    db = SessionLocal()
    try:
        rows = db.query(Project).filter(Project.slug.in_(slugs)).all()
        latest = latest_updates(db, [p.id for p in rows])
        return {p.slug: (p.status, latest[p.id].farol if p.id in latest else None) for p in rows}
    except Exception:  # noqa: BLE001 - the Compass still renders without the tracker
        logger.warning("compass: tracker states unavailable", exc_info=True)
        return {}
    finally:
        db.close()


def graph_group(index: BrainIndex, path: str) -> str:
    """The folder a node is colored by: the first folder under the base (wiki/<folder> in a company
    brain's wiki/), '' for pages at the root."""
    parts = index.rel(path).split("/")
    if len(parts) == 1:
        return ""
    if parts[0] == "wiki" and len(parts) > 2:
        return "wiki/" + parts[1]
    return parts[0]


def graph_data(brain: str, index: BrainIndex, focus: str | None = None, depth: int = 1) -> dict:
    """Nodes and links for the graph view: the pages within `depth` links of `focus`, or, without a
    focus, every page with at least one link (pages without links are only counted)."""
    adj = index.adjacency
    if focus is not None:
        nodes, frontier = {focus}, {focus}
        for _ in range(max(1, min(depth, 2))):
            frontier = {n for f in frontier for n in adj.get(f, ())} - nodes
            nodes |= frontier
    else:
        nodes = {p for p in index.pages if adj.get(p)}
    truncated = len(nodes) > MAX_GRAPH_NODES
    if truncated:  # the best-linked pages stay, and the focus always does
        ranked = sorted(nodes, key=lambda p: (p != focus, -len(adj.get(p, ())), p))
        nodes = set(ranked[:MAX_GRAPH_NODES])
    order = sorted(nodes, key=lambda p: (p != focus, -len(adj.get(p, set()) & nodes), p))
    position = {p: i for i, p in enumerate(order)}
    # a folder keeps its color in every view: the ranking is over the whole brain's linked pages
    sizes: dict[str, int] = {}
    for p in index.pages:
        if adj.get(p) or p == focus:
            sizes[graph_group(index, p)] = sizes.get(graph_group(index, p), 0) + 1
    color = {g: min(i, GRAPH_COLORS) for i, g in enumerate(sorted(sizes, key=lambda g: (-sizes[g], g)))}
    counts: dict[str, int] = {}
    for p in order:
        counts[graph_group(index, p)] = counts.get(graph_group(index, p), 0) + 1
    ranked_groups = sorted(counts, key=lambda g: (color[g], -counts[g], g))
    edges = sorted({tuple(sorted((position[a], position[b]))) for a in order for b in adj.get(a, ()) if b in nodes})
    return {
        "nodes": [{"id": index.rel(p), "title": index.titles[p], "url": url_of(brain, index, p),
                   "group": graph_group(index, p), "c": color[graph_group(index, p)],
                   "deg": len(adj.get(p, set()) & nodes), "focus": p == focus} for p in order],
        "edges": [list(e) for e in edges],
        "groups": [{"name": g, "c": color[g], "count": counts[g]} for g in ranked_groups],
        "orphans": 0 if focus is not None else sum(1 for p in index.pages if not adj.get(p)),
        "truncated": truncated,
    }


# ---------------------------------------------------------------- Markdown
def _wikilink_rule(state: StateInline, silent: bool) -> bool:
    src, pos = state.src, state.pos
    if not src.startswith("[[", pos):
        return False
    end = src.find("]]", pos + 2)
    inner = src[pos + 2:end] if end != -1 else ""
    if not inner.strip() or "\n" in inner or "[" in inner or "]" in inner:
        return False
    if not silent:
        token = state.push("wikilink", "", 0)
        token.meta = {"target": inner}
    state.pos = end + 2
    return True


def _render_wikilink(self, tokens, idx, options, env) -> str:
    inner = tokens[idx].meta["target"]
    target, bar, label = inner.partition("|")
    label = (label or target).strip()
    fragment = target.partition("#")[2].strip()
    ctx: _Context = env["ctx"]
    path = resolve_wikilink(target, ctx.here, ctx.index)
    if path == RAW:  # the source's own path stays out of the page unless the author named the link
        return f'<span class="evidence" title="Fonte em raw/: não aparece aqui">{escape(label if bar else "fonte")}</span>'
    if path is None:
        return f'<span class="missing" title="Página não encontrada">{escape(label)}</span>'
    anchor = f"#{quote(fragment)}" if fragment else ""
    text = label if bar else ctx.index.titles.get(path, label)  # unnamed: the page's own title
    return f'<a href="{escape(url_of(ctx.brain, ctx.index, path))}{anchor}">{escape(text)}</a>'


def _render_image(self, tokens, idx, options, env) -> str:
    alt = self.renderInlineAsText(tokens[idx].children or [], options, env)
    return f'<span class="evidence">[imagem{": " + escape(alt) if alt else ""}]</span>'


def _rewrite_links(state: StateCore) -> None:
    ctx: _Context = state.env["ctx"]
    for block in state.tokens:
        for token in block.children or ():
            if token.type != "link_open":
                continue
            href = str(token.attrs.get("href", ""))
            if href.startswith("#") or (href.startswith("/") and not href.startswith("//")):
                continue  # an anchor, or a path on this server (/ol/12, /p/x): its own screen checks access
            if SCHEME.match(href) or href.startswith("//"):
                if href.lower().startswith(("http://", "https://", "mailto:")):
                    token.attrs["rel"] = "noopener noreferrer"
                    token.attrs["target"] = "_blank"
                else:
                    token.attrs.pop("href", None)
                continue
            path = resolve_href(href, ctx.here, ctx.index)  # only a shown page or folder, RAW or None
            if path is None or path == RAW:
                token.attrs.pop("href", None)
                token.attrs["class"] = "evidence" if path == RAW else "missing"
                continue
            fragment = href.partition("#")[2]
            token.attrs["href"] = url_of(ctx.brain, ctx.index, path) + (f"#{fragment}" if fragment else "")


@dataclass
class _Context:
    brain: str
    here: str
    index: BrainIndex


def markdown() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": False})
    md.enable(["table", "strikethrough"])
    md.inline.ruler.before("link", "wikilink", _wikilink_rule)
    md.core.ruler.push("brain_links", _rewrite_links)
    md.add_render_rule("wikilink", _render_wikilink)
    md.add_render_rule("image", _render_image)
    return md


# ---------------------------------------------------------------- screens
def _clean(path: str) -> str | None:
    """The path from the URL, relative to the brain's base; a trailing / marks a folder. None if malformed."""
    folder = path.endswith("/")
    p = path.strip("/")
    if not p:
        return ""
    parts = p.split("/")
    if any(x in ("", ".", "..") or x.startswith(".") or "\\" in x for x in parts):
        return None
    return p + ("/" if folder else "")


class BrainWeb:
    """GET /b, /b/company/..., /b/me/...: read-only, signed in through TrackerWeb's session."""

    def __init__(self, settings: Settings, web: TrackerWeb, brains: Brains):
        from iho.tracker.web import HEADERS
        self.s, self.web, self.brains = settings, web, brains
        self.headers = HEADERS
        self.md = markdown()
        self._cache: OrderedDict[tuple[str, str | None, str], BrainIndex] = OrderedDict()
        self._lock = threading.Lock()

    def routes(self) -> list[Route]:
        return [
            Route("/compass", self.compass, methods=["GET"]),
            Route("/b", self.root, methods=["GET"]),
            Route("/b/{brain}", self.brain_root, methods=["GET"]),
            Route("/b/{brain}/{path:path}", self.page, methods=["GET"]),
        ]

    # ------------------------------------------------------------ plumbing
    def _index(self, repo: str, head: str | None, base: str, files: dict[str, bytes]) -> BrainIndex:
        key = (repo, head, base)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        index = build_index(files, base)
        with self._lock:
            self._cache[key] = index
            while len(self._cache) > INDEX_CACHE:
                self._cache.popitem(last=False)
        return index

    def _gate(self, request: Request) -> Response | str:
        if (moved := self.web._other_host(request)) is not None:
            return moved
        email = self.web.email_of(request)
        if email is None:
            return self.web._to_login(request)
        return email

    async def root(self, request: Request) -> Response:
        gate = self._gate(request)
        return gate if isinstance(gate, Response) else RedirectResponse("/b/company/", status_code=302)

    async def brain_root(self, request: Request) -> Response:
        gate = self._gate(request)
        if isinstance(gate, Response):
            return gate
        brain = request.path_params["brain"]
        if brain not in BRAINS:
            return self._unknown(gate)
        return RedirectResponse(f"/b/{brain}/", status_code=302)

    def _unknown(self, email: str) -> Response:
        return self._shell(email=email, brain="company", title="Não encontrado", status=404,
                           body=_notice("Este brain não existe aqui."))

    async def page(self, request: Request) -> Response:
        gate = self._gate(request)
        if isinstance(gate, Response):
            return gate
        email, brain = gate, request.path_params["brain"]
        actor = Actor(email=email, client_id="web")
        if brain not in BRAINS or actor.is_agent:
            return self._unknown(email)
        if "baixar" in request.query_params:
            return self._download(actor, email, brain)
        rel = _clean(request.path_params["path"])
        base = BASES[brain]
        try:
            if brain == "me" and rel and is_thread(rel):
                # A direct, owner-only page. Keep raw/ out of the wiki tree, search and graph.
                repo = self.brains._existing(actor)
                _, files = self.brains._snapshot(repo)
                if rel not in files:
                    return self._not_found(email, brain)
                text = text_of(files[rel])
                title = title_of(rel, text)
                single = BrainIndex(base="", pages={rel: text}, names={rel}, titles={rel: title}, folders=set())
                body = self._body(brain, rel, single, meta=True)
                return self._shell(email=email, brain=brain, title=title, body=f'<article class="page">{body}</article>')
            repo, head, files = self.brains.browse_files(actor, None if brain == "me" else "company", prefix=base)
        except IhoError as exc:
            if exc.code == "brain_missing":
                text = "Seu second brain ainda não existe. Peça ao Claude para rodar o setup-brain."
            elif brain == "company":
                text = PLAYBOOK_MISSING
            else:
                text = "Seu second brain não está disponível."
            return self._shell(email=email, brain=brain, title=self._label(brain), status=404, body=_notice(text))
        index = self._index(repo, head, base, files)

        q = request.query_params.get("q", "").strip()[:MAX_QUERY]
        if q:
            return self._search(actor, email, brain, q, index)
        if rel is None:
            return self._not_found(email, brain, index)
        path = base + rel.rstrip("/") if rel else index.root
        if "grafo" in request.query_params:
            if path in index.pages:
                depth = 2 if request.query_params.get("niveis") == "2" else 1
                return self._graph(email, brain, index, path, depth)
            if path in index.folders:
                return self._graph(email, brain, index, None, 1)
            return self._not_found(email, brain, index)
        if rel == "" or rel.endswith("/"):
            if path not in index.folders:
                return self._not_found(email, brain, index)
            return self._folder(email, brain, path, index)
        if path in index.pages:
            return self._page(email, brain, path, index)
        if path + ".md" in index.pages or path in index.folders:
            return RedirectResponse(url_of(brain, index, path + ".md" if path + ".md" in index.pages else path),
                                    status_code=302)
        return self._not_found(email, brain, index)

    async def compass(self, request: Request) -> Response:
        gate = self._gate(request)
        if isinstance(gate, Response):
            return gate
        actor = Actor(email=gate, client_id="web")
        if actor.is_agent:
            return self._unknown(gate)
        try:
            repo, head, files = self.brains.browse_files(actor, "company", prefix="")
        except IhoError:
            return self._shell(email=gate, brain="company", page="compass", title="Compass", status=404,
                               body=_notice(PLAYBOOK_MISSING))
        index = self._index(repo, head, "", files)
        text = index.pages.get(COMPASS)
        if text is None:
            return self._shell(email=gate, brain="company", page="compass", title="Compass", status=404,
                               body=_notice("O Compass ainda não foi publicado. Um admin publica pelo setup-os no Claude."))
        return self._compass(gate, index, text)

    def _download(self, actor: Actor, email: str, brain: str) -> Response:
        """The whole brain as .tar.gz, raw/ included: the same package brain_download_link gives, for the
        same people (`me` for its owner, the Playbook only for admins)."""
        prefix = "company-brain" if brain == "company" else "second-brain"
        try:
            data = self.brains.archive(actor, None if brain == "me" else "company", prefix=prefix)
        except IhoError as exc:
            text = {"brain_missing": "Seu second brain ainda não existe. Peça ao Claude para rodar o setup-brain.",
                    "brain_empty": ("O Playbook" if brain == "company" else "Seu second brain")
                    + " ainda não tem nenhum arquivo para baixar.",
                    "admin_only": "Só admins baixam o Playbook inteiro. As páginas continuam aqui para leitura."}.get(
                exc.code, PLAYBOOK_MISSING if brain == "company" else "Seu second brain não está disponível.")
            return self._shell(email=email, brain=brain, title="Baixar", status=exc.status, body=_notice(text))
        who = self.s.company_name if brain == "company" else email.split("@", 1)[0]
        slug = re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-")
        filename = "-".join(x for x in (prefix, slug, date.today().isoformat()) if x) + ".tar.gz"
        logger.info("web=download actor=%s brain=%s bytes=%d", email, brain, len(data))
        return Response(data, media_type="application/gzip",
                        headers={**self.headers, "Cache-Control": "no-store",
                                 "Content-Disposition": f'attachment; filename="{filename}"'})

    def _compass(self, email: str, index: BrainIndex, text: str) -> Response:
        fm, body = split_frontmatter(text[:MAX_PAGE_BYTES])
        meta = {k: (v[0] if v else "").strip().strip("\"'") for k, v in frontmatter_fields(fm)}
        env = {"ctx": _Context("company", COMPASS, index)}
        inline = lambda value: self.md.renderInline(value, env)  # noqa: E731

        chips = []
        if meta.get("version"):
            chips.append(f'<span class="chip">versão {escape(meta["version"])}</span>')
        try:
            end = date.fromisoformat(meta.get("period_end", ""))
        except ValueError:
            end = None
        if end is not None:
            days = (end - date.today()).days
            if days >= 0:
                left = "último dia" if days == 0 else f'falta{"m" if days > 1 else ""} {days} dia{"s" if days > 1 else ""}'
                chips.append(f'<span class="chip ok">vale até {end:%d/%m/%Y} · {left}</span>')
            else:
                chips.append(f'<span class="chip late">venceu em {end:%d/%m/%Y}: renovar pelo /compass</span>')
        for key, label in (("owner", "dono"), ("maintainer", "mantido por"), ("updated", "atualizado em")):
            if meta.get(key):
                chips.append(f'<span class="chip">{label} {escape(meta[key])}</span>')
        chips.append(f'<a class="chip link" href="{escape(url_of("company", index, COMPASS))}">ver o arquivo</a>')
        title = meta.get("title") or index.titles[COMPASS]
        # the document's own H1 is the screen's title: it is not repeated in the document below
        body = re.sub(r"\A\s*#\s+[^\n]*\n", "", body, count=1)
        head = (f'<header class="compass-head"><h1>{escape(title)}</h1>'
                f'<div class="chips">{"".join(chips)}</div></header>')

        parsed = parse_direction(body)
        weights = ""
        if parsed is not None:
            rows, first, last = parsed
            lines = body.split("\n")
            body = "\n".join(lines[:first] + ["_A tabela de prioridades está nas colunas acima._"] + lines[last:])
            groups: dict[int, list[dict[str, str]]] = {3: [], 2: [], 1: []}
            for row in rows:
                digits = re.sub(r"\D", "", row["weight"])
                groups.get(int(digits) if digits else 1, groups[1]).append(row)
            slug_of = lambda row: row.get("slug", "").strip("` ")  # noqa: E731
            states = tracker_states([slug_of(r) for r in rows if SLUG.match(slug_of(r))])
            columns = []
            for w, rows_w in groups.items():
                cards, done = [], 0
                for row in rows_w:
                    slug = slug_of(row)
                    known = SLUG.match(slug) is not None and slug in states
                    label, kind = project_tag(states.get(slug) if SLUG.match(slug) else None)
                    where = (f'<a href="/p/{escape(slug)}">{escape(slug)}</a>' if known
                             else inline(row.get("slug", "")))
                    owner = inline(row.get("owner", ""))
                    foot = " · ".join(x for x in (owner, where) if x)
                    why = inline(row.get("why", ""))
                    done += kind == "done"
                    cards.append((kind == "done", f'<article class="proj{" is-done" if kind == "done" else ""}">'
                                  f'<div class="proj-top"><h3>{inline(row["project"])}</h3>'
                                  f'<span class="tag {kind}">{label}</span></div>'
                                  + (f'<p class="why">{why}</p>' if why else "")
                                  + (f'<p class="proj-meta">{foot}</p>' if foot else "") + "</article>"))
                cards.sort(key=lambda c: c[0])  # finished projects go to the end of their column
                tally = f"{len(rows_w)}" + (f' · {done} concluído{"s" if done > 1 else ""}' if done else "")
                columns.append(f'<section class="weight w{w}"><h2><span class="badge">Peso {w}</span>'
                               f'<span class="count">{tally}</span></h2><p class="what">{WEIGHTS[w]}</p>'
                               + ("".join(c for _, c in cards) or '<p class="muted">Nada neste peso.</p>')
                               + "</section>")
            weights = f'<div class="weights">{"".join(columns)}</div>'
        doc = f'<article class="page compass-doc"><div class="md">{self.md.render(body, env)}</div></article>'
        foot = '<p class="muted compass-note">Só leitura. Para mudar a direção, rode /compass no Claude.</p>'
        return self._shell(email=email, brain="company", page="compass", title=title,
                           body=head + weights + doc + foot)

    # ------------------------------------------------------------ views
    def _crumbs(self, brain: str, index: BrainIndex, path: str) -> str:
        parts = [p for p in index.rel(path).split("/") if p]
        out = [f'<a href="/b/{brain}/">{escape(self._label(brain))}</a>']
        for i, part in enumerate(parts):
            if i == len(parts) - 1 and path in index.pages:
                out.append(f"<span>{escape(part)}</span>")
            else:
                folder = index.base + "/".join(parts[:i + 1])
                out.append(f'<a href="{escape(url_of(brain, index, folder))}">{escape(part)}</a>')
        return '<nav class="crumbs" aria-label="Caminho">' + '<span class="sep">/</span>'.join(out) + "</nav>"

    def _body(self, brain: str, path: str, index: BrainIndex, *, meta: bool) -> str:
        text = index.pages[path]
        if text is None:
            return _notice("Este arquivo não é texto.")
        fm, md_body = split_frontmatter(text[:MAX_PAGE_BYTES])
        env = {"ctx": _Context(brain, path, index)}
        head = ""
        if meta and (fields := frontmatter_fields(fm)):
            rows = "".join(f"<dt>{escape(k)}</dt><dd>{', '.join(self.md.renderInline(v, env) for v in vs) or '—'}</dd>"
                           for k, vs in fields)
            head = f'<dl class="fm">{rows}</dl>'
        cut = ('<p class="banner">Página grande demais: mostrando só o começo.</p>'
               if len(text) > MAX_PAGE_BYTES else "")
        return f'{head}<div class="md">{self.md.render(md_body, env)}</div>{cut}'

    def _page(self, email: str, brain: str, path: str, index: BrainIndex) -> Response:
        banner = ('<p class="banner">Esta página foi substituída por uma mais nova. A busca não a mostra.</p>'
                  if path in index.superseded else "")
        if brain == "company" and path == COMPASS:
            banner += '<p class="banner info">Este é o Compass. <a href="/compass">Ver as prioridades do período</a>.</p>'

        refs = index.backlinks.get(path, [])
        side = ("<ul>" + "".join(
            f'<li><a href="{escape(url_of(brain, index, s))}">{escape(index.titles[s])}</a>'
            f'<span class="path">{escape(index.rel(s))}</span></li>' for s in refs) + "</ul>") if refs else \
            '<p class="muted">Nenhuma página aponta para esta.</p>'
        html = (f'{self._crumbs(brain, index, path)}<div class="brain-grid"><article class="page">{banner}'
                f'{self._body(brain, path, index, meta=True)}</article>'
                f'<aside class="side"><h2>Citada em</h2>{side}</aside></div>')
        return self._shell(email=email, brain=brain, title=index.titles[path], body=html, tree=(index, path, "read"))

    def _folder(self, email: str, brain: str, folder: str, index: BrainIndex) -> Response:
        folders = subfolders(index, folder)
        pages = folder_pages(index, folder)
        index_page = posixpath.join(folder, "index.md")
        counts = {f: sum(1 for p in index.pages if p.startswith(f + "/")) for f in folders}
        items = [f'<li class="folder"><a href="{escape(url_of(brain, index, f))}">{escape(posixpath.basename(f))}/</a>'
                 f'<span class="path">{counts[f]} página{"s" if counts[f] != 1 else ""}</span></li>'
                 for f in folders]
        for p in pages:
            old = ' class="old"' if p in index.superseded else ""
            items.append(f'<li{old}><a href="{escape(url_of(brain, index, p))}">{escape(index.titles[p])}</a>'
                         f'<span class="path">{escape(posixpath.basename(p))}'
                         f'{" · substituída" if old else ""}</span></li>')
        intro = (f'<article class="page">{self._body(brain, index_page, index, meta=False)}</article>'
                 if index_page in index.pages else "")
        listing = f'<ul class="entries">{"".join(items)}</ul>' if items else '<p class="muted">Nada aqui ainda.</p>'
        title = posixpath.basename(index.rel(folder)) or self._label(brain)
        html = (f'{self._crumbs(brain, index, folder)}{intro}'
                f'<section class="listing"><h2>{escape(title)}</h2>{listing}</section>')
        return self._shell(email=email, brain=brain, title=title, body=html, tree=(index, folder, "read"))

    def _graph(self, email: str, brain: str, index: BrainIndex, focus: str | None, depth: int) -> Response:
        data = graph_data(brain, index, focus, depth)
        nodes, edges = data["nodes"], data["edges"]
        if focus is not None:
            here = url_of(brain, index, focus)
            current = ' aria-current="page"'
            levels = "".join(
                f'<a href="{escape(here)}?grafo=1{"&amp;niveis=2" if d == 2 else ""}"{current if d == depth else ""}>'
                f'{label}</a>' for d, label in ((1, "1 nível"), (2, "2 níveis")))
            title = f"Grafo: {index.titles[focus]}"
            controls = (f'<nav class="seg graph-levels" aria-label="Níveis">{levels}</nav>'
                        f'<a href="/b/{brain}/?grafo=1">Grafo {self._of(brain)} inteiro</a>')
            crumbs = self._crumbs(brain, index, focus)
        else:
            title = f"Grafo: {self._label(brain)}"
            orphans = data["orphans"]
            controls = (f'<span class="muted">{len(nodes)} páginas, {len(edges)} ligações'
                        + (f'; {orphans} sem ligação ficaram de fora' if orphans else "") + "</span>")
            crumbs = self._crumbs(brain, index, index.root)
        if data["truncated"]:
            controls += f'<span class="muted">mostrando as {MAX_GRAPH_NODES} páginas com mais ligações</span>'
        legend = "".join(f'<li><span class="dot c{g["c"]}"></span>{escape(g["name"] or "raiz")} '
                         f'<span class="muted">{g["count"]}</span></li>'
                         for g in data["groups"] if g["c"] < GRAPH_COLORS)
        if any(g["c"] == GRAPH_COLORS for g in data["groups"]):
            legend += f'<li><span class="dot c{GRAPH_COLORS}"></span>outros</li>'
        if len(nodes) < 2:
            box = _notice("Esta página ainda não tem ligações com outras." if focus else
                          "Nenhuma página tem ligações com outras ainda.")
        else:
            payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
            plain = "".join(f'<li><a href="{escape(n["url"])}">{escape(n["title"])}</a></li>' for n in nodes)
            box = (f'<div class="graph-box"><svg id="graph" class="graph" role="img" '
                   f'aria-label="{escape(title)}"></svg>'
                   '<div class="graph-tools"><button type="button" data-zoom="in" aria-label="Aproximar">+</button>'
                   '<button type="button" data-zoom="out" aria-label="Afastar">−</button>'
                   '<button type="button" data-zoom="fit">Centralizar</button></div></div>'
                   '<p class="muted graph-hint">Arraste o fundo para mover, use a rolagem ou os botões para '
                   'aproximar. Passe o mouse para ver as ligações; clique para abrir a página.</p>'
                   f'<script type="application/json" id="graph-data">{payload}</script>'
                   f'<noscript><ul class="entries">{plain}</ul></noscript>')
        html = (f'{crumbs}<section class="listing graph-view"><div class="listing-head"><h2>{escape(title)}</h2>'
                f'<div class="graph-controls">{controls}</div></div>'
                f'<ul class="legend">{legend}</ul>{box}</section>')
        return self._shell(email=email, brain=brain, title=title, body=html, tree=(index, focus or index.root, "graph"),
                           scripts=("brain-graph.js",))

    def _search(self, actor: Actor, email: str, brain: str, q: str, index: BrainIndex) -> Response:
        try:
            found = self.brains.search(actor, q, prefix=index.base or None, regex=False, case_sensitive=False,
                                       context=0, max_results=MAX_SEARCH_RESULTS, files_only=False,
                                       brain=None if brain == "me" else "company")
        except IhoError as exc:
            return self._shell(email=email, brain=brain, title="Busca", q=q, status=400, body=_notice(exc.message))
        grouped: OrderedDict[str, list[str]] = OrderedDict()
        for m in found["matches"]:
            path = m["path"]
            if path in index.names:  # raw/, hidden and non-Markdown files never show
                lines = grouped.setdefault(path, [])
                text = snippet(m["text"], path, index)
                if text and text != index.titles[path]:
                    lines.append(text)
        items = "".join(
            f'<li><a href="{escape(url_of(brain, index, path))}">{escape(index.titles[path])}</a>'
            f'<span class="path">{escape(index.rel(path))}</span>'
            + "".join(f'<p class="hit">{escape(line)}</p>' for line in lines[:3]) + "</li>"
            for path, lines in grouped.items())
        more = '<p class="muted">Há mais resultados: refine a busca.</p>' if found.get("truncated") else ""
        body = (f'<section class="listing"><h2>Busca: {escape(q)}</h2>'
                + (f'<ul class="entries results">{items}</ul>{more}' if items else
                   '<p class="muted">Nada encontrado. A busca é literal: tente outra palavra.</p>')
                + "</section>")
        return self._shell(email=email, brain=brain, title=f"Busca: {q}", q=q, body=body, tree=(index, ""))

    def _not_found(self, email: str, brain: str, index: BrainIndex | None = None) -> Response:
        return self._shell(email=email, brain=brain, title="Não encontrado", status=404,
                           body=_notice(f'Página não encontrada. <a href="/b/{brain}/">Voltar ao início</a>.'),
                           tree=(index, "") if index else None)

    def _tree(self, brain: str, index: BrainIndex, current: str, mode: str | None = None) -> str:
        """Every folder and page the brain shows, as nested <details>. The folders on the way to the current
        page or folder are open and it is marked; everything else starts closed. No script needed."""
        def branch(folder: str) -> str:
            items = []
            for f in subfolders(index, folder):
                inside = current == f or current.startswith(f + "/")
                mark = ' class="here"' if current == f else ""
                items.append(f'<li><details{" open" if inside else ""}><summary{mark}>'
                             f'{escape(posixpath.basename(f))}</summary>{branch(f)}</details></li>')
            for p in folder_pages(index, folder):
                mark = ' aria-current="page"' if p == current else ""
                items.append(f'<li><a href="{escape(url_of(brain, index, p))}"{mark} '
                             f'title="{escape(index.rel(p))}">{escape(index.titles[p])}</a></li>')
            return f'<ul>{"".join(items)}</ul>'

        return (f'{self._view_tools(brain, index, current, mode)}'
                f'<nav class="tree" aria-label="Pastas {escape(self._of(brain))}">{branch(index.root)}</nav>')

    def _view_tools(self, brain: str, index: BrainIndex, current: str, mode: str | None) -> str:
        """What is open, as text or as a graph: on top of the tree (and of the page on a phone)."""
        if mode is None:
            return ""
        is_page = current in index.pages
        read = url_of(brain, index, current)
        graph = f"{read}?grafo=1" if is_page else f"/b/{brain}/?grafo=1"
        on = ' aria-current="page"'
        return (f'<nav class="seg tree-tools" aria-label="Visualização">'
                f'<a href="{escape(read)}"{"" if mode == "graph" else on}>{"Página" if is_page else "Pastas"}</a>'
                f'<a href="{escape(graph)}"{on if mode == "graph" else ""}>Grafo</a></nav>')

    def _admin(self, email: str) -> bool:
        return self.brains.access.is_admin(Actor(email=email, client_id="web"))

    def _label(self, brain: str) -> str:
        """The name of a brain on screen: the company's is the Playbook, the person's own is their brain."""
        return "Playbook" if brain == "company" else "Meu brain"

    def _of(self, brain: str) -> str:
        """'do Playbook' / 'do brain', for 'Grafo do … inteiro' and the like."""
        return "do Playbook" if brain == "company" else "do brain"

    def _shell(self, *, email: str, brain: str, title: str, body: str, q: str = "", status: int = 200,
               tree: tuple[BrainIndex, str] | tuple[BrainIndex, str, str] | None = None, page: str = "brain",
               scripts: tuple[str, ...] = ()) -> HTMLResponse:
        if tree is not None:
            phone = self._view_tools(brain, *tree) if len(tree) == 3 else ""
            phone = f'<div class="phone-tools">{phone}</div>' if phone else ""
            body = (f'<div class="brain-layout"><aside class="tree-col">{self._tree(brain, *tree)}</aside>'
                    f'<div class="content-col">{phone}{body}</div></div>')
        company = self.s.company_name.strip()
        brand = f"Tracker {company}".strip()
        current = ' aria-current="page"'
        tabs = "".join(f'<a href="/b/{key}/"{current if key == brain and page == "brain" else ""}>'
                       f'{escape(self._label(key))}</a>' for key in BRAINS)
        suffix = "Compass" if page == "compass" else self._label(brain)
        head_title = title if title == suffix else f"{title} · {suffix}"
        where = "no Playbook" if brain == "company" else "no seu brain"
        whole = "o Playbook inteiro" if brain == "company" else "o seu second brain inteiro"
        download = (f'<a class="download" href="/b/{brain}/?baixar=1" download '
                    f'title="Baixar {whole} (.tar.gz, com raw/)">Baixar</a>'
                    if page == "brain" and status == 200 and (brain == "me" or self._admin(email)) else "")
        page = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{escape(head_title)}</title>
<link rel="stylesheet" href="/ui/ui.css?v={__version__}">
<link rel="stylesheet" href="/ui/brain.css?v={__version__}">
<script src="/ui/brain.js?v={__version__}" defer></script>{"".join(f'<script src="/ui/{name}?v={__version__}" defer></script>' for name in scripts)}
</head>
<body data-page="{page}" class="view-brain">
<header class="top">
  <div class="bar">
    <a class="brand" href="/">{escape(brand)}</a>
    <nav class="nav"><a href="/">Quadro</a><a href="/p">Projetos</a><a href="/team">Time</a><a href="/usage">Uso</a><a href="/b">Brain</a><a href="/compass">Compass</a></nav>
    <span class="who">{escape(email)}</span>
  </div>
  <div class="tools">
    <form class="search" role="search" method="get" action="/b/{brain}/">
      <input type="search" name="q" value="{escape(q)}" placeholder="Buscar {where}" aria-label="Buscar {where}">
    </form>
    <nav class="seg brain-tabs" aria-label="Brain">{tabs}</nav>{download}
  </div>
</header>
<main class="brain">
{body}
</main>
<footer class="foot">Só leitura. Mudanças {"no Playbook" if brain == "company" else "no brain"} são pelo Claude. Fontes em raw/ não aparecem aqui.</footer>
</body>
</html>"""
        return HTMLResponse(page, status_code=status, headers=self.headers)


def _notice(html: str) -> str:
    return f'<p class="notice">{html}</p>'
