"""Standalone login end to end: the OAuth dance an agent like claude.ai does, against a fake Google.

Discovery → dynamic client registration → /authorize (redirects upstream) → upstream sends the
person back to /oauth/callback → code to the agent → /token with PKCE → /mcp with the token.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import secrets
import threading
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import uvicorn

from conftest import _free_port, call, mcp_session
from iho.config import Settings
from iho.oauth import OAuthProvider
from iho.server import create_application

IDP = "https://idp.test"
REDIRECT = "https://claude.ai/api/mcp/auth_callback"
PROFILES = {
    "ana": {"email": "ana@example.com", "email_verified": True, "hd": "example.com"},
    "guest": {"email": "guest@outside.org", "email_verified": True},
    "stranger": {"email": "eve@elsewhere.com", "email_verified": True, "hd": "elsewhere.com"},
    "no-hd": {"email": "bob@example.com", "email_verified": True},
    "unverified": {"email": "carl@example.com", "email_verified": False, "hd": "example.com"},
}


def fake_idp(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/.well-known/openid-configuration":
        return httpx.Response(200, json={"issuer": IDP, "authorization_endpoint": f"{IDP}/auth",
                                         "token_endpoint": f"{IDP}/token", "userinfo_endpoint": f"{IDP}/userinfo"})
    if request.url.path == "/token":
        form = parse_qs(request.content.decode())
        assert form["client_secret"] == ["upstream-secret"] and form["code_verifier"][0]
        return httpx.Response(200, json={"access_token": f"up-{form['code'][0]}", "token_type": "Bearer"})
    if request.url.path == "/userinfo":
        who = request.headers["authorization"].removeprefix("Bearer up-")
        return httpx.Response(200, json=PROFILES[who])
    return httpx.Response(404)


def _serve(tmp_path, handler, **overrides):
    port = _free_port()
    kwargs = dict(
        _env_file=None, registered_agents=True, data_dir=tmp_path / "data", public_url=f"http://127.0.0.1:{port}",
        auth_mode="standalone", oidc_provider="google", oidc_issuer=IDP,
        oidc_client_id="upstream-client", oidc_client_secret="upstream-secret",
        allowed_domains="example.com", allowed_emails="guest@outside.org",
    )
    settings = Settings(**{**kwargs, **overrides})
    settings.data_dir.mkdir(parents=True)
    provider = OAuthProvider(settings, settings.db_path,
                             http_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    app = create_application(settings, oauth_provider=provider)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not srv.started:
        if time.time() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def oauth_server(tmp_path):
    yield from _serve(tmp_path, fake_idp)


def register(base: str, redirect: str = REDIRECT) -> httpx.Response:
    return httpx.post(f"{base}/register", json={
        "redirect_uris": [redirect], "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "client_name": "test agent"})


def login(base: str, who: str) -> tuple[str, dict, str]:
    """Run the dance up to the agent's redirect. Returns (client_id, redirect query, code_verifier)."""
    client_id = register(base).json()["client_id"]
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    r = httpx.get(f"{base}/authorize", params={
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "state": "agent-state",
        "code_challenge": challenge, "code_challenge_method": "S256"})
    assert r.status_code == 302, r.text
    upstream = urlparse(r.headers["location"])
    q = parse_qs(upstream.query)
    assert f"{upstream.scheme}://{upstream.netloc}{upstream.path}" == f"{IDP}/auth"
    assert q["client_id"] == ["upstream-client"] and q.get("hd", ["example.com"]) == ["example.com"]
    assert q["nonce"][0]
    assert q["redirect_uri"] == [f"{base}/oauth/callback"] and q["code_challenge_method"] == ["S256"]
    back = httpx.get(f"{base}/oauth/callback", params={"code": who, "state": q["state"][0]})
    assert back.status_code == 302
    location = urlparse(back.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == REDIRECT
    return client_id, {k: v[0] for k, v in parse_qs(location.query).items()}, verifier


def token(base: str, **form: str) -> httpx.Response:
    return httpx.post(f"{base}/token", data=form)


async def _whoami(base: str, access: str) -> dict:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {access}"}) as http:
        async with streamable_http_client(f"{base}/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await call(session, "iho_whoami")


def test_metadata_points_agents_at_this_server(oauth_server):
    base = oauth_server
    meta = httpx.get(f"{base}/.well-known/oauth-authorization-server").json()
    assert meta["authorization_endpoint"] == f"{base}/authorize"
    assert meta["registration_endpoint"] == f"{base}/register"
    assert "S256" in meta["code_challenge_methods_supported"]
    unauth = httpx.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                        headers={"Accept": "application/json, text/event-stream"})
    assert unauth.status_code == 401
    assert "resource_metadata=" in unauth.headers.get("www-authenticate", "")


def test_session_uses_the_registered_client_name(oauth_server):
    client_id, back, verifier = login(oauth_server, "ana")
    access = token(oauth_server, grant_type="authorization_code", code=back["code"], redirect_uri=REDIRECT,
                   client_id=client_id, code_verifier=verifier).json()["access_token"]

    async def run(session):
        await call(session, "brain_bootstrap")
        await call(session, "brain_session_start", {"title": "Login"})
        return await call(session, "brain_sessions")

    result = asyncio.run(mcp_session(oauth_server, run, access))
    assert result["items"][0]["client"] == "test agent"


def test_full_login_then_mcp_then_refresh_and_revoke(oauth_server):
    base = oauth_server
    client_id, back, verifier = login(base, "ana")
    assert back["state"] == "agent-state" and "code" in back
    wrong_pkce = token(base, grant_type="authorization_code", code=back["code"], redirect_uri=REDIRECT,
                       client_id=client_id, code_verifier="not-the-verifier-not-the-verifier-not-the-verifier")
    assert wrong_pkce.status_code == 400
    r = token(base, grant_type="authorization_code", code=back["code"], redirect_uri=REDIRECT,
              client_id=client_id, code_verifier=verifier)
    assert r.status_code == 200, r.text
    tokens = r.json()
    assert tokens["token_type"] == "Bearer" and tokens["expires_in"] == 3600 and tokens["refresh_token"]
    reused = token(base, grant_type="authorization_code", code=back["code"], redirect_uri=REDIRECT,
                   client_id=client_id, code_verifier=verifier)
    assert reused.status_code == 400

    me = asyncio.run(_whoami(base, tokens["access_token"]))
    assert me["email"] == "ana@example.com" and me["auth_mode"] == "standalone"

    refreshed = token(base, grant_type="refresh_token", refresh_token=tokens["refresh_token"], client_id=client_id)
    assert refreshed.status_code == 200, refreshed.text
    new = refreshed.json()
    assert asyncio.run(_whoami(base, new["access_token"]))["email"] == "ana@example.com"
    old = httpx.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                     headers={"Authorization": f"Bearer {tokens['access_token']}",
                              "Accept": "application/json, text/event-stream"})
    assert old.status_code == 401  # rotation retires the previous pair
    assert token(base, grant_type="refresh_token", refresh_token=tokens["refresh_token"],
                 client_id=client_id).status_code == 400

    # the SDK's revocation model requires the client_secret field even for public clients: send it empty
    revoke = {"token": new["refresh_token"], "client_id": client_id, "client_secret": ""}
    assert httpx.post(f"{base}/revoke", data=revoke).status_code == 200
    gone = httpx.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                      headers={"Authorization": f"Bearer {new['access_token']}",
                               "Accept": "application/json, text/event-stream"})
    assert gone.status_code == 401  # revoking the refresh token drops the whole grant


