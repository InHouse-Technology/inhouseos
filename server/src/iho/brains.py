"""The second-brain tools. Same names and contracts as the earlier brain-sync service (0.4.0), on local git.

Every read resolves the requested repo against server-side grants for the actual caller.
Personal brains remain owner-only; every member reads the Playbook. Agent-brain oversight
by owners/admins is retained, without impersonating the agent.

Backup and restore go through single-use links (brain_upload_link / brain_download_link): files go
from disk to the server with `curl`, not through the model. brain_push and brain_pull are for small
files or places without `curl`. Without a local folder (chat, Cowork), reading goes through
brain_list, brain_read and brain_search over an in-memory copy of the repo (iho.snapshot).
"""
from __future__ import annotations

import base64
import json
import logging
import re
from importlib.resources import files as package_files
from typing import Any, Callable

import yaml

from iho import me, snapshot
from iho import org_chart
from iho.actor import Actor
from iho.brain_access import BrainAccess
from iho.agents import agent_id_of, is_agent_email
from iho.config import Settings
from iho.errors import IhoError
from iho.gitstore import GitStore, Items
from iho.links import LinkStore
from iho.snapshot import SnapshotCache
from iho.skillbook import MAX_SECTIONS
from iho.sanitizer import KINDS, Sanitized, sanitize

logger = logging.getLogger("iho.audit")

COMPASS = "wiki/compass.md"
ORG = org_chart.ORG
COMPANY_SKILLS = "skills/"
PROCESSES = "wiki/processes/"
# The person's own choices about their brain live in their brain (so they travel with an export): settings
# (autosave), permissions per kind of action, style and ritual preferences in wiki/me/settings.json, written only
# by brain_set_me; their free text in wiki/me/about.md (iho.me). autosave: whether session notes (raw/sessoes/),
# the short memory (wiki/memory.md) and the pages the rituals write are written without asking each time
# (skills/brain.md → Automatic notes). Only an explicit false turns them off: missing or not a boolean (never
# answered) counts as on, and setup-brain says so and offers to turn it off. Brains from before keep them in
# wiki/settings.json and the schema's ritual preferences section; they are read there until the first change.
PERSON_SETTINGS = me.ME_SETTINGS
_EMAIL = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+$")


class _CompassLoader(yaml.SafeLoader):
    """Safe YAML with duplicate mapping keys refused rather than silently overwritten."""

    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        if len(mapping) != len(node.value):
            raise yaml.YAMLError("Duplicate Compass front-matter keys.")
        return mapping


def _compass_editors(data: bytes) -> frozenset[str]:
    """Only a valid email list in closed, leading YAML front matter grants permission."""
    try:
        lines = data.decode("utf-8").splitlines()
        if not lines or lines[0] != "---":
            return frozenset()
        frontmatter = yaml.load("\n".join(lines[1:lines.index("---", 1)]), Loader=_CompassLoader)
    except (UnicodeDecodeError, ValueError, yaml.YAMLError, RecursionError):
        return frozenset()
    entries = frontmatter.get("editors") if isinstance(frontmatter, dict) else None
    if not isinstance(entries, list) or any(
            not isinstance(entry, str) or not _EMAIL.fullmatch(entry.strip().lower()) for entry in entries):
        return frozenset()
    return frozenset(entry.strip().lower() for entry in entries)


def brain_repo(email: str) -> str:
    if not _EMAIL.match(email):
        raise IhoError(400, "invalid_actor", f"Cannot map {email!r} to a brain.")
    if is_agent_email(email):
        return f"agents/{agent_id_of(email)}"
    return f"people/{email}"


def clean_path(path: str) -> str:
    p = (path or "").strip().replace("\\", "/")
    parts = p.split("/")
    if not p or p.startswith("/") or any(x in ("", ".", "..") for x in parts) or parts[0] == ".git":
        raise IhoError(400, "invalid_path", f"Invalid path: {path!r}")
    if parts[-1] == ".env" or parts[-1].startswith(".env."):
        raise IhoError(400, "forbidden_path", "Secret files are not stored in the brain.")
    return p


def template_files(folder: str = "brain_template") -> dict[str, bytes]:
    """Initial personal or company files, from the selected package-data template folder."""
    out: dict[str, bytes] = {}

    def walk(node, prefix: str) -> None:
        for child in node.iterdir():
            rel = f"{prefix}{child.name}"
            if child.is_dir():
                walk(child, rel + "/")
            elif child.name != "__init__.py":
                out[rel] = child.read_bytes()

    walk(package_files("iho") / folder, "")
    return out


