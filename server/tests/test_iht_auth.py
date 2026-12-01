"""LAB-60 assertions and auth composition, with real signatures and no network or listening sockets."""
import asyncio
import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from iho.actor import build_verifier
from iho.agents import AgentStore, AgentTokenVerifier
from iho.config import Settings
from iho.iht_auth import IhtAccessToken, IhtVerifier
from iho.oauth import LoginRefused, OAuthProvider
from iho.offboarding import ActivePeopleVerifier, Deactivations
from iho.server import create_application

ISSUER = "https://inhouse.technology"
TOKEN = "dev-token-for-tests-0123456789"


@pytest.fixture(scope="module")
def keys():
    return [rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2)]


def jwk(key, kid="one"):
    return {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())), "kid": kid, "alg": "RS256"}


def settings(tmp_path, **kw):
    return Settings(_env_file=None, data_dir=tmp_path, dev_token=TOKEN, dev_user="ana@example.com",
                    public_url="https://lab.example.com/", allowed_domains="example.com",
                    allowed_emails="guest@outside.org,robot@agents.iho", iht_issuer=ISSUER, **kw)


def signed(key, *, kid="one", omit=(), **kw):
    now = int(time.time())
    claims = dict(iss=ISSUER, aud="https://lab.example.com", sub="stable-iht-id", email="ana@example.com",
                  email_verified=True, iat=now, exp=now + 300, jti="random", iht_kind="instance_access")
    claims.update(kw)
    for name in omit:
        claims.pop(name)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


def verifier(s, keys, **kw):
    async def fetch(url):
        assert url == f"{ISSUER}/.well-known/jwks.json"
        return {"keys": [jwk(keys[0])]}
    return IhtVerifier(s, fetcher=fetch, **kw)


class In(int):
    """Seconds from when the test runs (a parameter is built at collection, maybe minutes earlier)."""



@pytest.mark.parametrize("claims,omit,other_key", [
    ({"aud": "https://other.example.com"}, (), False),
    ({"aud": ["https://lab.example.com"]}, (), False),
    ({"iss": "https://impostor.example.com"}, (), False),
    ({"iat": In(-500), "exp": In(-200)}, (), False),
    ({}, (), True), ({}, ("iht_kind",), False),
    ({"email_verified": False}, (), False), ({"email_verified": "true"}, (), False),
    ({"email": "Ana@example.com"}, (), False), ({"email": " ana@example.com"}, (), False),
    ({"email": "not-an-email"}, (), False), ({"email": "robot@agents.iho"}, (), False),
    ({"exp": In(600)}, (), False),
    ({"iat": In(120)}, (), False),
    ({}, ("iat",), False), ({}, ("exp",), False), ({}, ("jti",), False),
])
@pytest.mark.parametrize("mode", ["dev", "iht"])
def test_refused(tmp_path, keys, claims, omit, other_key, mode):
    claims = {k: int(time.time()) + v if isinstance(v, In) else v for k, v in claims.items()}
    v = verifier(settings(tmp_path, auth_mode=mode), keys)
    assert asyncio.run(v.verify_token(signed(keys[int(other_key)], omit=omit, **claims))) is None


def test_valid_and_invited(tmp_path, keys):
    v = verifier(settings(tmp_path), keys)
    for email in ("ana@example.com", "guest@outside.org"):
        token = signed(keys[0], email=email)
        access = asyncio.run(v.verify_token(token))
        assert access.subject == email and access.client_id == "iht"
        assert isinstance(access, IhtAccessToken) and access.issuer == ISSUER
        assert access.expires_at == jwt.decode(token, options={"verify_signature": False})["exp"]


@pytest.mark.parametrize("mode", ["dev", "standalone", "iht"])
def test_outside_member_admission(tmp_path, keys, mode):
    s = settings(tmp_path, auth_mode=mode, oidc_client_id="client", oidc_client_secret="secret")
    deactivations = Deactivations(s.db_path)
    v = verifier(s, keys, is_deactivated=deactivations.is_deactivated)
    token = signed(keys[0], email="someone@gmail.com")
    access = asyncio.run(v.verify_token(token))
    if mode == "iht":
        assert access.subject == "someone@gmail.com"
        deactivations.add(access.subject, "admin@example.com", "left")
        assert asyncio.run(v.verify_token(token)) is None
    else:
        assert access is None


