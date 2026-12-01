"""Who is calling. Every tool reads the caller from here, whatever the auth mode.

The auth mode only decides which TokenVerifier turns a bearer token into an AccessToken.
The subject of that token is the person's email; tools never look at the token itself.
An agent (iho.agents) is an actor too: its subject is `<id>@agents.iho` and its client id `agent:<id>`.
"""
from __future__ import annotations

import hmac
from dataclasses import dataclass

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.fastmcp.exceptions import ToolError

from iho.agents import AGENT_CLIENT_PREFIX, agent_id_of, is_agent_email
from iho.config import AuthMode, Settings
from iho.gateway_auth import GatewayAccessToken
from iho.iht_auth import IhtAccessToken


@dataclass(frozen=True)
class Actor:
    email: str
    client_id: str
    door: str | None = None
    # from a gateway actor token only (gateway_auth): never from a direct login or the Playbook
    roles: frozenset[str] = frozenset()
    reports: frozenset[str] | None = None

    @property
    def via(self) -> str:
        if self.door:
            return "iht"
        # the REST door of a self-hosted MCP gateway (iho.gateway); GatewayVerifier sets this client id
        return "gateway" if self.client_id == "gateway" else "direct"

    @property
    def domain(self) -> str:
        return self.email.rsplit("@", 1)[1]

    @property
    def is_agent(self) -> bool:
        return is_agent_email(self.email)

    @property
    def kind(self) -> str:
        return "agent" if self.is_agent else "person"

    @property
    def agent_id(self) -> str | None:
        return agent_id_of(self.email) if self.is_agent else None


def current_actor() -> Actor:
    token = get_access_token()
    if token is None or not token.subject:
        raise ToolError("Could not identify the authenticated person.")
    gateway = token if isinstance(token, GatewayAccessToken) else None
    actor = Actor(email=token.subject.strip().lower(), client_id=token.client_id,
                  door=f"{token.issuer.rstrip('/')}/mcp" if isinstance(token, IhtAccessToken) else None,
                  roles=frozenset(gateway.roles) if gateway else frozenset(),
                  reports=frozenset(gateway.reports) if gateway and gateway.reports is not None else None)
    # the agent domain is reserved: only an agent token carries it, never a person's login
    if actor.is_agent != token.client_id.startswith(AGENT_CLIENT_PREFIX):
        raise ToolError("Could not identify the authenticated person.")
    return actor


class DevTokenVerifier(TokenVerifier):
    """Accepts exactly one token, IHO_DEV_TOKEN, as IHO_DEV_USER."""

    def __init__(self, settings: Settings):
        self._token = settings.dev_token.encode()
        self._user = settings.dev_user.strip().lower()

    async def verify_token(self, token: str) -> AccessToken | None:
        if not hmac.compare_digest(token.encode(), self._token):
            return None
        return AccessToken(token=token, client_id="dev", scopes=[], subject=self._user)


def build_verifier(settings: Settings, inner: TokenVerifier | None = None) -> TokenVerifier:
    from iho.iht_auth import IhtTokenVerifier, IhtVerifier
    if settings.auth_mode is AuthMode.IHT:
        return IhtVerifier(settings)
    return IhtTokenVerifier(settings, inner or DevTokenVerifier(settings))
