"""The tracker's screens in the browser (IHO_TRACKER_WEB): off by default, own OIDC login, read only."""
from __future__ import annotations

import threading
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from conftest import _free_port
from iho.config import Settings
from iho.oauth import OAuthProvider
from iho.server import create_application
from iho.tracker.config import settings as tracker_settings
from iho.tracker.web import COOKIE, parse_ref, safe_next
from test_oauth import IDP, fake_idp, login as agent_login


@pytest.fixture
def web(tmp_path):
    port = _free_port()
    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", public_url=f"http://127.0.0.1:{port}",
        auth_mode="standalone", oidc_provider="google", oidc_issuer=IDP,
        oidc_client_id="upstream-client", oidc_client_secret="upstream-secret",
        allowed_domains="example.com", allowed_emails="guest@outside.org",
        company_name="Acme", tracker_web=True, personal_agents=True, source_url="https://example.org/src.zip",
    )
    settings.data_dir.mkdir(parents=True)
    provider = OAuthProvider(settings, settings.db_path,
                             http_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake_idp)))
    before = tracker_settings.public_base_url
    app = create_application(settings, oauth_provider=provider)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not srv.started:
        if time.time() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", app
    srv.should_exit = True
    thread.join(timeout=5)
    tracker_settings.public_base_url = before  # module-wide: other tests expect relative links


@pytest.fixture
def hosted(tmp_path):
    """A company hosted by iht: /mcp takes iht assertions only; the browser signs in at iht's OpenID
    provider (faked by the same IDP) with the login client iht made for this company."""
    port = _free_port()
    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", public_url=f"http://127.0.0.1:{port}",
        auth_mode="iht", iht_issuer=IDP, oidc_client_id="upstream-client", oidc_client_secret="upstream-secret",
        allowed_domains="example.com", company_name="Acme", tracker_web=True,
    )
    settings.data_dir.mkdir(parents=True)
    provider = OAuthProvider(settings, settings.db_path,
                             http_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake_idp)))
    before = tracker_settings.public_base_url
    app = create_application(settings, oauth_provider=provider)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not srv.started:
        if time.time() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", app
    srv.should_exit = True
    thread.join(timeout=5)
    tracker_settings.public_base_url = before


def browser_login(base: str, who: str, next_path: str = "/ol/12") -> httpx.Response:
    """The browser's round trip: /login → upstream (faked: the code names the profile) → /oauth/callback."""
    r = httpx.get(f"{base}/login", params={"next": next_path})
    assert r.status_code == 302
    upstream = urlparse(r.headers["location"])
    assert f"{upstream.scheme}://{upstream.netloc}{upstream.path}" == f"{IDP}/auth"
    q = parse_qs(upstream.query)
    assert q["redirect_uri"] == [f"{base}/oauth/callback"]
    assert q["state"][0].startswith("web-") and q["code_challenge_method"] == ["S256"]
    return httpx.get(f"{base}/oauth/callback", params={"code": who, "state": q["state"][0]})


def signed_in(base: str, who: str = "ana") -> dict[str, str]:
    r = browser_login(base, who)
    assert r.status_code == 302, r.text
    return {COOKIE: r.cookies[COOKIE]}


# ---------------------------------------------------------------- off by default
def test_off_by_default(server):
    base, _ = server
    home = httpx.get(f"{base}/")
    assert home.status_code == 200 and "Tracker" not in home.text
    assert httpx.get(f"{base}/ol/12").status_code == 404
    assert httpx.get(f"{base}/api/actions").status_code == 404
    assert httpx.get(f"{base}/login").status_code == 404


def test_needs_a_login_provider(tmp_path):
    with pytest.raises(ValueError, match="IHO_TRACKER_WEB needs auth_mode=standalone or iht"):
        Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 30,
                 dev_user="ana@example.com", tracker_web=True)
    with pytest.raises(ValueError, match="IHO_OIDC_CLIENT_ID and IHO_OIDC_CLIENT_SECRET"):
        Settings(_env_file=None, data_dir=tmp_path, auth_mode="iht", iht_issuer=IDP, tracker_web=True,
                 oidc_client_id="iht-client")


# ---------------------------------------------------------------- login
def test_screen_without_session_goes_to_login(web):
    base, _ = web
    r = httpx.get(f"{base}/ol/12", params={"x": "1"})
    assert r.status_code == 302
    assert r.headers["location"] == "/login?next=%2Fol%2F12%3Fx%3D1"
    assert httpx.get(f"{base}/api/me").status_code == 401
    assert httpx.get(f"{base}/ui/board.js").status_code == 401


