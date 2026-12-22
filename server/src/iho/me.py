"""What the model needs to know about the person before acting, in one place of their own brain (LAB-433).

Before, it was spread over five files in four formats: the ritual preferences inside the schema (BRAIN.md, or
CLAUDE.md in older brains), autosave in wiki/settings.json, the connectors in wiki/me/connectors.md, the
person's own page in wiki/people/<email>.md and the short memory in wiki/memory.md. Now:

- wiki/me/settings.json (ME_SETTINGS): what the server reads and validates, written only by brain_set_me, one
  change per commit with its reason: `settings` (autosave), `permissions` per kind of action (the levels the
  agent may act on; LAB-427 runs them), `style` (tone, channel and hours, per audience) and `preferences` (short
  notes for the rituals, by key). Anything an older file held that the server does not know stays in `legacy`.
- wiki/me/about.md (ME_ABOUT): the person's free text, in Markdown, edited like any page.
- wiki/me/connectors.md: as before (the rituals keep it).

The person's own page and the short memory stay where the rituals write them; brain_me reads all of it and
returns one briefing. A brain from before keeps working: until its first brain_set_me, everything is read from
the old places (`migrate` without writing); that first write moves it, in a commit of its own, losing nothing.
"""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

ME_DIR = "wiki/me/"
ME_SETTINGS = "wiki/me/settings.json"
ME_ABOUT = "wiki/me/about.md"
ME_CONNECTORS = "wiki/me/connectors.md"
MEMORY = "wiki/memory.md"
LEGACY_SETTINGS = "wiki/settings.json"
SCHEMAS = ("BRAIN.md", "CLAUDE.md")
PREFERENCE_HEADINGS = ("## ritual preferences", "## preferências para os rituais", "## preferencias para os rituais")
SECTIONS = ("settings", "permissions", "style", "preferences")
VERSION = 1

# Permission levels per kind of action. Anything not listed is prepare_and_ask.
LEVELS = ("do_and_tell", "prepare_and_ask", "never")
DEFAULT_LEVEL = "prepare_and_ask"
LEVEL_TEXT = {
    "pt": {"do_and_tell": "faz e avisa depois", "prepare_and_ask": "prepara e pede o ok", "never": "nunca"},
    "en": {"do_and_tell": "does it and tells afterwards", "prepare_and_ask": "prepares it and asks for the OK",
           "never": "never"},
}
# The kinds of action a permission covers. LAB-427 adds to this list; a level for a kind not here is refused.
ACTIONS = {
    "follow_up_colleague": {"pt": "cobrar o prazo de um colega", "en": "follow up a colleague on a deadline"},
    "update_action": {"pt": "atualizar uma OL (nota, prazo, status)", "en": "update an action (note, due date, status)"},
    "draft_email_reply": {"pt": "preparar a resposta de um e-mail (rascunho)", "en": "draft an email reply"},
    "schedule_meeting": {"pt": "marcar reunião interna", "en": "schedule an internal meeting"},
}
# What no permission unlocks, whatever the level says.
LIMITS = {
    "pt": "dinheiro, mensagem para fora da empresa, apagar dados, decisão que afeta outras pessoas (passa pela "
          "aprovação) e dado sensível",
    "en": "money, messages outside the company, deleting data, decisions that affect other people (they go "
          "through approval) and sensitive data",
}
STYLE_ASPECTS = ("tone", "channel", "hours")
STYLE_TEXT = {"pt": {"tone": "Tom", "channel": "Canal", "hours": "Horário"},
              "en": {"tone": "Tone", "channel": "Channel", "hours": "Hours"}}
TEXT_MAX = 300
NOTE_MAX = 300
PAGE_MAX = 4000
_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_AUDIENCE = re.compile(r"^[a-z][a-z0-9_-]{0,29}$")
_BULLET = re.compile(r"^\s{0,3}[-*+]\s+(.*)$")
_PLACEHOLDER = re.compile(r"^_\(.*\)_$", re.S)
_COMMENT = re.compile(r"<!--.*?-->", re.S)


