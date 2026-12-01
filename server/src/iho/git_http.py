"""Smart HTTP v0/v1, with isolated receive-pack validation before atomic publication."""
from __future__ import annotations

import base64
import binascii
import logging
import os
import subprocess
import tempfile
from pathlib import Path

import anyio
from starlette.requests import Request
from starlette.responses import Response

from iho.actor import Actor
from iho.brains import Brains, brain_repo, clean_path
from iho.errors import IhoError
from iho.git_tokens import GitTokens
from iho.gitstore import GitStore, ZERO
from iho.sanitizer import sanitize

logger = logging.getLogger("iho.audit")
_SERVICES = {"git-upload-pack", "git-receive-pack"}
_SANITIZE = "Protected content must already be sanitized. Push through the server tools or sanitize first."


def _packet(data: bytes) -> bytes:
    return f"{len(data) + 4:04x}".encode() + data


class GitHTTP:
    def __init__(self, brains: Brains, tokens: GitTokens):
        self.brains, self.tokens = brains, tokens
        self.s, self.git = brains.s, brains.git

    def authorize(self, token: str, email: str) -> tuple[Actor, str]:
        subject = self.tokens.subject(token)
        if subject is None:
            raise IhoError(401, "git_auth", "A valid personal git token is required.")
        actor = Actor(subject, "git")
        # No selector, owner/admin oversight or shared grant can widen a git token's scope.
        if email != subject:
            raise IhoError(404, "brain_unavailable", "Brain unavailable.")
        repo = brain_repo(subject)
        self.brains._existing(actor, repo)
        return actor, repo

    async def handle(self, request: Request) -> Response:
        actor = None
        service = None
        advertise = False
        data = bytearray()
        try:
            try:
                scheme, encoded = request.headers.get("authorization", "").split(" ", 1)
                if scheme.lower() != "basic":
                    raise ValueError
                credentials = base64.b64decode(encoded, validate=True).decode("utf-8")
                _, token = credentials.split(":", 1)
            except (ValueError, UnicodeError, binascii.Error):
                raise IhoError(401, "git_auth", "Use Basic auth with a personal git token as the password.") from None
            email = request.path_params["email"]
            actor, repo = self.authorize(token, email)
            operation = request.path_params["operation"]
            advertise = operation == "info/refs" and request.method == "GET"
            service = request.query_params.get("service") if advertise else operation
            if service not in _SERVICES or (not advertise and request.method != "POST"):
                raise IhoError(404, "git_route", "Smart HTTP endpoint unavailable.")
            if not advertise:
                if request.headers.get("content-type", "") != f"application/x-{service}-request":
                    raise IhoError(415, "git_type", "Unsupported git request type.")
                if request.headers.get("content-encoding", "identity") != "identity":
                    raise IhoError(415, "git_encoding", "Compressed HTTP bodies are not supported.")
                if int(request.headers.get("content-length", "0")) > self.s.max_upload_bytes:
                    raise IhoError(413, "git_size", "Git request exceeds the upload byte limit.")
                async for chunk in request.stream():
                    data.extend(chunk)
                    if len(data) > self.s.max_upload_bytes:
                        raise IhoError(413, "git_size", "Git request exceeds the upload byte limit.")
            result = await anyio.to_thread.run_sync(
                lambda: self.run(token, email, repo, service, advertise, bytes(data)))
            outcome = "rejected" if service == "git-receive-pack" and b"ng " in result else "ok"
            logger.info("git=%s actor=%s advertise=%s bytes=%d status=%s",
                        service, actor.email, advertise, len(data), outcome)
            kind = "advertisement" if advertise else "result"
            return Response(result, media_type=f"application/x-{service}-{kind}", headers={"Cache-Control": "no-store"})
        except (IhoError, ValueError, subprocess.TimeoutExpired) as exc:
            status, message = (exc.status, exc.message) if isinstance(exc, IhoError) else (400, "Invalid or timed out git request.")
            logger.info("git=request actor=%s status=%d", actor.email if actor else "-", status)
            headers = {"Cache-Control": "no-store"}
            # Once receive-pack has unpacked, report policy failures in Git's protocol so
            # the real client displays the actionable reason, including with sideband.
            if (isinstance(exc, IhoError) and service == "git-receive-pack" and not advertise
                    and exc.code in {"git_sanitize", "git_mode", "git_path", "invalid_path",
                                     "forbidden_path", "git_refs", "git_history", "git_conflict"}):
                report = _packet(b"unpack ok\n") + _packet(
                    f"ng {self.git._ref} {message}\n".encode()) + b"0000"
                try:
                    length = int(data[:4], 16)
                    caps = bytes(data[4:length]).split(b"\0", 1)[1].split()
                except (ValueError, IndexError):
                    caps = []
                if b"side-band-64k" in caps:
                    report = _packet(b"\x01" + report) + b"0000"
                return Response(report, media_type="application/x-git-receive-pack-result", headers=headers)
            if status == 401:
                headers["WWW-Authenticate"] = 'Basic realm="InHouseOS git"'
            return Response(message + "\n", status_code=status, media_type="text/plain", headers=headers)

    def _rpc(self, path: Path, service: str, advertise: bool, data: bytes) -> bytes:
        args = ["git", "-c", "core.hooksPath=/dev/null", "-c", "receive.denyNonFastForwards=true",
                "-c", "receive.denyDeletes=true", "-c", "receive.fsckObjects=true",
                "-c", f"receive.maxInputSize={self.s.max_upload_bytes}", service[4:], "--stateless-rpc"]
        if advertise:
            args.append("--advertise-refs")
        result = subprocess.run([*args, str(path)], input=data, capture_output=True, timeout=60,
                                env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
        if result.returncode:
            raise IhoError(400, "git_rejected", "Git rejected the request (invalid pack or size limit).")
        return (_packet(f"# service={service}\n".encode()) + b"0000" if advertise else b"") + result.stdout

    def run(self, token: str, email: str, repo: str, service: str, advertise: bool, data: bytes) -> bytes:
        self.authorize(token, email)  # authorization after waiting for the worker, too
        if service == "git-upload-pack" or advertise:
            return self._rpc(self.git.path(repo), service, advertise, data)
        with tempfile.TemporaryDirectory(prefix="iho-git-") as tmp:
            stage = GitStore(Path(tmp))
            stage.create("incoming")
            path = stage.path("incoming")
            (path / "objects/info/alternates").write_text(str(self.git.path(repo).resolve() / "objects") + "\n")
            old = self.git.head(repo)
            if old:
                stage._git("incoming", "update-ref", stage._ref, old)
            response = self._rpc(path, service, False, data)
            refs = stage._git("incoming", "for-each-ref", "--format=%(refname)").stdout.decode().splitlines()
            if refs != [self.git._ref]:
                raise IhoError(400, "git_refs", "Only updates to main are supported; no tags, other branches or deletions.")
            new = stage.head("incoming")
            if new == old:
                return response  # receive-pack's own rejection/status report
            if not new or (old and stage._git("incoming", "merge-base", "--is-ancestor", old, new, ok=(0, 1)).returncode):
                raise IhoError(400, "git_history", "Only fast-forward updates to main are supported.")
            self.validate(stage, old, new)
            with self.git._lock(repo):
                self.authorize(token, email)  # revocation while receiving/validating must prevent publication
                # Import ONLY reachable validated history; discard any extra unreachable objects in the incoming pack.
                revisions = (new + "\n" + ("^" + old + "\n" if old else "")).encode()
                pack = stage._git("incoming", "pack-objects", "--stdout", "--revs", input=revisions).stdout
                self.git._git(repo, "index-pack", "--stdin", input=pack)
                moved = self.git._git(repo, "update-ref", self.git._ref, new, old or ZERO, ok=(0, 1, 128))
                if moved.returncode:
                    raise IhoError(409, "git_conflict", "The brain moved during this push. Fetch and retry.")
            return response

    def validate(self, stage: GitStore, old: str | None, new: str) -> None:
        commits = stage._git("incoming", "rev-list", "--max-count=201", new, *(["^" + old] if old else [])).stdout.splitlines()
        if len(commits) > 200:
            raise IhoError(413, "git_size", "At most 200 new commits per push.")
        checked = set()
        total = 0
        changed_paths = set()
        for commit in commits:
            sha = commit.decode()
            changed = set(stage._git("incoming", "diff-tree", "--root", "-m", "--no-commit-id", "--no-renames",
                                     "--name-only", "-r", "-z", sha).stdout.split(b"\0")) - {b""}
            changed_paths.update(changed)
            if len(changed_paths) > self.s.max_files_per_upload:
                raise IhoError(413, "git_size", "Push exceeds the upload file count limit.")
            entries = stage._git("incoming", "ls-tree", "-r", "-l", "-z", sha).stdout.split(b"\0")
            for entry in filter(None, entries):
                meta, raw_path = entry.split(b"\t", 1)
                if raw_path not in changed:
                    continue
                try:
                    name = raw_path.decode("utf-8")
                except UnicodeError:
                    raise IhoError(400, "git_path", "Git paths must be UTF-8.") from None
                if clean_path(name) != name:
                    raise IhoError(400, "git_path", "Git paths must be canonical.")
                mode, kind, blob, size = meta.split()
                if kind != b"blob" or mode not in (b"100644", b"100755"):
                    raise IhoError(400, "git_mode", "New files must be regular files (no symlinks or submodules).")
                if int(size) > self.s.max_file_bytes:
                    raise IhoError(413, "git_size", "File exceeds the file byte limit.")
                key = (blob, self.s.sanitizer.applies_to(name))
                if key in checked:
                    continue
                checked.add(key)
                total += int(size)
                if total > self.s.max_upload_bytes:
                    raise IhoError(413, "git_size", "Expanded content exceeds the upload byte limit.")
                if key[1]:
                    content = stage._git("incoming", "cat-file", "blob", blob.decode()).stdout
                    try:
                        text = content.decode("utf-8")
                    except UnicodeError:
                        raise IhoError(400, "git_sanitize", _SANITIZE) from None
                    if any(ord(c) < 32 and c not in "\t\n\r" for c in text) or sanitize(text, self.s.sanitizer).text != text:
                        raise IhoError(400, "git_sanitize", _SANITIZE)