def test_invited_email_from_another_domain_gets_in(oauth_server):
    _, back, _ = login(oauth_server, "guest")
    assert "code" in back


@pytest.mark.parametrize("who,reason", [
    ("stranger", "not part of this company"),
    ("no-hd", "Google Workspace"),
    ("unverified", "not verified"),
])
def test_refused_logins_go_back_as_access_denied(oauth_server, who, reason):
    _, back, _ = login(oauth_server, who)
    assert back["error"] == "access_denied" and reason in back["error_description"]
    assert "code" not in back


def test_registration_only_for_known_agent_hosts(oauth_server):
    assert register(oauth_server).status_code == 201
    assert register(oauth_server, "http://localhost:33418/callback").status_code == 201
    evil = register(oauth_server, "https://evil.example/callback")
    assert evil.status_code == 400 and evil.json()["error"] == "invalid_redirect_uri"


def test_stale_or_unknown_callback_state_is_refused(oauth_server):
    r = httpx.get(f"{oauth_server}/oauth/callback", params={"code": "ana", "state": "made-up"})
    assert r.status_code == 400


def test_other_openid_providers_stay_on_userinfo(tmp_path):
    # Generic OpenID providers use verified userinfo; no ID token is needed.
    gen = _serve(tmp_path, fake_idp, oidc_provider="oidc", oidc_issuer=IDP)
    base = next(gen)
    try:
        _, back, _ = login(base, "no-hd")  # verified e-mail at an allowed domain; `hd` is Google-only
        assert "code" in back
        _, back, _ = login(base, "unverified")
        assert back["error"] == "access_denied" and "not verified" in back["error_description"]
    finally:
        next(gen, None)


