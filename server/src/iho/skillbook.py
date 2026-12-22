"""The skills, served by the server itself: no plugin needed on the agent's side.

Each skill is package data under iho/skills: `<identity>/SKILL.md` with a small frontmatter (name,
description, when, aliases, docs) and the step by step in Markdown. Support documents that several
skills share (the tracker protocol, the pitfalls) sit at the root of that folder and go out with the
skill that lists them in `docs`, whole while the result fits SKILL_BUDGET; the rest are named in
docs_to_fetch and read one by one (os_get_skill doc=...). Company values are `{{placeholders}}` filled from instance settings
and the confirmed company connector policy, never written in the text. English editions mirror
that layout under skills/en. A skill with `plan: agents` in its frontmatter (the personal agents
rituals) is served only with the Agents plan (IHO_PERSONAL_AGENTS), and so is the text the other skills and
docs mark with `<!-- agents -->` ... `<!-- /agents -->` (iho.agent_text). A skill with `plan: iht` (app-section) and the text
marked `<!-- apps -->` ... `<!-- /apps -->` describe InHouseCloud apps on the connector: served only with
IHO_APPS_IN_CONNECTOR (and, for the skill, InHouse's managed sign-in). The Playbook's wiki/settings.json holds connector policy and
selects language (pt by default); lang
overrides it for one request. Names and aliases from either edition resolve to a stable identity.

A company also keeps its own skills in the Playbook, under skills/: `<identity>/SKILL.md` with the
same frontmatter and shared docs at the root of skills/. They are read at the current head on every
request (no restart, no release), written in the company's own words (one edition, served for any
lang) and filled with the same placeholders. They never replace the server's skills: a company skill
whose name or alias is already taken, that is invalid, or that lists a missing doc is left out of the
catalog and reported to admins as a warning. Only admins write skills/ (see Brains).

A company skill with `section_of: <ritual>` in its frontmatter is not a skill of its own: it is a
section the company adds to the output of that ritual (bomdia, the daily brief; fechar-pacote, the
wrap-up of the day; sextou, the week). It says when it runs (days, for whom), what to collect (tools),
how to present it (after which section), what goes into the person's queue, which suggestions it makes
and what it writes to the ritual's page (wiki/daily/ or wiki/weekly/). The ritual gets its sections in
company_sections, in order, so each company tunes its rituals with the tools it has, without a release.

The company also hides sections of the server's default output, in skills/rituals.json:
{"sextou": {"hide": ["agentes", {"section": "saude", "for": "area:Operações", "days": "sex"}]}}. The
ritual gets them in hidden_sections and leaves them out (with the collection that only serves them) for
whom and on the days they apply. Only output sections hide: the flow of the ritual (prepare, collect,
classify, write, the tracker and brain rules) stays the server's. The core never hides: the domain check,
privacy, never sending, the ok before writing to the tracker, the wiki/log.md line and the call that
counts the daily brief; an attempt is left out with a warning. Layers, from the bottom: the server's
default, then the company's changes, then each person's preferences for the rituals in their BRAIN.md, which win inside the rituals. A section that is invalid is left out with a warning, like any company skill. A section with
`app: <slug>` belongs to that InHouseCloud app: its tools are the app's gateway tools (`<slug>__<tool>`),
and the brief leaves it out, without a line, for someone who has none of them. Without IHO_APPS_IN_CONNECTOR such a
section is left out with a warning, since the connector serves no app tools. check_company_change
validates a change to skills/ before it is committed, so a section past the cap is refused, not dropped.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from importlib.resources import files as package_files
from importlib.resources.abc import Traversable
from typing import Any, Literal

from iho.agent_text import model_text
from iho.config import AuthMode, Settings
from iho.errors import IhoError
from iho.gitstore import GitStore

Language = Literal["pt", "en"]
COMPANY_SETTINGS_PATH = "wiki/settings.json"
COMPANY_SKILLS_DIR = "skills/"
# The personal agents routine: a scheduled run in the owner's own Claude account fetches it with
# os_get_skill and records its run with tracker_record_event kind=agents_run (routine_last_run_at).
AGENTS_ROUTINE = "meus-agentes"
DAILY_BRIEF = "bomdia"  # identity of the morning brief, the ritual that opens the day (tracker_digest)
# The daily package routine (iho.daily_package): the person's own scheduled routine fetches it with os_get_skill
# and fills the sources of the package the server prepared; while it runs, no first-answer note goes out.
DAILY_PACKAGE = "preparar-pacote"
# Characters of a skill's text, company sections and whole support docs in one os_get_skill result. Above it,
# a client may not take the result whole (Claude Code moves it to a file) and every chat pays for it.
SKILL_BUDGET = 40_000
_FETCH_NOTE = {
    "pt": "Os documentos de docs_to_fetch não couberam neste resultado; cada um vem inteiro em "
          "os_get_skill(name=\"{skill}\", doc=\"<nome>\"), e os passos da skill dependem deles.",
    "en": "The documents in docs_to_fetch did not fit this result; each one comes whole from "
          "os_get_skill(name=\"{skill}\", doc=\"<name>\"), and the skill's steps rely on them.",
}
# The managed edition's disclosures (hosting access, privacy links, the shortcut pack) sit between these markers
# so scripts/public_export.py can leave them out of the self-hosted copy. Served, the text stays and the markers go.
_PRIVATE_MARK = re.compile(r"^[ \t]*<!-- /?private -->[ \t]*(?:\n|\Z)", re.M)

_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
_LIST_KEYS = ("aliases", "docs", "legacy_aliases")
_IDENTITY = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")
_DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
                     r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
_PUBLIC_MAIL_DOMAINS = (
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com",
    "yahoo.com", "icloud.com", "proton.me", "protonmail.com", "uol.com.br", "bol.com.br",
)


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    when: str
    aliases: tuple[str, ...]
    docs: tuple[str, ...]
    body: str
    meta: dict[str, str] = field(default_factory=dict, compare=False)
    # Older names that still resolve (a slash command people typed before), never listed or advertised.
    legacy: tuple[str, ...] = ()


def _parse(text: str, where: str) -> Skill:
    m = _FRONTMATTER.match(text)
    if not m:
        raise ValueError(f"{where}: no frontmatter")
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if line.strip():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    # A section of a ritual says when it runs with days/for; `when` is optional there.
    required = {"name", "description"} | (set() if meta.get("section_of") else {"when"})
    missing = required - meta.keys()
    if missing:
        raise ValueError(f"{where}: frontmatter without {', '.join(sorted(missing))}")
    lists = {k: tuple(x.strip() for x in meta.get(k, "").split(",") if x.strip()) for k in _LIST_KEYS}
    return Skill(name=meta["name"], description=meta["description"], when=meta.get("when", ""),
                 aliases=lists["aliases"], docs=lists["docs"], body=text[m.end():].lstrip("\n"),
                 meta=meta, legacy=lists["legacy_aliases"])


def _key(name: str) -> str:
    return "-".join(name.strip().lstrip("/").lower().split())


def _fold(text: str) -> str:
    """_key without accents, for the company's own words (Terça, Saúde do brain)."""
    return _key(text).translate(str.maketrans("áàâãéêíóôõúç", "aaaaeeiooouc"))