@pytest.mark.parametrize("mode", ["dev", "standalone"])
@pytest.mark.parametrize("provider", ["google", "oidc"])
def test_direct_login_still_requires_allowlist(tmp_path, mode, provider):
    s = settings(tmp_path, auth_mode=mode, oidc_provider=provider,
                 oidc_client_id="client", oidc_client_secret="secret")
    oauth = OAuthProvider(s, s.db_path)
    with pytest.raises(LoginRefused, match="not part of this company"):
        oauth.admit({"email": "someone@gmail.com", "email_verified": True, "hd": "gmail.com"})
    assert oauth.admit({"email": "ana@example.com", "email_verified": True, "hd": "example.com"}) == "ana@example.com"
    assert oauth.admit({"email": "guest@outside.org", "email_verified": True}) == "guest@outside.org"


@pytest.mark.parametrize("provider", ["google", "oidc"])
def test_iht_mode_browser_login_is_iht_membership(tmp_path, provider):
    """In iht mode the only direct login is the tracker screens' one, at iht's own OpenID provider with a
    client bound to this company: iht answers only for members, so the lists do not decide, and Google's
    rules (`hd`) do not apply whatever IHO_OIDC_PROVIDER says. Unverified e-mails and agents stay out."""
    s = settings(tmp_path, auth_mode="iht", oidc_provider=provider,
                 oidc_client_id="client", oidc_client_secret="secret")
    assert s.login_issuer == s.iht_issuer and not s.google_login
    oauth = OAuthProvider(s, s.db_path)
    assert oauth.admit({"email": "pat@agency.com", "email_verified": True}) == "pat@agency.com"
    with pytest.raises(LoginRefused, match="not verified"):
        oauth.admit({"email": "ana@example.com", "email_verified": False})
    with pytest.raises(LoginRefused, match="not part of this company"):
        oauth.admit({"email": "robot@agents.iho", "email_verified": True})


@pytest.mark.parametrize("trust", [False, True])
def test_oidc_login_needs_a_verified_email(tmp_path, trust):
    """Generic OIDC: email_verified must be true. A missing claim passes only when the operator trusts the
    provider's directory (IHO_OIDC_TRUST_MISSING_EMAIL_VERIFIED); an explicit false never does."""
    s = settings(tmp_path, auth_mode="standalone", oidc_provider="oidc", oidc_issuer="https://login.example.com",
                 oidc_client_id="client", oidc_client_secret="secret", oidc_trust_missing_email_verified=trust)
    oauth = OAuthProvider(s, s.db_path)
    assert oauth.admit({"email": "ana@example.com", "email_verified": True}) == "ana@example.com"
    assert oauth.admit({"email": "ana@example.com", "email_verified": "true"}) == "ana@example.com"
    for refused in (False, "false", "", 0):
        with pytest.raises(LoginRefused, match="not verified"):
            oauth.admit({"email": "ana@example.com", "email_verified": refused})
    if trust:
        assert oauth.admit({"email": "ana@example.com"}) == "ana@example.com"
    else:
        with pytest.raises(LoginRefused, match="not verified"):
            oauth.admit({"email": "ana@example.com"})


def test_google_login_never_trusts_a_missing_claim(tmp_path):
    s = settings(tmp_path, auth_mode="standalone", oidc_provider="google", oidc_client_id="client",
                 oidc_client_secret="secret", oidc_trust_missing_email_verified=True)
    with pytest.raises(LoginRefused, match="not verified"):
        OAuthProvider(s, s.db_path).admit({"email": "ana@example.com", "hd": "example.com"})


def test_cache_rotation_and_expiry(tmp_path, keys, monkeypatch):
    calls = []
    async def fetch(url):
        calls.append(url)
        return {"keys": [jwk(keys[0])] if len(calls) == 1 else [jwk(keys[0]), jwk(keys[1], "two")]}
    v = IhtVerifier(settings(tmp_path), fetcher=fetch)
    async def check():
        assert await v.verify_token(signed(keys[0]))
        assert await v.verify_token(signed(keys[0]))
        assert len(calls) == 1
        assert await v.verify_token(signed(keys[1], kid="two"))
        assert len(calls) == 2
        assert await v.verify_token(signed(keys[1], kid="missing")) is None
        assert len(calls) == 3
        monkeypatch.setattr("iho.iht_auth.time.monotonic", lambda: v._until + 1)
        assert await v.verify_token(signed(keys[0]))
        assert len(calls) == 4
    asyncio.run(check())


