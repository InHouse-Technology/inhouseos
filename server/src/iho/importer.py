"""Import a second brain that already exists (another company OS, Obsidian, a folder of markdown) into the
caller's own brain, keeping its git history when there is one.

Three steps, so the person sees what comes in before anything is written:

1. upload (single-use link): a git bundle, or a .zip / .tar.gz of the folder. A `.git/` folder
   inside the archive brings the history; the files of the folder are the final state, uncommitted
   changes included. The upload is only staged, per person, in `<data>/imports/`, for a day.
2. preview: what would be written, against the current brain, without writing.
3. apply: the history is rewritten commit by commit (same message, author and date; protected paths
   such as raw/ go through the sanitizer in EVERY commit, so unredacted content never reaches the
   server), then one commit adapts frontmatter, wiki/index.md and wiki/log.md. An empty brain takes
   the imported history as its base; an existing one gets a merge commit with both parents.

The staging repo is ours: only object files are copied out of an uploaded `.git/` (never its config,
hooks, refs or alternates), and a bundle is fetched as data.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import tarfile
import tempfile
import threading
import time
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from stat import S_ISLNK
from typing import Any

from iho.agents import is_agent_email
from iho.brains import Brains, brain_repo, clean_path, template_files
from iho.errors import IhoError
from iho.gitstore import ZERO, GitStore
from iho.sanitizer import KINDS, sanitize

STAGE = "src"
TIP, FINAL = "refs/iho/tip", "refs/iho/final"
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
_TOOL_DIRS = {".git", ".obsidian", ".trash", "__pycache__", "__MACOSX", ".Trash", "node_modules"}
_TOOL_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
_OBJECT = re.compile(r"objects/(?:[0-9a-f]{2}/[0-9a-f]{38}|pack/pack-[0-9a-f]{40,64}\.(?:pack|idx))")
_SHA = re.compile(r"[0-9a-f]{40}")
_LINK = re.compile(r"\[\[([^\]|#\n]+)")
_LIST_CAP = 30


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def _id(email: str) -> str:
    return hashlib.sha256(email.lower().encode()).hexdigest()[:24]


# ------------------------------------------------------------------ rules shared by history and final
@dataclass
class Rules:
    prefix: str
    exclude: tuple[str, ...]
    max_file_bytes: int
    policy: Any
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(KINDS, 0))

    def target(self, path: str) -> tuple[str | None, str | None]:
        """(path in the brain, None) or (None, why it stays out)."""
        parts = path.split("/")
        if any(p in _TOOL_DIRS for p in parts[:-1]) or parts[-1] in _TOOL_FILES or parts[-1].startswith("._"):
            return None, "tool_file"
        if parts[-1].endswith(".pyc"):
            return None, "tool_file"
        try:
            p = clean_path(self.prefix + path)
        except IhoError as exc:
            return None, "secret" if exc.code == "forbidden_path" else "invalid_path"
        if any(p == e.rstrip("/") or p.startswith(e if e.endswith("/") else e + "/") for e in self.exclude):
            return None, "excluded"
        return p, None

    def content(self, path: str, data: bytes, *, count: bool = True) -> tuple[bytes | None, str | None]:
        if len(data) > self.max_file_bytes:
            return None, "too_large"
        if not self.policy.applies_to(path):
            return data, None
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return None, "binary_in_protected_path"
        if any(ord(c) < 32 and c not in "\t\n\r" for c in text):
            return None, "binary_in_protected_path"
        clean = sanitize(text, self.policy)
        if count:
            for kind, n in clean.counts.items():
                self.counts[kind] += n
        return clean.text.encode("utf-8"), None


def _layout(paths: list[str]) -> str:
    """An LLM wiki keeps its paths; a loose vault goes under wiki/."""
    return "" if any(p in ("BRAIN.md", "CLAUDE.md") or p.startswith(("wiki/", "raw/")) for p in paths) else "wiki/"


def _norm_excludes(exclude: list[str] | None) -> tuple[str, ...]:
    out = []
    for e in exclude or []:
        e = str(e).strip().replace("\\", "/").lstrip("./").strip()
        if e and ".." not in e.split("/"):
            out.append(e)
    return tuple(out)


# ------------------------------------------------------------------ markdown adaptation
def _split_frontmatter(text: str) -> tuple[str | None, str]:
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return None, text
    m = re.search(r"\r?\n---[ \t]*(\r?\n|$)", text[3:])
    if not m:
        return None, text
    return text[: 3 + m.start()], text[3 + m.end():]


def _title(text: str, path: str) -> str:
    fm, body = _split_frontmatter(text)
    if fm:
        m = re.search(r"(?m)^title:[ \t]*(.+)$", fm)
        if m:
            return m[1].strip().strip("\"'")
    m = re.search(r"(?m)^#[ \t]+(.+)$", body)
    return m[1].strip() if m else path.rsplit("/", 1)[-1][:-3]


def adapt_page(path: str, data: bytes, today: str) -> tuple[bytes, str | None]:
    """Frontmatter for a wiki page, without touching its content. Returns (data, 'added'|'visibility'|None)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data, None
    fm, _ = _split_frontmatter(text)
    if fm is None:
        title = json.dumps(_title(text, path), ensure_ascii=False)
        head = (f"---\ntitle: {title}\ncreated: {today}\nupdated: {today}\ntags: []\n"
                f"sources: [import]\nvisibility: private\n---\n\n")
        return (head + text).encode("utf-8"), "added"
    if re.search(r"(?m)^visibility[ \t]*:", fm):
        return data, None
    nl = "\r\n" if fm.endswith("\r") or "\r\n" in fm else "\n"
    return (fm.rstrip("\r") + nl + "visibility: private" + text[len(fm):]).encode("utf-8"), "visibility"