# Company sections ---------------------------------------------------------------------------------
# Rituals whose output takes sections from the Playbook, and hides default ones, by server identity.
SECTION_RITUALS = ("bomdia", "fechar-pacote", "sextou")
MAX_SECTIONS = 8  # per ritual
RITUALS_CONFIG_PATH = "skills/rituals.json"
_Anchors = tuple[tuple[str, str, str, tuple[str, ...]], ...]
# Where a section can sit in the output: after one of the ritual's own sections (Present), in that order.
# `topo` is right after the title. The same ids name the default sections a company
# hides; `topo` is a place, not a section.
_ANCHORS: _Anchors = (
    ("topo", "topo do pacote", "top of the brief", ("top",)),
    ("hoje", "Hoje", "Today", ("today",)),
    ("fila", "Sua fila", "Your queue", ("queue",)),
    ("agentes", "Agentes pessoais", "Personal agents", ("agents",)),
    ("posso", "Posso fazer", "I can help", ("can-help",)),
    ("faxina", "Faxina", "Cleanup", ("cleanup",)),
    ("cobrar", "Cobrar", "Follow up", ("follow-up",)),
    ("decidir", "Decidir", "Decide", ("decide",)),
    ("time", "Seu time", "Your team", ("team",)),
    ("aguardando", "Aguardando terceiro", "Waiting on an external party", ("waiting",)),
    ("saiu", "Saiu do seu acompanhamento", "No longer on your watch list", ("moved",)),
    ("atribuidas", "Atribuídas a você", "Assigned to you", ("assigned",)),
    ("chegou", "Chegou", "New arrivals", ("arrivals",)),
    ("reunioes", "Reuniões", "Meetings", ("meetings", "Reuniões sem página", "Meetings without pages")),
    ("novidades", "Novidades", "Project news", ("news",)),
    ("saude", "Saúde do brain", "Brain health", ("health",)),
    ("pacote", "Pacote do dia", "Daily brief", ("brief",)),
    ("ajustar", "Ajustar o pacote", "Adjust the brief", ("adjust",)),
)
_WRAP_UP_ANCHORS: _Anchors = (
    ("topo", "topo do fechamento", "top of the wrap-up", ("top",)),
    ("fechado", "Fechado hoje", "Closed today", ("closed",)),
    ("cobrancas", "Cobranças enviadas", "Follow-ups sent", ("follow-ups",)),
    ("fechar", "Para fechar", "Ready to close", ("to-close", "ready-to-close")),
    ("chegou", "Chegou depois do pacote", "Arrived after the brief", ("arrivals",)),
    ("reunioes", "Reuniões sem página", "Meetings without pages", ("meetings",)),
    ("sugestoes", "Sugestões sem desfecho", "Suggestions without outcomes", ("suggestions",)),
    ("update", "Update de projeto", "Project update", ("project-update",)),
    ("amanha", "Amanhã", "Tomorrow", ("tomorrow",)),
)
_WEEK_ANCHORS: _Anchors = (
    ("topo", "topo da semana", "top of the week", ("top",)),
    ("revisao", "Revisão das pendências", "Review of old items", ("review",)),
    ("pacote", "Pacote do dia", "Daily brief", ("brief",)),
    ("feito", "Feito na semana", "Done this week", ("done",)),
    ("updates", "Updates de projeto", "Project updates", ("project-updates",)),
    ("aberto", "Ficou aberto", "Still open", ("open",)),
    ("proxima", "Próxima semana", "Next week", ("next-week",)),
    ("sinais", "Sinais", "Signals", ("signals",)),
    ("saude", "Saúde do brain", "Brain health", ("health",)),
    ("reunioes", "Reuniões sem página", "Meetings without a page", ("meetings",)),
    ("escapou", "Escapou do pacote", "Slipped past the brief", ("slipped",)),
    ("agentes", "Agentes pessoais", "Personal agents", ("agents",)),
    ("prioridades", "Três prioridades para segunda", "Three priorities for Monday", ("priorities",)),
)
RITUAL_ANCHORS: dict[str, _Anchors] = {"bomdia": _ANCHORS, "fechar-pacote": _WRAP_UP_ANCHORS, "sextou": _WEEK_ANCHORS}
DEFAULT_ANCHORS = {"bomdia": "novidades", "fechar-pacote": "amanha", "sextou": "proxima"}
DEFAULT_ANCHOR = DEFAULT_ANCHORS["bomdia"]
DEFAULT_ORDER = 50  # several sections after the same anchor: lower order first, then folder name
_ANCHOR_NAMES = {ritual: {_fold(n): anchor for anchor, pt, en, extra in anchors for n in (anchor, pt, en, *extra)}
                 for ritual, anchors in RITUAL_ANCHORS.items()}