class MeError(ValueError):
    """A change brain_set_me refuses: code and a message that says what is accepted."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def empty() -> dict[str, Any]:
    return {"version": VERSION, "settings": {}, "permissions": {}, "style": {}, "preferences": {}}


def _text(data: bytes | None) -> str:
    return data.decode("utf-8", "replace") if data else ""


def _one_line(value: str) -> str:
    return " ".join(str(value).split())


def slug(text: str, taken: set[str] | frozenset[str] = frozenset()) -> str:
    bare = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()
    words = re.findall(r"[a-z0-9]+", bare)[:5]
    base = "-".join(words)[:40].strip("-") or "pref"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}-{n}", n + 1
    return key


# ---------------------------------------------------------------- reading what is there
def _clean(doc: Any) -> tuple[dict[str, Any], list[str]]:
    """A stored document, keeping only what has the expected shape; what was dropped goes to `legacy`."""
    out, problems = empty(), []
    if not isinstance(doc, dict):
        return out, ["wiki/me/settings.json is not a JSON object"]
    legacy = dict(doc.get("legacy") or {}) if isinstance(doc.get("legacy"), dict) else {}
    settings = doc.get("settings") if isinstance(doc.get("settings"), dict) else {}
    for k, v in settings.items():
        if k == "autosave" and isinstance(v, bool) or k == "autosave_answered" and isinstance(v, str):
            out["settings"][k] = v
        else:
            legacy[f"settings.{k}"] = v
    for k, v in (doc.get("permissions") or {}).items() if isinstance(doc.get("permissions"), dict) else ():
        if k in ACTIONS and isinstance(v, dict) and v.get("level") in LEVELS:
            out["permissions"][k] = {f: v[f] for f in ("level", "note", "since") if isinstance(v.get(f), str)}
        else:
            legacy[f"permissions.{k}"] = v
            problems.append(f"permission {k!r} is not valid and is not applied")
    for aspect, entries in (doc.get("style") or {}).items() if isinstance(doc.get("style"), dict) else ():
        if aspect in STYLE_ASPECTS and isinstance(entries, dict):
            for audience, v in entries.items():
                if _AUDIENCE.match(str(audience)) and isinstance(v, str) and v.strip():
                    out["style"].setdefault(aspect, {})[audience] = v
                else:
                    legacy[f"style.{aspect}.{audience}"] = v
        else:
            legacy[f"style.{aspect}"] = entries
    for k, v in (doc.get("preferences") or {}).items() if isinstance(doc.get("preferences"), dict) else ():
        if _SLUG.match(str(k)) and isinstance(v, str) and v.strip():
            out["preferences"][k] = v
        else:
            legacy[f"preferences.{k}"] = v
    for k, v in doc.items():
        if k not in (*SECTIONS, "version", "legacy"):
            legacy[k] = v
    if legacy:
        out["legacy"] = legacy
    return out, problems


def _preference_section(text: str) -> tuple[int, int] | None:
    """(first, end) line indexes of the body of the ritual preferences section of a schema, or None."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip().lower() in PREFERENCE_HEADINGS:
            end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith(("## ", "# "))), len(lines))
            return i + 1, end
    return None


def _split_preferences(body: list[str]) -> tuple[list[str], str]:
    """Bullets of the section (continuation lines joined) and whatever else it said, placeholders left out."""
    bullets: list[str] = []
    rest: list[str] = []
    for line in body:
        m = _BULLET.match(line)
        if m:
            bullets.append(m.group(1).strip())
        elif bullets and line.startswith((" ", "\t")) and line.strip() and not rest:
            bullets[-1] += " " + line.strip()
        elif line.strip() and not _PLACEHOLDER.match(line.strip()):
            rest.append(line)
    return [b for b in bullets if b], "\n".join(rest).strip()


def _schema(files: dict[str, bytes]) -> str | None:
    return next((p for p in SCHEMAS if p in files), None)


