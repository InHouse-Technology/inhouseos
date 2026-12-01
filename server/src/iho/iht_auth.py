"""Trust short iht assertions without replacing local login or the instance's people policy.

Only the configured issuer selects this path. Keys stay in memory for five minutes; an unknown kid
gets one fresh JWKS for rotation. Failed assertions never fall through to another login mechanism.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import jwt
from mcp.server.auth.provider import AccessToken, TokenVerifier

from iho.config import Settings
from iho.people_auth import allowed_person


async def _fetch_jwks(url: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=10) as http:
        response = await http.get(url)
        response.raise_for_status()
        return response.json()


class IhtAccessToken(AccessToken):
    """Provenance set only after an instance assertion's signature and claims pass."""

    issuer: str


class IhtVerifier(TokenVerifier):
    def __init__(self, settings: Settings, *, fetcher: Callable[[str], Awaitable[dict[str, Any]]] = _fetch_jwks,
                 is_deactivated: Callable[[str], bool] | None = None):
        self.s, self._fetcher, self._deactivated = settings, fetcher, is_deactivated
        self._keys: list[dict[str, Any]] = []
        self._until = 0.0
        self._lock = asyncio.Lock()

    def matches(self, token: str) -> bool:
        if not self.s.iht_issuer or len(token.split(".")) != 3:
            return False
        try:
            return jwt.decode(token, options={"verify_signature": False}).get("iss") == self.s.iht_issuer
        except jwt.PyJWTError:
            return False

    async def _key(self, kid: str) -> Any:
        async with self._lock:
            # A stale/empty cache is already a fresh lookup; only a warm cache needs a second fetch.
            fresh = time.monotonic() >= self._until
            for attempt in range(2):
                if fresh or attempt:
                    jwks = await self._fetcher(f"{self.s.iht_issuer}/.well-known/jwks.json")
                    self._keys = jwks["keys"]
                    self._until = time.monotonic() + 300
                for key in self._keys:
                    if (key.get("kid") == kid and key.get("kty") == "RSA"
                            and key.get("alg", "RS256") == "RS256" and key.get("use", "sig") == "sig"):
                        return jwt.PyJWK.from_dict(key, algorithm="RS256").key
                if fresh:
                    break
        return None

    async def verify_token(self, token: str) -> AccessToken | None:
        if not self.matches(token):
            return None
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if header.get("alg") != "RS256" or not isinstance(kid, str) or not kid:
                return None
            key = await self._key(kid)
            if key is None:
                return None
            claims = jwt.decode(token, key, algorithms=["RS256"], issuer=self.s.iht_issuer,
                                audience=self.s.normalized_public_url, leeway=30,
                                options={"require": ["iss", "aud", "sub", "iat", "exp", "jti"], "strict_aud": True})
            if (type(claims["iat"]) is not int or type(claims["exp"]) is not int
                    or not 0 < claims["exp"] - claims["iat"] <= 300
                    or claims.get("iht_kind") != "instance_access" or claims.get("email_verified") is not True):
                return None
            email = claims.get("email")
            if not isinstance(email, str) or email != email.strip().lower() or not allowed_person(self.s, email):
                return None
            if self._deactivated is not None and self._deactivated(email):
                return None
            return IhtAccessToken(token=token, client_id="iht", subject=email, scopes=[],
                                  expires_at=claims["exp"], issuer=claims["iss"])
        except (jwt.PyJWTError, httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            return None


class IhtTokenVerifier(TokenVerifier):
    """Select iht assertions before the existing person's token verifier; agents wrap this outside."""

    def __init__(self, settings: Settings, inner: TokenVerifier):
        self.iht = IhtVerifier(settings)
        self._inner = inner

    async def verify_token(self, token: str) -> AccessToken | None:
        if self.iht.matches(token):
            return await self.iht.verify_token(token)
        return await self._inner.verify_token(token)