_ANCHOR_ORDER = {ritual: {anchor: i for i, (anchor, *_rest) in enumerate(anchors)}
                 for ritual, anchors in RITUAL_ANCHORS.items()}
_ANCHOR_TITLES = {ritual: {anchor: {"pt": pt, "en": en} for anchor, pt, en, _extra in anchors}
                  for ritual, anchors in RITUAL_ANCHORS.items()}
# The core of a ritual: never hidden. Not output sections, but the names an admin would reach for.
CORE = {"dominio": "the domain check", "conferencia-de-dominio": "the domain check", "domain-check": "the domain check",
        "privacidade": "privacy", "privacy": "privacy", "nunca-enviar": "never sending", "never-send": "never sending",
        "ok": "the ok before writing to the tracker", "ok-tracker": "the ok before writing to the tracker",
        "log": "the wiki/log.md line", "wiki-log": "the wiki/log.md line",
        "digest": "the call that counts the daily brief", "tracker-digest": "the call that counts the daily brief",
        "pacote-aberto": "the call that counts the daily brief"}
_WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DAY_NAMES = {
    **{d: (i,) for i, d in enumerate(_WEEK)},
    **{d: (i,) for i, d in enumerate(("seg", "ter", "qua", "qui", "sex", "sab", "dom"))},
    **{d: (i,) for i, d in enumerate(("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"))},
    **{d: (i,) for i, d in enumerate(("monday", "tuesday", "wednesday", "thursday", "friday",
                                       "saturday", "sunday"))},
    "dias-uteis": (0, 1, 2, 3, 4), "weekdays": (0, 1, 2, 3, 4),
    "todos": tuple(range(7)), "every-day": tuple(range(7)), "all": tuple(range(7)),
}
_AUDIENCE = {"todos": "all", "all": "all", "everyone": "all",
             "lideranca": "leaders", "leaders": "leaders", "leadership": "leaders"}
_EMAIL = re.compile(r"[^@\s,]+@[^@\s,]+\.[^@\s,]+")
# Body headings, either language. collect and present are required.
_SECTION_PARTS = {"coletar": "collect", "collect": "collect", "apresentar": "present", "present": "present",
                  "fila": "queue", "sua-fila": "queue", "queue": "queue", "your-queue": "queue",
                  "sugestões": "suggestions", "sugestoes": "suggestions", "suggestions": "suggestions",
                  "gravar": "write", "write": "write", "quando": "when", "when": "when"}
_HEADING = re.compile(r"^##[ \t]+(.+?)[ \t]*$", re.M)
# An InHouseCloud app slug (company-app.yaml app.slug); its gateway tools are named <slug>__<tool>.
_APP_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{1,30}[a-z0-9]")


@dataclass(frozen=True)
class Section:
    """A company section of a ritual, validated."""
    identity: str
    ritual: str
    skill: Skill
    title: str
    after: str
    order: int
    days: tuple[str, ...]
    audience: tuple[str, ...]
    tools: tuple[str, ...]
    app: str | None = None


def _days(raw: str) -> tuple[str, ...]:
    """days: of a section or of a hidden section. Empty: every day. ValueError says what to fix."""
    days: set[int] = set()
    for token in (t.strip() for t in raw.split(",") if t.strip()):
        found = _DAY_NAMES.get(_fold(token))
        if found is None:
            raise ValueError(f"days: {token!r} is not a day. Use seg..dom, mon..sun, dias-uteis or todos.")
        days.update(found)
    return tuple(_WEEK[i] for i in sorted(days or range(7)))


def _audience(raw: str) -> tuple[str, ...]:
    """for: of a section or of a hidden section. Empty: everyone. ValueError says what to fix."""
    audience: list[str] = []
    for token in (t.strip() for t in raw.split(",") if t.strip()):
        low = token.lower()
        if _fold(low) in _AUDIENCE:
            audience.append(_AUDIENCE[_fold(low)])
        elif low.startswith("area:") and token[5:].strip():
            audience.append(f"area:{token[5:].strip()}")
        elif _EMAIL.fullmatch(low):
            audience.append(f"email:{low}")
        else:
            raise ValueError(f"for: {token!r} is not todos, lideranca, area:<Área> or an e-mail.")
    return tuple(dict.fromkeys(audience)) or ("all",)


