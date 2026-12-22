"""The optional gateway provider door: real RSA signatures, ASGI only (no network or ports).

Both claim shapes it was written for: a plain MCP gateway and InHouseCloud's MCP gateway.
"""
from __future__ import annotations

import asyncio
import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.types import CallToolResult, TextContent
from pydantic import ValidationError

from iho.actor import current_actor
from iho.apps import APP_MIME, APP_URI
from iho.config import Settings
from iho.errors import IhoError
from iho.gateway import PREFIX
from iho.gateway_auth import GatewayVerifier, LoginRefused
from iho.offboarding import Deactivations
from iho.server import create_application

ISSUER = "https://internal-mcp.example.com"
AUDIENCE = "inhouseos.internal-mcp"
SCOPE = "inhouseos.tools"
DEV_TOKEN = "d" * 30
ROUTES = (("GET", "/tools"), ("POST", "/tools/iho_whoami/execute"), ("GET", "/resources"),
          ("GET", "/resources/read"))


@pytest.fixture(scope="module")
def keys():
    return [rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2)]


def settings(**extra):
    return Settings(_env_file=None, **({
        "auth_mode": "dev", "dev_token": DEV_TOKEN, "dev_user": "dev@example.com", "allowed_domains": "example.com",
        "allowed_emails": "guest@outside.test", "admin_emails": "ana@example.com", "gateway_issuer": ISSUER,
        "gateway_audience": AUDIENCE, "gateway_scope": SCOPE} | extra))


def plain_claims(**extra):
    """What a plain MCP gateway signs: client, oauth_client_id and request_id besides the required claims."""
    now = int(time.time())
    return {"iss": ISSUER, "aud": AUDIENCE, "sub": "ana@example.com", "scope": SCOPE, "client": "claude",
            "oauth_client_id": "oauth-client", "request_id": "request", "jti": "request",
            "iat": now, "nbf": now, "exp": now + 120} | extra


def ihc_claims(**extra):
    """What InHouseCloud's gateway signs (portal/src/jwt.js createActorSigner)."""
    now = int(time.time())
    return {"iss": ISSUER, "aud": AUDIENCE, "sub": "ana@example.com", "email": "ana@example.com", "name": "Ana",
            "username": "ana", "groups": ["ihc-users"], "scope": SCOPE, "client_id": None, "request_id": "request",
            "jti": "request", "iat": now, "nbf": now, "exp": now + 300} | extra


def signed(key, *, kid="one", payload=None, shape=plain_claims, **extra):
    return jwt.encode(shape(**extra) if payload is None else payload, key, algorithm="RS256", headers={"kid": kid})


def jwk(key, kid="one"):
    return dict(json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())), kid=kid, alg="RS256", use="sig")


def verifier(s, key):
    async def fetch(url):
        assert url == s.gateway_jwks_url
        return {"keys": [jwk(key)]}
    return GatewayVerifier(s, fetcher=fetch)


def verify(s, key, token):
    return asyncio.run(verifier(s, key).verify_token(token))


# ---------------------------------------------------------------- the token
@pytest.mark.parametrize("shape", [plain_claims, ihc_claims])
def test_both_gateway_claim_shapes(tmp_path, keys, shape):
    s = settings(data_dir=tmp_path, gateway_jwks_url="https://keys.example.com/gateway.json")
    for email in ("ANA@example.com", "guest@outside.test"):
        extra = {"email": email} if shape is ihc_claims else {}
        token = signed(keys[0], shape=shape, sub=email, scope=f"other {SCOPE}", **extra)
        access = verify(s, keys[0], token)
        assert access.subject == email.lower() and access.client_id == "gateway"
        assert access.token == token and SCOPE in access.scopes and access.request_id == "request"
        assert access.gateway_client == ("claude" if shape is plain_claims else None)


def test_only_the_common_claims_are_required(tmp_path, keys):
    s = settings(data_dir=tmp_path)
    base = plain_claims()
    common = {k: base[k] for k in ("iss", "aud", "sub", "scope", "jti", "iat", "nbf", "exp")}
    assert verify(s, keys[0], signed(keys[0], payload=common)).subject == "ana@example.com"
    for missing in common:
        payload = dict(common)
        del payload[missing]
        assert verify(s, keys[0], signed(keys[0], payload=payload)) is None, missing


def test_roles_and_reports_are_optional(tmp_path, keys):
    s = settings(data_dir=tmp_path)
    plain = verify(s, keys[0], signed(keys[0]))
    assert plain.roles == [] and plain.reports is None
    full = verify(s, keys[0], signed(keys[0], roles=["leadership", "c_level", "owner"],
                                     reports=["Ciro@example.com ", "dani@example.com"]))
    assert full.roles == ["c_level", "leadership"] and full.reports == ["ciro@example.com", "dani@example.com"]
    assert verify(s, keys[0], signed(keys[0], reports=[])).reports == []