def _encode(data: bytes) -> dict[str, str]:
    try:
        return {"content": data.decode("utf-8"), "encoding": "text"}
    except UnicodeDecodeError:
        return {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"}


def _decode(f: dict[str, Any], max_bytes: int) -> bytes:
    content = f.get("content")
    if content is None:
        raise IhoError(400, "missing_content", f"No content for {f.get('path')!r}.")
    data = base64.b64decode(content) if f.get("encoding") == "base64" else str(content).encode("utf-8")
    if len(data) > max_bytes:
        raise IhoError(400, "file_too_large", f"{f.get('path')!r} is over {max_bytes} bytes.")
    return data


def _message(message: str | None) -> str:
    m = (message or "").strip()
    if len(m) < 3:
        raise IhoError(400, "invalid_message", "Commit message needs at least 3 characters.")
    return m




def _frontmatter(data: bytes) -> dict[str, Any]:
    """The YAML frontmatter of a page, or {} when there is none or it does not parse."""
    text = data.decode("utf-8", "replace")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    try:
        meta = yaml.safe_load(text[4:end])
    except yaml.YAMLError:
        return {}
    return meta if isinstance(meta, dict) else {}

class Brains:
    def __init__(self, settings: Settings, git: GitStore, links: LinkStore):
        self.s, self.git, self.links = settings, git, links
        self.snapshots = SnapshotCache(settings.snapshot_cache_repos)
        self.access = BrainAccess(settings)
        # SkillBook.check_company_change, set by the server: a write to the company's skills/ is
        # validated before it is committed (a brief section past the cap is refused, never dropped).
        self.skills_check: Callable[[dict[str, bytes | None]], dict[str, Any]] | None = None

    def _audit(self, tool: str, actor: Actor, result: dict[str, Any]) -> dict[str, Any]:
        logger.info("tool=%s actor=%s head=%s", tool, actor.email, result.get("head"))
        return result

    def _resolve(self, actor: Actor, brain: str | None = None, *, write: bool = False) -> str:
        own = brain_repo(actor.email)
        repo = own if brain is None else brain
        if not self.access.active(actor):
            raise IhoError(403, "brain_denied", "Brain access is unavailable.")
        if write and repo != own:
            # ADMIN, or a write grant on the existing Playbook. Creating it stays ADMIN-only.
            exists = self.git.exists(repo)
            if not (exists and self.access.can_write(actor, repo)):
                self.access.admin(actor)
            if repo != "company" or (exists and not self.access.can_read(actor, repo, own)):
                raise IhoError(404, "brain_unavailable", "Brain unavailable.")
        elif not self.access.can_read(actor, repo, own):
            # Identical response for nonexistent and unreadable repos, before any git/cache lookup.
            raise IhoError(404, "brain_unavailable", "Brain unavailable.")
        return repo

    def _existing(self, actor: Actor, brain: str | None = None, *, write: bool = False) -> str:
        repo = self._resolve(actor, brain, write=write)
        if not self.git.exists(repo):
            if brain is not None:
                raise IhoError(404, "brain_unavailable", "Brain unavailable.")
            raise IhoError(404, "brain_missing", "Your second brain does not exist yet: run brain_bootstrap.")
        return repo

    def catalog(self, actor: Actor) -> dict[str, Any]:
        own = brain_repo(actor.email)
        self._resolve(actor)
        repos = [r for r in self.git.names() if self.access.can_read(actor, r, own)]
        return {"brains": repos}

    def _snapshot(self, repo: str) -> tuple[str | None, dict[str, bytes]]:
        head = self.git.head(repo)
        return head, self.snapshots.get(repo, head, lambda: self.git.files(repo, head))

    def _link_url(self, kind: str, token: str) -> str:
        return f"{self.s.normalized_public_url}/cli/{kind}/{token}"

    def commit(self, actor: Actor, *, message: str, base_head: str | None, items: Items,
               brain: str | None = None) -> dict[str, Any]:
        from iho.personal_agents import check_owner, reserved

        items = [(clean_path(path), data) for path, data in items]
        ordinary = items
        if brain == "company":
            ordinary = []
            for path, data in items:
                if reserved(path):
                    if not self.s.personal_agents:
                        # Off the Agents plan the published definitions stay exactly as they are.
                        raise IhoError(403, "personal_agents_unavailable", "Personal agents are part of the "
                                       "Agents plan and are off on this InHouseOS: personal-agents/ cannot "
                                       "be changed. The definitions already there are kept.")
                    # These instructions run with the owner's access, including when an admin writes.
                    check_owner(self, actor, path, delete=data is None)
                else:
                    ordinary.append((path, data))
        repo = self._existing(actor, brain, write=bool(ordinary) or not items)
        if repo != brain_repo(actor.email) and not self.access.is_admin(actor):
            self._check_write_grant(repo, ordinary)
        return self._commit(actor, repo, message=message, base_head=base_head, items=items)

    def _commit(self, actor: Actor, repo: str, *, message: str, base_head: str | None,
                items: Items) -> dict[str, Any]:
        """Commit after path-specific authorization, preserving sanitization and conflicts."""
        from iho.personal_agents import parse, reserved

        prepared: Items = []
        counts = dict.fromkeys(KINDS, 0)
        for path, data in items:
            path = clean_path(path)
            if data is not None and self.s.sanitizer.applies_to(path):
                # Always process the complete resulting file, including old append/edit content.
                text = data.text if isinstance(data, Sanitized) else snapshot.text_of(data)
                if text is None or any(ord(c) < 32 and c not in "\t\n\r" for c in text):
                    raise IhoError(400, "unsanitizable_file", "Protected paths require UTF-8 text without binary controls.")
                data = sanitize(text, self.s.sanitizer)
                for kind, count in data.counts.items():
                    counts[kind] += count
            if repo == "company" and reserved(path) and data is not None:
                parse(path, data.text.encode("utf-8") if isinstance(data, Sanitized) else data,
                      self.s.max_file_bytes)
            prepared.append((path, data))
        skill_warnings = self._check_company_skills(repo, prepared)
        result = self.git.commit(repo, items=prepared, message=sanitize(_message(message), self.s.sanitizer).text,
                                 base_head=base_head,
                                 author_name=actor.email.split("@")[0], author_email=actor.email)
        return {"repo": repo, **result, "sanitization": counts,
                **({"company_skill_warnings": skill_warnings} if skill_warnings else {})}

    def _check_company_skills(self, repo: str, items: Items) -> list[dict[str, str]]:
        """A change to the company's skills/ that would leave a brief section out for the cap is
        refused, naming the sections there are; other warnings of the written paths come back."""
        if repo != "company" or self.skills_check is None or not any(p.startswith(COMPANY_SKILLS) for p, _ in items):
            return []
        check = self.skills_check({p: None if d is None else d.text.encode("utf-8") if isinstance(d, Sanitized) else d
                                   for p, d in items})
        if check["refused"]:
            written = ", ".join(p for p, d in items if p.startswith(COMPANY_SKILLS) and d is not None)
            left_out = ", ".join(w["path"] for w in check["refused"])
            sections = "; ".join(f"{x['title']} ({x['path']})" for x in check["sections"])
            raise IhoError(409, "too_many_sections",
                           f"The daily brief takes at most {MAX_SECTIONS} company sections and already has them: {sections}. "
                           f"Writing {written} would leave {left_out} out, so nothing was written. Remove or merge "
                           "one section (delete its SKILL.md) in the same change and save again.")
        return check["warnings"]

    def _check_write_grant(self, repo: str, items: Items) -> None:
        """What a write grant may change: never the Compass nor the company's skills, then
        IHO_WRITE_GRANT_PATHS / _DELETES. Checked on the whole commit before anything is written."""
        allowed, excluded = self.s.write_grant_rules
        for path, data in items:
            p = clean_path(path)
            if repo == "company" and p == COMPASS:
                raise IhoError(403, "admin_only", "A write grant cannot change the Compass; use os_set_compass "
                                                     "as an admin, C-level, or editor named in the Compass.")
            if repo == "company" and p == ORG:
                # Confirmed managers and c_level in it decide who sees whom in the tracker.
                raise IhoError(403, "admin_only", "A write grant cannot change the org chart; each person "
                                                     "uses org_set_me, and an admin edits the rest.")
            if repo == "company" and p.startswith(COMPANY_SKILLS):
                # The server runs these as instructions for everyone's agent.
                raise IhoError(403, "admin_only", "Only an admin changes the company's skills (skills/).")
            if data is None and not self.s.write_grant_deletes:
                raise IhoError(400, "forbidden_delete", f"{p}: a write grant does not delete files here; ask an admin.")
            if (allowed and not any(r.match(p) for r in allowed)) or any(r.match(p) for r in excluded):
                raise IhoError(400, "forbidden_path", f"{p} cannot be written with a write grant. Allowed: "
                                                      f"{self.s.write_grant_paths}.")

    # ------------------------------------------------------------ lifecycle
    def status(self, actor: Actor, brain: str | None = None) -> dict[str, Any]:
        repo = self._resolve(actor, brain)
        if not self.git.exists(repo):
            if repo == "company":
                # Every member reads the Playbook, so saying it is not there yet leaks nothing. Before
                # setup-os it is the expected state, not an error: an admin creates it, anyone else asks one.
                return {"repo": None, "next": "brain_bootstrap" if self.access.is_admin(actor) else "admin_runs_setup_os"}
            if brain is not None:
                raise IhoError(404, "brain_unavailable", "Brain unavailable.")
            return {"repo": None, "next": "brain_bootstrap"}
        out = {"repo": repo, "head": self.git.head(repo), "next": "brain_download_link"}
        if repo == brain_repo(actor.email):
            out["autosave"] = self.autosave(actor.email)
        return out

    def autosave(self, email: str) -> bool:
        """Whether automatic notes are on (wiki/me/settings.json, or wiki/settings.json in a brain from before):
        off only when the person said no (false)."""
        repo = brain_repo(email)
        if not self.git.exists(repo):
            return True
        return me.autosave(me.load(self._snapshot(repo)[1])["doc"])

    def me(self, actor: Actor, lang: str, *, as_json: bool = False) -> dict[str, Any]:
        """What the model needs to know about the caller before acting, from their own brain (iho.me)."""
        repo = self._existing(actor)
        head, files = self._snapshot(repo)
        org = self.org_of(actor.email) if not actor.is_agent else {}
        v = me.view(files, actor.email, lang, org)
        out: dict[str, Any] = {"repo": repo, "head": head}
        if as_json:
            out["me"] = v
        else:
            out["briefing"] = me.markdown(v, lang)
        return self._audit("brain_me", actor, out)

    def set_me(self, actor: Actor, section: str, key: str, value: Any, *, reason: str, day: str,
               note: str | None = None, lang: str = "pt") -> dict[str, Any]:
        """One validated change to the caller's wiki/me/settings.json, as its own commit with the reason. In a
        brain from before, the old places move there first, in a commit of their own (iho.me.migrate)."""
        why = " ".join((reason or "").split())
        if not 3 <= len(why) <= 200:
            raise IhoError(400, "invalid_reason", "reason says why, in 3 to 200 characters: it becomes the commit "
                                                  "message.")
        repo = self._existing(actor, None, write=True)
        head, files = self._snapshot(repo)
        doc = me.load(files)["doc"]
        try:  # validated before anything is written, the move included
            changed = me.apply(doc, section, key, value, note, day)
        except me.MeError as exc:
            raise IhoError(400, exc.code, exc.message) from exc
        migrated = False
        if me.ME_SETTINGS not in files:
            old = me.migrate(files)
            items: Items = [(me.ME_SETTINGS, me.dump(old["doc"]))]
            if me.ME_ABOUT not in files:
                items.append((me.ME_ABOUT, me.about_page(lang, old["about"])))
            elif old["about"]:  # the person's own words are kept, after what the page already says
                kept = files[me.ME_ABOUT].rstrip(b"\n") + b"\n\n" + old["about"].strip().encode("utf-8") + b"\n"
                items.append((me.ME_ABOUT, kept))
            if old["schema_text"] is not None:
                items.append((old["schema"], old["schema_text"].encode("utf-8")))
            if me.LEGACY_SETTINGS in files:
                items.append((me.LEGACY_SETTINGS, None))
            result = self._commit(actor, repo, message="me: settings and ritual preferences move to wiki/me/",
                                  base_head=head, items=items)
            if result.get("conflict"):
                raise IhoError(409, "brain_moved", "The brain changed meanwhile; nothing was written. Try again.")
            head = result.get("head") or self.git.head(repo)
            migrated = True
        out = {"section": section, "key": key, "value": value, "path": me.ME_SETTINGS, "migrated": migrated}
        same = {s: changed.get(s) for s in me.SECTIONS} == {s: doc.get(s) for s in me.SECTIONS}
        if same and not (section == "settings" and key == "autosave"):
            return self._audit("brain_set_me", actor, {**out, "changed": False, "head": head})
        shown = "null" if value is None else json.dumps(value, ensure_ascii=False)
        message = f"me: {section} {key} = {shown[:80]}: {why}"
        result = self._commit(actor, repo, message=message, base_head=head, items=[(me.ME_SETTINGS, me.dump(changed))])
        if result.get("conflict"):
            raise IhoError(409, "brain_moved", "The brain changed meanwhile; nothing was written. Try again.")
        return self._audit("brain_set_me", actor, {**out, "changed": True, "head": result.get("head")})

    def set_autosave(self, actor: Actor, agree: bool, day: str, lang: str = "pt") -> dict[str, Any]:
        """Record the person's answer about automatic notes (brain_set_autosave, kept for its callers)."""
        result = self.set_me(actor, "settings", "autosave", agree, day=day, lang=lang,
                             reason="the person's answer about automatic notes")
        return self._audit("brain_set_autosave", actor, {"autosave": agree, "path": me.ME_SETTINGS,
                                                         "head": result.get("head")})

    def bootstrap(self, actor: Actor, brain: str | None = None) -> dict[str, Any]:
        repo = self._resolve(actor, brain, write=True)
        created = False
        with self.git._lock(repo):
            self._resolve(actor, brain, write=True)
            if not self.git.exists(repo):
                self.git.create(repo)
                created = True
        if self.git.head(repo) is None:
            company_template = "company_template_en" if self.s.company_language == "en" else "company_template"
            initial = template_files() if repo == brain_repo(actor.email) else template_files(company_template)
            if repo == "company":
                initial["wiki/settings.json"] = b'{"language":"en"}\n' if self.s.company_language == "en" else b'{"language":"pt"}\n'
            self.commit(actor, items=sorted(initial.items()), message="bootstrap: new brain", base_head=None,
                        brain=brain)
        return self._audit("brain_bootstrap", actor, {"repo": repo, "head": self.git.head(repo), "next": "brain_download_link", "created": created})

    def get_compass(self, actor: Actor) -> dict[str, Any]:
        repo = self._resolve(actor, "company")
        if not self.git.exists(repo):
            return {"configured": False, "head": None, "next": "setup-os"}
        head, files = self._snapshot(repo)
        data = files.get("wiki/compass.md")
        return {"configured": data is not None, "head": head, "path": "wiki/compass.md",
                "text": data.decode("utf-8") if data is not None else "", "next": "setup-os" if data is None else None}

    def can_write_compass(self, actor: Actor) -> bool:
        """An active human admin, C-level member, or editor in the published Compass."""
        if actor.is_agent or not self.access.active(actor):
            return False
        if self.access.is_admin(actor):
            return True
        if not self.access.member(actor):
            return False
        if not self.git.exists("company"):
            return False
        _, files = self._snapshot("company")
        if self.is_c_level(actor.email, files):
            return True
        return actor.email.strip().lower() in _compass_editors(files.get(COMPASS, b""))

    def set_compass(self, actor: Actor, text: str, base_head: str) -> dict[str, Any]:
        if not self.can_write_compass(actor):
            raise IhoError(403, "admin_only", "Only an active human admin, C-level member, or editor named "
                                                 "in the Compass can publish it.")
        repo = self._existing(actor, "company")
        if not text.strip() or len(text.encode("utf-8")) > self.s.max_read_bytes:
            raise IhoError(400, "invalid_compass", "Compass must be nonempty UTF-8 text within max_read_bytes.")
        if not re.fullmatch(r"[0-9a-f]{40}", base_head):
            raise IhoError(400, "invalid_base_head", "Read the company head before writing the Compass.")
        data = _decode({"path": COMPASS, "content": text}, self.s.max_file_bytes)
        return self._audit("brain_push", actor, self._commit(
            actor, repo, message="compass: direção e regras", items=[(COMPASS, data)], base_head=base_head))

    # ------------------------------------------------------------ org chart (wiki/org.md)
    def org_source(self) -> tuple[str | None, bytes | None]:
        """Company head and wiki/org.md, for the tracker's org cache. No actor: the server reads it."""
        if not self.git.exists("company"):
            return None, None
        head, files = self._snapshot("company")
        return head, files.get(ORG)

    def process_slugs(self) -> frozenset[str]:
        """The Playbook's processes in use, for the tracker's process field on an action: the paths under
        wiki/processes/ without .md. Left out: templates (a name starting with _), pages with status
        descontinuado and pages with superseded_by. No actor: the server reads it."""
        if not self.git.exists("company"):
            return frozenset()
        _, files = self._snapshot("company")
        slugs = set()
        for path, data in files.items():
            if not path.startswith(PROCESSES) or not path.endswith(".md"):
                continue
            slug = path[len(PROCESSES):-3]
            if not slug or any(part.startswith("_") for part in slug.split("/")):
                continue
            meta = _frontmatter(data)
            if str(meta.get("status") or "").strip().lower() == "descontinuado" or meta.get("superseded_by"):
                continue
            slugs.add(slug)
        return frozenset(slugs)

    def is_c_level(self, email: str, files: dict[str, bytes] | None = None) -> bool:
        if files is None:
            if not self.git.exists("company"):
                return False
            _, files = self._snapshot("company")
        who = org_chart.email(email)
        return any(p.email == who and p.c_level for p in org_chart.people(files.get(ORG)))

    def _org_member(self, actor: Actor) -> str:
        if actor.is_agent:
            raise IhoError(403, "agent_cannot_change_org", "An agent has no place of its own in the org chart.")
        if not (self.access.active(actor) and (self.access.member(actor) or self.access.is_admin(actor))):
            raise IhoError(403, "not_a_member", "Only active members of the company are in its org chart.")
        if not self.git.exists("company"):
            raise IhoError(409, "company_missing", "The Playbook does not exist yet: an admin runs setup-os.")
        return "company"

    def _org_write(self, actor: Actor, change, message: str) -> dict[str, Any]:
        """Read wiki/org.md, apply `change` to it, commit on the head read; retry if someone else wrote."""
        repo = self._org_member(actor)
        for _ in range(3):
            head, files = self._snapshot(repo)
            try:
                data, row = change(files.get(ORG))
            except ValueError as exc:
                raise IhoError(400, "invalid_org_row", str(exc)) from exc
            except LookupError as exc:
                raise IhoError(404, "not_your_report", str(exc)) from exc
            result = self._commit(actor, repo, message=message, items=[(ORG, data)], base_head=head)
            if not result.get("conflict"):
                self._audit("brain_push", actor, result)
                return {"row": row, "head": result.get("head"), "committed": result.get("committed", True)}
        raise IhoError(409, "conflict", "The Playbook kept changing; try again.")

    def org_set_me(self, actor: Actor, *, title: str, area: str | None = None, manager_email: str | None = None,
                   name: str | None = None) -> dict[str, Any]:
        me = actor.email.strip().lower()
        out = self._org_write(actor, lambda data: org_chart.set_me(
            data, me, name=name, title=title, area=area, manager_email=manager_email),
            message=f"org: {me} atualizou a própria linha")
        manager = out["row"].get("manager_email")
        out["manager_pending"] = bool(manager) and out["row"].get("manager_status") == org_chart.PENDING
        out["next"] = (f"{manager} confirms it in their next morning brief (org_confirm_report); until then "
                       "it does not give them the team view." if out["manager_pending"] else None)
        return out

    def org_confirm_report(self, actor: Actor, report_email: str, confirm: bool) -> dict[str, Any]:
        me = actor.email.strip().lower()
        report = (report_email or "").strip().lower()
        return self._org_write(actor, lambda data: org_chart.confirm(data, me, report, confirm),
                               message=f"org: {me} {'confirmou' if confirm else 'recusou'} {report} como reporte")

    def org_pending(self, actor: Actor) -> dict[str, Any]:
        repo = self._org_member(actor)
        _, files = self._snapshot(repo)
        return {"pending": [{"email": p.email, "name": p.name, "title": p.title, "area": p.area}
                            for p in org_chart.pending_for(files.get(ORG), actor.email)]}

    def _org_people(self) -> tuple[str | None, list[org_chart.Person]]:
        """The rows of wiki/org.md, without people deactivated on this instance."""
        if not self.git.exists("company"):
            return None, []
        head, files = self._snapshot("company")
        gone = self.access.deactivations.is_deactivated
        return head, [p for p in org_chart.people(files.get(ORG)) if not gone(p.email)]

    def org_chart(self, actor: Actor) -> dict[str, Any]:
        """The whole org chart, for every active member and agent: only confirmed managers count."""
        if not (self.access.active(actor) and (self.access.member(actor) or self.access.is_admin(actor))):
            raise IhoError(403, "not_a_member", "Only active members of the company read its org chart.")
        head, people = self._org_people()
        rows = [{"email": p.email, "name": p.name, "title": p.title, "area": p.area,
                 "manager_email": p.manager_email if p.manager_confirmed else None,
                 "manager_pending": p.manager_email if p.manager_email and not p.manager_confirmed else None,
                 "c_level": p.c_level} for p in sorted(people, key=lambda p: (p.name.lower(), p.email))]
        return {"source": ORG, "head": head, "people": rows, "count": len(rows),
                "configured": head is not None and bool(rows)}

    def org_of(self, email: str) -> dict[str, Any]:
        """One person's place in the org chart: confirmed manager, confirmed direct reports and roles."""
        who = org_chart.email(email)
        _, people = self._org_people()
        me = next((p for p in people if p.email == who), None)
        reports = sorted(p.email for p in people if p.manager_confirmed and p.manager_email == who)
        roles = sorted(({"c_level"} if me and me.c_level else set()) | ({"leadership"} if reports else set()))
        return {"manager_email": me.manager_email if me and me.manager_confirmed else None,
                "reports": reports, "roles": roles}

    # ------------------------------------------------------------ links
    def upload_link(self, actor: Actor, message: str, base_head: str | None,
                    brain: str | None = None) -> dict[str, Any]:
        # The repo is checked again when the link is used: a write grant revoked in between stops it.
        repo = self._existing(actor, brain, write=True)
        token, expires = self.links.create(email=actor.email, kind="upload", repo=repo,
                                           message=sanitize(_message(message), self.s.sanitizer).text,
                                           base_head=(base_head or "").strip() or None,
                                           ttl_seconds=self.s.link_ttl_seconds)
        url = self._link_url("upload", token)
        return {"repo": repo, "head": self.git.head(repo), "url": url, "expires_at": expires, "single_use": True,
                "usage": f"curl -fsS -F 'file=@\"<path>\";filename=\"<path>\"' [-F 'delete=<path>'] '{url}'",
                "notes": "One -F per file, with the path relative to the brain root as filename. "
                         f"Up to {self.s.max_files_per_upload} files and {self.s.max_upload_bytes} bytes per link."}

    def _downloadable(self, actor: Actor, brain: str | None) -> str:
        """The repository to package whole. Anyone downloads their own brain; the Playbook, only admins
        (the others read its pages with brain_read and brain_search). Checked again when a link is used."""
        repo = self._existing(actor, brain)
        if repo == "company" and not self.access.is_admin(actor):
            raise IhoError(403, "admin_only", "Only admins download the whole Playbook. Read its pages "
                                              "with brain_read or brain_search.")
        return repo

    def download_link(self, actor: Actor, brain: str | None = None) -> dict[str, Any]:
        repo = self._downloadable(actor, brain)
        head = self.git.head(repo)
        if head is None:
            raise IhoError(409, "brain_empty", "Your second brain has no commit yet: run brain_bootstrap.")
        token, expires = self.links.create(email=actor.email, kind="download", repo=repo, message=None,
                                           base_head=head, ttl_seconds=self.s.link_ttl_seconds)
        url = self._link_url("download", token)
        return {"repo": repo, "head": head, "url": url, "expires_at": expires, "single_use": True,
                "usage": f"curl -fsSL '{url}' | tar -xzf - --strip-components=1 -C <brain folder>",
                "notes": "Overwrites the files in the package; does not delete local files that are not in the repo."}

    def download(self, link_email: str, link_repo: str, head: str) -> tuple[str, bytes]:
        actor = Actor(link_email, "link")
        self._downloadable(actor, link_repo)
        return link_repo.rsplit("/", 1)[-1], self.git.archive_targz(link_repo, head, "second-brain")

    def archive(self, actor: Actor, brain: str | None = None, *, prefix: str = "second-brain") -> bytes:
        """The whole brain at its head as .tar.gz, raw/ included, for the browser's download button
        (iho.brain_web). Same access check and the same package as brain_download_link."""
        repo = self._downloadable(actor, brain)
        head = self.git.head(repo)
        if head is None:
            raise IhoError(409, "brain_empty", "This brain has no commit yet.")
        return self.git.archive_targz(repo, head, prefix)

    # ------------------------------------------------------------ reads
    def changes(self, actor: Actor, since: str | None, brain: str | None = None) -> dict[str, Any]:
        """Commits and the net change per file since a commit; without `since`, only the head."""
        repo = self._existing(actor, brain)
        head = self.git.head(repo)
        since = (since or "").strip()
        if not since:
            return {"repo": repo, "head": head}
        base = self.git.resolve(repo, since) if re.fullmatch(r"[0-9a-f]{4,40}", since) and head else None
        if base is None:
            raise IhoError(400, "unknown_commit", f"{since} is not a commit of {repo}. Read the head again with "
                                                  "brain_changes without since, or download the brain.")
        commits, files = self.git.changed(repo, base, head)
        cap = self.s.max_list_entries
        return {"repo": repo, "head": head, "commits": commits[:cap], "files": files[:cap],
                "truncated": len(commits) > cap or len(files) > cap}

    def list(self, actor: Actor, prefix: str | None, depth: int | None, brain: str | None = None) -> dict[str, Any]:
        repo = self._existing(actor, brain)
        head, files = self._snapshot(repo)
        listed = snapshot.list_entries(files, (prefix or "").strip(), depth, self.s.max_list_entries)
        return {"repo": repo, "head": head, **listed}

    def read(self, actor: Actor, path: str, offset: int | None, limit: int | None,
             brain: str | None = None) -> dict[str, Any]:
        repo = self._existing(actor, brain)
        p = clean_path(path)
        head, files = self._snapshot(repo)
        if p not in files:
            raise IhoError(404, "not_found", f"{p} is not in your second brain. Use brain_list or brain_search.")
        lines = max(1, limit or self.s.read_default_lines)
        return {"repo": repo, "head": head, **snapshot.read_lines(p, files[p], offset or 1, lines, self.s.max_read_bytes)}

    def browse_files(self, actor: Actor, brain: str | None = None, *,
                     prefix: str = "") -> tuple[str, str | None, dict[str, bytes]]:
        """(repo, head, files under `prefix`) of one brain the caller reads, for the browser view
        (iho.brain_web). Same access check as brain_read; raw/ is always left out."""
        repo = self._existing(actor, brain)
        head, files = self._snapshot(repo)
        return repo, head, {p: data for p, data in files.items()
                            if p.startswith(prefix) and p.split("/", 1)[0] != "raw"}

    def search(self, actor: Actor, query: str, *, prefix: str | None, regex: bool, case_sensitive: bool,
               context: int, max_results: int | None, files_only: bool, brain: str | None = None,
               include_superseded: bool = False) -> dict[str, Any]:
        repo = self._existing(actor, brain)
        head, files = self._snapshot(repo)
        found = snapshot.search(
            files, (prefix or "").strip(), query, regex=regex, case_sensitive=case_sensitive,
            context=min(max(0, context), self.s.max_search_context),
            max_results=min(max(1, max_results or self.s.search_default_results), self.s.max_search_results),
            files_only=files_only, max_line_chars=self.s.max_line_chars, include_superseded=include_superseded)
        return {"repo": repo, "head": head, **found}

    def pull(self, actor: Actor, prefix: str | None, cursor: int | None, brain: str | None = None) -> dict[str, Any]:
        repo = self._existing(actor, brain)
        head, files = self._snapshot(repo)
        wanted = (prefix or "").strip()
        paths = snapshot.under(files, wanted)
        if repo == "company" and not self.access.is_admin(actor):
            # The Playbook whole is for admins (see _downloadable); the others pull one file by its path.
            if wanted not in files:
                raise IhoError(403, "admin_only", "Only admins pull the Playbook in bulk. Pass one file's "
                                                  "path as prefix, or read with brain_read and brain_search.")
            paths = [wanted]
        i = start = max(0, cursor or 0)
        out: list[dict[str, Any]] = []
        total = 0
        while i < len(paths) and len(out) < self.s.max_files_per_pull:
            data = files[paths[i]]
            if out and total + len(data) > self.s.max_bytes_per_pull:
                break
            out.append({"path": paths[i], **_encode(data)})
            total += len(data)
            i += 1
        result = {"repo": repo, "head": head, "files": out, "total": len(paths), "cursor": start,
                  "next_cursor": i if i < len(paths) else None}
        if total > self.s.pull_hint_bytes:
            result["hint"] = (f"This read brought {total // 1000} KB into the conversation. To find something, use "
                              "brain_search; for one file or a slice, brain_read; for the layout, brain_list.")
        return result

    # ------------------------------------------------------------ writes
    def _guard_me(self, actor: Actor, items: Items, brain: str | None = None) -> None:
        """wiki/me/settings.json of one's own brain changes only through brain_set_me (validated, one commit per
        change with its reason), never by a free edit, push or delete through the write tools."""
        if brain is not None and brain != brain_repo(actor.email):
            return
        for path, _ in items:
            if clean_path(path) == me.ME_SETTINGS:
                raise IhoError(400, "me_settings_by_tool",
                               f"{me.ME_SETTINGS} is not edited freely: each setting, permission, style entry or "
                               "preference changes through brain_set_me, validated, with its reason.")

    def _write_one(self, actor: Actor, path: str, data: bytes, message: str, base_head: str | None) -> dict[str, Any]:
        self._guard_me(actor, [(path, data)])
        if len(data) > self.s.max_file_bytes:
            raise IhoError(400, "file_too_large", f"{path} would be over {self.s.max_file_bytes} bytes.")
        return self._audit("write", actor, self.commit(actor, message=message, base_head=base_head,
                                                       items=[(path, data)]))

    def append(self, actor: Actor, path: str, text: str, message: str) -> dict[str, Any]:
        repo = self._existing(actor, write=True)
        p = clean_path(path)
        if not text:
            raise IhoError(400, "invalid_text", "Empty text.")
        head, files = self._snapshot(repo)
        current = files.get(p, b"")
        sep = b"\n" if current and not current.endswith(b"\n") else b""
        added = text.encode("utf-8") + (b"" if text.endswith("\n") else b"\n")
        # append applies on top of the current head with that head as base: what another machine
        # wrote stays before it, and a write that lands in between is refused instead of lost
        return self._write_one(actor, p, current + sep + added, message, head)

    def edit(self, actor: Actor, path: str, old: str, new: str, message: str, *, replace_all: bool,
             base_head: str | None) -> dict[str, Any]:
        repo = self._existing(actor, write=True)
        p = clean_path(path)
        if not old:
            raise IhoError(400, "invalid_old", "Empty old.")
        head, files = self._snapshot(repo)
        if p not in files:
            raise IhoError(404, "not_found", f"{p} is not in your second brain.")
        text = snapshot.text_of(files[p])
        if text is None:
            raise IhoError(400, "binary_file", f"{p} is not text.")
        n = text.count(old)
        if n == 0:
            raise IhoError(409, "old_not_found", f"The text is not in {p} at head {(head or '')[:7]}. "
                                                 "Read it again with brain_read and retry.")
        if n > 1 and not replace_all:
            raise IhoError(400, "old_ambiguous", f"The text appears {n} times in {p}. Add context to `old` "
                                                 "or use replace_all.")
        return self._write_one(actor, p, text.replace(old, new).encode("utf-8"), message, base_head or head)

    def push(self, actor: Actor, message: str, files_in: list[dict[str, Any]], base_head: str | None,
             brain: str | None = None) -> dict[str, Any]:
        from iho.personal_agents import reserved

        if not files_in or len(files_in) > self.s.max_files_per_push:
            raise IhoError(400, "invalid_files", f"Between 1 and {self.s.max_files_per_push} files per call.")
        items: Items = []
        for f in files_in:
            p = clean_path(str(f.get("path", "")))
            try:
                data = None if f.get("delete") else _decode(f, self.s.max_file_bytes)
            except IhoError as exc:
                if brain == "company" and reserved(p) and exc.code == "file_too_large":
                    raise IhoError(400, "invalid_personal_agent", exc.message) from exc
                raise
            items.append((p, data))
        self._guard_me(actor, items, brain)
        return self._audit("brain_push", actor, self.commit(actor, message=message, base_head=base_head, items=items, brain=brain))