def test_database_from_before_the_nonce_is_upgraded(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE oauth_pending (state TEXT PRIMARY KEY, client_id TEXT NOT NULL, params TEXT NOT NULL,"
                " verifier TEXT NOT NULL, expires_at REAL NOT NULL)")
    con.commit()
    con.close()
    settings = Settings(_env_file=None, registered_agents=True, data_dir=tmp_path, auth_mode="standalone", oidc_client_id="c",
                        oidc_client_secret="s", allowed_domains="example.com")
    OAuthProvider(settings, db)
    cols = {row[1] for row in sqlite3.connect(db).execute("PRAGMA table_info(oauth_pending)")}
    assert "nonce" in cols


def _provider(tmp_path, **overrides) -> OAuthProvider:
    kwargs = dict(_env_file=None, registered_agents=True, data_dir=tmp_path, auth_mode="standalone",
                  oidc_client_id="c", oidc_client_secret="s", allowed_domains="example.com",
                  allowed_emails="guest@outside.org")
    return OAuthProvider(Settings(**{**kwargs, **overrides}), tmp_path / "iho.db")


def _client():
    from mcp.shared.auth import OAuthClientInformationFull
    return OAuthClientInformationFull(client_id="claude", redirect_uris=[REDIRECT])


def _refresh(provider: OAuthProvider, refresh: str):
    from mcp.server.auth.provider import RefreshToken
    return asyncio.run(provider.exchange_refresh_token(
        _client(), RefreshToken(token=refresh, client_id="claude", scopes=[]), []))


def test_tokens_follow_todays_lists(tmp_path):
    # the upstream is asked only at login: an address or domain taken out of the lists stops working on the
    # next request, without waiting for its refresh token to run out
    first = _provider(tmp_path)
    ana = first._issue("g1", "claude", "ana@example.com", [], None)
    guest = first._issue("g2", "claude", "guest@outside.org", [], None)
    assert asyncio.run(first.load_access_token(ana.access_token)) is not None
    assert asyncio.run(first.load_access_token(guest.access_token)) is not None

    after = _provider(tmp_path, allowed_domains="example.com", allowed_emails="")  # the restart after the change
    assert asyncio.run(after.load_access_token(ana.access_token)) is not None
    assert asyncio.run(after.load_access_token(guest.access_token)) is None
    assert asyncio.run(after.load_refresh_token(_client(), guest.refresh_token)) is None
    from mcp.server.auth.provider import TokenError
    with pytest.raises(TokenError) as refused:
        _refresh(after, guest.refresh_token)
    assert "cannot sign in" in refused.value.error_description

    gone = _provider(tmp_path, allowed_domains="other.com", allowed_emails="")
    assert asyncio.run(gone.load_access_token(ana.access_token)) is None


def test_a_login_ends_after_session_days_refreshed_or_not(tmp_path):
    from mcp.server.auth.provider import TokenError
    provider = _provider(tmp_path, session_days=30)
    now = int(time.time())
    started = now - 30 * 86400 + 1800  # half an hour left
    pair = provider._issue("g", "claude", "ana@example.com", [], None, started)
    assert 1790 <= pair.expires_in <= 1800  # the access token stops with the login, not an hour later
    new = _refresh(provider, pair.refresh_token)
    ends = provider._q("SELECT DISTINCT expires_at, started_at FROM oauth_tokens WHERE kind = 'refresh'"
                       " AND revoked = 0")
    assert ends == [(started + 30 * 86400, started)]  # refreshing keeps the login time, the end does not slide
    assert new.expires_in <= 1800
    with pytest.raises(TokenError) as late:
        provider._issue("late", "claude", "ana@example.com", [], None, now - 31 * 86400)
    assert "sign in again" in late.value.error_description

    unlimited = _provider(tmp_path, session_days=0)
    assert unlimited._issue("old", "claude", "ana@example.com", [], None, now - 400 * 86400).expires_in == 3600


def test_grants_from_before_the_limit_count_from_their_next_refresh(tmp_path):
    import sqlite3
    db = tmp_path / "iho.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE oauth_tokens (token_hash TEXT PRIMARY KEY, kind TEXT NOT NULL, grant_id TEXT NOT NULL,"
                " client_id TEXT NOT NULL, subject TEXT NOT NULL, scopes TEXT NOT NULL, resource TEXT,"
                " expires_at INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)")
    con.execute("INSERT INTO oauth_tokens VALUES (?, 'refresh', 'g', 'claude', 'ana@example.com', '[]', NULL, ?, 0)",
                (hashlib.sha256(b"old-refresh").hexdigest(), int(time.time()) + 86400))
    con.commit()
    con.close()
    provider = _provider(tmp_path)
    new = _refresh(provider, "old-refresh")
    assert new.expires_in == 3600
    started = provider._q("SELECT started_at FROM oauth_tokens WHERE revoked = 0")
    assert len(started) == 2 and all(abs(s - time.time()) < 60 for (s,) in started)