def test_jwks_url_defaults_to_the_issuer():
    assert settings(gateway_issuer=ISSUER + "/").gateway_jwks_url == ISSUER + "/.well-known/jwks.json"
    assert settings(gateway_issuer=ISSUER + "/").gateway_issuer == ISSUER
    # InHouseCloud: the apps read the JWKS on the cloud's private network
    assert settings(gateway_jwks_url="http://mcp:8090/.well-known/jwks.json").gateway_jwks_url.startswith("http://mcp")


class In(int):
    """Seconds from when the test runs (a parameter is built at collection, maybe minutes earlier)."""


@pytest.mark.parametrize("change", [
    {"aud": "other"}, {"aud": [AUDIENCE]}, {"scope": "other"}, {"scope": SCOPE + ".extra"},
    {"scope": [SCOPE]}, {"iss": "https://evil.test"}, {"exp": In(-100)},
    {"nbf": In(100)}, {"iat": In(100)},
    {"exp": In(1000)}, {"sub": "person"}, {"sub": "a@@example.com"},
    {"sub": "a b@example.com"}, {"client": ""}, {"client": 7}, {"oauth_client_id": ""}, {"request_id": ""},
    {"client_id": 5}, {"client_id": ""}, {"email": "other@example.com"}, {"email": None},
    {"groups": "ihc-users"}, {"groups": [1]}, {"exp": "123"}, {"jti": ""},
    {"roles": "c_level"}, {"roles": [1]}, {"reports": "bia@example.com"}, {"reports": ["bia"]}, {"reports": [None]},
])
def test_invalid_claims(tmp_path, keys, change):
    change = {k: int(time.time()) + v if isinstance(v, In) else v for k, v in change.items()}
    assert verify(settings(data_dir=tmp_path), keys[0], signed(keys[0], **change)) is None


def test_algorithms_signatures_and_untrusted_issuer_never_fetch(tmp_path, keys):
    calls = []
    async def fetch(url):
        calls.append(url)
        return {"keys": [jwk(keys[0])]}
    v = GatewayVerifier(settings(data_dir=tmp_path), fetcher=fetch)
    async def check():
        for token in (jwt.encode(plain_claims(), "", algorithm="none", headers={"kid": "one"}),
                      jwt.encode(plain_claims(), "s" * 32, algorithm="HS256", headers={"kid": "one"}),
                      signed(keys[0], iss="https://evil.test"), signed(keys[0], kid=""), "a.b.c", DEV_TOKEN):
            assert await v.verify_token(token) is None
        assert calls == []
        assert await v.verify_token(signed(keys[1])) is None  # right kid, wrong key
    asyncio.run(check())