def _is_sensitive(data: bytes) -> bool:
    fm, _ = _split_frontmatter(data.decode("utf-8", errors="replace"))
    return bool(fm and re.search(r"(?m)^sensitive[ \t]*:[ \t]*['\"]?(true|yes|sim)['\"]?[ \t]*$", fm, re.I))


def _indexable(path: str) -> bool:
    return (path.startswith("wiki/") and path.endswith(".md") and path not in ("wiki/index.md", "wiki/log.md")
            and not path.startswith(("wiki/daily/", "wiki/weekly/", "wiki/me/", "wiki/_templates/"))
            and not path.rsplit("/", 1)[-1].startswith("_"))


def missing_from_index(index: str, files: dict[str, bytes]) -> list[str]:
    links = set()
    for target in _LINK.findall(index):
        t = target.strip().removesuffix(".md")
        links.add(t.removeprefix("wiki/"))
    out = []
    for p in sorted(files):
        if _indexable(p):
            rel = p[len("wiki/"):-3]
            if rel not in links and rel.rsplit("/", 1)[-1] not in links:
                out.append(p)
    return out


def index_section(index: str, pages: list[str], files: dict[str, bytes], today: str, lang: str) -> str:
    if not pages:
        return index
    lines = [f"## {'Importado em' if lang == 'pt' else 'Imported'} {today}", ""]
    folder = None
    for p in pages:
        rel = p[len("wiki/"):-3]
        here = rel.rsplit("/", 1)[0] if "/" in rel else ""
        if here != folder:
            folder = here
            lines += ([""] if lines[-1] else []) + [f"### {here or '/'}"]
        title = _title(files[p].decode("utf-8", errors="replace"), p)
        lines.append(f"- [[{rel}]]" + (f" — {title}" if title and title != rel.rsplit('/', 1)[-1] else ""))
    return index.rstrip("\n") + "\n\n" + "\n".join(lines) + "\n"


def merge_log(imported: bytes | None, current: bytes | None, template: bytes | None, line: str) -> bytes:
    base = (imported if imported is not None else current if current is not None else template or b"").decode(
        "utf-8", errors="replace")
    if imported is not None and current is not None and current != template:
        have = set(base.splitlines())
        extra = [x for x in current.decode("utf-8", errors="replace").splitlines()
                 if x.startswith("## [") and x not in have]
        if extra:
            base = base.rstrip("\n") + "\n" + "\n".join(extra)
    return (base.rstrip("\n") + "\n" + line + "\n").encode("utf-8")


