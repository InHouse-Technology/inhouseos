"""The tracker's screens in the browser (IHO_TRACKER_WEB, off by default).

The read-only screens of the earlier project tracker (0.16.2) (app/ui, app/routers/ui.py), served by iho-server:
the board (/), an action (/ol/{id}), a decision (/d/{id}), projects (/p, /p/{slug}) and the team view
(/team), the usage view (/usage: daily-brief adoption and who did the done actions), what InHouseOS can do
(/recursos: the feature catalog for whoever looks, iho.features), plus the old links /a/{id}, /time and /uso. Their JavaScript reads the tracker's REST routes
(/api/actions, /api/decisions, ...), the same routers the tools use; only GET and HEAD are served, so
nothing is ever written from the browser (opening /recursos only records, as usage, that the catalog was shown).

Who is looking: a person signed in through the server's own OpenID login, with the same admission rules
as /mcp (iho.oauth.OAuthProvider.admit), never a header set by a proxy. Standalone, the login is
IHO_OIDC_*; in iht mode (a hosted company) it is iht's OpenID provider, with a login client iht made for
this company, so only its members get in. The upstream
sends the browser back to the same /oauth/callback as the agents; a state from this module's own pending
table tells the two apart. The session is a random token in an HttpOnly cookie; only its SHA-256 is
stored, and a deactivated person loses it on the next request. Visibility is the tracker's: own items,
plus everything for IHO_TRACKER_ADMIN_EMAILS.

One host: the cookie and the callback live on IHO_PUBLIC_URL. A request on any other host that reaches
this server (an old name pointed at it) is redirected there with the same path, so old links keep working.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import re
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlencode, urlsplit

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request as FastAPIRequest, status
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from iho import __version__
from iho.config import Settings
from iho.tracker.auth import Identity, current_identity, get_or_create_person
from iho.tracker import org
from iho.tracker.db import get_db
from iho.tracker.routers import (actions, decisions, digest, events, features, me, people, processes, projects, team,
                                 usage)

if TYPE_CHECKING:
    from iho.oauth import OAuthProvider
    from iho.offboarding import Deactivations

logger = logging.getLogger("iho.audit")

UI_DIR = Path(__file__).resolve().parent / "ui"
COOKIE = "iho_tracker"
PENDING_SECONDS = 600
ASSETS = {"ui.css": "text/css; charset=utf-8", "common.js": "text/javascript; charset=utf-8",
          "board.js": "text/javascript; charset=utf-8", "item.js": "text/javascript; charset=utf-8",
          "project.js": "text/javascript; charset=utf-8", "team.js": "text/javascript; charset=utf-8",
          "usage.js": "text/javascript; charset=utf-8", "features.js": "text/javascript; charset=utf-8",
          "brain.css": "text/css; charset=utf-8",
          "brain.js": "text/javascript; charset=utf-8",
          "brain-graph.js": "text/javascript; charset=utf-8"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
HEADERS = {"Cache-Control": "no-cache", "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
           "Referrer-Policy": "same-origin"}
PREFIX = {"a": "ol", "d": "d"}  # internal kind -> path in the URL
APPROVAL_PATH = re.compile(r"^/api/actions/\d{1,9}/agent-approval$")  # the browser's one write (Agents plan)
REF = re.compile(r"^(?:(ol|d)-?)?0*(\d{1,9})$", re.IGNORECASE)

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracker_web_pending (
    state TEXT PRIMARY KEY, verifier TEXT NOT NULL, next TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tracker_web_sessions (
    token_hash TEXT PRIMARY KEY, email TEXT NOT NULL, expires_at REAL NOT NULL);
"""


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def safe_next(value: str | None) -> str:
    """Only a path on this server: no scheme, no host, no //evil.example."""
    value = (value or "").strip()
    if not value.startswith("/") or value.startswith("//") or "\\" in value or any(ord(c) < 32 for c in value):
        return "/"
    return value


def parse_ref(ref: str) -> tuple[str | None, int] | None:
    """'19' -> (None, 19); 'OL-0019' -> ('a', 19); 'D-7' -> ('d', 7); anything else -> None."""
    m = REF.match(ref.strip())
    if not m:
        return None
    return {"ol": "a", "d": "d"}.get((m.group(1) or "").lower()), int(m.group(2))