def test_browser_login_then_screens_and_api(web):
    base, _ = web
    r = browser_login(base, "ana", "/ol/12")
    assert r.status_code == 302 and r.headers["location"] == "/ol/12"
    cookie = r.headers["set-cookie"]
    assert f"{COOKIE}=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    jar = {COOKIE: r.cookies[COOKIE]}

    page = httpx.get(f"{base}/ol/12", cookies=jar)
    assert page.status_code == 200
    assert "Tracker Acme" in page.text and "Tracker Estoca" not in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    board = httpx.get(f"{base}/", cookies=jar)
    assert board.status_code == 200 and 'data-page="board"' in board.text
    assert 'href="https://example.org/src.zip">Código-fonte (AGPL v3)</a>' in board.text
    for path in ("/p", "/p/algum-projeto", "/team", "/usage", "/d/7"):
        assert httpx.get(f"{base}{path}", cookies=jar).status_code == 200, path
    js = httpx.get(f"{base}/ui/board.js", cookies=jar)
    assert js.status_code == 200 and js.headers["content-type"].startswith("text/javascript")
    assert 'tab: "Acme"' in js.text

    me = httpx.get(f"{base}/api/me", cookies=jar)
    assert me.status_code == 200 and me.json()["person"]["email"] == "ana@example.com"
    assert httpx.get(f"{base}/api/actions", cookies=jar).status_code == 200
    assert httpx.get(f"{base}/api/digest", cookies=jar).status_code == 200
    usage = httpx.get(f"{base}/api/usage", cookies=jar)
    assert usage.status_code == 200 and usage.json()["scope"] == "self"


def test_what_you_can_do_screen(web):
    # LAB-428: the feature catalog for whoever looks, with what was already shown to them
    base, _ = web
    jar = {COOKIE: browser_login(base, "ana", "/recursos").cookies[COOKIE]}
    page = httpx.get(f"{base}/recursos", cookies=jar)
    assert page.status_code == 200 and 'data-page="features"' in page.text and "/ui/features.js" in page.text
    assert 'href="/recursos">Recursos</a>' in httpx.get(f"{base}/", cookies=jar).text
    assert httpx.get(f"{base}/ui/features.js", cookies=jar).status_code == 200
    first = httpx.get(f"{base}/api/features", cookies=jar).json()
    assert first["tips"] is True and {"bomdia", "sextou", "novo-projeto"} <= {i["id"] for i in first["items"]}
    assert all("shown" not in i and not i["used"] for i in first["items"])
    # seeing the screen counts as shown there, so the tip does not repeat it
    again = httpx.get(f"{base}/api/features", cookies=jar).json()
    assert {i["shown"]["via"] for i in again["items"]} == {"tela"}
    assert httpx.get(f"{base}/api/features").status_code == 401
    assert httpx.get(f"{base}/recursos", follow_redirects=False).status_code == 302


@pytest.mark.parametrize("plan", [True, False])
def test_agent_marks_follow_the_agents_plan(tmp_path, plan):
    """Pages carry data-agents="on" only with the Agents plan; the scripts show agent tags only then."""
    from iho.tracker.web import TrackerWeb
    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", public_url="http://127.0.0.1:9",
        auth_mode="standalone", oidc_provider="google", oidc_issuer=IDP,
        oidc_client_id="upstream-client", oidc_client_secret="upstream-secret",
        allowed_domains="example.com", tracker_web=True, personal_agents=plan,
    )
    settings.data_dir.mkdir(parents=True)
    web = TrackerWeb(settings, OAuthProvider(settings, settings.db_path))
    for page in ("index.html", "item.html", "project.html", "team.html"):
        assert ('data-agents="on"' in web._read(page)) is plan, page


def test_login_keeps_admission_rules(web):
    base, _ = web
    for who in ("stranger", "unverified", "no-hd"):
        r = browser_login(base, who)
        assert r.status_code == 403, who
        assert COOKIE not in r.cookies


def test_login_state_is_single_use_and_next_stays_local(web):
    base, _ = web
    r = httpx.get(f"{base}/login", params={"next": "https://evil.example/x"})
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    done = httpx.get(f"{base}/oauth/callback", params={"code": "ana", "state": state})
    assert done.status_code == 302 and done.headers["location"] == "/"
    again = httpx.get(f"{base}/oauth/callback", params={"code": "ana", "state": state})
    assert again.status_code == 400  # an unknown state falls through to the agents' callback: expired


def test_agents_login_still_works_with_screens_on(web):
    base, _ = web
    _, query, _ = agent_login(base, "ana")
    assert query.get("code")


def test_logout_ends_the_session(web):
    base, _ = web
    jar = signed_in(base)
    assert httpx.get(f"{base}/logout", cookies=jar).status_code == 200
    assert httpx.get(f"{base}/api/me", cookies=jar).status_code == 401


