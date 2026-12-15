"""End to end over real HTTP: uvicorn in a thread, the official MCP client against /mcp."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from mcp import ClientSession
from pydantic import ValidationError
from starlette.testclient import TestClient

from conftest import TOKEN, mcp_session
from iho import __version__
from iho.config import Settings
from iho.server import create_application


@pytest.mark.parametrize("auth_mode,issuer", [
    ("dev", ""),
    ("standalone", ""),
    ("dev", "https://inhouse.technology"),
    ("standalone", "https://inhouse.technology"),
    ("iht", "https://inhouse.technology"),
])
@pytest.mark.parametrize("language,lang", [(None, "en"), ("en-US", "en"), ("fr", "en"),
                                          ("pt-BR,pt;q=0.9,en;q=0.8", "pt"), ("PT-pt", "pt")])
def test_home(tmp_path, monkeypatch, auth_mode, issuer, language, lang):
    monkeypatch.setenv("GIT_COMMIT_SHA", "private-commit-sentinel")
    settings = Settings(
        _env_file=None, data_dir=tmp_path, public_url="https://os.example.com/team/",
        auth_mode=auth_mode, iht_issuer=issuer, company_name='  Acme & <script>"company"</script>  ',
        dev_token=TOKEN, dev_user="private-user@example.com", admin_emails="private-admin@example.com",
        oidc_client_id="private-client-id", oidc_client_secret="private-client-secret",
        allowed_domains="private-domain.example", allowed_emails="private-guest@example.com",
    )
    with TestClient(create_application(settings)) as client:
        response = client.get("/", headers={"Accept-Language": language} if language else {})
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    for header in ("cache-control", "expires", "etag", "last-modified"):
        assert header not in response.headers
    html = response.text
    title = "InHouseOS — Acme &amp; &lt;script&gt;&quot;company&quot;&lt;/script&gt;"
    assert f"<title>{title}</title>" in html
    assert f"<h1>{title}</h1>" in html
    assert '<script>' not in html
    assert f'<html lang="{lang}">' in html
    assert f"<code>{issuer or settings.normalized_public_url}/mcp</code>" in html
    if lang == "pt":
        assert "O InHouseOS é usado dentro do Claude; não há nada para fazer no navegador." in html
        assert "No Claude, abra Configurações → Conectores" in html
        if issuer:
            assert "Entre com a conta Google da sua empresa ou do convite." in html
            assert f'<a href="{issuer}">Veja sua empresa</a>' in html
    else:
        assert "InHouseOS is used inside Claude; there is nothing to do in the browser." in html
        assert "In Claude, open Settings → Connectors" in html
        if issuer:
            assert "Sign in with your company Google account or the one you were invited with." in html
            assert f'<a href="{issuer}">See your company</a>' in html
    if issuer:
        assert settings.normalized_public_url not in html
    else:
        assert "<a " not in html
    for private in (TOKEN, settings.dev_user, settings.admin_emails, settings.oidc_client_id,
                    settings.oidc_client_secret, settings.allowed_domains, settings.allowed_emails,
                    "private-commit-sentinel", __version__):
        assert private not in html


def test_home_without_company_name(tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_mode="dev", dev_token=TOKEN,
                        dev_user="ana@example.com", company_name=" ")
    with TestClient(create_application(settings)) as client:
        html = client.get("/", headers={"Accept-Language": "pt-BR"}).text
    assert "<title>InHouseOS</title>" in html
    assert "<h1>InHouseOS</h1>" in html


@pytest.mark.parametrize("url", ["http://example.org", "https://user:x@example.org", "javascript:alert(1)"])
def test_refuse_unsafe_source(tmp_path, url):
    with pytest.raises(ValidationError, match="source_url|IHO_SOURCE_URL"):
        Settings(_env_file=None, data_dir=tmp_path, dev_token=TOKEN, dev_user="ana@example.com", source_url=url)


@pytest.mark.parametrize("lang,label", [("pt", "Código-fonte desta versão"), ("en", "Source code for this version")])
def test_source_link(tmp_path, monkeypatch, lang, label):
    monkeypatch.setenv("IHO_SOURCE_URL", "https://example.org/build?v=1&format=zip")
    settings = Settings(_env_file=None, data_dir=tmp_path, dev_token=TOKEN, dev_user="ana@example.com")
    with TestClient(create_application(settings)) as client:
        html = client.get("/", headers={"Accept-Language": lang}).text
    assert f'href="https://example.org/build?v=1&amp;format=zip">{label} (AGPL v3)</a>' in html


def test_health_and_data_dir(server):
    base, settings = server
    r = httpx.get(f"{base}/health")
    assert r.status_code == 200
    assert r.json()["service"] == "iho-server"
    assert settings.repos_dir.is_dir()


def test_mcp_lists_tools_and_knows_the_caller(server):
    base, settings = server
    settings.source_url = "https://example.org/release.zip"

    async def run(session: ClientSession):
        tools = await session.list_tools()
        result = await session.call_tool("iho_whoami", {})
        return [t.name for t in tools.tools], result

    names, result = asyncio.run(mcp_session(base, run))
    assert "iho_whoami" in names
    payload = json.loads(result.content[0].text)
    assert payload["email"] == "ana@example.com"
    assert payload["domain"] == "example.com"
    assert payload["auth_mode"] == "dev"
    assert payload["source_url"] == "https://example.org/release.zip"
    assert payload["license"] == "AGPL-3.0-only"


def test_mcp_refuses_missing_or_wrong_token(server):
    base, _ = server
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"Accept": "application/json, text/event-stream"}
    assert httpx.post(f"{base}/mcp", json=body, headers=headers).status_code == 401
    wrong = {**headers, "Authorization": "Bearer not-the-token-not-the-token"}
    assert httpx.post(f"{base}/mcp", json=body, headers=wrong).status_code == 401


@pytest.mark.parametrize(
    "overrides",
    [
        {"dev_token": "", "dev_user": "a@b.com"},
        {"dev_token": "short", "dev_user": "a@b.com"},
        {"dev_token": TOKEN, "dev_user": "not-an-email"},
        {"auth_mode": "standalone", "dev_token": TOKEN, "dev_user": "a@b.com"},
    ],
)
def test_settings_refuse_unsafe_or_unimplemented(tmp_path, overrides):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, data_dir=tmp_path, **({"auth_mode": "dev"} | overrides))