@pytest.mark.parametrize("standalone", [False, True])
def test_composition_and_deactivation(tmp_path, keys, standalone):
    s = settings(tmp_path, **({"auth_mode": "standalone", "oidc_client_id": "client",
                              "oidc_client_secret": "secret"} if standalone else {}))
    deactivations = Deactivations(s.db_path)
    agents = AgentStore(s.db_path)
    _, link = agents.register(agent_id="robot", name="Robot", owner_email="ana@example.com",
                             description=None, created_by="ana@example.com")
    _, agent_token = agents.reveal(link)
    if standalone:
        provider = OAuthProvider(s, s.db_path)
        provider.agents, provider.deactivations = agents, deactivations
        provider.iht._fetcher = verifier(s, keys)._fetcher
        local = provider._issue("grant", "claude", "ana@example.com", [], None).access_token
        verify = provider.load_access_token
    else:
        inner = build_verifier(s)
        inner.iht = verifier(s, keys)
        verify = AgentTokenVerifier(agents, ActivePeopleVerifier(deactivations, inner)).verify_token
        local = TOKEN
    async def check():
        token = signed(keys[0])
        assert (await verify(local)).subject == "ana@example.com"
        assert (await verify(agent_token)).client_id == "agent:robot"
        assert (await verify(token)).client_id == "iht"
        assert await verify(signed(keys[0], aud="wrong")) is None
        assert await verify(signed(keys[0], iss="https://wrong.example.com")) is None
        deactivations.add("ana@example.com", "admin@example.com", "left")
        assert await verify(token) is None
        assert await verify(local) is None
    asyncio.run(check())


@pytest.mark.parametrize("standalone", [False, True])
def test_off(tmp_path, keys, standalone):
    s = settings(tmp_path)
    s.iht_issuer = ""
    provider = OAuthProvider(s, s.db_path) if standalone else None
    verify = provider.load_access_token if provider else build_verifier(s).verify_token
    assert asyncio.run(verify(signed(keys[0]))) is None
    assert asyncio.run(verifier(s, keys).verify_token(signed(keys[0]))) is None
    local = provider._issue("grant", "claude", "ana@example.com", [], None).access_token if provider else TOKEN
    assert asyncio.run(verify(local)).subject == "ana@example.com"


@pytest.mark.parametrize("issuer", ["http://evil.com", "https://inhouse.technology/", "https://u:p@host",
                                    "https://host?query", "https://host#fragment"])
def test_issuer_configuration(tmp_path, issuer):
    with pytest.raises(ValueError, match="IHO_IHT_ISSUER"):
        Settings(_env_file=None, dev_token=TOKEN, dev_user="ana@example.com", iht_issuer=issuer)


@pytest.mark.parametrize("enabled", [False, True])
def test_health(tmp_path, enabled):
    s = settings(tmp_path)
    if not enabled:
        s.iht_issuer = ""
    with TestClient(create_application(s)) as client:
        assert client.get("/health").json()["iht"] is enabled


def test_jwks_outage_and_malformed_token(tmp_path, keys):
    async def fetch(url):
        raise httpx.ConnectError("offline")
    v = IhtVerifier(settings(tmp_path), fetcher=fetch)
    for token in (signed(keys[0]), "bad.jwt.value", "opaque"):
        assert asyncio.run(v.verify_token(token)) is None


def test_oauth_refuses_agent_domain_even_if_invited(tmp_path):
    provider = OAuthProvider(settings(tmp_path), tmp_path / "oauth.db")
    with pytest.raises(LoginRefused):
        provider.admit({"email": "robot@agents.iho", "email_verified": True})


@pytest.mark.parametrize("issuer", ["http://localhost:8080", "http://127.0.0.1:8080", ISSUER])
def test_issuer_permitted(issuer):
    assert Settings(_env_file=None, dev_token=TOKEN, dev_user="ana@example.com", iht_issuer=issuer).iht_issuer == issuer


def test_bad_headers_and_numeric_claims(tmp_path, keys):
    v = verifier(settings(tmp_path), keys)
    claims = jwt.decode(signed(keys[0]), options={"verify_signature": False})
    tokens = [jwt.encode(claims, keys[0], algorithm="RS256"),
              jwt.encode(claims, "a-secret-at-least-thirty-two-bytes", algorithm="HS256", headers={"kid": "one"}),
              signed(keys[0], exp=float("inf")), signed(keys[0], iat="bad")]
    for token in tokens:
        assert asyncio.run(v.verify_token(token)) is None


def test_iht_mode_requires_issuer():
    with pytest.raises(ValueError, match="auth_mode=iht needs IHO_IHT_ISSUER"):
        Settings(_env_file=None, auth_mode="iht", iht_issuer="")
    assert Settings(_env_file=None, auth_mode="iht", iht_issuer=ISSUER,
                    dev_token="", dev_user="", oidc_client_id="", oidc_client_secret="", oidc_issuer="").auth_mode == "iht"