class WebSessions:
    """Pending browser logins and signed-in browsers, in the server's SQLite file."""

    def __init__(self, db_path: Path, ttl_seconds: int):
        self.ttl = ttl_seconds
        self._db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript(SCHEMA)

    def _q(self, sql: str, args: tuple = ()) -> list[tuple]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def start(self, next_path: str) -> tuple[str, str]:
        """A new pending login: (state, PKCE challenge)."""
        state = "web-" + secrets.token_urlsafe(32)
        verifier, challenge = _pkce_pair()
        self._q("INSERT INTO tracker_web_pending (state, verifier, next, expires_at) VALUES (?, ?, ?, ?)",
                (state, verifier, next_path, time.time() + PENDING_SECONDS))
        return state, challenge

    def take(self, state: str) -> tuple[str, str] | None:
        """(verifier, next) of a pending login, used once; None if unknown or expired."""
        rows = self._q("SELECT verifier, next, expires_at FROM tracker_web_pending WHERE state = ?", (state,))
        self._q("DELETE FROM tracker_web_pending WHERE state = ? OR expires_at < ?", (state, time.time()))
        if not rows or rows[0][2] < time.time():
            return None
        return rows[0][0], rows[0][1]

    def is_pending(self, state: str) -> bool:
        return bool(state) and bool(self._q("SELECT 1 FROM tracker_web_pending WHERE state = ?", (state,)))

    def create(self, email: str) -> str:
        token = secrets.token_urlsafe(32)
        now = time.time()
        self._q("DELETE FROM tracker_web_sessions WHERE expires_at < ?", (now,))
        self._q("INSERT INTO tracker_web_sessions (token_hash, email, expires_at) VALUES (?, ?, ?)",
                (_hash(token), email, now + self.ttl))
        return token

    def email(self, token: str | None) -> str | None:
        if not token:
            return None
        rows = self._q("SELECT email FROM tracker_web_sessions WHERE token_hash = ? AND expires_at > ?",
                       (_hash(token), time.time()))
        return rows[0][0] if rows else None

    def end(self, token: str | None) -> None:
        if token:
            self._q("DELETE FROM tracker_web_sessions WHERE token_hash = ?", (_hash(token),))

    def revoke_subject(self, email: str) -> None:
        self._q("DELETE FROM tracker_web_sessions WHERE email = ?", (email.strip().lower(),))


