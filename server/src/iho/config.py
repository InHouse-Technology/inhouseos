"""Settings, all from IHO_* environment variables."""
from __future__ import annotations

import re

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import HttpUrl, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from iho.sanitizer import SanitizerPolicy


class AuthMode(StrEnum):
    # One fixed bearer token mapped to one person. For a laptop or a test box only.
    DEV = "dev"
    # The server is its own OAuth authorization server, login through Google or another OpenID provider (LAB-53).
    STANDALONE = "standalone"
    # Hosted instance: only iht assertions, plus registered agent tokens.
    IHT = "iht"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="IHO_", env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    public_url: str = "http://localhost:8080"
    source_url: HttpUrl | Literal[""] = ""

    @field_validator("source_url")
    @classmethod
    def _public_source(cls, url: HttpUrl | Literal[""]) -> HttpUrl | Literal[""]:
        if url and (url.scheme != "https" or url.username is not None or url.password is not None):
            raise ValueError("IHO_SOURCE_URL must be an HTTPS URL without credentials")
        return url

    host: str = "0.0.0.0"
    port: int = 8080
    log_level: str = "INFO"
    sanitizer: SanitizerPolicy = SanitizerPolicy()

    auth_mode: AuthMode = AuthMode.DEV
    dev_token: str = ""
    dev_user: str = ""
    iht_issuer: str = ""  # required in iht mode; optional additional login otherwise

    # optional REST provider door for a self-hosted MCP gateway (iho.gateway); empty issuer: off.
    # Independent of /mcp authentication, in every auth mode.
    gateway_issuer: str = ""
    gateway_audience: str = ""
    gateway_scope: str = ""
    gateway_jwks_url: str = ""  # empty: <issuer>/.well-known/jwks.json
    # Other apps behind the same gateway that may read the org chart and nothing else, with the actor
    # token the gateway gave them for that same call: "audience=scope,audience=scope". Empty: none.
    gateway_org_readers: str = ""

    # standalone login: the server is the OAuth server agents connect to; people sign in upstream
    oidc_provider: str = "google"  # google | oidc (any OpenID provider with discovery)
    oidc_issuer: str = "https://accounts.google.com"
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    # A login needs the provider to vouch for the e-mail: email_verified true. Some company directories (an
    # Authentik or Keycloak whose admins set every address) do not send the claim at all; true accepts a missing
    # claim from them. An explicit false is always refused, and Google always needs true.
    oidc_trust_missing_email_verified: bool = False
    allowed_domains: str = ""  # comma list: who signs in with a verified company e-mail
    allowed_emails: str = ""  # comma list: invited people from outside those domains
    # DCR is open (claude.ai needs it); only these hosts may receive codes, so a random site cannot
    # register itself and collect logins
    oauth_redirect_hosts: str = "claude.ai,claude.com,chatgpt.com,localhost,127.0.0.1"
    access_token_seconds: int = 3600
    refresh_token_days: int = 30
    # a login lasts at most this long, refreshed or not; then the person signs in upstream again. 0: no limit
    session_days: int = 30

    # what a write grant (iho.brain_access) may change in the Playbook; admins are never limited.
    # Comma list of globs on the path from the brain root: `*` within a folder, `**` across folders,
    # `!glob` excludes. Empty: any path. E.g. "processos/**/*.md,*.md,!CLAUDE.md,!README.md".
    write_grant_paths: str = ""
    write_grant_deletes: bool = True  # false: write-grant holders never delete files

    # agent_register, agent_list, agent_pause, agent_resume and agent_rotate_token (agents with their
    # own identity, for InHouseAgents). Off by default: personal agents replace them (LAB-203). Off, no
    # agent token signs in, and at startup the tokens of agents already registered are revoked for good.
    registered_agents: bool = False

    # personal agents (iho.personal_agents): the personal_agent_* tools, personal_agent on tracker actions
    # and writes under personal-agents/ in the Playbook. Part of the Agents plan: iht sets it on the
    # machines it manages; a self-hosted instance sets it by hand. Off: the tools are gone, the tracker
    # answers personal_agents_unavailable, writes there are refused and existing definitions stay as they are.
    personal_agents: bool = False

    # InHouseCloud apps on the connector: the app-section skill (plan: iht, also needs iht sign-in), the
    # company sections with `app:` and the text marked <!-- apps --> (iho.agent_text) in skills, docs, tool
    # descriptions and the server instructions. Off by default: the connector does not serve app tools,
    # so nothing the model reads may describe them. Turn on only where `<app>__<tool>` tools reach /mcp.
    apps_in_connector: bool = False

    # EXPERIMENT (tracker_wait): a tool that holds the call until a tracker event reaches the caller or
    # max_seconds runs out, to measure how long a chat client keeps an MCP call open. Off by default;
    # turn on only on an instance where the test runs, and off again when it ends.
    experimental_wait: bool = False
    experimental_wait_poll_seconds: float = 5.0
    # EXPERIMENT (tracker_wait, streaming): /mcp answers as a stream (SSE) instead of one JSON body, and
    # tracker_wait sends a progress notification and a debug log every keepalive seconds, so bytes keep
    # flowing and a wait can outlive Cloudflare's 100 s, up to 220 s (claude.ai cuts a tool call at 230 s).
    experimental_wait_stream: bool = False
    experimental_wait_keepalive_seconds: float = 20.0

    # the tracker's screens in the browser (iho.tracker.web): board, /ol/N, /d/N, /p, /team, read only.
    # Off by default. Standalone: people sign in through IHO_OIDC_*, like on /mcp. iht: through iht's
    # own OpenID provider, with a login client iht made for this company (IHO_OIDC_CLIENT_ID/SECRET).
    tracker_web: bool = False
    tracker_web_session_hours: float = 12

    # who registers agents (iho.agents) and reads their brains; empty: the tracker admins (IHO_TRACKER_ADMIN_EMAILS)
    admin_emails: str = ""

    # company values the skills are filled with (iho.skillbook): never written in the skill text
    company_name: str = ""
    company_language: Literal["pt", "en"] | None = None
    company_domain: str = ""  # empty: the first of allowed_domains
    company_connectors: str = "Slack,Gmail,Google Calendar,Google Drive"  # what each person connects on their agent
    company_meeting_notes: str = ""  # official source of meeting notes, e.g. "Gemini notes in Google Drive"
    # where the tracker links a project's Radar plans: the plan id is appended, e.g. https://radar.example.com/planos/
    # empty: the ids show without a link
    radar_plans_url: str = ""

    # scheduled snapshots (iho.backup); unset = off. Copying them off the machine is the operator's tool.
    backup_dir: Path | None = None
    backup_every_hours: float = 24
    backup_keep: int = 7

    # the daily package (iho.daily_package): the part of the daily brief the server already knows, written to
    # each active person's brain before the conversation. Off: nothing is prepared and no note goes out.
    # Prepared at daily_package_hour, then checked every daily_package_checkin_hours within business_hours
    # ("HH-HH", both included), on business days, in company_timezone.
    daily_package: bool = True
    daily_package_hour: int = 6
    daily_package_checkin_hours: int = 2
    business_hours: str = "08-18"
    company_timezone: str = "America/Sao_Paulo"

    @field_validator("business_hours")
    @classmethod
    def _hours_range(cls, value: str) -> str:
        m = re.fullmatch(r"\s*(\d{1,2})\s*-\s*(\d{1,2})\s*", value)
        if not m or not 0 <= int(m[1]) <= int(m[2]) <= 23:
            raise ValueError("IHO_BUSINESS_HOURS must be HH-HH, e.g. 08-18")
        return f"{int(m[1]):02d}-{int(m[2]):02d}"

    @field_validator("company_timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("IHO_COMPANY_TIMEZONE must be an IANA zone, e.g. America/Sao_Paulo") from exc
        return value

    @field_validator("daily_package_hour")
    @classmethod
    def _hour(cls, value: int) -> int:
        if not 0 <= value <= 23:
            raise ValueError("IHO_DAILY_PACKAGE_HOUR must be 0 to 23")
        return value

    @field_validator("daily_package_checkin_hours")
    @classmethod
    def _checkin(cls, value: int) -> int:
        if not 1 <= value <= 6:
            raise ValueError("IHO_DAILY_PACKAGE_CHECKIN_HOURS must be 1 to 6")
        return value

    search_log_enabled: bool = True
    search_log_retention_days: int = 183

    # brains: limits ported from the earlier brain-sync service (0.4.0)
    link_ttl_seconds: int = 300
    max_files_per_upload: int = 200
    max_upload_bytes: int = 50_000_000
    max_file_bytes: int = 1_000_000
    # importing an existing second brain (bundle, .zip, .tar.gz) during setup-brain
    import_link_ttl_seconds: int = 1800
    import_ttl_seconds: int = 86400
    max_import_bytes: int = 100_000_000
    max_import_files: int = 5000
    max_import_commits: int = 5000
    max_files_per_push: int = 100
    max_files_per_pull: int = 200
    max_bytes_per_pull: int = 4_000_000
    pull_hint_bytes: int = 100_000
    snapshot_cache_repos: int = 32
    max_list_entries: int = 2000
    read_default_lines: int = 400
    max_read_bytes: int = 60_000
    search_default_results: int = 30
    max_search_results: int = 200
    max_search_context: int = 5
    max_line_chars: int = 300

    @model_validator(mode="after")
    def _check_auth(self) -> Settings:
        if self.search_log_retention_days <= 0:
            raise ValueError("search_log_retention_days must be positive")
        if self.iht_issuer:
            issuer = urlsplit(self.iht_issuer)
            if (not issuer.hostname or issuer.username or issuer.password or issuer.query or issuer.fragment
                    or self.iht_issuer.endswith("/") or not (issuer.scheme == "https" or
                    issuer.scheme == "http" and issuer.hostname in {"localhost", "127.0.0.1"})):
                raise ValueError("IHO_IHT_ISSUER needs HTTPS (HTTP only on localhost / 127.0.0.1), no trailing slash.")
        if self.gateway_issuer.strip():
            self._check_gateway()
        if self.radar_plans_url:
            radar = urlsplit(self.radar_plans_url)
            if radar.scheme != "https" or not radar.hostname or radar.username or radar.password or any(
                    c in self.radar_plans_url for c in "\"'\\<> "):
                raise ValueError("IHO_RADAR_PLANS_URL needs an HTTPS URL to which a plan id is appended.")
        if self.tracker_web and self.auth_mode is AuthMode.DEV:
            raise ValueError("IHO_TRACKER_WEB needs auth_mode=standalone or iht: the browser signs in through a login provider.")
        if self.tracker_web and self.auth_mode is AuthMode.IHT and not (self.oidc_client_id and self.oidc_client_secret):
            raise ValueError("IHO_TRACKER_WEB with auth_mode=iht needs IHO_OIDC_CLIENT_ID and IHO_OIDC_CLIENT_SECRET:"
                             " the login client iht made for this company.")
        if self.tracker_web_session_hours <= 0:
            raise ValueError("tracker_web_session_hours must be positive")
        if self.auth_mode is AuthMode.DEV:
            if not self.dev_token or not self.dev_user:
                raise ValueError("auth_mode=dev needs IHO_DEV_TOKEN and IHO_DEV_USER.")
            if len(self.dev_token) < 24:
                raise ValueError("IHO_DEV_TOKEN must have at least 24 characters.")
            if "@" not in self.dev_user:
                raise ValueError("IHO_DEV_USER must be an email address.")
        elif self.auth_mode is AuthMode.STANDALONE:
            if not self.oidc_client_id or not self.oidc_client_secret:
                raise ValueError("auth_mode=standalone needs IHO_OIDC_CLIENT_ID and IHO_OIDC_CLIENT_SECRET.")
            if not self.allowed_domain_set and not self.allowed_email_set:
                raise ValueError("auth_mode=standalone needs IHO_ALLOWED_DOMAINS or IHO_ALLOWED_EMAILS.")
            if self.oidc_provider not in ("google", "oidc"):
                raise ValueError("IHO_OIDC_PROVIDER must be google or oidc.")
        elif self.auth_mode is AuthMode.IHT:
            if not self.iht_issuer:
                raise ValueError("auth_mode=iht needs IHO_IHT_ISSUER.")
        return self

    def _check_gateway(self) -> None:
        # The issuer is only compared, never chosen by a token. An explicit JWKS URL may use HTTP: a
        # gateway on the same private network (InHouseCloud's http://mcp:8090/.well-known/jwks.json).
        self.gateway_issuer = self.gateway_issuer.strip().rstrip("/")
        self.gateway_jwks_url = self.gateway_jwks_url.strip()
        local = {"localhost", "127.0.0.1"}
        for name, value in (("ISSUER", self.gateway_issuer), ("JWKS_URL", self.gateway_jwks_url)):
            if not value:
                continue
            url = urlsplit(value)
            try:
                _ = url.port  # an invalid port is refused as well
            except ValueError:
                raise ValueError(f"IHO_GATEWAY_{name} is not a valid URL.") from None
            host = url.hostname or ""
            http_ok = name == "JWKS_URL" or host in local or host.endswith(".localhost")
            if (not (url.scheme == "https" or url.scheme == "http" and http_ok) or not host
                    or url.username or url.password or url.query or url.fragment
                    or any(c.isspace() for c in value)):
                raise ValueError(f"IHO_GATEWAY_{name} needs an HTTPS URL"
                                 + (" (HTTP only on localhost)." if name == "ISSUER" else "."))
        self.gateway_audience = self.gateway_audience.strip()
        self.gateway_scope = self.gateway_scope.strip()
        if not self.gateway_audience or not self.gateway_scope or any(c.isspace() for c in self.gateway_scope):
            raise ValueError("The gateway door needs IHO_GATEWAY_AUDIENCE and one IHO_GATEWAY_SCOPE.")
        self.gateway_jwks_url = self.gateway_jwks_url or f"{self.gateway_issuer}/.well-known/jwks.json"
        readers = self.gateway_org_reader_map  # raises on a malformed entry
        if self.gateway_audience in readers:
            raise ValueError("IHO_GATEWAY_ORG_READERS cannot repeat IHO_GATEWAY_AUDIENCE.")

    @property
    def gateway_org_reader_map(self) -> dict[str, str]:
        """IHO_GATEWAY_ORG_READERS as audience -> scope."""
        out: dict[str, str] = {}
        for item in self.gateway_org_readers.split(","):
            if not item.strip():
                continue
            audience, sep, scope = (part.strip() for part in item.partition("="))
            if not sep or not audience or not scope or any(c.isspace() for c in audience + scope) or audience in out:
                raise ValueError("IHO_GATEWAY_ORG_READERS takes audience=scope pairs, separated by commas.")
            out[audience] = scope
        return out

    @property
    def write_grant_rules(self) -> tuple[list[re.Pattern[str]], list[re.Pattern[str]]]:
        """(allowed, excluded) path patterns of IHO_WRITE_GRANT_PATHS."""
        allowed, excluded = [], []
        for raw in (x.strip() for x in self.write_grant_paths.split(",")):
            if raw:
                (excluded if raw.startswith("!") else allowed).append(_glob(raw.removeprefix("!").strip()))
        return allowed, excluded

    @property
    def allowed_domain_set(self) -> set[str]:
        return {d.strip().lower() for d in self.allowed_domains.split(",") if d.strip()}

    @property
    def allowed_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.allowed_emails.split(",") if e.strip()}

    @property
    def admin_email_set(self) -> set[str]:
        own = {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}
        if own:
            return own
        from iho.tracker.config import settings as tracker_settings
        return tracker_settings.admin_email_set

    @property
    def oauth_redirect_host_set(self) -> set[str]:
        return {h.strip().lower() for h in self.oauth_redirect_hosts.split(",") if h.strip()}

    @property
    def login_issuer(self) -> str:
        """Where the browser signs in: iht itself in iht mode (its OpenID provider), else IHO_OIDC_ISSUER."""
        return self.iht_issuer if self.auth_mode is AuthMode.IHT else self.oidc_issuer

    @property
    def google_login(self) -> bool:
        """Google's own rules apply (verified e-mail, Workspace `hd`): only for a standalone Google login."""
        return self.auth_mode is AuthMode.STANDALONE and self.oidc_provider == "google"

    @property
    def normalized_public_url(self) -> str:
        return self.public_url.rstrip("/")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "iho.db"

    @property
    def repos_dir(self) -> Path:
        return self.data_dir / "repos"


def _glob(pattern: str) -> re.Pattern[str]:
    """`**/` any folders (none included), `**` anything, `*` and `?` within one folder."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?"); i += 3
        elif pattern.startswith("**", i):
            out.append(".*"); i += 2
        elif pattern[i] == "*":
            out.append("[^/]*"); i += 1
        elif pattern[i] == "?":
            out.append("[^/]"); i += 1
        else:
            out.append(re.escape(pattern[i])); i += 1
    return re.compile("".join(out) + r"\Z")


@lru_cache
def get_settings() -> Settings:
    return Settings()