@pytest.mark.parametrize("registered_agents", [True, False])
def test_iht_only_application(tmp_path, keys, monkeypatch, registered_agents):
    s = settings(tmp_path, auth_mode="iht", registered_agents=registered_agents)
    fetcher = verifier(s, keys)._fetcher
    original = IhtVerifier.__init__

    def init(self, settings, **kwargs):
        original(self, settings, fetcher=fetcher, **kwargs)

    monkeypatch.setattr(IhtVerifier, "__init__", init)
    provider = OAuthProvider(s, s.db_path)
    local_token = provider._issue("grant", "claude", "ana@example.com", [], None).access_token
    agents = AgentStore(s.db_path)
    _, link = agents.register(agent_id="robot", name="Robot", owner_email="ana@example.com",
                             description=None, created_by="ana@example.com")
    _, agent_token = agents.reveal(link)
    from iho.actor import DevTokenVerifier
    app = create_application(s, token_verifier=DevTokenVerifier(s), oauth_provider=provider)
    with TestClient(app) as client:
        health = client.get("/health").json()
        assert health["auth_mode"] == "iht" and health["iht"] is True
        for path, method in [("/authorize", "get"), ("/token", "post"), ("/register", "post"),
                             ("/revoke", "post"), ("/oauth/callback", "get"),
                             ("/.well-known/oauth-authorization-server", "get")]:
            assert getattr(client, method)(path).status_code == 404
        metadata = client.get("/.well-known/oauth-protected-resource/mcp").json()
        assert metadata["resource"] == "https://lab.example.com/mcp"
        assert [v.rstrip("/") for v in metadata["authorization_servers"]] == [ISSUER]
        headers = {"Accept": "application/json, text/event-stream"}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "iho_whoami", "arguments": {}}}
        for token in (None, TOKEN, local_token, "garbage", signed(keys[0], aud="wrong"),
                      signed(keys[0], iss="https://impostor.example.com"),
                      signed(keys[0], email="robot@agents.iho"), signed(keys[1]),
                      *(() if registered_agents else (agent_token,))):
            auth = {"Authorization": f"Bearer {token}"} if token else {}
            assert client.post("/mcp", headers={**headers, **auth}, json=body).status_code == 401
        accepted = [(signed(keys[0]), "person")] + ([(agent_token, "agent")] if registered_agents else [])
        for token, kind in accepted:
            response = client.post("/mcp", headers={**headers, "Authorization": f"Bearer {token}"}, json=body)
            assert response.status_code == 200
            who = json.loads(response.json()["result"]["content"][0]["text"])
            assert who["kind"] == kind
            assert who["via"] == ("iht" if kind == "person" else "direct")
            assert who.get("door") == (ISSUER + "/mcp" if kind == "person" else None)
        link = agents.rotate("robot")
        assert client.get(f"/cli/agent-token/{link}").status_code == 200
        assert client.get(f"/cli/agent-token/{link}").status_code == 404
        Deactivations(s.db_path).add("ana@example.com", "admin@example.com", "left")
        assert client.post("/mcp", headers={**headers, "Authorization": f"Bearer {signed(keys[0])}"},
                           json=body).status_code == 401