def _section(identity: str, skill: Skill, ritual: str) -> Section:
    """Validate a section's frontmatter and body; ValueError says what to fix."""
    meta = skill.meta
    after_raw = meta.get("after", "").strip()
    after = _ANCHOR_NAMES[ritual].get(_fold(after_raw)) if after_raw else DEFAULT_ANCHORS[ritual]
    if after is None:
        raise ValueError(f"after: {after_raw!r} is not a section of {ritual}. "
                         f"Use one of: {', '.join(a for a, *_ in RITUAL_ANCHORS[ritual])}.")
    days = _days(meta.get("days", ""))
    audience = _audience(meta.get("for", ""))
    order_raw = meta.get("order", "").strip() or str(DEFAULT_ORDER)
    if not re.fullmatch(r"\d{1,2}", order_raw):
        raise ValueError(f"order: {order_raw!r} is not a number from 0 to 99.")
    tools = tuple(t.strip() for t in meta.get("tools", "").split(",") if t.strip())
    if any(not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", t) for t in tools):
        raise ValueError("tools: names of tools, comma separated.")
    app = meta.get("app", "").strip().lower() or None
    if app is not None:
        if not _APP_SLUG.fullmatch(app):
            raise ValueError(f"app: {meta['app']!r} is not an app slug (lower-case letters, digits and hyphens).")
        if not tools or any(not t.startswith(f"{app}__") for t in tools):
            raise ValueError(f"tools: a section of the app {app} calls the app's tools, named {app}__<tool>.")
    parts = {_SECTION_PARTS.get(_fold(h)) for h in _HEADING.findall(skill.body)}
    missing = [p for p in ("collect", "present") if p not in parts]
    if missing:
        names = {"collect": "## Coletar (## Collect)", "present": "## Apresentar (## Present)"}
        raise ValueError(f"body without {', '.join(names[p] for p in missing)}.")
    return Section(identity=identity, ritual=ritual, skill=skill,
                   title=meta.get("title", "").strip() or skill.name, after=after, order=int(order_raw),
                   days=days, audience=audience, tools=tools, app=app)


@dataclass(frozen=True)
class Hidden:
    """A default section of a ritual's output that the company hides, for whom and on which days."""
    ritual: str
    section: str
    days: tuple[str, ...]
    audience: tuple[str, ...]


def _hidden(config: Any, names: dict[str, str], warn) -> dict[str, tuple[Hidden, ...]]:
    """skills/rituals.json: {"<ritual>": {"hide": ["<section>", {"section", "for", "days"}]}}. What does not
    validate stays out with a warning; the rest of the file still applies."""
    path = RITUALS_CONFIG_PATH
    if not isinstance(config, dict):
        warn(path, "invalid_rituals", 'Not a JSON object like {"sextou": {"hide": ["agentes"]}}.')
        return {}
    out: dict[str, list[Hidden]] = {}
    for key, entry in config.items():
        ritual = names.get(_key(str(key)))
        if ritual not in SECTION_RITUALS:
            warn(path, "unsupported_ritual", f"{key!r}: only {', '.join(SECTION_RITUALS)} hide sections.")
            continue
        hide = entry.get("hide") if isinstance(entry, dict) else None
        if not isinstance(hide, list):
            warn(path, "invalid_rituals", f'{key}: expected {{"hide": [<section>, ...]}}.')
            continue
        for item in hide:
            raw = item.get("section") if isinstance(item, dict) else item
            if not isinstance(raw, str) or not raw.strip():
                warn(path, "invalid_hide", f"{key}: each item is a section id or {{section, for, days}}.")
                continue
            if _key(raw) in CORE or _fold(raw) in CORE:
                warn(path, "core_section", f"{key}: {raw!r} is {CORE.get(_key(raw)) or CORE[_fold(raw)]}, part of "
                                           "the ritual's core; it never hides.")
                continue
            section = _ANCHOR_NAMES[ritual].get(_fold(raw))
            if section is None or section == "topo":
                warn(path, "unknown_section", f"{key}: {raw!r} is not a section of {ritual}. Use one of: "
                     f"{', '.join(a for a, *_ in RITUAL_ANCHORS[ritual] if a != 'topo')}.")
                continue
            try:
                days = _days(str(item.get("days", ""))) if isinstance(item, dict) else _days("")
                audience = _audience(str(item.get("for", ""))) if isinstance(item, dict) else _audience("")
            except ValueError as exc:
                warn(path, "invalid_hide", f"{key}: {raw}: {exc}")
                continue
            out.setdefault(ritual, []).append(Hidden(ritual=ritual, section=section, days=days, audience=audience))
    return {ritual: tuple(items) for ritual, items in out.items()}


@dataclass(frozen=True)
class CompanySkills:
    """The Playbook's own skills at one head, already validated against the server's catalog."""
    head: str | None
    skills: dict[str, Skill]
    docs: dict[str, str]
    names: dict[str, str]
    warnings: tuple[dict[str, str], ...]
    sections: dict[str, tuple[Section, ...]] = field(default_factory=dict)
    hidden: dict[str, tuple[Hidden, ...]] = field(default_factory=dict)


_NO_COMPANY_SKILLS = CompanySkills(head=None, skills={}, docs={}, names={}, warnings=())


class SkillBook:
    def __init__(self, settings: Settings):
        root = package_files("iho") / "skills"
        # Text about personal agents (between <!-- agents --> markers) only with the Agents plan, and about
        # InHouseCloud apps on the connector (<!-- apps -->) only with IHO_APPS_IN_CONNECTOR.
        self.apps = settings.apps_in_connector
        self.editions = {lang: self._load(root if lang == "pt" else root / lang, agents=settings.personal_agents,
                                          apps=self.apps)
                         for lang in ("pt", "en")}
        # A skill with `plan: agents` belongs to the Agents plan, and one with `plan: iht` to InHouseCloud apps
        # on the connector: they reach the instance only through InHouse's managed sign-in, and only where the
        # connector serves their tools. Without that, it is not served at all.
        off = {plan for plan, on in (("agents", settings.personal_agents),
                                     ("iht", self.apps and settings.auth_mode is AuthMode.IHT)) if not on}
        for skills, _ in self.editions.values():
            for identity in [i for i, s in skills.items() if s.meta.get("plan") in off]:
                del skills[identity]
        self.skills, self.docs = self.editions["pt"]
        if self.editions["en"][0].keys() != self.skills.keys():
            raise ValueError("English and Portuguese skill editions must match")
        self._names: dict[str, str] = {}
        self._legacy: set[str] = set()
        for skills, docs in self.editions.values():
            for identity, skill in skills.items():
                self._legacy.update(_key(name) for name in skill.legacy)
                for name in (skill.name, *skill.aliases, *skill.legacy):
                    key = _key(name)
                    if key in self._names and self._names[key] != identity:
                        raise ValueError(f"Ambiguous skill alias: {name}")
                    self._names[key] = identity
                unknown = set(skill.docs) - docs.keys()
                if unknown:
                    raise ValueError(f"skill {skill.name} lists missing docs: {', '.join(sorted(unknown))}")
        self.settings = settings
        self.git = GitStore(settings.repos_dir)
        self.values = company_values(settings)
        self._company_skills = _NO_COMPANY_SKILLS

    @staticmethod
    def _load(root: Traversable, *, agents: bool, apps: bool) -> tuple[dict[str, Skill], dict[str, str]]:
        # Directory names are stable identities across editions, independent of display names.
        skills: dict[str, Skill] = {}
        docs: dict[str, str] = {}
        for node in sorted(root.iterdir(), key=lambda n: n.name):
            if node.is_dir() and (node / "SKILL.md").is_file():
                where = f"skills/{node.name}/SKILL.md"
                text = _PRIVATE_MARK.sub("", (node / "SKILL.md").read_text("utf-8"))
                skills[node.name] = _parse(model_text(text, agents=agents, apps=apps, where=where), where)
            elif node.name.endswith(".md"):
                text = _PRIVATE_MARK.sub("", node.read_text("utf-8"))
                docs[node.name] = model_text(text, agents=agents, apps=apps, where=f"skills/{node.name}")
        return skills, docs

    def _company_settings(self) -> dict[str, Any]:
        """Read only shared settings, never any person's brain. Invalid/unset: empty.

        Resolve the current head on each request so setup-os takes effect without a restart.
        The normal Playbook write boundary restricts changes to human instance admins.
        """
        if self.git.exists("company"):
            data = self.git.read_file("company", self.git.head("company"), COMPANY_SETTINGS_PATH)
            if data is not None:
                try:
                    config = json.loads(data)
                    if isinstance(config, dict):
                        return config
                except (ValueError, UnicodeDecodeError):
                    pass
        return {}

    def company_skills(self) -> CompanySkills:
        """The company's own skills at the current head, parsed once per head."""
        head = self.git.head("company") if self.git.exists("company") else None
        cached = self._company_skills
        if cached.head == head:
            return cached
        loaded = self._load_company_skills(head)
        self._company_skills = loaded
        return loaded

    def _load_company_skills(self, head: str | None) -> CompanySkills:
        if head is None:
            return _NO_COMPANY_SKILLS
        return self._validate_company_skills(head, self.git.files("company", head, prefix=COMPANY_SKILLS_DIR.rstrip("/")))

    def check_company_change(self, changes: dict[str, bytes | None]) -> dict[str, Any]:
        """Validate a change to the Playbook's skills/ before it is committed.

        changes maps paths to their new bytes (None deletes). Returns `refused` (sections that the
        change would leave out for the cap, which were not left out before) and `warnings` (the
        warnings of the paths the change writes), so a write never drops a section in silence."""
        changes = {p: d for p, d in changes.items() if p.startswith(COMPANY_SKILLS_DIR)}
        if not changes:
            return {"refused": [], "warnings": [], "sections": []}
        head = self.git.head("company") if self.git.exists("company") else None
        files = dict(self.git.files("company", head, prefix=COMPANY_SKILLS_DIR.rstrip("/")) if head else {})
        before = self._validate_company_skills(head, files)
        for path, data in changes.items():
            if data is None:
                files.pop(path, None)
            else:
                files[path] = data
        after = self._validate_company_skills(None, files)
        capped = {w["path"] for w in before.warnings if w["code"] == "too_many_sections"}
        return {
            "refused": [w for w in after.warnings if w["code"] == "too_many_sections" and w["path"] not in capped],
            "warnings": [w for w in after.warnings if w["path"] in changes],
            "sections": [{"name": x.skill.name, "title": x.title, "path": f"{COMPANY_SKILLS_DIR}{x.identity}/SKILL.md"}
                         for ritual in SECTION_RITUALS for x in before.sections.get(ritual, ())],
        }

    def _validate_company_skills(self, head: str | None, files: dict[str, bytes]) -> CompanySkills:
        bundled_docs = self.editions["pt"][1]
        warnings: list[dict[str, str]] = []

        def warn(path: str, code: str, message: str) -> None:
            warnings.append({"path": path, "code": code, "message": message})

        def text_of(path: str, data: bytes) -> str | None:
            if len(data) > self.settings.max_read_bytes:
                warn(path, "too_large", f"Larger than {self.settings.max_read_bytes} bytes.")
                return None
            try:
                return data.decode("utf-8").replace("\r\n", "\n")
            except UnicodeDecodeError:
                warn(path, "invalid_text", "Not UTF-8 text.")
                return None

        docs: dict[str, str] = {}
        found: dict[str, tuple[str, Skill]] = {}
        for path, data in sorted(files.items()):
            parts = path[len(COMPANY_SKILLS_DIR):].split("/")
            if len(parts) == 1 and parts[0].endswith(".md"):
                if parts[0] in bundled_docs:
                    warn(path, "doc_conflict", f"{parts[0]} is a server doc; rename the company's copy.")
                elif (text := text_of(path, data)) is not None:
                    docs[parts[0]] = text
            elif len(parts) == 2 and parts[1] == "SKILL.md":
                if not _IDENTITY.fullmatch(parts[0]):
                    warn(path, "invalid_name", "Folder names use lower-case letters, digits and hyphens.")
                elif (text := text_of(path, data)) is not None:
                    try:
                        found[parts[0]] = (path, _parse(text, path))
                    except ValueError as exc:
                        warn(path, "invalid_skill", str(exc))
        skills: dict[str, Skill] = {}
        names: dict[str, str] = {}
        taken_by: dict[str, str] = {}  # every name in use by a company skill or section
        sections: dict[str, list[Section]] = {}
        known = set(company_values(self.settings)) | {"connector_url"}
        for identity, (path, skill) in found.items():
            keys = {_key(n) for n in (identity, skill.name, *skill.aliases)}
            taken = sorted(k for k in keys if k in self._names)
            repeated = sorted(k for k in keys if k in taken_by)
            missing = sorted(set(skill.docs) - docs.keys() - bundled_docs.keys())
            if taken:
                warn(path, "name_conflict", f"Already a server skill name: {', '.join(taken)}. Rename it.")
                continue
            if repeated:
                warn(path, "name_conflict", f"Already used by company skill {taken_by[repeated[0]]}: "
                                            f"{', '.join(repeated)}.")
                continue
            if missing:
                warn(path, "missing_docs", f"Lists docs that do not exist: {', '.join(missing)}.")
                continue
            if "section_of" in skill.meta:
                ritual = self._names.get(_key(skill.meta["section_of"]))
                if ritual not in SECTION_RITUALS:
                    warn(path, "unsupported_ritual", f"section_of: {skill.meta['section_of']!r}. "
                                                     f"Only {', '.join(SECTION_RITUALS)} take company sections.")
                    continue
                if skill.meta.get("app", "").strip() and not self.apps:
                    warn(path, "invalid_section", "app: sections of an app are off on this instance; "
                                                  "remove app: and list the section's tools.")
                    continue
                try:
                    section = _section(identity, skill, ritual)
                except ValueError as exc:
                    warn(path, "invalid_section", str(exc))
                    continue
                if len(sections.get(ritual, ())) >= MAX_SECTIONS:
                    warn(path, "too_many_sections", f"{ritual} takes at most {MAX_SECTIONS} company sections.")
                    continue
                sections.setdefault(ritual, []).append(section)
            else:
                skills[identity] = skill
                names.update(dict.fromkeys(keys, identity))
            taken_by.update(dict.fromkeys(keys, identity))
            texts = [skill.description, skill.when, skill.body,
                     *(docs[d] for d in skill.docs if d in docs)]
            unknown = sorted({k for t in texts for k in _PLACEHOLDER.findall(t)} - known)
            if unknown:
                warn(path, "unknown_placeholder", f"Left as written: {', '.join(unknown)}.")
        ordered = {ritual: tuple(sorted(items, key=lambda x: (_ANCHOR_ORDER[ritual][x.after], x.order, x.identity)))
                   for ritual, items in sections.items()}
        hidden: dict[str, tuple[Hidden, ...]] = {}
        if RITUALS_CONFIG_PATH in files and (text := text_of(RITUALS_CONFIG_PATH, files[RITUALS_CONFIG_PATH])) is not None:
            try:
                config = json.loads(text)
            except ValueError as exc:
                warn(RITUALS_CONFIG_PATH, "invalid_rituals", f"Not valid JSON: {exc}.")
            else:
                hidden = _hidden(config, self._names, warn)
        return CompanySkills(head=head, skills=skills, docs=docs, names=names, warnings=tuple(warnings),
                             sections=ordered, hidden=hidden)

    def company_language(self) -> tuple[Language, bool]:
        lang = self._company_settings().get("language")
        if lang not in ("pt", "en"):
            lang = self.settings.company_language
        return (lang, True) if lang in ("pt", "en") else ("pt", False)

    def language(self, lang: Language | None = None) -> Language:
        if lang is not None and lang not in ("pt", "en"):
            raise IhoError(400, "invalid_language", "lang must be pt or en.")
        return lang if lang is not None else self.company_language()[0]

    def aliases(self, identity: str, lang: Language) -> list[str]:
        name = self.editions[lang][0][identity].name
        return sorted(n for n, target in self._names.items()
                      if target == identity and n != name and n not in self._legacy)

    def identity(self, name: str) -> str | None:
        """The stable identity (folder name) of a server skill, by any name or alias."""
        return self._names.get(_key(name))

    def prompt_names(self) -> list[str]:
        """Every name a prompt answers to, legacy ones included."""
        return sorted(self._names)

    def legacy_names(self) -> frozenset[str]:
        """Names that still work but are never listed (e.g. /morning, now /goodmorning)."""
        return frozenset(self._legacy)

    def fill(self, text: str, *, connector_url: str | None = None, lang: Language = "pt") -> str:
        needs_policy = {"required_connectors", "recommended_connectors", "account_domains"}.intersection(
            _PLACEHOLDER.findall(text))
        policy = self._company_settings().get("connectors") if needs_policy else None
        values = company_values(self.settings, lang, policy)
        if connector_url is not None:
            values["connector_url"] = connector_url
        return _fill(text, values)

    def list(self, lang: Language | None = None, *, admin: bool = False) -> dict[str, Any]:
        lang = self.language(lang)
        company = self.company_skills()
        listed = {
            "lang": lang,
            "skills": [{"name": s.name, "description": self.fill(s.description, lang=lang),
                        "when": self.fill(s.when, lang=lang), "aliases": self.aliases(identity, lang),
                        "source": "server",
                        **({"company_sections": [x.title for x in company.sections[identity]]}
                           if company.sections.get(identity) else {})}
                       for identity, s in self.editions[lang][0].items()]
                      + [{"name": s.name, "description": self.fill(s.description, lang=lang),
                          "when": self.fill(s.when, lang=lang), "source": "company",
                          "aliases": sorted(n for n, target in company.names.items()
                                            if target == identity and n != s.name)}
                         for identity, s in company.skills.items()],
            "next": "os_get_skill(name) returns a ritual's steps. Company rituals (source company) are written by "
                    "the company's admins; every ritual runs when the person asks for it.",
        }
        if admin and company.warnings:
            listed["company_skill_warnings"] = list(company.warnings)
        return listed

    def company_names(self) -> list[str]:
        return sorted(self.company_skills().names)

    def get(self, name: str, *, connector_url: str | None = None, lang: Language | None = None,
            admin: bool = False, doc: str | None = None) -> dict[str, Any]:
        """A skill with its support docs, whole while they fit SKILL_BUDGET; the others in docs_to_fetch.
        With doc, only that support doc of the skill (doc_not_found when the skill does not list it)."""
        if lang is not None:
            self.language(lang)  # Validate even when the company has no setting.
        config = self._company_settings()
        company_lang = config.get("language")
        if company_lang not in ("pt", "en"):
            company_lang = self.settings.company_language
        configured = company_lang in ("pt", "en")
        company_lang = company_lang if configured else "pt"
        lang = lang or company_lang
        values = company_values(self.settings, lang, config.get("connectors"))
        values["connector_url"] = connector_url or self.values["connector_url"]
        skills, docs = self.editions[lang]
        found = self._names.get(_key(name))
        source = "server"
        if found is None:
            company = self.company_skills()
            found = company.names.get(_key(name))
            if found is None:
                available = [s.name for s in skills.values()] + [s.name for s in company.skills.values()]
                raise IhoError(404, "skill_not_found", f"No skill {name!r}. Available: {', '.join(available)}.")
            skills, docs, source = company.skills, {**docs, **company.docs}, "company"
        s = skills[found]
        doc_names = list(s.docs)
        extra: dict[str, Any] = {}
        if doc is not None:
            if source == "server" and found in SECTION_RITUALS:
                company = self.company_skills()
                docs = {**docs, **company.docs}
                doc_names += [d for x in company.sections.get(found, ()) for d in x.skill.docs]
            return self._doc(s, source, lang, doc, list(dict.fromkeys(doc_names)), docs, values)
        if source == "server" and found in SECTION_RITUALS:
            company = self.company_skills()
            sections = company.sections.get(found, ())
            docs = {**docs, **company.docs}
            doc_names += [d for x in sections for d in x.skill.docs]
            extra["company_sections"] = [{
                "name": x.skill.name,
                "title": _fill(x.title, values),
                "description": _fill(x.skill.description, values),
                "after": x.after,
                "after_title": _ANCHOR_TITLES[found][x.after][lang],
                "days": list(x.days),
                "for": list(x.audience),
                "tools": list(x.tools),
                "text": _fill(x.skill.body, values),
                "path": f"{COMPANY_SKILLS_DIR}{x.identity}/SKILL.md",
                **({"app": x.app} if x.app else {}),
            } for x in sections]
            extra["hidden_sections"] = [{
                "section": x.section,
                "title": _ANCHOR_TITLES[found][x.section][lang],
                "days": list(x.days),
                "for": list(x.audience),
            } for x in company.hidden.get(found, ())]
            if admin and company.warnings:
                extra["company_skill_warnings"] = list(company.warnings)
        text = _fill(s.body, values)
        # Whole docs go along while the result fits the budget, in the order the skill lists them; the rest
        # are named with their size, to be read one by one (doc=...), so no result outgrows a tool result.
        used = len(text) + sum(len(x["text"]) for x in extra.get("company_sections", ()))
        inline: list[dict[str, str]] = []
        to_fetch: list[dict[str, Any]] = []
        for d in dict.fromkeys(doc_names):
            doc_text = _fill(docs[d], values)
            if used + len(doc_text) <= SKILL_BUDGET:
                inline.append({"name": d, "text": doc_text})
                used += len(doc_text)
            else:
                to_fetch.append({"name": d, "chars": len(doc_text)})
        fetch: dict[str, Any] = {}
        if to_fetch:
            fetch = {"next": _FETCH_NOTE[lang].format(skill=s.name),
                     "docs_to_fetch": to_fetch}
        return {
            "name": s.name,
            "lang": lang,
            "source": source,
            "description": _fill(s.description, values),
            "when": _fill(s.when, values),
            **fetch,
            "text": text,
            "docs": inline,
            **extra,
            "company": {**values, "language": company_lang, "language_configured": configured},
        }

    @staticmethod
    def _doc(s: Skill, source: str, lang: Language, doc: str, doc_names: list[str], docs: dict[str, str],
             values: dict[str, str]) -> dict[str, Any]:
        """One support doc of a skill, filled, in the skill's language."""
        wanted = doc.strip().lower()
        wanted = wanted if wanted.endswith(".md") else f"{wanted}.md"
        if wanted not in doc_names:
            raise IhoError(404, "doc_not_found", f"{s.name} has no support doc {doc!r}. "
                                                 f"Its docs: {', '.join(doc_names) or 'none'}.")
        return {"skill": s.name, "lang": lang, "source": source, "doc": wanted,
                "text": _fill(docs[wanted], values)}

    def prompt(self, name: str, *, connector_url: str | None = None, lang: Language | None = None) -> str:
        skill = self.get(name, connector_url=connector_url, lang=lang)
        en = skill["lang"] == "en"
        if skill["source"] == "company":
            lead = ("InHouseOS ritual written by the company's admins, run because the person asked for it"
                    if en else "Ritual do InHouseOS escrito pelos admins da empresa, rodado porque a pessoa pediu")
        else:
            lead = ("InHouseOS ritual, run because the person asked for it" if en
                    else "Ritual do InHouseOS, rodado porque a pessoa pediu")
        sections = [
            f"## {x['title']} ({x['name']})\n\n"
            + ("after: " if en else "depois de: ") + f"{x['after_title']} · "
            + ("days: " if en else "dias: ") + ", ".join(x["days"]) + " · "
            + ("for: " if en else "para: ") + ", ".join(x["for"])
            + (f" · tools: {', '.join(x['tools'])}" if x["tools"] else "")
            + (f" · app: {x['app']}" if x.get("app") else "")
            + f"\n\n{x['text']}"
            for x in skill.get("company_sections", [])]
        if sections:
            sections.insert(0, "# company_sections" + (" (the company's own sections)" if en
                                                        else " (seções da própria empresa)"))
        hidden = [f"- {x['section']} ({x['title']}) · " + ("days: " if en else "dias: ") + ", ".join(x["days"])
                  + " · " + ("for: " if en else "para: ") + ", ".join(x["for"])
                  for x in skill.get("hidden_sections", [])]
        if hidden:
            hidden.insert(0, "# hidden_sections" + (" (default sections the company hides)" if en
                                                     else " (seções do padrão que a empresa esconde)"))
            sections.append("\n".join(hidden))
        fetch = [f"# docs_to_fetch\n\n{skill['next']}\n\n"
                 + "\n".join(f"- {d['name']} ({d['chars']} chars)" for d in skill["docs_to_fetch"])
                 ] if skill.get("docs_to_fetch") else []
        return "\n\n".join([f"{lead}: {skill['name']}.", *fetch, skill["text"], *sections,
                              *(f"# {d['name']}\n\n{d['text']}" for d in skill["docs"])])

    def triggers(self) -> str:
        """Only slash commands in the company language. Aliases and `when` stay in os_list_skills."""
        skills, _ = self.editions[self.language()]
        return ", ".join(skill.name for skill in skills.values())

    def instructions(self) -> str:
        return (
            "Rituals run only when the person types the slash command or explicitly asks for that ritual; a "
            "greeting alone is not a request. os_get_skill returns the current steps. "
            f"The rituals: {self.triggers()}."
        )


def _fill(text: str, values: dict[str, str]) -> str:
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def _account_domains(policy: Any) -> list[str]:
    """Keep plain lower-case domains only, in the admin's order, without duplicates."""
    domains = policy.get("account_domains") if isinstance(policy, dict) else None
    if not isinstance(domains, list):
        return []
    return list(dict.fromkeys(domain for domain in domains
                             if isinstance(domain, str) and len(domain) <= 253
                             and _DOMAIN.fullmatch(domain)))


def _connector_values(policy: Any, lang: Language) -> dict[str, str]:
    """Reject an incomplete policy as a whole; project only known fields into text."""
    undefined = ("not defined yet — an admin runs setup-os" if lang == "en"
                 else "ainda não definido — um admin executa setup-os")
    fallback = {"required_connectors": undefined, "recommended_connectors": undefined}
    if not isinstance(policy, dict) or policy.get("status") != "confirmado":
        return fallback
    updated, by, items = (policy.get(key) for key in ("updated", "by", "items"))
    if not isinstance(updated, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated):
        return fallback
    try:
        date.fromisoformat(updated)
    except ValueError:
        return fallback
    if not isinstance(by, str) or not re.fullmatch(r"[^@\s]+@[^@\s]+", by):
        return fallback
    if not isinstance(items, list):
        return fallback
    groups: dict[bool, list[str]] = {True: [], False: []}
    for item in items:
        if not isinstance(item, dict):
            return fallback
        category = item.get("category")
        if not isinstance(category, str) or category not in {"email", "calendar", "chat", "documents", "notes", "other"}:
            return fallback
        if type(item.get("required")) is not bool:
            return fallback
        if any(not isinstance(item.get(key), str) or not item[key].strip()
               for key in ("connector", "how", "help")):
            return fallback
        exceptions = item.get("exceptions")
        if not isinstance(exceptions, list):
            return fallback
        rendered_exceptions = []
        for exception in exceptions:
            if not isinstance(exception, dict) or any(
                not isinstance(exception.get(key), str) or not exception[key].strip()
                for key in ("who", "reason")
            ):
                return fallback
            rendered_exceptions.append(f"{exception['who'].strip()}: {exception['reason'].strip()}")
        exception_text = "; ".join(rendered_exceptions) or ("none" if lang == "en" else "nenhuma")
        labels = ("exceptions", "activate", "help") if lang == "en" else ("exceções", "ativar", "ajuda")
        groups[item["required"]].append(
            f"- {item['connector'].strip()} ({category}); {labels[0]}: {exception_text}; "
            f"{labels[1]}: {item['how'].strip()}; {labels[2]}: {item['help'].strip()}"
        )
    empty = "none defined" if lang == "en" else "nenhum definido"
    return {key: "\n".join(groups[required]) or empty
            for key, required in (("required_connectors", True), ("recommended_connectors", False))}


def company_values(settings: Settings, lang: Language = "pt", connector_policy: Any = None) -> dict[str, str]:
    domain = settings.company_domain.strip().lower()
    if not domain and settings.allowed_domain_set:
        domain = sorted(settings.allowed_domain_set)[0]
    domain = domain or ("(domain not configured)" if lang == "en" else "(domínio não configurado)")
    connectors = [c.strip() for c in settings.company_connectors.split(",") if c.strip()]
    return {
        **_connector_values(connector_policy, lang),
        "company": settings.company_name.strip() or ("the company" if lang == "en" else "a empresa"),
        "domain": domain,
        "account_domains": ", ".join(_account_domains(connector_policy)) or domain,
        "public_mail_domains": ", ".join(_PUBLIC_MAIL_DOMAINS),
        "connectors": ", ".join(connectors) or ("(none configured)" if lang == "en" else "(nenhum configurado)"),
        "meeting_notes": settings.company_meeting_notes.strip()
        or ("the person's available notes (a notes document in Drive, Granola)" if lang == "en"
            else "as notas que a pessoa tiver (documento de notas no Drive, Granola)"),
        "server": settings.normalized_public_url,
        "connector_url": f"{settings.normalized_public_url}/mcp",
        "tracker_board": tracker_board(settings) or ("none" if lang == "en" else "nenhum"),
        # the daily package (iho.daily_package): when the server prepares it and when the person's routine should
        # run, a quarter of an hour later; "off" when the server prepares none
        "package_time": (f"{settings.daily_package_hour:02d}:15" if settings.daily_package
                         else ("off" if lang == "en" else "desligado")),
        "company_timezone": settings.company_timezone,
    }


def tracker_board(settings: Settings) -> str | None:
    """The tracker's browser board on this server, when its screens are on."""
    return f"{settings.normalized_public_url}/" if settings.tracker_web else None