def test_deactivated_person_loses_the_session(web):
    base, app = web
    jar = signed_in(base)
    app.state.tracker_web.deactivations.add("ana@example.com", "admin@example.com", None)
    assert httpx.get(f"{base}/api/me", cookies=jar).status_code == 401
    assert httpx.get(f"{base}/ol/1", cookies=jar).status_code == 302


# ---------------------------------------------------------------- read only, links, hosts
def test_api_is_read_only(web):
    base, _ = web
    jar = signed_in(base)
    for method in ("POST", "PATCH", "PUT", "DELETE"):
        r = httpx.request(method, f"{base}/api/actions", cookies=jar, json={"title": "x"})
        assert r.status_code == 405, method


def test_inner_api_uses_server_publication_check(web):
    base, app = web
    jar = signed_in(base)
    # The public browser API is read only. Exercise its routers directly so that a future
    # write route also uses the server's checker with the web identity override.
    with TestClient(app.state.tracker_web.api, cookies=jar) as client:
        refused = client.post("/api/actions", json={
            "waiting_on_email": "bia@example.com", "title": "Revisar contrato",
            "personal_agent": "bia@example.com/ausente",
        })
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "unknown_personal_agent"


def test_owner_answers_agent_proposal_on_the_page(web):
    base, app = web
    jar = signed_in(base)  # ana
    api = app.state.tracker_web.api
    api.state.personal_agent_exists = lambda ref: True
    ref = "ana@example.com/preferencia"
    with TestClient(api, cookies=jar) as client:
        action = client.post("/api/actions", json={"waiting_on_email": "ana@example.com", "title": "Preferencia",
                                                   "personal_agent": ref, "done_definition": "Teste criado."}).json()
        prop = client.post("/api/events", json={"entity_type": "action", "entity_id": action["id"], "kind": "note",
                                                "payload": {"text": "Previa", "agent": ref, "proposal": {
                                                    "summary": "Criar teste_3", "tool": "apply", "args": {}}}}).json()
    url = f"{base}/api/actions/{action['id']}/agent-approval"
    body = {"proposal_id": prop["id"], "decision": "approved"}
    # only JSON from a page of this tracker gets past the read-only door
    assert httpx.post(url, json=body, cookies=jar).status_code == 405
    assert httpx.post(url, json=body, cookies=jar, headers={"Origin": "https://evil.example"}).status_code == 405
    assert httpx.post(url, data=body, cookies=jar, headers={"Origin": base}).status_code == 405
    assert httpx.post(f"{base}/api/actions/{action['id']}/close", json={}, cookies=jar,
                      headers={"Origin": base}).status_code == 405
    assert httpx.post(url, json=body, headers={"Origin": base}).status_code == 401  # no session
    r = httpx.post(url, json=body, cookies=jar, headers={"Origin": base})
    assert r.status_code == 201, r.text
    assert r.json()["payload"]["via"] == "web" and r.json()["payload"]["decision"] == "approved"
    again = httpx.post(url, json=body, cookies=jar, headers={"Origin": base})
    assert again.status_code == 409 and again.json()["detail"]["code"] == "already_decided"


@pytest.mark.parametrize("company", ["Acme", ""])
@pytest.mark.parametrize("radar", ["", "https://radar.example.com/planos/"])
def test_screens_name_the_company_not_estoca(tmp_path, radar, company):
    """Every served screen and script says the company's name (or stays generic without one), never the
    {{empresa}} token or Estoca; Radar plans link only where the company set its Radar."""
    from iho.tracker.web import ASSETS, TrackerWeb
    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", public_url="http://127.0.0.1:9",
        auth_mode="standalone", oidc_provider="google", oidc_issuer=IDP,
        oidc_client_id="upstream-client", oidc_client_secret="upstream-secret",
        allowed_domains="example.com", company_name=company, tracker_web=True, radar_plans_url=radar,
    )
    settings.data_dir.mkdir(parents=True)
    web = TrackerWeb(settings, OAuthProvider(settings, settings.db_path))
    for name in (*ASSETS, "index.html", "item.html", "project.html", "team.html", "usage.html"):
        text = web._read(name)
        assert "estoca" not in text.lower() and "{{empresa}}" not in text, name
    index, board = web._read("index.html"), web._read("board.js")
    if company:
        assert "<title>Tracker Acme</title>" in index
        assert 'tab: "Acme"' in board and "alguém da Acme" in board
    else:
        assert "<title>Tracker</title>" in index
        assert 'tab: "Empresa"' in board and "alguém da empresa" in board
    project = web._read("project.js")
    assert f'const RADAR_PLANS = "{radar}";' in project


@pytest.mark.parametrize("url", ["http://radar.example.com/planos/", "https://radar.example.com/p?x=\"1\"", "radar/planos/"])
def test_radar_plans_url_must_be_https(tmp_path, url):
    with pytest.raises(ValueError, match="IHO_RADAR_PLANS_URL"):
        Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token="x" * 24, dev_user="a@example.com",
                 radar_plans_url=url)