class TrackerWeb:
    """Routes, login and session check for the tracker's screens."""

    def __init__(self, settings: Settings, provider: OAuthProvider, deactivations: Deactivations | None = None,
                 org_source=None, personal_agent_exists: Callable[[str], bool] | None = None,
                 process_slugs: Callable[[], frozenset[str]] | None = None,
                 features: Callable[[str], dict[str, Any]] | None = None):
        self.s = settings
        self.org_source = org_source  # () -> (company head, wiki/org.md), for the team view
        self.provider = provider
        self.deactivations = deactivations
        self.sessions = WebSessions(settings.db_path, int(settings.tracker_web_session_hours * 3600))
        self.secure = settings.normalized_public_url.startswith("https://")
        self.host = (urlsplit(settings.normalized_public_url).netloc or "").lower()
        company = settings.company_name.strip()
        # {{empresa}} in the screens is the company's own name; without one, the phrases stay generic.
        # Order matters: the whole phrases first, then the bare token.
        self.words = {"Tracker {{empresa}}": f"Tracker {company}".strip(),
                      "alguém da {{empresa}}": f"alguém da {company}" if company else "alguém da empresa",
                      "{{empresa}}": company or "Empresa"}
        if settings.source_url:
            link = f'<a href="{escape(str(settings.source_url))}">Código-fonte (AGPL v3)</a>'
            self.words["</nav>"] = link + "</nav>"
        if settings.radar_plans_url:
            # Radar plan links only where the company has a Radar (config.py allows no quote in the URL)
            self.words['const RADAR_PLANS = "";'] = f'const RADAR_PLANS = "{settings.radar_plans_url}";'
        if settings.personal_agents:
            # Agents plan: the pages mark the actions asked of a personal agent. Off, they stay hidden,
            # although actions keep their reference until the plan comes back.
            self.words["<body data-page="] = '<body data-agents="on" data-page='
        self.api = self._api_app()
        self.api.state.personal_agent_exists = personal_agent_exists
        self.api.state.process_slugs = process_slugs
        self.api.state.features = features  # email -> the catalog for that person (iho.features)
        provider.web = self  # the shared /oauth/callback hands browser logins back here

    # ------------------------------------------------------------ who is looking
    def email_of(self, request: Request) -> str | None:
        email = self.sessions.email(request.cookies.get(COOKIE))
        if email and self.deactivations is not None and self.deactivations.is_deactivated(email):
            self.sessions.revoke_subject(email)
            return None
        return email

    def _api_app(self) -> FastAPI:
        api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        for r in (me, people, projects, actions, decisions, events, digest, team, usage, processes, features):
            api.include_router(r.router)

        def web_identity(request: FastAPIRequest, db: Session = Depends(get_db)) -> Identity:
            email = self.email_of(request)
            if email is None:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "sem sessao: entre de novo")
            ident = Identity(email=email, via="web")
            if self.org_source is not None:
                org.sync_from_brain(db, *self.org_source())
            org.apply(db, ident)
            ident.person = get_or_create_person(db, email)
            db.commit()
            return ident

        api.dependency_overrides[current_identity] = web_identity
        return api

    def _approval_post(self, request: Request) -> bool:
        """The one write the browser makes: the owner's answer to their personal agent's proposal.
        Only with the Agents plan, as JSON, from a page of this tracker (Origin is the public URL)."""
        if request.method != "POST" or not self.s.personal_agents or not APPROVAL_PATH.match(request.url.path):
            return False
        origin = (request.headers.get("origin") or "").rstrip("/").lower()
        mine = self.s.normalized_public_url.rstrip("/").lower()
        ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
        return origin == mine and ctype == "application/json"

    async def api_endpoint(self, scope, receive, send) -> None:
        # The browser only reads: anything but GET/HEAD never reaches the tracker's routers, except
        # the owner's answer to an agent proposal (_approval_post).
        request = Request(scope, receive)
        if scope["method"] not in ("GET", "HEAD") and not self._approval_post(request):
            response: Response = JSONResponse({"detail": "so leitura: mudancas sao pelo Claude"}, status_code=405,
                                              headers={"Allow": "GET, HEAD"})
        elif (moved := self._other_host(request)) is not None:
            response = moved
        else:
            await self.api(scope, receive, send)
            return
        await response(scope, receive, send)

    # ------------------------------------------------------------ login
    def _other_host(self, request: Request) -> Response | None:
        host = (request.headers.get("host") or "").lower()
        if not self.host or not host or host == self.host:
            return None
        target = self.s.normalized_public_url + request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(target, status_code=302)

    def _to_login(self, request: Request) -> RedirectResponse:
        here = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(f"/login?{urlencode({'next': here})}", status_code=302)

    async def login(self, request: Request) -> Response:
        if (moved := self._other_host(request)) is not None:
            return moved
        next_path = safe_next(request.query_params.get("next"))
        try:
            oidc = await self.provider._oidc()
        except httpx.HTTPError:
            return _page(503, "O provedor de login não respondeu. Tente de novo em instantes.")
        state, challenge = self.sessions.start(next_path)
        query = {"client_id": self.s.oidc_client_id, "redirect_uri": self.provider.callback_url,
                 "response_type": "code", "scope": "openid email profile", "state": state,
                 "code_challenge": challenge, "code_challenge_method": "S256"}
        if self.s.google_login and len(self.s.allowed_domain_set) == 1:
            query["hd"] = next(iter(self.s.allowed_domain_set))
        return RedirectResponse(f"{oidc['authorization_endpoint']}?{urlencode(query)}", status_code=302)

    async def callback(self, request: Request) -> Response | None:
        """The browser's return from the upstream login; None when the state is an agent's."""
        state = request.query_params.get("state", "")
        if not self.sessions.is_pending(state):
            return None
        taken = self.sessions.take(state)
        if taken is None:
            return _page(400, 'Este link de login expirou. <a href="/">Entre de novo</a>.')
        verifier, next_path = taken
        if request.query_params.get("error"):
            return _page(403, 'Login cancelado. <a href="/">Tentar de novo</a>.')
        # imported here: iho.oauth imports nothing from the tracker, keep it that way
        from iho.oauth import LoginRefused
        try:
            info = await self.provider._claims(request.query_params.get("code", ""), verifier)
            email = self.provider.admit(info)
        except LoginRefused as exc:
            return _page(403, _escape(str(exc)))
        except httpx.HTTPError:
            return _page(503, 'O provedor de login não respondeu. <a href="/">Tentar de novo</a>.')
        token = self.sessions.create(email)
        logger.info("tracker_web login actor=%s", email)
        response = RedirectResponse(next_path, status_code=302)
        response.set_cookie(COOKIE, token, max_age=self.sessions.ttl, httponly=True, secure=self.secure,
                            samesite="lax", path="/")
        return response

    async def logout(self, request: Request) -> Response:
        self.sessions.end(request.cookies.get(COOKIE))
        response = _page(200, 'Você saiu do tracker. <a href="/">Entrar de novo</a>.')
        response.delete_cookie(COOKIE, path="/")
        return response

    # ------------------------------------------------------------ screens
    def _read(self, name: str) -> str:
        text = _asset(name).replace("{{v}}", __version__)
        for old, new in self.words.items():
            text = text.replace(old, new)
        return text

    def _screen(self, request: Request, name: str) -> Response:
        if (moved := self._other_host(request)) is not None:
            return moved
        if self.email_of(request) is None:
            return self._to_login(request)
        return HTMLResponse(self._read(name), headers=HEADERS)

    def _qs(self, request: Request) -> str:
        return f"?{request.url.query}" if request.url.query else ""

    def _item(self, request: Request, kind: str) -> Response:
        ref = request.path_params["ref"]
        parsed = parse_ref(ref)
        if parsed is not None:
            prefix, n = parsed
            target = prefix or kind
            if target != kind or ref != str(n):
                if (moved := self._other_host(request)) is not None:
                    return moved
                return RedirectResponse(f"/{PREFIX[target]}/{n}{self._qs(request)}", status_code=302)
        return self._screen(request, "item.html")  # the page says "not found or no access"

    async def board(self, request: Request) -> Response:
        return self._screen(request, "index.html")

    async def action(self, request: Request) -> Response:
        return self._item(request, "a")

    async def decision(self, request: Request) -> Response:
        return self._item(request, "d")

    async def projects(self, request: Request) -> Response:
        return self._screen(request, "project.html")

    async def team(self, request: Request) -> Response:
        return self._screen(request, "team.html")

    async def usage(self, request: Request) -> Response:
        return self._screen(request, "usage.html")

    async def features(self, request: Request) -> Response:
        return self._screen(request, "features.html")

    async def legacy_team(self, request: Request) -> Response:
        return RedirectResponse(f"/team{self._qs(request)}", status_code=301)

    async def legacy_usage(self, request: Request) -> Response:
        return RedirectResponse(f"/usage{self._qs(request)}", status_code=301)

    async def legacy_action(self, request: Request) -> Response:
        ref = request.path_params["ref"]
        parsed = parse_ref(ref)
        if parsed is None:
            return RedirectResponse(f"/ol/{quote(ref, safe='')}{self._qs(request)}", status_code=301)
        prefix, n = parsed
        return RedirectResponse(f"/{PREFIX[prefix or 'a']}/{n}{self._qs(request)}", status_code=301)

    async def asset(self, request: Request) -> Response:
        name = request.path_params["name"]
        if name not in ASSETS:
            return Response("nao existe", status_code=404)
        if (moved := self._other_host(request)) is not None:
            return moved
        if self.email_of(request) is None:
            return Response("sem sessao", status_code=401)
        return Response(self._read(name), media_type=ASSETS[name], headers=HEADERS)

    def routes(self) -> list[Route]:
        """The screens and /login. Inserted before the server's home page, so / is the board."""
        return [
            Route("/", self.board, methods=["GET"]),
            Route("/ol/{ref}", self.action, methods=["GET"]),
            Route("/d/{ref}", self.decision, methods=["GET"]),
            Route("/p", self.projects, methods=["GET"]),
            Route("/p/{slug}", self.projects, methods=["GET"]),
            Route("/team", self.team, methods=["GET"]),
            Route("/usage", self.usage, methods=["GET"]),
            Route("/recursos", self.features, methods=["GET"]),
            Route("/uso", self.legacy_usage, methods=["GET"]),
            Route("/time", self.legacy_team, methods=["GET"]),
            Route("/a/{ref}", self.legacy_action, methods=["GET"]),
            Route("/ui/{name}", self.asset, methods=["GET"]),
            Route("/login", self.login, methods=["GET"]),
            Route("/logout", self.logout, methods=["GET", "POST"]),
        ]

    def api_route(self) -> Route:
        """The tracker's REST routes the screens read. Appended after every other route: the gateway door
        (/api/internal/mcp/v1/...) is matched first and keeps its own token check."""
        return Route("/api/{rest:path}", _ASGI(self.api_endpoint))


class _ASGI:
    """Starlette runs a plain callable object as a raw ASGI app (a function would get a Request)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        await self.app(scope, receive, send)


@lru_cache
def _asset(name: str) -> str:
    return (UI_DIR / name).read_text(encoding="utf-8")


def _escape(text: str) -> str:
    return escape(text)


def _page(status_code: int, message: str) -> HTMLResponse:
    return HTMLResponse('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Tracker</title>'
                        f"</head><body><p>{message}</p></body></html>", status_code=status_code, headers=HEADERS)


def configure_links(settings: Settings, tracker_settings: Any) -> None:
    """With the screens on, links in tool answers are absolute: IHO_TRACKER_PUBLIC_BASE_URL, else this server."""
    if settings.tracker_web and not tracker_settings.public_base_url:
        tracker_settings.public_base_url = settings.normalized_public_url