def migrate(files: dict[str, bytes]) -> dict[str, Any]:
    """What the old places of a brain say, in the new form, without writing: {doc, about, schema, schema_text,
    sources}. `about` is the free text of the old preferences section (or ""), `schema_text` the schema with
    that section pointing to wiki/me/ (None when there is no section or nothing in it), `sources` the old paths that held
    something."""
    doc, sources = empty(), []
    if LEGACY_SETTINGS in files:
        sources.append(LEGACY_SETTINGS)
        try:
            old = json.loads(_text(files[LEGACY_SETTINGS]))
        except ValueError:
            old = {"unreadable": _text(files[LEGACY_SETTINGS])}
        if not isinstance(old, dict):
            old = {"unreadable": old}
        for k, v in old.items():
            if k == "autosave" and isinstance(v, bool) or k == "autosave_answered" and isinstance(v, str):
                doc["settings"][k] = v
            else:
                doc.setdefault("legacy", {})[k] = v
    about, schema_text = "", None
    schema = _schema(files)
    if schema:
        text = _text(files[schema])
        span = _preference_section(text)
        if span:
            lines = text.splitlines()
            bullets, about = _split_preferences(lines[span[0]:span[1]])
            for b in bullets:
                doc["preferences"][slug(b, set(doc["preferences"]))] = _one_line(b)
            if not (bullets or about):  # only the pointer or the template's placeholder: nothing to move
                return {"doc": doc, "about": "", "schema": schema, "schema_text": None, "sources": sources}
            sources.append(schema)
            pt = lines[span[0] - 1].strip().lower() != PREFERENCE_HEADINGS[0]
            pointer = ("_(Agora em `wiki/me/`: configurações, permissões, estilo e preferências para os rituais em "
                       "`settings.json`; o texto livre da pessoa em `about.md`.)_" if pt else
                       "_(Now in `wiki/me/`: settings, permissions, style and ritual preferences in `settings.json`; "
                       "the person's free text in `about.md`.)_")
            new = lines[:span[0]] + ["", pointer, ""] + lines[span[1]:]
            schema_text = "\n".join(new).rstrip("\n") + "\n"
    return {"doc": doc, "about": about, "schema": schema, "schema_text": schema_text, "sources": sources}


def load(files: dict[str, bytes]) -> dict[str, Any]:
    """The person's settings as the server applies them: {doc, migrated, sources, problems}. Before the first
    brain_set_me (no wiki/me/settings.json), read from the old places."""
    if ME_SETTINGS in files:
        try:
            raw = json.loads(_text(files[ME_SETTINGS]))
        except ValueError:
            doc, problems = empty(), ["wiki/me/settings.json is not valid JSON; defaults apply"]
            doc["legacy"] = {"unreadable": _text(files[ME_SETTINGS])}
            return {"doc": doc, "migrated": True, "sources": [], "problems": problems}
        doc, problems = _clean(raw)
        return {"doc": doc, "migrated": True, "sources": [], "problems": problems}
    old = migrate(files)
    return {"doc": old["doc"], "migrated": False, "sources": old["sources"], "problems": []}


def autosave(doc: dict[str, Any]) -> bool:
    """Automatic notes are off only when the person said no (false)."""
    return doc.get("settings", {}).get("autosave") is not False


def about_page(lang: str, body: str = "") -> bytes:
    title = "Sobre mim" if lang == "pt" else "About me"
    hint = ("<!-- Texto livre da pessoa sobre como ela trabalha, nas palavras dela. Configurações, permissões, estilo "
            "e preferências para os rituais ficam em settings.json, que só muda pela tool do servidor. -->"
            if lang == "pt" else
            "<!-- The person's own words on how they work. Settings, permissions, style and ritual preferences live "
            "in settings.json, which changes only through the server's tool. -->")
    text = f"---\ntitle: {title}\nvisibility: private\n---\n\n# {title}\n\n{hint}\n"
    return (text + (f"\n{body.strip()}\n" if body.strip() else "")).encode("utf-8")