def test_iht_outside_member_uses_brains(tmp_path, keys, monkeypatch):
    s = settings(tmp_path, auth_mode="iht", admin_emails="ana@example.com")
    fetcher = verifier(s, keys)._fetcher
    original = IhtVerifier.__init__

    def init(self, settings, **kwargs):
        original(self, settings, fetcher=fetcher, **kwargs)

    monkeypatch.setattr(IhtVerifier, "__init__", init)
    member = signed(keys[0], email="someone@gmail.com", admin=True, roles=["admin"])
    admin = signed(keys[0])
    with TestClient(create_application(s)) as client:
        def raw(token, name, **arguments):
            return client.post("/mcp", headers={"Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream"}, json={"jsonrpc": "2.0", "id": 1,
                "method": "tools/call", "params": {"name": name, "arguments": arguments}})

        def call(token, name, **arguments):
            response = raw(token, name, **arguments)
            assert response.status_code == 200, response.text
            result = response.json()["result"]
            assert not result.get("isError"), result
            return json.loads(result["content"][0]["text"])

        who = call(member, "iho_whoami")
        assert who["email"] == "someone@gmail.com" and who["via"] == "iht" and who["admin"] is False
        call(member, "brain_bootstrap")
        call(member, "brain_push", message="my page", files=[{"path": "wiki/mine.md", "content": "private"}])
        assert call(member, "brain_read", path="wiki/mine.md")["content"] == "private"
        call(admin, "brain_bootstrap", brain="company")
        call(member, "brain_list", brain="company")
        assert raw(member, "brain_push", brain="company", message="try", files=[
            {"path": "wiki/x.md", "content": "x"}]).json()["result"]["isError"]
        call(admin, "brain_grant", kind="person", subject="someone@gmail.com")
        link = call(member, "brain_upload_link", brain="company", message="by link")
        assert client.post(link["url"], files={"file": ("wiki/by-link.md", b"x")}).status_code == 200
        result = raw(member, "brain_grant", kind="company", subject="*").json()["result"]
        assert result["isError"] and "admin_only" in result["content"][0]["text"]
        link = call(member, "brain_upload_link", brain="company", message="late")
        call(admin, "brain_revoke", kind="person", subject="someone@gmail.com")
        assert client.post(link["url"], files={"file": ("wiki/late.md", b"x")}).status_code == 403
        assert raw(member, "brain_download_link", brain="company").json()["result"]["isError"]  # admins only
        link = call(member, "brain_download_link")
        Deactivations(s.db_path).add("someone@gmail.com", "ana@example.com", "left")
        assert raw(member, "iho_whoami").status_code == 401
        assert client.get(link["url"]).status_code == 403


@pytest.mark.parametrize("mode", ["dev", "standalone", "iht"])
def test_caller_provenance_and_onboarding_prompts(tmp_path, keys, monkeypatch, mode):
    s = settings(tmp_path, auth_mode=mode, **({"oidc_client_id": "client", "oidc_client_secret": "secret"}
                                           if mode == "standalone" else {}))
    s.iht_issuer = "https://door.example.com"
    if mode != "dev":  # the browser board is on: whoami and setup-brain hand out its link
        s.tracker_web, s.oidc_client_id, s.oidc_client_secret = True, "client", "secret"
        from iho.tracker.config import settings as tracker_settings
        monkeypatch.setattr(tracker_settings, "public_base_url", tracker_settings.public_base_url)  # module-wide
    board = s.normalized_public_url + "/" if mode != "dev" else None
    original = IhtVerifier.__init__

    async def fetch(url):
        assert url == "https://door.example.com/.well-known/jwks.json"
        return {"keys": [jwk(keys[0])]}

    def init(self, settings, **kwargs):
        original(self, settings, fetcher=fetch, **kwargs)

    monkeypatch.setattr(IhtVerifier, "__init__", init)
    provider = OAuthProvider(s, s.db_path) if mode == "standalone" else None
    # A local OAuth client named 'iht' is still direct; provenance is not a client-id heuristic.
    direct = provider._issue("grant", "iht", "ana@example.com", [], None).access_token if provider else TOKEN
    app = create_application(s, oauth_provider=provider)
    with TestClient(app) as client:
        def rpc(token, method, params):
            response = client.post("/mcp", headers={"Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            assert response.status_code == 200, response.text
            return response.json()["result"]

        indirect = signed(keys[0], iss=s.iht_issuer)
        callers = [(indirect, "iht", s.iht_issuer + "/mcp")]
        if mode != "iht":
            callers.extend([(direct, "direct", s.normalized_public_url + "/mcp"),
                            (indirect, "iht", s.iht_issuer + "/mcp")])
        for token, via, connector in callers:
            who = json.loads(rpc(token, "tools/call", {"name": "iho_whoami"})["content"][0]["text"])
            assert who["via"] == via and who["server"] == s.normalized_public_url
            assert who.get("door") == (connector if via == "iht" else None)
            assert who.get("tracker_board") == board
            for name in ("setup-os", "setup-brain"):
                result = rpc(token, "tools/call", {"name": "os_get_skill", "arguments": {"name": name}})
                skill = json.loads(result["content"][0]["text"])
                prompt = rpc(token, "prompts/get", {"name": name})
                assert connector in skill["text"] and skill["text"] in prompt["messages"][0]["content"]["text"]
                assert skill["company"]["connector_url"] == connector
                assert skill["company"]["tracker_board"] == (board or "nenhum")
        Deactivations(s.db_path).add("ana@example.com", "admin@example.com", "left")
        for method, params in (("prompts/list", {}), ("prompts/get", {"name": "setup-os"})):
            response = client.post("/mcp", headers={"Authorization": f"Bearer {indirect}",
                "Accept": "application/json, text/event-stream"}, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            assert response.status_code == 401