def test_cache_rotation_unknown_kid_refetch_once(tmp_path, keys, monkeypatch):
    import iho.gateway_auth as module
    calls, clock = [], [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    async def fetch(url):
        calls.append(url)
        return {"keys": [jwk(keys[0])] + ([jwk(keys[1], "two")] if len(calls) > 1 else [])}
    async def check():
        v = GatewayVerifier(settings(data_dir=tmp_path), fetcher=fetch)
        assert await v.verify_token(signed(keys[0]))
        assert await v.verify_token(signed(keys[0]))
        assert len(calls) == 1
        assert await v.verify_token(signed(keys[1], kid="two"))
        assert len(calls) == 2
        assert await v.verify_token(signed(keys[0], kid="unknown")) is None
        assert len(calls) == 3
        clock[0] += 301
        assert await v.verify_token(signed(keys[0]))
        assert len(calls) == 4
    asyncio.run(check())


@pytest.mark.parametrize("body", [{}, {"keys": None}, {"keys": [None]}, {"keys": [{}] * 33}])
def test_bad_or_unbounded_jwks(tmp_path, keys, body):
    async def fetch(url):
        return body
    assert asyncio.run(GatewayVerifier(settings(data_dir=tmp_path), fetcher=fetch).verify_token(signed(keys[0]))) is None


def test_fetch_failure_and_leeway(tmp_path, keys):
    async def fetch(url):
        raise httpx.ConnectError("private detail")
    s = settings(data_dir=tmp_path)
    assert asyncio.run(GatewayVerifier(s, fetcher=fetch).verify_token(signed(keys[0]))) is None
    now = int(time.time())
    assert verify(s, keys[0], signed(keys[0], iat=now - 120, nbf=now - 120, exp=now - 10))


@pytest.mark.parametrize("mode", ["dev", "standalone", "iht"])
def test_direct_login_admission_in_every_mode(tmp_path, keys, mode):
    # In iht mode too: the gateway is not iht, so the company's own domains and invitations decide.
    s = settings(data_dir=tmp_path, auth_mode=mode, iht_issuer="https://iht.test", oidc_client_id="client",
                 oidc_client_secret="secret")
    Deactivations(s.db_path).add("left@example.com", "ana@example.com", None)
    for email in ("refused@outside.test", "robot@agents.iho", "left@example.com"):
        with pytest.raises(LoginRefused):
            verify(s, keys[0], signed(keys[0], sub=email))
    assert verify(s, keys[0], signed(keys[0], sub="guest@outside.test"))


@pytest.mark.parametrize("change", [
    {"gateway_issuer": "http://gateway.test"}, {"gateway_issuer": "https://user@gateway.test"},
    {"gateway_issuer": "https://gateway.test?keys=evil"}, {"gateway_issuer": "https://gateway.test:bad"},
    {"gateway_issuer": "https://gateway.test/#x"}, {"gateway_jwks_url": "ftp://keys.test"},
    {"gateway_jwks_url": "https://keys.test/jwks?x=1"}, {"gateway_audience": " "}, {"gateway_scope": ""},
    {"gateway_scope": "two scopes"},
])
def test_invalid_settings(change):
    with pytest.raises(ValidationError):
        settings(**change)


# ---------------------------------------------------------------- the door
@pytest.fixture
def provider(tmp_path, keys):
    s = settings(data_dir=tmp_path)
    app = create_application(s)
    app.state.gateway_verifier._fetcher = verifier(s, keys[0])._fetcher
    return app, s


def client_for(app, **kwargs):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://instance.test", **kwargs)


def bearer(key, **extra):
    return {"Authorization": "Bearer " + signed(key, **extra)}


def test_catalog_matches_mcp_and_resources(provider, keys):
    app, _ = provider
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            assert (await client.get("/health")).json()["gateway"] is True
            catalog = (await client.get(PREFIX + "/tools", headers=bearer(keys[0]))).json()
            direct = await client.post("/mcp", headers={"Authorization": "Bearer " + DEV_TOKEN,
                                                        "Accept": "application/json, text/event-stream"},
                                       json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            assert direct.status_code == 200
            tools = direct.json()["result"]["tools"]
            assert catalog["schema_version"] == "1"
            assert [{k: v for k, v in t.items() if k != "access"} for t in catalog["tools"]] == tools
            by_name = {t["name"]: t for t in catalog["tools"]}
            assert {"brain_changes", "tracker_digest", "iho_whoami"} <= set(by_name)
            assert by_name["brain_changes"]["access"] == "read" and by_name["brain_push"]["access"] == "write"
            assert by_name["os_show_queue"]["_meta"]["ui"]["resourceUri"] == APP_URI
            assert "outputSchema" in by_name["iho_whoami"] or all("outputSchema" not in t for t in tools)
            listed = (await client.get(PREFIX + "/resources", headers=bearer(keys[0]))).json()["resources"]
            assert listed == [r.model_dump(mode="json", by_alias=True, exclude_none=True)
                              for r in await app.state.mcp.list_resources()]
            assert any(r["uri"] == APP_URI and r["mimeType"] == APP_MIME for r in listed)
            read = await client.get(PREFIX + "/resources/read", params={"uri": APP_URI}, headers=bearer(keys[0]))
            part = read.json()["contents"][0]
            assert part["uri"] == APP_URI and part["mimeType"] == APP_MIME and "<html" in part["text"].lower()
            missing = await client.get(PREFIX + "/resources/read", params={"uri": "ui://unknown"},
                                       headers=bearer(keys[0]))
            assert missing.status_code == 404 and missing.json()["error"]["code"] == "resource_not_found"
    asyncio.run(check())


@pytest.mark.parametrize("shape", [plain_claims, ihc_claims])
def test_existing_tools_see_the_gateway_person(provider, keys, shape):
    app, _ = provider
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            async def call(name, args, sub="ana@example.com"):
                extra = {"email": sub} if shape is ihc_claims else {}
                return await client.post(f"{PREFIX}/tools/{name}/execute", json={"arguments": args},
                                         headers=bearer(keys[0], shape=shape, sub=sub, **extra))
            ana, guest = await asyncio.gather(call("iho_whoami", {}), call("iho_whoami", {}, "guest@outside.test"))
            for response, email, admin in ((ana, "ana@example.com", True), (guest, "guest@outside.test", False)):
                body = response.json()
                assert response.status_code == 200, response.text
                assert body["isError"] is False and body["content"] and "_meta" in body
                assert json.loads(body["content"][0]["text"]) == body["result"]
                assert body["result"]["email"] == email and body["result"]["admin"] is admin
                assert body["result"]["via"] == "gateway" and "door" not in body["result"]
            assert get_access_token() is None
            # a brain round trip, as the person, through tools that never heard of the gateway
            assert (await call("brain_bootstrap", {})).json()["result"]["repo"] == "people/ana@example.com"
            assert (await call("brain_session_start", {"title": "Gateway"})).json()["result"]["written"]
            thread = (await call("brain_sessions", {})).json()["result"]["items"][0]
            assert thread["client"] == ("Claude" if shape is plain_claims else None)
            pushed = (await call("brain_push", {"message": "via gateway", "files": [
                {"path": "wiki/gw.md", "content": "hello"}]})).json()["result"]
            changes = (await call("brain_changes", {"since": pushed["head"][:12]})).json()["result"]
            assert changes == {"repo": "people/ana@example.com", "head": pushed["head"], "commits": [],
                               "files": [], "truncated": False}
            denied = await call("search_gaps", {}, "guest@outside.test")
            assert denied.status_code == 403 and denied.json()["error"]["code"] == "admin_only"
    asyncio.run(check())


def test_tracker_team_comes_from_the_company_org_chart_not_the_token(provider, keys):
    app, _ = provider
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            async def call(name, args, sub, **extra):
                return await client.post(f"{PREFIX}/tools/{name}/execute", json={"arguments": args},
                                         headers=bearer(keys[0], sub=sub, **extra))
            assert (await call("brain_bootstrap", {"brain": "company"}, "ana@example.com")).status_code == 200
            assert (await call("tracker_digest", {}, "ciro@example.com")).status_code == 200
            absence = {"email": "ciro@example.com", "start": "2026-11-09", "reason": "em campo: cliente"}
            # a gateway claim no longer makes anyone a manager
            lead = {"roles": ["leadership"], "reports": ["ciro@example.com"]}
            assert (await call("tracker_add_absence", absence, "bia@example.com", **lead)).status_code == 403
            # ciro names bia; pending gives her nothing yet
            mine = await call("org_set_me", {"title": "SDR", "area": "Vendas", "manager_email": "bia@example.com"},
                              "ciro@example.com")
            assert mine.status_code == 200, mine.text
            assert mine.json()["result"]["manager_pending"] is True
            assert (await call("tracker_add_absence", absence, "bia@example.com")).status_code == 403
            pending = (await call("org_pending", {}, "bia@example.com")).json()["result"]["pending"]
            assert [p["email"] for p in pending] == ["ciro@example.com"]
            refused = await call("org_confirm_report", {"email": "ciro@example.com", "confirm": True}, "eva@example.com")
            assert refused.status_code == 404 and refused.json()["error"]["code"] == "not_your_report"
            ok = await call("org_confirm_report", {"email": "ciro@example.com", "confirm": True}, "bia@example.com")
            assert ok.status_code == 200 and ok.json()["result"]["row"]["manager_status"] == "confirmado"
            added = await call("tracker_add_absence", absence, "bia@example.com")
            assert added.status_code == 200, added.text
            seen = await call("tracker_adoption", {}, "bia@example.com")
            # a leader gets their own numbers plus a team total with no names; one report is too few for a total
            body = seen.json()["result"]
            assert [p["person"]["email"] for p in body["items"]] == ["bia@example.com"]
            assert body["team"]["people"] == 1 and "met" not in body["team"] and "ciro" not in json.dumps(body["team"])
            refused = await call("tracker_adoption", {"person": "ciro@example.com"}, "bia@example.com")
            assert refused.status_code == 403 and refused.json()["error"]["code"] == "named_person_not_exposed"
            assert (await call("tracker_metrics", {"person": "ciro@example.com"}, "bia@example.com")).status_code == 403
            weeks = (await call("tracker_adoption_weeks", {}, "bia@example.com")).json()["result"]
            assert "people" not in weeks and "ciro" not in json.dumps(weeks)
            team = (await call("tracker_team_stuck", {}, "bia@example.com")).json()["result"]
            # ciro is in bia's tree (members counts him) but no per-person totals come through MCP
            assert team["members"] == 1 and team["people"] == [] and team["org"]["source"] == "brain"
            # neither the review's weighted rate nor the process report's named people come through MCP
            mine = (await call("tracker_review", {}, "bia@example.com")).json()["result"]
            assert "rate" not in json.dumps(mine) and "desistencia_weight" not in mine and "closed" in mine["total"]
            report = json.dumps((await call("tracker_process_report", {}, "bia@example.com")).json()["result"])
            assert "waiting_on_top" not in report
            # a manager with no name in the tracker gets the org chart's
            await call("org_set_me", {"title": "Head", "area": "Vendas", "name": "Bia Lima",
                                      "manager_email": "eva@example.com"}, "bia@example.com")
            await call("org_confirm_report", {"email": "bia@example.com", "confirm": True}, "eva@example.com")
            # eva becomes C-level (an admin edits her row) and opens someone else's team: every manager
            # is listed, by name, even those outside that team
            await call("org_set_me", {"title": "COO", "area": "Diretoria"}, "eva@example.com")
            org = (await call("brain_read", {"path": "wiki/org.md", "brain": "company"}, "ana@example.com")).json()
            text = "\n".join(l[:l.rstrip(" |").rfind("|") + 1] + " sim |" if l.startswith("| eva@example.com |") else l
                             for l in org["result"]["content"].split("\n"))
            edited = await call("brain_push", {"message": "org: c_level", "brain": "company", "base_head":
                                               org["result"]["head"], "files": [{"path": "wiki/org.md", "content": text}]},
                                "ana@example.com")
            assert edited.status_code == 200, edited.text
            other = await call("tracker_team_stuck", {"gestor": "ciro@example.com"}, "eva@example.com")
            assert other.status_code == 200, other.text
            assert {"email": "bia@example.com", "name": "Bia Lima"} in other.json()["result"]["gestores"]
            # ciro moves to another manager: bia stops seeing him at once, eva only after confirming
            await call("org_set_me", {"title": "SDR", "area": "Vendas", "manager_email": "eva@example.com"},
                       "ciro@example.com")
            assert (await call("tracker_add_absence", absence, "bia@example.com")).status_code == 403
            assert (await call("tracker_add_absence", absence, "eva@example.com")).status_code == 403
            # nobody else's row, and agents have no row of their own
            org = (await call("brain_read", {"path": "wiki/org.md", "brain": "company"}, "ana@example.com")).json()
            assert org["result"]["content"].count("ciro@example.com |") == 1
    asyncio.run(check())


def test_compass_and_tracker_c_level_come_from_the_org_chart_and_published_editors(provider, keys):
    app, _ = provider
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            async def call(name, args=None, sub="ana@example.com", **claims):
                return await client.post(f"{PREFIX}/tools/{name}/execute", json={"arguments": args or {}},
                                         headers=bearer(keys[0], sub=sub, **claims))
            boot = (await call("brain_bootstrap", {"brain": "company"})).json()["result"]
            head = boot["head"]
            # the token's c_level claim is ignored
            who = (await call("iho_whoami", sub="bia@example.com", roles=["c_level"])).json()["result"]
            assert who["admin"] is False and who["compass_editor"] is False
            assert (await call("os_set_compass", {"text": "# Gateway direction", "base_head": head},
                               sub="bia@example.com", roles=["c_level"])).status_code == 403
            # bia writes her row; she cannot make herself C-level, an admin can
            await call("org_set_me", {"title": "CEO", "area": "Diretoria"}, sub="bia@example.com")
            assert (await call("iho_whoami", sub="bia@example.com")).json()["result"]["compass_editor"] is False
            org = (await call("brain_read", {"path": "wiki/org.md", "brain": "company"})).json()["result"]
            text = "\n".join(line[:line.rstrip().rstrip("|").rstrip().rfind("|") + 1] + " sim |"
                              if line.startswith("| bia@example.com |") else line
                              for line in org["content"].split("\n"))
            assert text != org["content"], org["content"]
            pushed = await call("brain_push", {"message": "org: c_level", "brain": "company", "base_head": org["head"],
                                               "files": [{"path": "wiki/org.md", "content": text}]})
            assert pushed.status_code == 200 and pushed.json()["result"]["committed"], pushed.text
            head = pushed.json()["result"]["head"]
            who = (await call("iho_whoami", sub="bia@example.com")).json()["result"]
            assert who["admin"] is False and who["compass_editor"] is True
            result = await call("os_set_compass", {"text": "# Direction", "base_head": head}, sub="bia@example.com")
            assert result.status_code == 200 and result.json()["result"]["committed"], result.text
            head = result.json()["result"]["head"]
            await call("tracker_create_project", {"slug": "direction", "name": "Direction"})
            changed = await call("tracker_update_project", {"slug": "direction", "priority": 1}, sub="bia@example.com")
            assert changed.status_code == 200 and changed.json()["result"]["priority"] == 1
            assert (await call("tracker_update_project", {"slug": "direction", "priority": 3},
                               sub="dani@example.com", roles=["c_level"])).status_code == 403
            editors = "---\neditors: [ciro@example.com]\n---\n# Named editor"
            assert (await call("os_set_compass", {"text": editors, "base_head": head},
                               sub="bia@example.com")).status_code == 200
            who = (await call("iho_whoami", sub="ciro@example.com")).json()["result"]
            assert who["admin"] is False and who["compass_editor"] is True
            assert (await call("tracker_update_project", {"slug": "direction", "priority": 3},
                               sub="ciro@example.com")).status_code == 200
    asyncio.run(check())


def test_auth_errors_and_door_never_takes_mcp_tokens(provider, keys):
    app, _ = provider
    @app.state.mcp.tool()
    def gateway_crash() -> dict:
        raise RuntimeError("private implementation detail")
    @app.state.mcp.tool()
    def gateway_iho_error() -> dict:
        raise IhoError(409, "conflict_here", "Moved on.")
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            for method, path in ROUTES:
                for auth in ({}, {"Authorization": "Bearer bad"}, {"Authorization": "Bearer " + DEV_TOKEN},
                             {"Authorization": "Basic " + DEV_TOKEN}):
                    r = await client.request(method, PREFIX + path, headers=auth)
                    assert r.status_code == 401 and set(r.json()["error"]) == {"code", "message"}
                for sub in ("refused@outside.test", "robot@agents.iho"):
                    refused = await client.request(method, PREFIX + path, headers=bearer(keys[0], sub=sub))
                    assert refused.status_code == 403 and refused.json()["error"]["code"] == "person_refused"
            async def call(name, args):
                return await client.post(f"{PREFIX}/tools/{name}/execute", headers=bearer(keys[0]),
                                         json={"arguments": args})
            for name, args, status, code in (
                    ("brain_read", {"path": "wiki/none.md"}, 404, "brain_missing"),
                    ("brain_changes", {"since": "zz"}, 404, "brain_missing"),
                    ("missing", {}, 404, "tool_not_found"), ("bad.name", {}, 400, "invalid_tool_name"),
                    ("brain_read", {}, 400, "invalid_arguments"),
                    ("gateway_iho_error", {}, 400, "conflict_here"),
                    ("gateway_crash", {}, 500, "provider_unavailable")):
                r = await call(name, args)
                assert r.status_code == status, r.text
                assert r.json()["error"]["code"] == code
                assert "private implementation detail" not in r.text
            for body in ({}, {"arguments": []}, [], None):
                r = await client.post(PREFIX + "/tools/iho_whoami/execute", headers=bearer(keys[0]), json=body)
                assert r.status_code == 400
            r = await client.post(PREFIX + "/tools/iho_whoami/execute", headers=bearer(keys[0]), content="{")
            assert r.status_code == 400
            # /mcp still answers its own tokens, and never a gateway token
            mcp_headers = {"Accept": "application/json, text/event-stream"}
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
            assert (await client.post("/mcp", json=body, headers={**mcp_headers, **bearer(keys[0])})).status_code == 401
            ok = await client.post("/mcp", json=body, headers={**mcp_headers, "Authorization": "Bearer " + DEV_TOKEN})
            assert ok.status_code == 200
    asyncio.run(check())


def test_deactivation_applies_on_the_next_call(provider, keys):
    app, s = provider
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            path = PREFIX + "/tools/iho_whoami/execute"
            assert (await client.post(path, headers=bearer(keys[0], sub="guest@outside.test"),
                                      json={"arguments": {}})).status_code == 200
            Deactivations(s.db_path).add("guest@outside.test", "ana@example.com", None)
            r = await client.post(path, headers=bearer(keys[0], sub="guest@outside.test"), json={"arguments": {}})
            assert r.status_code == 403 and r.json()["error"]["code"] == "person_refused"
    asyncio.run(check())


def test_full_mcp_result_is_preserved(provider, keys, monkeypatch):
    from iho.tracker import reminder
    monkeypatch.setattr(reminder, "is_business_day", lambda _day: False)  # no daily brief note, whatever the day
    app, _ = provider
    result = CallToolResult(content=[TextContent(type="text", text="done")], structuredContent={"ok": True},
                            isError=False, _meta={"approval": {"key": "secret"}})
    failed = CallToolResult(content=[TextContent(type="text", text="Call failed")], isError=True)
    @app.state.mcp.tool()
    def gateway_result() -> CallToolResult:
        assert current_actor().email == "ana@example.com"
        return result
    @app.state.mcp.tool()
    def gateway_failed() -> CallToolResult:
        return failed
    async def check():
        async with client_for(app, headers=bearer(keys[0])) as client:
            ok = (await client.post(PREFIX + "/tools/gateway_result/execute", json={"arguments": {}})).json()
            assert ok == {**result.model_dump(mode="json", by_alias=True, exclude_none=True), "result": {"ok": True}}
            # an error result goes through as MCP; without `result`, InHouseCloud reports it as an error
            bad = (await client.post(PREFIX + "/tools/gateway_failed/execute", json={"arguments": {}})).json()
            assert bad == {**failed.model_dump(mode="json", by_alias=True, exclude_none=True),
                           "structuredContent": None, "_meta": None}
    asyncio.run(check())


@pytest.mark.parametrize("mode", ["dev", "standalone", "iht"])
def test_door_off_by_default_in_every_mode(tmp_path, mode):
    s = settings(data_dir=tmp_path, auth_mode=mode, iht_issuer="https://iht.test", oidc_client_id="client",
                 oidc_client_secret="secret", gateway_issuer="", gateway_audience="", gateway_scope="")
    app = create_application(s)
    assert not hasattr(app.state, "gateway_verifier")
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            assert (await client.get("/health")).json()["gateway"] is False
            for method, path in ROUTES:
                assert (await client.request(method, PREFIX + path)).status_code == 404
    asyncio.run(check())


def test_door_on_an_iht_instance_leaves_mcp_to_iht(tmp_path, keys):
    s = settings(data_dir=tmp_path, auth_mode="iht", iht_issuer="https://iht.test")
    app = create_application(s)
    app.state.gateway_verifier._fetcher = verifier(s, keys[0])._fetcher
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            r = await client.post(PREFIX + "/tools/iho_whoami/execute", headers=bearer(keys[0]), json={"arguments": {}})
            assert r.status_code == 200 and r.json()["result"]["via"] == "gateway"
            mcp = await client.post("/mcp", headers={**bearer(keys[0]), "Accept": "application/json, text/event-stream"},
                                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            assert mcp.status_code == 401
    asyncio.run(check())


def test_schema_rejects_bad_input_before_the_tool(provider, keys):
    app, _ = provider
    called = []
    @app.state.mcp.tool()
    def gateway_count(count: int) -> dict:
        called.append(count)
        return {"count": count}
    async def check():
        async with client_for(app, headers=bearer(keys[0])) as client:
            for arguments in ({}, {"count": "invalid"}):
                r = await client.post(PREFIX + "/tools/gateway_count/execute", json={"arguments": arguments})
                assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_arguments"
            assert called == []
            r = await client.post(PREFIX + "/tools/gateway_count/execute", json={"arguments": {"count": 1}})
            assert r.status_code == 200 and r.json()["result"] == {"count": 1} and called == [1]
    asyncio.run(check())


def test_the_ihc_portal_reads_personal_agent_usage_only_on_the_agents_plan(tmp_path, keys):
    """The InHouseCloud portal's Agentes ativos page: one door call; off the plan the tool is not there."""
    def door(folder, **extra):
        s = settings(data_dir=tmp_path / folder, **extra)
        app = create_application(s)
        app.state.gateway_verifier._fetcher = verifier(s, keys[0])._fetcher
        return app

    async def usage(app, sub):
        async with app.router.lifespan_context(app), client_for(app) as client:
            await client.post(f"{PREFIX}/tools/brain_bootstrap/execute", json={"arguments": {"brain": "company"}},
                              headers=bearer(keys[0], shape=ihc_claims, sub="ana@example.com", email="ana@example.com"))
            return await client.post(f"{PREFIX}/tools/personal_agent_usage/execute", json={"arguments": {}},
                                     headers=bearer(keys[0], shape=ihc_claims, sub=sub, email=sub))

    on = door("on", personal_agents=True)
    answer = asyncio.run(usage(on, "ana@example.com"))
    assert answer.status_code == 200, answer.text
    assert answer.json()["result"] == {"head": answer.json()["result"]["head"], "days": 30, "agents": [], "invalid": 0}
    member = asyncio.run(usage(door("member", personal_agents=True), "guest@outside.test"))
    assert member.status_code == 200 and member.json()["result"]["agents"] == []  # only their own agents
    off = asyncio.run(usage(door("off"), "ana@example.com"))
    assert off.status_code == 404 and off.json()["error"]["code"] == "tool_not_found"


# ---------------------------------------------------------------- the org chart, read by another app
READER_AUDIENCE, READER_SCOPE = "office.internal-mcp", "office.tools"


def test_org_chart_whoami_and_an_org_reader_token(tmp_path, keys):
    s = settings(data_dir=tmp_path, gateway_org_readers=f"{READER_AUDIENCE}={READER_SCOPE}")
    app = create_application(s)
    app.state.gateway_verifier._fetcher = verifier(s, keys[0])._fetcher

    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            async def call(name, args=None, sub="ana@example.com", **claims):
                return await client.post(f"{PREFIX}/tools/{name}/execute", json={"arguments": args or {}},
                                         headers=bearer(keys[0], sub=sub, **claims))
            empty = (await call("org_chart")).json()["result"]
            assert empty == {"source": "wiki/org.md", "head": None, "people": [], "count": 0, "configured": False}
            assert (await call("brain_bootstrap", {"brain": "company"})).status_code == 200
            await call("org_set_me", {"title": "SDR", "area": "Vendas", "manager_email": "bia@example.com"},
                       sub="ciro@example.com")
            await call("org_set_me", {"title": "Head", "area": "Vendas", "name": "Bia"}, sub="bia@example.com")
            await call("org_set_me", {"title": "AE", "area": "Vendas", "manager_email": "bia@example.com"},
                       sub="dani@example.com")
            await call("org_confirm_report", {"email": "ciro@example.com", "confirm": True}, sub="bia@example.com")
            chart = (await call("org_chart", sub="guest@outside.test")).json()["result"]
            rows = {p["email"]: p for p in chart["people"]}
            assert chart["configured"] is True and chart["count"] == 3 and chart["head"]
            assert rows["ciro@example.com"]["manager_email"] == "bia@example.com"
            assert rows["dani@example.com"]["manager_email"] is None  # pending counts nowhere
            assert rows["dani@example.com"]["manager_pending"] == "bia@example.com"
            assert rows["bia@example.com"] | {} == {"email": "bia@example.com", "name": "Bia", "title": "Head",
                                                   "area": "Vendas", "manager_email": None,
                                                   "manager_pending": None, "c_level": False}
            # whoami carries the org chart's roles, never the token's
            bia = (await call("iho_whoami", sub="bia@example.com", roles=["c_level"])).json()["result"]
            assert bia["roles"] == ["leadership"] and bia["reports"] == ["ciro@example.com"]
            assert bia["manager_email"] is None
            ciro = (await call("iho_whoami", sub="ciro@example.com")).json()["result"]
            assert ciro["roles"] == [] and ciro["reports"] == [] and ciro["manager_email"] == "bia@example.com"
            # a deactivated person leaves the chart and nobody's reports
            Deactivations(s.db_path).add("ciro@example.com", by="ana@example.com", reason="saiu")
            assert "ciro@example.com" not in {p["email"] for p in (await call("org_chart")).json()["result"]["people"]}
            assert (await call("iho_whoami", sub="bia@example.com")).json()["result"]["roles"] == []

            # another app's actor token reads the org chart and nothing else
            reader = {"aud": READER_AUDIENCE, "scope": READER_SCOPE}
            listed = await client.get(PREFIX + "/tools", headers=bearer(keys[0], **reader))
            assert [t["name"] for t in listed.json()["tools"]] == ["org_chart"]
            read = await call("org_chart", **reader)
            assert read.status_code == 200 and read.json()["result"]["count"] == 2
            for name in ("iho_whoami", "brain_read", "org_set_me"):
                denied = await call(name, {"path": "wiki/org.md"} if name == "brain_read" else None, **reader)
                assert denied.status_code == 403 and denied.json()["error"]["code"] == "tool_not_allowed"
            for path in ("/resources", "/resources/read"):
                denied = await client.get(PREFIX + path, params={"uri": APP_URI}, headers=bearer(keys[0], **reader))
                assert denied.status_code == 403
            # the reader's audience with the wrong scope, or an unknown audience, is no token at all
            for claims in ({"aud": READER_AUDIENCE, "scope": SCOPE}, {"aud": "other.internal-mcp", "scope": READER_SCOPE}):
                assert (await call("org_chart", **claims)).status_code == 401
            # a refused or deactivated person stays refused through a reader token too
            assert (await call("org_chart", sub="refused@outside.test", **reader)).status_code == 403
            assert (await call("org_chart", sub="ciro@example.com", **reader)).status_code == 403
    asyncio.run(check())


@pytest.mark.parametrize("readers", ["office", "office=", "=x", "a=b c", "a=b,a=c", f"{AUDIENCE}=x"])
def test_invalid_org_readers(readers):
    with pytest.raises(ValidationError):
        settings(gateway_org_readers=readers)


def test_the_daily_brief_note_reaches_the_model_but_not_the_result(provider, keys, monkeypatch):
    from iho.tracker import reminder
    monkeypatch.setattr(reminder, "is_business_day", lambda _day: True)
    app, _ = provider
    async def check():
        async with app.router.lifespan_context(app), client_for(app) as client:
            # the note waits for the person's brain (setup-brain opens the first brief itself)
            await client.post(f"{PREFIX}/tools/brain_bootstrap/execute", json={"arguments": {}}, headers=bearer(keys[0]))
            who = (await client.post(f"{PREFIX}/tools/iho_whoami/execute", json={"arguments": {}},
                                     headers=bearer(keys[0]))).json()
            # only another ritual's steps carry it, never a plain tool
            assert who["structuredContent"] is None and len(who["content"]) == 1
            body = (await client.post(f"{PREFIX}/tools/os_get_skill/execute", json={"arguments": {"name": "sextou"}},
                                      headers=bearer(keys[0]))).json()
            # `result` is still the skill's JSON; the note is the last content block
            assert body["result"]["name"] == "sextou" and "iho/notice" not in json.dumps(body["result"])
            assert body["content"][-1]["_meta"] == {"iho/notice": "daily_brief"}
            listed = (await client.post(f"{PREFIX}/tools/tracker_list_actions/execute", json={"arguments": {}},
                                        headers=bearer(keys[0]))).json()
            assert listed["result"] == listed["structuredContent"] and "items" in listed["result"]
    asyncio.run(check())