@pytest.mark.parametrize("redirect", [
    "https://chatgpt.com/connector/oauth/cb_123",  # servers without RFC 9207 iss get a callback per connector
    "https://chatgpt.com/connector_platform_oauth_redirect",
])
@pytest.mark.parametrize("scope", [None, "openid email profile"])
def test_chatgpt_registers_and_gets_a_code(oauth_server, redirect, scope):
    base = oauth_server
    client_id = register(base, redirect).json()["client_id"]
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    params = {"response_type": "code", "client_id": client_id, "redirect_uri": redirect, "state": "gpt",
              "code_challenge": challenge, "code_challenge_method": "S256", "resource": f"{base}/mcp"}
    if scope:
        params["scope"] = scope
    r = httpx.get(f"{base}/authorize", params=params)
    assert r.status_code == 302, r.text
    q = parse_qs(urlparse(r.headers["location"]).query)
    back = httpx.get(f"{base}/oauth/callback", params={"code": "ana", "state": q["state"][0]})
    location = urlparse(back.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == redirect
    code = parse_qs(location.query)["code"][0]
    issued = token(base, grant_type="authorization_code", code=code, client_id=client_id, redirect_uri=redirect,
                   code_verifier=verifier, resource=f"{base}/mcp")
    assert issued.status_code == 200, issued.text
    assert asyncio.run(_whoami(base, issued.json()["access_token"]))["email"] == "ana@example.com"
