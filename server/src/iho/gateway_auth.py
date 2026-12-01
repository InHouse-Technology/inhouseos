"""Actor JWTs from a self-hosted MCP gateway: configured trust only, independent of /mcp authentication.

Gateway-neutral: only the claims every gateway sends are required. A plain MCP gateway may add
`client`, `oauth_client_id` and `request_id`; InHouseCloud's gateway adds `client_id` (may be null),
`request_id`, `email` and `groups`. Those are accepted when well formed, never required.
Such a gateway may also send `roles` and `reports`; they are checked for shape and otherwise ignored:
who leads whom comes only from the company's org chart (iho.tracker.org).

IHO_GATEWAY_ORG_READERS lets another app behind the same gateway forward, during a call, the actor token
the gateway signed for it (its own audience and scope), to read the org chart and nothing else.

Only the configured issuer selects a key, and only from the configured JWKS URL: keys stay in memory
for five minutes and an unknown kid gets at most one fresh fetch per call.
"""
from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import jwt
from mcp.server.auth.provider import AccessToken

from iho.config import Settings
from iho.offboarding import Deactivations
from iho.people_auth import allowed_person

CACHE_SECONDS = 300
MAX_KEYS = 32
LEEWAY_SECONDS = 30
MAX_LIFETIME_SECONDS = 300
GATEWAY_CLIENT_ID = "gateway"
ROLES = {"c_level", "leadership"}
ORG_CHART_TOOL = "org_chart"
REQUIRED = ["iss", "aud", "sub", "scope", "jti", "iat", "nbf", "exp"]
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class LoginRefused(Exception):
    """The gateway token is valid, but this person may not use this instance (HTTP 403)."""


class GatewayAccessToken(AccessToken):
    """Set only after a gateway actor token's signature and claims pass."""

    issuer: str
    request_id: str | None = None
    gateway_client: str | None = None
    roles: list[str] = []
    reports: list[str] | None = None  # None: the gateway did not say; [] : nobody reports to this person
    only_tools: list[str] | None = None  # an org reader's token: just these tools, no resources


async def _fetch_jwks(url: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as http:
        response = await http.get(url)
        response.raise_for_status()
        return response.json()


def _optional_text(claims: dict[str, Any], name: str, *, nullable: bool = False) -> str | None:
    """A client claim is accepted when absent (or null where the gateway sends null), else non-empty text."""
    if name not in claims or (nullable and claims[name] is None):
        return None
    value = claims[name]
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError(f"invalid {name}")
    return value.strip()


class GatewayVerifier:
    def __init__(self, settings: Settings, *, deactivations: Deactivations | None = None,
                 fetcher: Callable[[str], Awaitable[dict[str, Any]]] = _fetch_jwks):
        self.s, self._fetcher = settings, fetcher
        self._deactivations = deactivations or Deactivations(settings.db_path)
        self._keys: list[dict[str, Any]] = []
        self._until = 0.0
        self._lock = asyncio.Lock()

    async def _refresh(self) -> None:
        keys = (await self._fetcher(self.s.gateway_jwks_url))["keys"]
        if not isinstance(keys, list) or len(keys) > MAX_KEYS or any(not isinstance(k, dict) for k in keys):
            raise ValueError("Invalid JWKS")
        self._keys = keys
        self._until = time.monotonic() + CACHE_SECONDS

    async def _key(self, kid: str) -> Any:
        async with self._lock:
            refreshed = False
            if time.monotonic() >= self._until:
                await self._refresh()
                refreshed = True
            for attempt in range(2):
                for key in self._keys:
                    if (key.get("kid") == kid and key.get("kty") == "RSA"
                            and key.get("use", "sig") == "sig" and key.get("alg", "RS256") == "RS256"):
                        return jwt.PyJWK.from_dict(key, algorithm="RS256").key
                # At most one fetch per call, including a cold or expired cache.
                if attempt == 0 and not refreshed:
                    await self._refresh()
                    refreshed = True
        raise ValueError("Unknown signing key")

    async def verify_token(self, token: str) -> GatewayAccessToken | None:
        """None for a bad token (HTTP 401); raises LoginRefused for a valid token of someone not admitted."""
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if (not self.s.gateway_issuer or header.get("alg") != "RS256"
                    or not isinstance(kid, str) or not kid or len(kid) > 256):
                return None
            # An untrusted issuer never triggers a key fetch, nor chooses its URL.
            unverified = jwt.decode(token, options={"verify_signature": False})
            if unverified.get("iss") != self.s.gateway_issuer:
                return None
            audience, wanted_scope, only = self.s.gateway_audience, self.s.gateway_scope, None
            readers = self.s.gateway_org_reader_map
            if isinstance(unverified.get("aud"), str) and unverified["aud"] in readers:
                audience = unverified["aud"]
                wanted_scope, only = readers[audience], [ORG_CHART_TOOL]
            claims = jwt.decode(token, await self._key(kid), algorithms=["RS256"],
                                issuer=self.s.gateway_issuer, audience=audience,
                                leeway=LEEWAY_SECONDS, options={"require": REQUIRED, "strict_aud": True})
            iat, nbf, exp = claims["iat"], claims["nbf"], claims["exp"]
            scope, subject = claims["scope"], claims["sub"]
            if (any(type(value) is not int for value in (iat, nbf, exp))
                    or not 0 < exp - iat <= MAX_LIFETIME_SECONDS or nbf > exp
                    or not isinstance(scope, str) or wanted_scope not in scope.split()
                    or not isinstance(subject, str) or not _EMAIL.fullmatch(subject.strip())
                    or not isinstance(claims["jti"], str) or not claims["jti"].strip()):
                return None
            email = subject.strip().lower()
            # InHouseCloud repeats the person in `email`: when present it must be the same person.
            if "email" in claims and (not isinstance(claims["email"], str)
                                      or claims["email"].strip().lower() != email):
                return None
            if "groups" in claims and (not isinstance(claims["groups"], list)
                                       or any(not isinstance(g, str) for g in claims["groups"])):
                return None
            roles = claims.get("roles", [])
            reports = claims.get("reports")
            if (not isinstance(roles, list) or any(not isinstance(r, str) for r in roles)
                    or (reports is not None and (not isinstance(reports, list) or any(
                        not isinstance(r, str) or not _EMAIL.fullmatch(r.strip()) for r in reports)))):
                return None
            clients = (_optional_text(claims, "client"), _optional_text(claims, "client_id", nullable=True),
                       _optional_text(claims, "oauth_client_id"))
            client = next((c for c in clients if c), None)
            request_id = _optional_text(claims, "request_id")
        except (jwt.PyJWTError, httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            return None
        # Same admission as a direct login: the company's domains and invitations, never an agent identity,
        # never a deactivated person. In iht mode too: the gateway is not iht, nobody checked membership.
        if not allowed_person(self.s, email, direct_login=True):
            raise LoginRefused(f"{email} is not part of this company's InHouseOS.")
        if self._deactivations.is_deactivated(email):
            raise LoginRefused(f"{email} is deactivated on this InHouseOS.")
        return GatewayAccessToken(token=token, client_id=GATEWAY_CLIENT_ID, subject=email, scopes=scope.split(),
                                  expires_at=exp, issuer=self.s.gateway_issuer, request_id=request_id,
                                  gateway_client=client, roles=sorted(set(roles) & ROLES),
                                  reports=None if reports is None else sorted({r.strip().lower() for r in reports}),
                                  only_tools=only)
