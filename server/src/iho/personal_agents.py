"""Owner-authored tasks in the Playbook, validated and cached at each head."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import yaml

from iho.actor import Actor
from iho.brains import Brains, _CompassLoader, _EMAIL
from iho.errors import IhoError

FOLDER = "personal-agents"
_SLUG = re.compile(r"[a-z][a-z0-9-]{0,63}\Z")
_INPUT = re.compile(r"[a-z][a-z0-9_]{0,39}\Z")
_REQUIRED = {"name", "description", "inputs", "tools", "limits", "approval"}


def reserved(path: str) -> bool:
    return path == FOLDER or path.startswith(FOLDER + "/")


def _invalid(message: str) -> IhoError:
    return IhoError(400, "invalid_personal_agent", message)


def identity(path: str) -> tuple[str, str]:
    parts = path.split("/")
    if (len(parts) != 3 or parts[0] != FOLDER or not _EMAIL.fullmatch(parts[1])
            or not parts[2].endswith(".md") or not _SLUG.fullmatch(parts[2][:-3])):
        raise _invalid("Use personal-agents/<lowercase email>/<slug>.md; slug uses lowercase letters, "
                       "digits and hyphens, starts with a letter, and has at most 64 characters.")
    return parts[1], parts[2][:-3]


def check_owner(brains: Brains, actor: Actor, path: str, *, delete: bool) -> None:
    owner, _ = identity(path)
    if (actor.is_agent or not brains.access.active(actor) or not (
            (actor.email == owner and brains.access.member(actor))
            or (delete and brains.access.is_admin(actor)))):
        raise IhoError(403, "personal_agent_owner_only", "Only the active human owner can publish or change "
                       "a personal agent; the owner or an admin can delete it.")


def parse(path: str, data: bytes, max_bytes: int) -> dict[str, Any]:
    owner, slug = identity(path)
    if len(data) > max_bytes:
        raise _invalid(f"Personal agent must be within max_file_bytes ({max_bytes} bytes).")
    try:
        lines = data.decode("utf-8").splitlines(keepends=True)
        if not lines or lines[0].strip() != "---":
            raise ValueError("YAML frontmatter is required between leading --- lines.")
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
        meta = yaml.load("".join(lines[1:end]), Loader=_CompassLoader)
    except (UnicodeDecodeError, ValueError, StopIteration, yaml.YAMLError, RecursionError) as exc:
        raise _invalid("Provide UTF-8 YAML frontmatter between --- lines, with no duplicate keys.") from exc
    if not isinstance(meta, dict):
        raise _invalid("Frontmatter must be a mapping.")
    missing = _REQUIRED - meta.keys()
    unknown = meta.keys() - _REQUIRED - {"owner"}
    if missing:
        raise _invalid(f"Missing frontmatter keys: {', '.join(sorted(missing))}.")
    if unknown:
        raise _invalid(f"Unknown frontmatter keys: {', '.join(sorted(map(str, unknown)))}.")
    name, description = meta["name"], meta["description"]
    if not isinstance(name, str) or not 2 <= len(name.strip()) or len(name) > 80:
        raise _invalid("name must be a string of 2 to 80 characters.")
    if (not isinstance(description, str) or not description.strip() or len(description) > 300
            or description.splitlines() != [description]):
        raise _invalid("description must be a nonempty single-line string of at most 300 characters.")
    inputs = meta["inputs"]
    if not isinstance(inputs, list):
        raise _invalid("inputs must be a list of mappings with name, description and optional required.")
    names: set[str] = set()
    normalized = []
    for entry in inputs:
        if (not isinstance(entry, dict) or entry.keys() - {"name", "description", "required"}
                or not isinstance(entry.get("name"), str) or not _INPUT.fullmatch(entry["name"])
                or entry["name"] in names or not isinstance(entry.get("description"), str)
                or not entry["description"].strip() or not isinstance(entry.get("required", False), bool)):
            raise _invalid("Each input needs a unique name ([a-z][a-z0-9_]{0,39}), a nonempty description, "
                           "and an optional boolean required; no other keys are allowed.")
        names.add(entry["name"])
        normalized.append({**entry, "required": entry.get("required", False)})
    if (not isinstance(meta["tools"], list) or not meta["tools"]
            or any(not isinstance(tool, str) or not tool.strip() for tool in meta["tools"])):
        raise _invalid("tools must be a nonempty list of nonempty strings.")
    for key in ("limits", "approval"):
        if not isinstance(meta[key], str) or not meta[key].strip():
            raise _invalid(f"{key} must be a nonempty string.")
    if "owner" in meta and meta["owner"] != owner:
        raise _invalid("owner must equal the lowercase email in the path.")
    body = "".join(lines[end + 1:]).lstrip("\r\n")
    if not body.strip():
        raise _invalid("Add a nonempty Markdown body after the frontmatter.")
    return {**meta, "inputs": normalized, "owner_email": owner, "slug": slug,
            "ref": f"{owner}/{slug}", "path": path, "text": body}


@dataclass(frozen=True)
class Catalog:
    head: str | None
    agents: dict[str, dict[str, Any]]
    warnings: tuple[dict[str, str], ...]


class PersonalAgents:
    def __init__(self, brains: Brains):
        self.brains = brains
        self._cached = Catalog(None, {}, ())

    def _catalog(self) -> Catalog:
        git = self.brains.git
        head = git.head("company") if git.exists("company") else None
        if self._cached.head == head:
            return self._cached
        agents, warnings = {}, []
        for path, data in sorted(git.files("company", head, prefix=FOLDER).items()):
            try:
                agent = parse(path, data, self.brains.s.max_file_bytes)
                agents[agent["ref"]] = agent
            except IhoError as exc:
                warnings.append({"path": path, "code": exc.code, "message": exc.message})
        loaded = Catalog(head, agents, tuple(warnings))
        self._cached = loaded
        return loaded

    def list(self, actor: Actor, owner_email: str | None = None) -> dict[str, Any]:
        self.brains._resolve(actor, "company")
        catalog = self._catalog()
        owner = owner_email.strip().lower() if owner_email is not None else None
        keys = ("owner_email", "slug", "ref", "name", "description", "inputs", "path")
        return {"head": catalog.head,
                "agents": [{k: agent[k] for k in keys} for agent in catalog.agents.values()
                           if owner is None or agent["owner_email"] == owner],
                "warnings": [w for w in catalog.warnings if
                             (owner is None or w["path"].split("/")[1:2] == [owner]) and
                             (self.brains.access.is_admin(actor)
                              or w["path"].split("/")[1:2] == [actor.email])]}

    def get(self, actor: Actor, ref: str) -> dict[str, Any]:
        self.brains._resolve(actor, "company")
        catalog = self._catalog()
        if ref not in catalog.agents:
            raise IhoError(404, "personal_agent_not_found", "Personal agent not found.")
        return {**catalog.agents[ref], "head": catalog.head}

    def save(self, actor: Actor, slug: str, text: str, base_head: str | None = None) -> dict[str, Any]:
        path = f"{FOLDER}/{actor.email}/{slug}.md"
        return self.brains._audit("personal_agent_save", actor, self.brains.commit(
            actor, brain="company", message=f"personal agent: save {slug}", base_head=base_head,
            items=[(path, text.encode("utf-8"))]))

    def remove(self, actor: Actor, ref: str) -> dict[str, Any]:
        path = f"{FOLDER}/{ref}.md"
        identity(path)
        return self.brains._audit("personal_agent_remove", actor, self.brains.commit(
            actor, brain="company", message=f"personal agent: remove {ref}", base_head=None,
            items=[(path, None)]))

    def usage(self, actor: Actor, usage: dict[str, dict[str, Any]], days: int,
              owner_email: str | None = None, runs: dict[str, str] | None = None) -> dict[str, Any]:
        """The published agents with their tracker usage; refs no longer published are left out.
        With owner_email, only that owner's agents. runs: per owner email, the last run of their
        "meus agentes" routine (routine_last_run_at, None when it never ran)."""
        self.brains._resolve(actor, "company")
        catalog = self._catalog()
        idle = {"requests": 0, "open": 0, "last_requested_at": None, "track_record": {}}
        keys = ("ref", "owner_email", "slug", "name", "description", "tools", "path")
        runs = runs or {}
        agents = [{**{k: agent[k] for k in keys}, **usage.get(ref, idle),
                   "routine_last_run_at": runs.get(agent["owner_email"])}
                  for ref, agent in catalog.agents.items()
                  if owner_email is None or agent["owner_email"] == owner_email]
        agents.sort(key=lambda a: (-a["requests"], a["owner_email"], a["slug"]))
        return {"head": catalog.head, "days": days, "agents": agents, "invalid": len(catalog.warnings)}

    def exists(self, ref: str) -> bool:
        """A valid definition at the current company head; no caller permissions are cached."""
        return ref in self._catalog().agents