# ------------------------------------------------------------------ archive reading
def _members(raw: bytes, kind: str, max_bytes: int, max_entries: int) -> tuple[dict[str, bytes], list[dict]]:
    files: dict[str, bytes] = {}
    skipped: list[dict] = []
    total = 0

    def add(name: str, read) -> None:
        nonlocal total
        name = name.replace("\\", "/")
        while name.startswith("./"):
            name = name[2:]
        if not name or name.endswith("/"):
            return
        if len(files) >= max_entries:
            raise IhoError(413, "import_too_many_files", f"The archive has more than {max_entries} entries.")
        data = read()
        total += len(data)
        if total > max_bytes:
            raise IhoError(413, "import_too_large", f"The archive expands past {max_bytes} bytes.")
        files[name] = data

    if kind == "zip":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                if S_ISLNK(info.external_attr >> 16):
                    skipped.append({"path": info.filename, "reason": "symlink"})
                    continue
                if info.flag_bits & 0x1:
                    raise IhoError(400, "import_encrypted", "Encrypted zip files are not supported.")
                if info.file_size > max_bytes:
                    raise IhoError(413, "import_too_large", f"The archive expands past {max_bytes} bytes.")
                add(info.filename, lambda info=info: z.read(info))
    else:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as t:
            for m in t:
                if m.isdir():
                    continue
                if not m.isfile():
                    skipped.append({"path": m.name, "reason": "symlink" if m.issym() or m.islnk() else "not_a_file"})
                    continue
                if m.size > max_bytes:
                    raise IhoError(413, "import_too_large", f"The archive expands past {max_bytes} bytes.")
                add(m.name, lambda m=m: t.extractfile(m).read())  # type: ignore[union-attr]
    # One folder at the top (a zipped folder, a git server's "Download ZIP"): its contents are the brain.
    names = [n for n in files if not n.startswith("__MACOSX/")]
    files = {n: files[n] for n in names}
    tops = {n.split("/", 1)[0] for n in names}
    if len(tops) == 1 and all("/" in n for n in names) and next(iter(tops)) not in ("wiki", "raw", ".git"):
        cut = len(next(iter(tops))) + 1
        files = {n[cut:]: d for n, d in files.items()}
    return files, skipped


def _kind(head: bytes) -> str:
    if head.startswith((b"# v2 git bundle\n", b"# v3 git bundle\n")):
        return "bundle"
    if head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06"):
        return "zip"
    if head.startswith(b"\x1f\x8b") or head[257:262] == b"ustar":
        return "tar"
    raise IhoError(400, "import_format", "Send a git bundle, a .zip or a .tar.gz of the brain folder.")