def dump(doc: dict[str, Any]) -> bytes:
    ordered = {"version": VERSION, **{s: doc.get(s, {}) for s in SECTIONS}}
    if doc.get("legacy"):
        ordered["legacy"] = doc["legacy"]
    return (json.dumps(ordered, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


# ---------------------------------------------------------------- one change
def apply(doc: dict[str, Any], section: str, key: str, value: Any, note: str | None, day: str) -> dict[str, Any]:
    """`doc` with one validated change (a copy). value None removes the entry (permissions: back to the
    default). Raises MeError with what is accepted."""
    doc = json.loads(json.dumps(doc))
    for s in SECTIONS:
        doc.setdefault(s, {})
    key = (key or "").strip()
    if section not in SECTIONS:
        raise MeError("invalid_section", f"section is one of {', '.join(SECTIONS)}.")
    if note is not None and section != "permissions":
        raise MeError("invalid_note", "note goes only with a permission (its scope or condition).")
    if section == "settings":
        if key != "autosave":
            raise MeError("invalid_key", "settings has one key: autosave (true or false).")
        if not isinstance(value, bool):
            raise MeError("invalid_value", "autosave is true or false.")
        doc["settings"].update(autosave=value, autosave_answered=day)
    elif section == "permissions":
        if key not in ACTIONS:
            raise MeError("invalid_key", "Kinds of action: " + "; ".join(f"{k} ({v['en']})" for k, v in ACTIONS.items())
                          + ".")
        if value is None:
            doc["permissions"].pop(key, None)
        elif value not in LEVELS:
            raise MeError("invalid_value", f"A permission level is one of {', '.join(LEVELS)} (null: back to "
                                           f"{DEFAULT_LEVEL}).")
        else:
            entry = {"level": value, "since": day}
            if note and note.strip():
                if len(note) > NOTE_MAX:
                    raise MeError("invalid_note", f"note has at most {NOTE_MAX} characters.")
                entry["note"] = _one_line(note)
            doc["permissions"][key] = entry
    elif section == "style":
        aspect, _, audience = key.partition(".")
        if aspect not in STYLE_ASPECTS or not _AUDIENCE.match(audience):
            raise MeError("invalid_key", "A style key is <aspect>.<audience>: aspect tone, channel or hours; "
                                         "audience a short lowercase word such as default, team, clients, "
                                         "leadership (e.g. tone.team).")
        if value is None:
            doc["style"].get(aspect, {}).pop(audience, None)
            if not doc["style"].get(aspect):
                doc["style"].pop(aspect, None)
        else:
            doc["style"].setdefault(aspect, {})[audience] = _check_text(value)
    else:
        if not _SLUG.match(key):
            raise MeError("invalid_key", "A preference key is a short lowercase slug (letters, digits, - or _), "
                                         "e.g. no-meetings-before-10.")
        if value is None:
            if key not in doc["preferences"]:
                raise MeError("not_found", f"No preference {key!r}. Keys: {', '.join(doc['preferences']) or 'none'}.")
            doc["preferences"].pop(key)
        else:
            doc["preferences"][key] = _check_text(value)
    return doc


def _check_text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MeError("invalid_value", "The value is a short text (null removes it).")
    if len(value) > TEXT_MAX:
        raise MeError("invalid_value", f"At most {TEXT_MAX} characters: one short line.")
    return _one_line(value)


# ---------------------------------------------------------------- the briefing
def _body(data: bytes | None, limit: int = PAGE_MAX) -> tuple[str, str | None]:
    """A page without frontmatter or HTML comments, capped; and its `updated` when it has one."""
    text = _text(data)
    updated = None
    if text.startswith("---\n") and (end := text.find("\n---", 4)) >= 0:
        m = re.search(r"^updated:\s*(\S+)", text[4:end], re.M)
        updated = m.group(1) if m else None
        text = text[end + 4:]
    text = _COMMENT.sub("", text).strip()
    if len(text) > limit:
        text = text[:limit].rsplit("\n", 1)[0] + "\n…"
    return text, updated


def missing_connectors(data: bytes | None) -> list[str]:
    """Connectors whose status is `missing` in the connectors table."""
    out = []
    for line in _text(data).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[1].lower() == "missing":
            out.append(cells[0])
    return out


def view(files: dict[str, bytes], email: str, lang: str, org: dict[str, Any] | None = None) -> dict[str, Any]:
    """Everything brain_me returns, as data (the JSON form, and what the Markdown is made from)."""
    lang = lang if lang in LEVEL_TEXT else "pt"
    state = load(files)
    doc = state["doc"]
    about = re.sub(r"\A#[^\n]*\n?", "", _body(files.get(ME_ABOUT))[0]).strip() if ME_ABOUT in files else (
        migrate(files)["about"] if not state["migrated"] else "")
    own = f"wiki/people/{email}.md"
    memory, memory_updated = _body(files.get(MEMORY)) if MEMORY in files else ("", None)
    connectors = _body(files.get(ME_CONNECTORS))[0] if ME_CONNECTORS in files else ""
    perms = {k: {"action": ACTIONS[k][lang], **doc["permissions"].get(k, {"level": DEFAULT_LEVEL})} for k in ACTIONS}
    return {
        "email": email, "org": org or {},
        "autosave": autosave(doc), "autosave_answered": doc["settings"].get("autosave_answered"),
        "permissions": perms, "default_level": DEFAULT_LEVEL, "limits": LIMITS[lang],
        "style": doc["style"], "preferences": doc["preferences"], "about": about,
        "connectors": connectors, "missing_connectors": missing_connectors(files.get(ME_CONNECTORS)),
        "own_page": {"path": own, "text": _body(files.get(own))[0] if own in files else None},
        "memory": {"path": MEMORY, "updated": memory_updated, "text": memory or None},
        "stored_in": ME_SETTINGS if state["migrated"] else None,
        "old_places": state["sources"], "problems": state["problems"],
    }


_MD = {
    "pt": {
        "title": "Sobre {email}", "settings": "Configurações",
        "autosave_on": "Anotações automáticas (autosave): **ligadas**. Sessões, rascunho do dia, memória curta e as "
                       "páginas dos rituais são gravados sem pedir a cada vez, e a resposta diz o que anotou.",
        "autosave_off": "Anotações automáticas (autosave): **desligadas**. Nada é anotado sem ela pedir; os rituais "
                        "mostram o que gravariam e só gravam com o ok dela.",
        "answered": " (resposta de {day})", "never_answered": " (nunca respondeu: ligadas por padrão)",
        "org": "Gestor: {manager}. Papéis: {roles}. Liderados diretos: {reports}.",
        "permissions": "Permissões por tipo de ação",
        "perm_intro": "O que o agente pode fazer sozinho por ela. Tipo não listado: {default}.",
        "perm_default": " (padrão)", "limits": "Nenhuma permissão libera: {limits}.",
        "style": "Estilo", "preferences": "Preferências para os rituais", "about": "Nas palavras dela ({path})",
        "connectors": "Conectores ({path})", "missing": "Faltam conectar: {names}.", "none_missing": "Nenhum faltando.",
        "own_page": "Página dela ({path})", "memory": "Memória curta ({path}, atualizada em {day})",
        "empty": "(nada registrado)", "old": "Ainda nos lugares antigos ({paths}); vão para wiki/me/ na primeira "
                                             "mudança por brain_set_me.",
        "change": "Para mudar configuração, permissão, estilo ou preferência: brain_set_me, com o motivo (nunca "
                  "editar o JSON). O texto livre fica em {about}.",
    },
    "en": {
        "title": "About {email}", "settings": "Settings",
        "autosave_on": "Automatic notes (autosave): **on**. Sessions, the day's draft, the short memory and the "
                       "ritual pages are written without asking each time, and the answer says what was noted.",
        "autosave_off": "Automatic notes (autosave): **off**. Nothing is noted unless they ask; the rituals show what "
                        "they would write and write only with their OK.",
        "answered": " (answered on {day})", "never_answered": " (never answered: on by default)",
        "org": "Manager: {manager}. Roles: {roles}. Direct reports: {reports}.",
        "permissions": "Permissions per kind of action",
        "perm_intro": "What the agent may do on their behalf. Any kind not listed: {default}.",
        "perm_default": " (default)", "limits": "No permission unlocks: {limits}.",
        "style": "Style", "preferences": "Ritual preferences", "about": "In their own words ({path})",
        "connectors": "Connectors ({path})", "missing": "Not connected yet: {names}.", "none_missing": "None missing.",
        "own_page": "Their page ({path})", "memory": "Short memory ({path}, updated on {day})",
        "empty": "(nothing recorded)", "old": "Still in the old places ({paths}); they move to wiki/me/ on the first "
                                              "change through brain_set_me.",
        "change": "To change a setting, permission, style or preference: brain_set_me, with the reason (never edit "
                  "the JSON). The free text is {about}.",
    },
}


def markdown(v: dict[str, Any], lang: str) -> str:
    t = _MD[lang if lang in _MD else "pt"]
    lt = LEVEL_TEXT[lang if lang in LEVEL_TEXT else "pt"]
    out = [f"# {t['title'].format(email=v['email'])}", ""]
    org = v["org"]
    if org.get("manager_email") or org.get("roles") or org.get("reports"):
        out += [t["org"].format(manager=org.get("manager_email") or "—", roles=", ".join(org.get("roles", [])) or "—",
                                reports=", ".join(org.get("reports", [])) or "—"), ""]
    answered = (t["answered"].format(day=v["autosave_answered"]) if v["autosave_answered"]
                else t["never_answered"] if v["autosave"] else "")
    out += [f"## {t['settings']}", "", "- " + t["autosave_on" if v["autosave"] else "autosave_off"] + answered, ""]
    out += [f"## {t['permissions']}", "", t["perm_intro"].format(default=lt[v["default_level"]]), ""]
    for key, p in v["permissions"].items():
        default = t["perm_default"] if "since" not in p else ""
        line = f"- {p['action']} (`{key}`): **{lt[p['level']]}** (`{p['level']}`){default}"
        if p.get("note"):
            line += f": {p['note']}"
        if p.get("since"):
            line += f" (desde {p['since']})" if lang == "pt" else f" (since {p['since']})"
        out.append(line)
    out += ["", t["limits"].format(limits=v["limits"]), ""]
    out += [f"## {t['style']}", ""]
    style_lines = [f"- {STYLE_TEXT[lang if lang in STYLE_TEXT else 'pt'][a]}, {aud} (`{a}.{aud}`): {text}"
                   for a in STYLE_ASPECTS for aud, text in v["style"].get(a, {}).items()]
    out += (style_lines or [t["empty"]]) + [""]
    out += [f"## {t['preferences']}", ""]
    out += ([f"- {text} (`{k}`)" for k, text in v["preferences"].items()] or [t["empty"]]) + [""]
    out += [f"## {t['about'].format(path=ME_ABOUT)}", "", v["about"] or t["empty"], ""]
    out += [f"## {t['connectors'].format(path=ME_CONNECTORS)}", ""]
    if v["connectors"]:
        out += [t["missing"].format(names=", ".join(v["missing_connectors"])) if v["missing_connectors"]
                else t["none_missing"], "", v["connectors"], ""]
    else:
        out += [t["empty"], ""]
    page = v["own_page"]
    out += [f"## {t['own_page'].format(path=page['path'])}", "", page["text"] or t["empty"], ""]
    mem = v["memory"]
    out += [f"## {t['memory'].format(path=mem['path'], day=mem['updated'] or '—')}", "", mem["text"] or t["empty"], ""]
    if v["old_places"]:
        out += [t["old"].format(paths=", ".join(v["old_places"])), ""]
    if v["problems"]:
        out += ["- " + p for p in v["problems"]] + [""]
    out.append(t["change"].format(about=ME_ABOUT))
    return "\n".join(out).rstrip() + "\n"