def test_answer_door_closed_without_the_agents_plan(tmp_path):
    from iho.tracker.web import TrackerWeb
    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", public_url="http://127.0.0.1:9",
        auth_mode="standalone", oidc_provider="google", oidc_issuer=IDP,
        oidc_client_id="upstream-client", oidc_client_secret="upstream-secret",
        allowed_domains="example.com", tracker_web=True, personal_agents=False,
    )
    settings.data_dir.mkdir(parents=True)
    web = TrackerWeb(settings, OAuthProvider(settings, settings.db_path))

    class Req:
        method = "POST"
        url = type("U", (), {"path": "/api/actions/1/agent-approval"})()
        headers = {"origin": "http://127.0.0.1:9", "content-type": "application/json"}

    assert web._approval_post(Req()) is False
    web.s = Settings(**{**settings.model_dump(), "personal_agents": True, "_env_file": None})
    assert web._approval_post(Req()) is True


def test_old_links_redirect(web):
    base, _ = web
    jar = signed_in(base)
    cases = {"/a/19": (301, "/ol/19"), "/a/D-7": (301, "/d/7"), "/ol/OL-0019": (302, "/ol/19"),
             "/ol/D-0007": (302, "/d/7"), "/d/0007": (302, "/d/7"), "/time?gestor=a%40example.com": (301, "/team?gestor=a%40example.com"),
             "/uso?weeks=4": (301, "/usage?weeks=4")}
    for path, (code, location) in cases.items():
        r = httpx.get(f"{base}{path}", cookies=jar)
        assert (r.status_code, r.headers.get("location")) == (code, location), path


def test_other_host_is_sent_to_the_public_url(web):
    base, _ = web
    r = httpx.get(f"{base}/ol/12?x=1", headers={"Host": "tracker.example.com"})
    assert r.status_code == 302 and r.headers["location"] == f"{base}/ol/12?x=1"
    r = httpx.get(f"{base}/api/me", headers={"Host": "tracker.example.com"})
    assert r.status_code == 302 and r.headers["location"] == f"{base}/api/me"


def test_tool_links_become_absolute(web):
    base, _ = web
    assert tracker_settings.public_base_url == base


def test_parse_ref_and_safe_next():
    assert parse_ref("19") == (None, 19)
    assert parse_ref("OL-0019") == ("a", 19)
    assert parse_ref("d-7") == ("d", 7)
    assert parse_ref("x19") is None
    assert safe_next("/ol/1?a=b") == "/ol/1?a=b"
    for bad in ("//evil.example", "https://evil.example", "\\\\evil", "ol/1", "", None):
        assert safe_next(bad) == "/", bad


# ---------------------------------------------------------------- hosted by iht
def test_hosted_board_signs_in_at_iht(hosted):
    base, _ = hosted
    r = httpx.get(f"{base}/")
    assert r.status_code == 302 and r.headers["location"] == "/login?next=%2F"
    login = httpx.get(f"{base}/login")
    q = parse_qs(urlparse(login.headers["location"]).query)
    assert q["client_id"] == ["upstream-client"] and "hd" not in q  # Google's hint is not iht's
    r = browser_login(base, "ana", "/")
    assert r.status_code == 302 and r.headers["location"] == "/"
    board = httpx.get(f"{base}/", cookies={COOKIE: r.cookies[COOKIE]})
    assert board.status_code == 200 and "Tracker Acme" in board.text and 'data-page="board"' in board.text
    me = httpx.get(f"{base}/api/me", cookies={COOKIE: r.cookies[COOKIE]})
    assert me.status_code == 200 and me.json()["person"]["email"] == "ana@example.com"


def test_hosted_membership_decides(hosted):
    """iht answers only for the company's members: no Workspace `hd`, another domain (an invited
    contractor) get in; an e-mail iht did not verify does not."""
    base, _ = hosted
    for who in ("no-hd", "stranger"):
        r = browser_login(base, who)
        assert r.status_code == 302 and COOKIE in r.cookies, who
    r = browser_login(base, "unverified")
    assert r.status_code == 403 and COOKIE not in r.cookies


def test_hosted_mcp_stays_iht_only(hosted):
    base, _ = hosted
    assert httpx.post(f"{base}/register", json={"redirect_uris": ["https://claude.ai/cb"]}).status_code == 404
    r = httpx.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                   headers={"Accept": "application/json, text/event-stream"})
    assert r.status_code == 401
    # an agent-style callback (not a browser login) has nothing to finish here
    assert httpx.get(f"{base}/oauth/callback", params={"state": "x", "code": "ana"}).status_code == 400