# ------------------------------------------------------------------ the store
class Importer:
    def __init__(self, brains: Brains):
        self.brains, self.s = brains, brains.s
        self.root = self.s.data_dir / "imports"
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock(self, email: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(email, threading.Lock())

    def _dir(self, email: str) -> Path:
        return self.root / _id(email)

    def _expire(self) -> None:
        if not self.root.is_dir():
            return
        for d in self.root.iterdir():
            try:
                meta = json.loads((d / "meta.json").read_text())
                if time.time() - meta["created_ts"] <= self.s.import_ttl_seconds:
                    continue
            except (OSError, ValueError, KeyError):
                try:
                    if time.time() - d.stat().st_mtime <= 3600:
                        continue  # still being written
                except FileNotFoundError:
                    continue  # another request already consumed it
            shutil.rmtree(d, ignore_errors=True)

    def _person(self, actor) -> str:
        if is_agent_email(actor.email):
            raise IhoError(403, "person_only", "Importing an existing brain is for people, into their own brain.")
        return self.brains._resolve(actor, write=True)

    # -------------------------------------------------------------- 0. link
    def link(self, actor) -> dict[str, Any]:
        repo = self._person(actor)
        token, expires = self.brains.links.create(email=actor.email, kind="import", repo=repo, message=None,
                                                  base_head=None, ttl_seconds=self.s.import_link_ttl_seconds)
        url = self.brains._link_url("import", token)
        return {"url": url, "expires_at": expires, "single_use": True,
                "usage": f"curl -fsS -F 'file=@<brain.bundle | brain.zip | brain.tar.gz>' '{url}'",
                "notes": "Opening the URL in a browser shows an upload form. Accepts a git bundle "
                         "(git bundle create brain.bundle --all), or a .zip/.tar.gz of the folder; a .git folder "
                         f"inside brings the history. Up to {self.s.max_import_bytes} bytes and "
                         f"{self.s.max_import_files} files. Nothing is written to the brain until the import is applied."}

    # -------------------------------------------------------------- 1. stage
    def stage(self, email: str, upload: Path, size: int) -> dict[str, Any]:
        with self._lock(email):
            self._expire()
            self.root.mkdir(parents=True, exist_ok=True)
            work = Path(tempfile.mkdtemp(prefix="stage-", dir=self.root))
            try:
                meta = self._stage(work, upload, size)
                meta.update(email=email, id=hashlib.sha256(f"{email}{time.time_ns()}".encode()).hexdigest()[:16],
                            created=datetime.now(UTC).isoformat(timespec="seconds"), created_ts=time.time())
                (work / "meta.json").write_text(json.dumps(meta))
                target = self._dir(email)
                shutil.rmtree(target, ignore_errors=True)
                work.rename(target)
            except Exception:
                shutil.rmtree(work, ignore_errors=True)
                raise
        return {"import_id": meta["id"], "source": meta["source"], "history": meta["history"],
                "files": meta["files"], "next": "preview"}

    def _stage(self, work: Path, upload: Path, size: int) -> dict[str, Any]:
        with upload.open("rb") as f:
            kind = _kind(f.read(512))
        store = GitStore(work)
        store.create(STAGE)
        meta: dict[str, Any] = {"source": kind, "history": False, "history_note": None, "skipped": [], "bytes": size}
        if kind == "bundle":
            heads = store._git(STAGE, "bundle", "list-heads", str(upload), ok=(0, 1, 128))
            refs = [ln.split(" ", 1) for ln in heads.stdout.decode().splitlines() if " " in ln]
            if heads.returncode or not refs:
                raise IhoError(400, "import_bundle", "The bundle could not be read.")
            names = {r: s for s, r in refs}
            ref = next((r for r in ("HEAD", "refs/heads/main", "refs/heads/master") if r in names), None)
            heads_only = [r for r in names if r.startswith("refs/heads/")]
            ref = ref or (heads_only[0] if len(heads_only) == 1 else None)
            if ref is None:
                raise IhoError(400, "import_bundle", "The bundle has several branches and no HEAD: bundle one branch.")
            got = store._git(STAGE, "-c", "transfer.fsckObjects=true", "fetch", "--quiet", "--no-tags",
                             str(upload), f"{ref}:{TIP}", ok=(0, 1, 128))
            if got.returncode:
                raise IhoError(400, "import_bundle", "The bundle is incomplete or invalid: create it with "
                                                     "`git bundle create brain.bundle --all`.")
            meta["history"] = True
            store._git(STAGE, "update-ref", FINAL, store._git(STAGE, "rev-parse", TIP).stdout.decode().strip())
        else:
            files, skipped = _members(upload.read_bytes(), kind, self.s.max_import_bytes,
                                      self.s.max_import_files * 20)
            meta["skipped"] = skipped
            gitfiles = {n[5:]: d for n, d in files.items() if n.startswith(".git/")}
            worktree: dict[str, bytes] = {}
            for n, d in files.items():
                if n.startswith(".git/") or n == ".git":
                    continue
                try:
                    worktree[clean_path(n)] = d
                except IhoError as exc:  # absolute, "..", secrets: never staged
                    skipped.append({"path": n[:200], "reason": "secret" if exc.code == "forbidden_path"
                                    else "invalid_path"})
            tip = self._history_from_dotgit(store, gitfiles, meta) if gitfiles else None
            if worktree:
                tree = _tree_of(store, STAGE, worktree)
                final = store._git(STAGE, "commit-tree", tree, "-m", "import: working tree",
                                   env=_who("import", "import@localhost")).stdout.decode().strip()
                store._git(STAGE, "update-ref", FINAL, final)
            elif tip:
                store._git(STAGE, "update-ref", FINAL, tip)
            else:
                raise IhoError(400, "import_empty", "The archive has no files.")
        final_files = store.files(STAGE, FINAL)
        if len(final_files) > self.s.max_import_files:
            raise IhoError(413, "import_too_many_files", f"More than {self.s.max_import_files} files.")
        meta["files"] = len(final_files)
        if meta["history"]:
            count = int(store._git(STAGE, "rev-list", "--count", TIP).stdout.decode().strip() or 0)
            if count > self.s.max_import_commits:
                raise IhoError(413, "import_too_many_commits", f"More than {self.s.max_import_commits} commits.")
            meta["commits"] = count
        return meta

    def _history_from_dotgit(self, store: GitStore, git: dict[str, bytes], meta: dict[str, Any]) -> str | None:
        """Only object files are copied out of an uploaded .git: no config, hooks, refs or alternates."""
        base = store.path(STAGE)
        for rel, data in git.items():
            if _OBJECT.fullmatch(rel) or rel == "shallow":
                dest = base / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
        head = git.get("HEAD", b"").decode("utf-8", errors="replace").strip()
        sha = None
        if head.startswith("ref: "):
            ref = head[5:].strip()
            loose = git.get(ref, b"").decode(errors="replace").strip()
            if _SHA.fullmatch(loose):
                sha = loose
            else:
                for line in git.get("packed-refs", b"").decode(errors="replace").splitlines():
                    parts = line.split(" ", 1)
                    if len(parts) == 2 and parts[1].strip() == ref and _SHA.fullmatch(parts[0]):
                        sha = parts[0]
        elif _SHA.fullmatch(head):
            sha = head
        ok = sha and store._git(STAGE, "rev-list", "--quiet", "--objects", sha, ok=(0, 1, 128)).returncode == 0
        if not ok:
            meta["history_note"] = "unreadable_git_history"
            return None
        store._git(STAGE, "update-ref", TIP, sha)
        meta["history"] = True
        return sha

    # -------------------------------------------------------------- 2. preview
    def _meta(self, actor, import_id: str | None) -> tuple[Path, dict[str, Any]]:
        self._expire()
        d = self._dir(actor.email)
        try:
            meta = json.loads((d / "meta.json").read_text())
        except (OSError, ValueError):
            raise IhoError(404, "import_missing", "No staged import: send the brain through an import link.") from None
        if meta.get("email") != actor.email or (import_id and import_id != meta["id"]):
            raise IhoError(404, "import_missing", "That import is not staged anymore: send the brain again.")
        return d, meta

    def _plan(self, actor, d: Path, meta: dict, exclude: tuple[str, ...], lang: str, today: str,
              current: dict[str, bytes]) -> dict[str, Any]:
        store = GitStore(d)
        raw_final = store.files(STAGE, FINAL)
        rules = Rules(_layout(list(raw_final)), exclude, self.s.max_file_bytes, self.s.sanitizer)
        imported: dict[str, bytes] = {}
        skipped = [dict(s) for s in meta.get("skipped", [])]
        for path, data in raw_final.items():
            target, why = rules.target(path)
            if target is not None:
                data, why = rules.content(target, data)
            if target is None or data is None:
                skipped.append({"path": path, "reason": why})
                continue
            imported[target] = data
        template = template_files()
        result = dict(current)
        conflicts, replaced, frontmatter = [], [], {"added": [], "visibility": []}
        for p, data in imported.items():
            if p in ("wiki/log.md", "wiki/index.md"):
                continue
            change = None
            if p.startswith("wiki/") and p.endswith(".md"):
                data, change = adapt_page(p, data, today)
            old = current.get(p)
            if old is not None and old != data and old != template.get(p):
                conflicts.append(p)
                continue
            if old is not None and old != data:
                replaced.append(p)
            result[p] = data
            if change:
                frontmatter[change].append(p)
        for p, data in template.items():
            if p not in result and not (p == "raw/.gitkeep" and any(x.startswith("raw/") for x in result)):
                if p not in ("wiki/log.md", "wiki/index.md"):
                    result[p] = data
        index = imported.get("wiki/index.md")
        if index is not None:
            index, change = adapt_page("wiki/index.md", index, today)
        else:
            index = current.get("wiki/index.md", template["wiki/index.md"])
        index_text = index.decode("utf-8", errors="replace")
        missing = missing_from_index(index_text, result)
        result["wiki/index.md"] = index_section(index_text, missing, result, today, lang).encode("utf-8")
        commits = meta.get("commits", 0) if meta["history"] else 0
        if lang == "pt":
            line = (f"## [{today}] import | {meta['source']}: {commits} commits, {len(imported)} arquivos, "
                    f"{len(skipped)} ignorados, {len(conflicts)} conflitos, {len(missing)} no índice")
        else:
            line = (f"## [{today}] import | {meta['source']}: {commits} commits, {len(imported)} files, "
                    f"{len(skipped)} skipped, {len(conflicts)} conflicts, {len(missing)} indexed")
        result["wiki/log.md"] = merge_log(imported.get("wiki/log.md"), current.get("wiki/log.md"),
                                          template.get("wiki/log.md"), line)
        return {"rules": rules, "imported": imported, "skipped": skipped, "result": result, "conflicts": conflicts,
                "replaced": replaced, "frontmatter": frontmatter, "index_added": missing, "commits": commits}

    def _current(self, repo: str) -> tuple[str | None, dict[str, bytes]]:
        if not self.brains.git.exists(repo):
            return None, {}
        head = self.brains.git.head(repo)
        return head, self.brains.git.files(repo, head)

    def preview(self, actor, exclude: list[str] | None = None) -> dict[str, Any]:
        repo = self._person(actor)
        with self._lock(actor.email):
            d, meta = self._meta(actor, None)
            head, current = self._current(repo)
            plan = self._plan(actor, d, meta, _norm_excludes(exclude), "en", _today(), current)
            store = GitStore(d)
            history = None
            if meta["history"]:
                log = store._git(STAGE, "log", "--format=%ae%x1f%aI", TIP).stdout.decode().splitlines()
                authors: dict[str, int] = {}
                for rec in log:
                    a = rec.split("\x1f")[0]
                    authors[a] = authors.get(a, 0) + 1
                dates = sorted(rec.split("\x1f")[1] for rec in log if "\x1f" in rec)
                history = {"commits": len(log), "first": dates[0][:10] if dates else None,
                           "last": dates[-1][:10] if dates else None,
                           "authors": dict(sorted(authors.items(), key=lambda x: -x[1])[:10])}
        imported = plan["imported"]
        folders: dict[str, int] = {}
        for p in imported:
            parts = p.split("/")
            key = "/".join(parts[:2]) + "/" if len(parts) > 2 else (parts[0] + "/" if len(parts) > 1 else parts[0])
            folders[key] = folders.get(key, 0) + 1
        reasons: dict[str, int] = {}
        for s in plan["skipped"]:
            reasons[s["reason"]] = reasons.get(s["reason"], 0) + 1
        sensitive = sorted(p for p, data in imported.items() if p.endswith(".md") and _is_sensitive(data))
        outside = sorted({p.split("/", 1)[0] + ("/" if "/" in p else "") for p in imported
                          if not p.startswith(("wiki/", "raw/")) and p not in ("BRAIN.md", "CLAUDE.md", ".gitignore")})
        return {
            "import_id": meta["id"], "source": meta["source"], "staged_at": meta["created"],
            "history": history, "history_note": meta.get("history_note"),
            "layout": "kept" if plan["rules"].prefix == "" else "moved_under_wiki",
            "files": {"total": len(imported), "by_folder": dict(sorted(folders.items()))},
            "outside_structure": outside,
            "skipped": {"count": len(plan["skipped"]), "by_reason": reasons, "sample": plan["skipped"][:_LIST_CAP]},
            "sensitive_pages": {"count": len(sensitive), "paths": sensitive[:_LIST_CAP]},
            "frontmatter": {"added": len(plan["frontmatter"]["added"]),
                            "visibility_added": len(plan["frontmatter"]["visibility"]),
                            "sample": (plan["frontmatter"]["added"] + plan["frontmatter"]["visibility"])[:_LIST_CAP]},
            "redactions_in_final_files": plan["rules"].counts,
            "brain": {"exists": head is not None, "head": head,
                      "conflicts_kept_current": plan["conflicts"][:_LIST_CAP],
                      "conflicts": len(plan["conflicts"]), "template_files_replaced": plan["replaced"]},
            "index_entries_added": {"count": len(plan["index_added"]), "sample": plan["index_added"][:_LIST_CAP]},
            "excluded_prefixes": list(plan["rules"].exclude),
            "next": "apply with import_id and base_head (the brain head above) after the person's ok",
        }

    # -------------------------------------------------------------- 3. apply
    def apply(self, actor, import_id: str, base_head: str | None, exclude: list[str] | None,
              lang: str = "en") -> dict[str, Any]:
        repo = self._person(actor)
        git = self.brains.git
        with self._lock(actor.email):
            d, meta = self._meta(actor, import_id)
            head, current = self._current(repo)
            base = (base_head or "").strip()
            if base and (head is None or not head.startswith(base)):
                return {"committed": False, "conflict": True, "head": head,
                        "next": "The brain moved since the preview: preview again and apply with the new head."}
            today = _today()
            excludes = _norm_excludes(exclude)
            plan = self._plan(actor, d, meta, excludes, lang, today, current)
            stage = GitStore(d)
            tip = None
            if meta["history"]:
                hist_rules = Rules(plan["rules"].prefix, excludes, self.s.max_file_bytes, self.s.sanitizer)
                tip = _rewrite(stage, hist_rules)
            with git._lock(repo):
                self._person(actor)
                if not git.exists(repo):
                    git.create(repo)
            if tip:
                pack = stage._git(STAGE, "pack-objects", "--stdout", "--revs", input=(tip + "\n").encode()).stdout
                git._git(repo, "index-pack", "--stdin", input=pack)
            tree = _tree_of(git, repo, plan["result"])
            parents = [p for p in (head, tip) if p]
            if lang == "pt":
                message = f"import: second brain existente ({meta['source']}, {plan['commits']} commits)"
            else:
                message = f"import: existing second brain ({meta['source']}, {plan['commits']} commits)"
            args = [x for p in parents for x in ("-p", p)]
            who = _who(actor.email.split("@")[0], actor.email)
            new = git._git(repo, "commit-tree", tree, *args, "-m", message, env=who).stdout.decode().strip()
            with git._lock(repo):
                moved = git._git(repo, "update-ref", git._ref, new, head or ZERO, ok=(0, 1, 128))
            if moved.returncode:
                return {"committed": False, "conflict": True, "head": git.head(repo),
                        "next": "The brain moved during the import: preview again and apply."}
            shutil.rmtree(d, ignore_errors=True)
        counts = dict(plan["rules"].counts)
        return self.brains._audit("brain_import_apply", actor, {
            "committed": True, "repo": repo, "head": new, "history_commits": plan["commits"] if tip else 0,
            "files_imported": len(plan["imported"]), "skipped": len(plan["skipped"]),
            "conflicts_kept_current": plan["conflicts"][:_LIST_CAP], "index_entries_added": len(plan["index_added"]),
            "frontmatter_added": len(plan["frontmatter"]["added"]),
            "visibility_added": len(plan["frontmatter"]["visibility"]),
            "redactions_in_final_files": counts})


# ------------------------------------------------------------------ git helpers
def _who(name: str, email: str) -> dict[str, str]:
    return {"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": "iho-server", "GIT_COMMITTER_EMAIL": "iho-server@localhost"}


def _tree_of(store: GitStore, name: str, files: dict[str, bytes]) -> str:
    """A tree with exactly these files, written in one pass."""
    if not files:
        return EMPTY_TREE
    with tempfile.TemporaryDirectory() as tmp:
        paths = sorted(files)
        listing = []
        for i, p in enumerate(paths):
            f = Path(tmp) / str(i)
            f.write_bytes(files[p])
            listing.append(str(f))
        shas = store._git(name, "hash-object", "-w", "--no-filters", "--stdin-paths",
                          input=("\n".join(listing) + "\n").encode()).stdout.decode().split()
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        store._git(name, "read-tree", "--empty", env=env)
        info = "\0".join(f"100644 {sha}\t{p}" for sha, p in zip(shas, paths)) + "\0"
        store._git(name, "update-index", "-z", "--index-info", input=info.encode(), env=env)
        return store._git(name, "write-tree", env=env).stdout.decode().strip()


def _unquote(raw: bytes) -> bytes:
    """A path as git's fast-export prints it: bare, or C-quoted with escapes and octal bytes."""
    if not raw.startswith(b'"'):
        return raw
    out, i, body = bytearray(), 1, raw
    simple = {ord("n"): 10, ord("t"): 9, ord("r"): 13, ord("a"): 7, ord("b"): 8, ord("f"): 12, ord("v"): 11,
              ord('"'): 34, ord("\\"): 92}
    while i < len(body) and body[i] != 34:
        c = body[i]
        if c == 92:
            n = body[i + 1]
            if n in simple:
                out.append(simple[n])
                i += 2
            else:
                out.append(int(body[i + 1:i + 4], 8))
                i += 4
        else:
            out.append(c)
            i += 1
    return bytes(out)


def _quote(path: str) -> bytes:
    return b'"' + path.encode("utf-8").replace(b"\\", b"\\\\").replace(b'"', b'\\"').replace(b"\n", b"\\n") + b'"'


def _commands(stream: bytes):
    """fast-export output as (line, data) pairs; data is the payload of a `data <n>` line."""
    i = 0
    while i < len(stream):
        j = stream.find(b"\n", i)
        j = len(stream) if j < 0 else j
        line = stream[i:j]
        i = j + 1
        if line.startswith(b"data "):
            n = int(line[5:])
            yield line, stream[i:i + n]
            i += n
            if stream[i:i + 1] == b"\n":
                i += 1
        else:
            yield line, None


def _rewrite(store: GitStore, rules: Rules) -> str | None:
    """The imported history with the import rules applied to every commit, in one fast-export /
    fast-import pass: paths mapped or dropped, protected files sanitized (or removed when they cannot
    be), commit messages sanitized; messages, authors and dates kept. Returns the new tip."""
    exported = store._git(STAGE, "-c", "core.quotePath=true", "fast-export", "--no-data", "--reencode=yes",
                          "--signed-tags=strip", TIP).stdout
    commands = list(_commands(exported))
    # First pass: blob sizes in one batch, then the protected blobs' content in another.
    refs: set[str] = set()
    protected: set[str] = set()
    for line, _ in commands:
        if line.startswith(b"M "):
            mode, ref, raw = line[2:].split(b" ", 2)
            try:
                target, _ = rules.target(_unquote(raw).decode("utf-8"))
            except UnicodeDecodeError:
                continue
            if target and mode in (b"100644", b"100755"):
                refs.add(ref.decode())
                if rules.policy.applies_to(target):
                    protected.add(ref.decode())
    sizes: dict[str, int] = {}
    if refs:
        checked = store._git(STAGE, "cat-file", "--batch-check", input=("\n".join(sorted(refs)) + "\n").encode())
        for row in checked.stdout.decode().splitlines():
            parts = row.split()
            if len(parts) == 3:
                sizes[parts[0]] = int(parts[2])
    contents: dict[str, bytes] = {}
    order = sorted(sha for sha in protected if sizes.get(sha, 0) <= rules.max_file_bytes)
    if order:
        out = store._git(STAGE, "cat-file", "--batch", input=("\n".join(order) + "\n").encode()).stdout
        i = 0
        for sha in order:
            j = out.index(b"\n", i)
            size = int(out[i:j].split()[2])
            contents[sha] = out[j + 1:j + 1 + size]
            i = j + 1 + size + 1
    cleaned: dict[str, bytes | None] = {}
    stream = bytearray()
    commits = 0
    pending_data = None  # the command that owns the next data payload
    for line, data in commands:
        if data is not None:
            if pending_data == b"commit":
                text = sanitize(data.decode("utf-8", errors="replace").strip() or "import", rules.policy).text
                data = text.encode("utf-8") + b"\n"
            stream += b"data %d\n" % len(data) + data + b"\n"
            pending_data = None
            continue
        if line.startswith((b"commit ", b"reset ")):
            word = line.split(b" ", 1)[0]
            commits += word == b"commit"
            stream += word + b" refs/iho/rewritten\n"
            if word == b"commit":
                pending_data = b"commit"
            continue
        if line.startswith(b"M "):
            mode, ref, raw = line[2:].split(b" ", 2)
            try:
                target, _ = rules.target(_unquote(raw).decode("utf-8"))
            except UnicodeDecodeError:
                continue
            if target is None:
                continue
            if mode not in (b"100644", b"100755"):
                stream += b"D " + _quote(target) + b"\n"
                continue
            sha = ref.decode()
            if sizes.get(sha, 0) > rules.max_file_bytes:
                stream += b"D " + _quote(target) + b"\n"
                continue
            if sha in contents:
                if sha not in cleaned:
                    cleaned[sha], _ = rules.content(target, contents[sha], count=False)
                body = cleaned[sha]
                if body is None:
                    stream += b"D " + _quote(target) + b"\n"
                    continue
                stream += b"M " + mode + b" inline " + _quote(target) + b"\n" + b"data %d\n" % len(body) + body + b"\n"
                continue
            stream += b"M " + mode + b" " + ref + b" " + _quote(target) + b"\n"
            continue
        if line.startswith(b"D "):
            try:
                target, _ = rules.target(_unquote(line[2:]).decode("utf-8"))
            except UnicodeDecodeError:
                continue
            if target is not None:
                stream += b"D " + _quote(target) + b"\n"
            continue
        if line.startswith((b"C ", b"R ", b"N ", b"feature ", b"progress ", b"original-oid ")):
            continue  # not produced with these flags; never pass unknown path operations through
        stream += line + b"\n"
    if not commits:
        return None
    stream += b"done\n"
    store._git(STAGE, "fast-import", "--quiet", "--done", input=bytes(stream))
    return store._git(STAGE, "rev-parse", "refs/iho/rewritten").stdout.decode().strip()
