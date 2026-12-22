"""The brains in the browser (/b): the Playbook (repo `company`) and your own second brain, read only."""
from __future__ import annotations

import io
import json
import tarfile
import threading
import time

import httpx
import pytest
import uvicorn

from conftest import _free_port
from iho.brain_web import RAW, build_index, graph_data, markdown, parse_direction, resolve_href, resolve_wikilink, _Context
from iho.config import Settings
from iho.gitstore import GitStore
from iho.oauth import OAuthProvider
from iho.sanitizer import sanitize
from iho.server import create_application
from iho.tracker.config import settings as tracker_settings
from test_oauth import IDP, PROFILES, fake_idp
from test_tracker_web import signed_in

ANA, BIA = "people/ana@example.com", "people/bia@example.com"


def put(git: GitStore, repo: str, files: dict) -> None:
    if not git.exists(repo):
        git.create(repo)
    items = [(p, sanitize(d) if p.startswith("raw/") else d.encode()) for p, d in files.items()]
    out = git.commit(repo, items=items, message="test", author_name="t", author_email="t@example.com")
    assert out.get("committed", True) is not False, out


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setitem(PROFILES, "bia", {"email": "bia@example.com", "email_verified": True, "hd": "example.com"})
    port = _free_port()
    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", public_url=f"http://127.0.0.1:{port}",
        auth_mode="standalone", oidc_provider="google", oidc_issuer=IDP,
        oidc_client_id="upstream-client", oidc_client_secret="upstream-secret",
        allowed_domains="example.com", company_name="Acme", tracker_web=True, admin_emails="bia@example.com",
    )
    settings.data_dir.mkdir(parents=True)
    provider = OAuthProvider(settings, settings.db_path,
                             http_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake_idp)))
    before = tracker_settings.public_base_url
    app = create_application(settings, oauth_provider=provider)
    git = GitStore(settings.repos_dir)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not srv.started:
        if time.time() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", git
    srv.should_exit = True
    thread.join(timeout=5)
    tracker_settings.public_base_url = before


# The Playbook in both layouts, as an older company OS leaves it: iho's wiki/ next to older folders at the root,
# with links written from the brain root.
COMPANY = {
    "index.md": "# Acme brain\n\n- [[wiki/compass]]\n- [Kafka](projetos/sunset-kafka.md)\n- [[wiki/processes/compras]]\n",
    "CLAUDE.md": "# Schema\n",
    ".gitignore": "x\n",
    "raw/chat/thread-1.md": "fonte-crua-da-empresa\n",
    "wiki/compass.md": "---\nversion: 2026-11-18.1\n---\n# Compass\n\nPrioridade: clientes.\n",
    "wiki/processes/compras.md": "# Compras\n\nVer o [compass](../compass.md) e [[pessoas/davi]].\n",
    "pessoas/davi.md": "# Davi\n",
    "projetos/sunset-kafka.md": ("---\nowner: ana@example.com\n---\n# Sunset do Kafka\n\n"
                                "Ver [[wiki/compass]] e [[raw/chat/thread-1]].\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"),
    "decisoes/2026-11-01-a.md": "# Decisão A\n\nUsar [[projetos/sunset-kafka|o projeto]].\n",
}


def main_of(r: httpx.Response) -> str:
    return r.text.split("<main")[1].split("</main>")[0]


# ---------------------------------------------------------------- off by default
def test_off_by_default(server):
    base, _ = server
    assert httpx.get(f"{base}/b").status_code == 404
    assert httpx.get(f"{base}/b/company/").status_code == 404


def test_needs_a_session(site):
    base, _ = site
    r = httpx.get(f"{base}/b/company/wiki/compass.md")
    assert r.status_code == 302 and r.headers["location"].startswith("/login?next=%2Fb%2Fcompany%2Fwiki%2Fcompass.md")
    assert httpx.get(f"{base}/ui/brain.css").status_code == 401


# ---------------------------------------------------------------- the Playbook
def test_company_brain_pages_links_backlinks_and_search(site):
    base, git = site
    put(git, "company", COMPANY)
    jar = signed_in(base, "ana")

    r = httpx.get(f"{base}/b", cookies=jar)
    assert r.status_code == 302 and r.headers["location"] == "/b/company/"

    home = httpx.get(f"{base}/b/company/", cookies=jar)
    assert home.status_code == 200 and "default-src 'self'" in home.headers["content-security-policy"]
    # the company tab is the Playbook, the personal one is "Meu brain"; the company name is not a tab
    assert 'aria-current="page">Playbook</a><a href="/b/me/">Meu brain</a>' in home.text
    assert "<title>Playbook</title>" in home.text
    assert 'placeholder="Buscar no Playbook"' in home.text and "Mudanças no Playbook" in home.text
    root = main_of(home)
    assert "Acme brain" in root and 'href="/b/company/wiki/compass.md">Compass</a>' in root
    for folder in ("wiki", "projetos", "decisoes", "pessoas"):
        assert f'href="/b/company/{folder}/"' in root
    assert "raw" not in root and ".gitignore" not in root

    page = httpx.get(f"{base}/b/company/projetos/sunset-kafka.md", cookies=jar)
    assert page.status_code == 200
    body = main_of(page)
    assert "<h1>Sunset do Kafka</h1>" in body and "<table>" in body
    assert "<title>Sunset do Kafka · Playbook</title>" in page.text
    assert 'href="/b/company/wiki/compass.md"' in body           # [[wiki/compass]] from the root
    assert ">fonte</span>" in body and "raw/chat" not in body    # [[raw/...]] is text, the path is not shown
    assert "<dt>owner</dt>" in body                              # frontmatter as data
    assert 'href="/b/company/decisoes/2026-11-01-a.md"' in body  # backlink, "Citada em"

    compras = main_of(httpx.get(f"{base}/b/company/wiki/processes/compras.md", cookies=jar))
    assert 'href="/b/company/wiki/compass.md">compass</a>' in compras and 'href="/b/company/pessoas/davi.md"' in compras

    # without .md and a folder without / are redirected to the canonical address
    r = httpx.get(f"{base}/b/company/wiki/compass", cookies=jar)
    assert r.status_code == 302 and r.headers["location"] == "/b/company/wiki/compass.md"
    r = httpx.get(f"{base}/b/company/projetos", cookies=jar)
    assert r.status_code == 302 and r.headers["location"] == "/b/company/projetos/"

    found = httpx.get(f"{base}/b/company/", params={"q": "clientes"}, cookies=jar)
    assert found.status_code == 200 and 'href="/b/company/wiki/compass.md"' in found.text
    hits = main_of(httpx.get(f"{base}/b/company/", params={"q": "kafka"}, cookies=jar))
    assert "Usar o projeto." in hits and "[[" not in hits and "raw/" not in hits
    assert "Nada encontrado" in httpx.get(f"{base}/b/company/", params={"q": "zzz"}, cookies=jar).text

    # raw/ and hidden files are not pages here, by address or by search
    for path in ("raw/chat/thread-1.md", "raw/", ".gitignore", "%2e%2e/people"):
        r = httpx.get(f"{base}/b/company/{path}", cookies=jar)
        assert r.status_code == 404 and "fonte-crua" not in r.text, path
    assert "Nada encontrado" in main_of(httpx.get(f"{base}/b/company/", params={"q": "fonte-crua"}, cookies=jar))
    assert httpx.get(f"{base}/b/company/nope.md", cookies=jar).status_code == 404


def test_folder_tree_on_the_left(site):
    base, git = site
    put(git, "company", COMPANY)
    jar = signed_in(base, "ana")
    page = httpx.get(f"{base}/b/company/wiki/processes/compras.md", cookies=jar).text
    tree = page.split('<aside class="tree-col">')[1].split("</aside>")[0]
    # every folder and page shown, the way to the open page unfolded and the page marked
    assert "<details open><summary>wiki</summary>" in tree and "<details open><summary>processes</summary>" in tree
    assert "<details><summary>projetos</summary>" in tree and "<details><summary>decisoes</summary>" in tree
    assert 'href="/b/company/wiki/processes/compras.md" aria-current="page"' in tree
    assert 'href="/b/company/projetos/sunset-kafka.md"' in tree and 'title="projetos/sunset-kafka.md">Sunset do Kafka<' in tree
    assert tree.index("<summary>decisoes</summary>") < tree.index('href="/b/company/index.md"')  # folders first
    assert "raw" not in tree and ".gitignore" not in tree
    # a folder view marks the folder; search and not-found keep the tree
    folder = httpx.get(f"{base}/b/company/projetos/", cookies=jar).text
    assert '<details open><summary class="here">projetos</summary>' in folder
    assert '<aside class="tree-col">' in httpx.get(f"{base}/b/company/", params={"q": "kafka"}, cookies=jar).text
    assert '<aside class="tree-col">' in httpx.get(f"{base}/b/company/nope.md", cookies=jar).text
    script = httpx.get(f"{base}/ui/brain.js", cookies=jar)
    assert script.status_code == 200 and "javascript" in script.headers["content-type"]
    assert '<script src="/ui/brain.js' in page


def test_company_brain_not_created_yet(site):
    base, _ = site
    r = httpx.get(f"{base}/b/company/", cookies=signed_in(base, "ana"))
    assert r.status_code == 404 and "O Playbook ainda não foi criado" in r.text


# ---------------------------------------------------------------- who reads what
def test_own_brain_only_wiki_and_nobody_elses(site):
    base, git = site
    put(git, "company", COMPANY)
    put(git, ANA, {"CLAUDE.md": "# schema-da-ana\n", "wiki/index.md": "# Brain da Ana\n\n[[daily/2026-11-18]]\n",
                   "wiki/daily/2026-11-18.md": "# Dia\n\nsegredo-da-ana\n", "raw/chat/thread-1.md": "fonte-crua-da-ana\n"})
    put(git, BIA, {"wiki/index.md": "# Brain da Bia\n"})
    put(git, "shared/diretoria", {"wiki/index.md": "# Diretoria\n"})
    ana, bia = signed_in(base, "ana"), signed_in(base, "bia")

    mine = httpx.get(f"{base}/b/me/", cookies=ana)
    assert mine.status_code == 200 and "Brain da Ana" in mine.text and 'href="/b/me/daily/"' in mine.text
    assert 'href="/b/me/daily/2026-11-18.md">Dia</a>' in mine.text  # [[daily/...]] from wiki/
    assert "segredo-da-ana" in httpx.get(f"{base}/b/me/daily/2026-11-18.md", cookies=ana).text

    # only wiki/: raw/ and the schema never show, not in listings, by address or in search
    assert "raw" not in main_of(mine) and "CLAUDE" not in main_of(mine)
    for path in ("/b/me/raw/chat/thread-1.md", "/b/me/%2e%2e/raw/chat/thread-1.md", "/b/me/../raw/chat/thread-1.md",
                 "/b/me/%2e%2e/CLAUDE.md"):
        r = httpx.get(f"{base}{path}", cookies=ana)
        assert r.status_code in (404, 302) and "fonte-crua-da-ana" not in r.text and "schema-da-ana" not in r.text
    for q in ("fonte-crua", "schema-da-ana"):
        assert "Nada encontrado" in main_of(httpx.get(f"{base}/b/me/", params={"q": q}, cookies=ana))

    # the admin sees their own brain under /b/me, and there is no address for anyone else's
    theirs = httpx.get(f"{base}/b/me/", cookies=bia)
    assert "Brain da Bia" in theirs.text and "Brain da Ana" not in theirs.text
    assert "segredo-da-ana" not in main_of(httpx.get(f"{base}/b/me/", params={"q": "segredo"}, cookies=bia))
    for who in (ana, bia):
        for path in ("/b/people/ana@example.com/", "/b/people/bia@example.com/index.md", "/b/people",
                     "/b/shared/diretoria/", "/b/ana@example.com/", "/b/agents/x/", "/b/raw/",
                     "/b/company/people/ana@example.com/", "/b/company/%2e%2e/people/ana@example.com/"):
            r = httpx.get(f"{base}{path}", cookies=who)
            assert r.status_code == 404, path
            assert "Brain da" not in r.text and "Diretoria" not in r.text and "segredo" not in r.text


def test_session_page_is_owner_only_and_does_not_open_the_rest_of_raw(site):
    base, git = site
    path = "raw/sessoes/threads/2026-12/2026-12-21-revisao.md"
    hidden = ["raw/sessoes/2026-12-21.md", "raw/sessoes/threads-other/test.md",
              "raw/sessoes/threads/.hidden.md", "raw/sessoes/threads/test.txt", "raw/chat/thread.md"]
    put(git, ANA, {path: "---\ntitle: Revisão\n---\n\n- Nota privada\n",
                   **{p: "Outra fonte" for p in hidden}, "wiki/index.md": "# Ana"})
    put(git, BIA, {"wiki/index.md": "# Bia"})
    put(git, "company", {path: "Outra fonte"})
    ana, bia = signed_in(base, "ana"), signed_in(base, "bia")
    page = httpx.get(f"{base}/b/me/{path}", cookies=ana)
    assert page.status_code == 200 and "Revisão" in page.text and "Nota privada" in page.text
    for url, jar in [(f"me/{path}", bia), (f"company/{path}", ana),
                     *((f"me/{p}", ana) for p in hidden + ["raw/sessoes/threads/"])]:
        denied = httpx.get(f"{base}/b/{url}", cookies=jar)
        assert denied.status_code == 404 and "Nota privada" not in denied.text and "Outra fonte" not in denied.text
    search = httpx.get(f"{base}/b/me/", params={"q": "Nota privada"}, cookies=ana)
    assert "Nada encontrado" in main_of(search)


def test_own_brain_missing(site):
    base, git = site
    put(git, "company", COMPANY)
    r = httpx.get(f"{base}/b/me/", cookies=signed_in(base, "ana"))
    assert r.status_code == 404 and "setup-brain" in r.text


def _members(data: bytes) -> dict[str, bytes]:
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}


def test_download_whole_brain(site, monkeypatch):
    monkeypatch.setitem(PROFILES, "carla", {"email": "carla@example.com", "email_verified": True, "hd": "example.com"})
    base, git = site
    put(git, "company", COMPANY)
    put(git, ANA, {"wiki/index.md": "# Brain da Ana\n", "raw/chat/thread-1.md": "fonte-crua-da-ana\n"})
    put(git, BIA, {"wiki/index.md": "# Brain da Bia\n"})
    ana, bia = signed_in(base, "ana"), signed_in(base, "bia")

    # everyone has the button on their own brain; on the Playbook only admins (bia) do
    for brain in ("company", "me"):
        html = httpx.get(f"{base}/b/{brain}/", cookies=bia).text
        assert f'class="download" href="/b/{brain}/?baixar=1"' in html
    assert 'class="download" href="/b/me/?baixar=1"' in httpx.get(f"{base}/b/me/", cookies=ana).text
    assert 'class="download"' not in httpx.get(f"{base}/b/company/", cookies=ana).text
    r = httpx.get(f"{base}/b/company/", params={"baixar": "1"}, cookies=ana)
    assert r.status_code == 403 and "Só admins" in r.text and r.headers["content-type"].startswith("text/html")

    r = httpx.get(f"{base}/b/company/", params={"baixar": "1"}, cookies=bia)
    assert r.status_code == 200 and r.headers["content-type"] == "application/gzip"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["content-disposition"].startswith('attachment; filename="company-brain-acme-')
    files = _members(r.content)
    assert files["company-brain/wiki/compass.md"].startswith(b"---")
    assert "company-brain/raw/chat/thread-1.md" in files and "company-brain/.gitignore" in files

    # me is always the signed-in person's own brain, raw/ included; nobody else's
    mine = httpx.get(f"{base}/b/me/", params={"baixar": "1"}, cookies=ana)
    assert mine.headers["content-disposition"].startswith('attachment; filename="second-brain-ana-')
    files = _members(mine.content)
    assert files["second-brain/wiki/index.md"] == b"# Brain da Ana\n" and "second-brain/raw/chat/thread-1.md" in files
    theirs = _members(httpx.get(f"{base}/b/me/", params={"baixar": "1"}, cookies=bia).content)
    assert theirs == {"second-brain/wiki/index.md": b"# Brain da Bia\n"}
    for path in ("/b/people/ana@example.com/", "/b/shared/diretoria/"):
        assert httpx.get(f"{base}{path}", params={"baixar": "1"}, cookies=bia).status_code == 404

    # needs a session; a missing brain is a notice, not an empty file
    assert httpx.get(f"{base}/b/company/", params={"baixar": "1"}).status_code == 302
    r = httpx.get(f"{base}/b/me/", params={"baixar": "1"}, cookies=signed_in(base, "carla"))
    assert r.status_code == 404 and "setup-brain" in r.text and 'class="download"' not in r.text


def test_tracker_nav_links_to_the_brain(site):
    base, _ = site
    board = httpx.get(f"{base}/", cookies=signed_in(base, "ana"))
    assert '<a href="/b">Brain</a>' in board.text


# ---------------------------------------------------------------- rendering
def _index(base="wiki/", pages=("wiki/projects/x.md", "wiki/compass.md", "wiki/processes/a/b.md")):
    return build_index({p: b"# t\n" for p in pages}, base)


def _render(text: str, here: str = "wiki/projects/x.md", brain: str = "me", **kw) -> str:
    return markdown().render(text, {"ctx": _Context(brain, here, _index(**kw))})


def test_markdown_has_no_html_or_script_links():
    out = _render('<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>\n\n'
                  '[a](javascript:alert(1)) [b](data:text/html,x) [c](https://example.com) ![i](https://x/y.png)')
    assert "<script" not in out and "<img" not in out and "&lt;script&gt;" in out
    assert 'href="javascript' not in out and 'href="data' not in out and out.count("<a ") == 1
    assert 'href="https://example.com" rel="noopener noreferrer" target="_blank"' in out
    assert "[imagem: i]" in out


def test_links_resolve_to_shown_pages_only():
    out = _render("[c](../compass.md) [r](../../raw/x.md) [up](../../../etc/passwd) [f](../processes/a/) "
                  "[s](../../CLAUDE.md) [root](../) "
                  "[[processes/a/b]] [[nope]] [[raw/chat/x|a fonte]] [[compass#Topo|o compass]]")
    assert 'href="/b/me/compass.md"' in out
    assert 'href="/b/me/processes/a/"' in out and 'href="/b/me/">root</a>' in out
    assert 'href="/b/me/processes/a/b.md">t</a>' in out  # an unnamed [[link]] shows the page's title
    assert '<a class="evidence">r</a>' in out and '<a class="missing">up</a>' in out and '<a class="missing">s</a>' in out
    assert '<span class="missing" title="Página não encontrada">nope</span>' in out
    assert '<span class="evidence" title="Fonte em raw/: não aparece aqui">a fonte</span>' in out
    assert 'href="/b/me/compass.md#Topo">o compass</a>' in out
    assert "etc/passwd" not in out
    tracker = _render("[acao](/ol/12) [ext](//evil.example/x)")
    assert 'href="/ol/12"' in tracker and "evil.example" not in tracker.split(">ext<")[0]


def test_company_links_from_the_root():
    pages = ("index.md", "wiki/compass.md", "pessoas/davi.md", "projetos/x.md")
    out = _render("[[wiki/compass]] [[pessoas/davi]] [up](../index.md) [w](../wiki/) [[raw/a]]",
                  here="projetos/x.md", brain="company", base="", pages=pages)
    assert 'href="/b/company/wiki/compass.md"' in out and 'href="/b/company/pessoas/davi.md"' in out
    assert 'href="/b/company/index.md"' in out and 'href="/b/company/wiki/"' in out
    assert ">fonte</span>" in out


def test_resolvers():
    index = _index(pages=("wiki/projects/x.md", "wiki/compass.md", "wiki/projects/y.md"))
    assert resolve_wikilink("raw/chat/a", "wiki/projects/x.md", index) == RAW
    assert resolve_wikilink("wiki/compass", "wiki/projects/x.md", index) == "wiki/compass.md"
    assert resolve_wikilink("compass", "wiki/projects/x.md", index) == "wiki/compass.md"
    assert resolve_wikilink("y", "wiki/projects/x.md", index) == "wiki/projects/y.md"  # from the page's folder
    assert resolve_wikilink("../../etc/passwd", "wiki/projects/x.md", index) is None
    assert resolve_href("y.md", "wiki/projects/x.md", index) == "wiki/projects/y.md"
    assert resolve_href("../", "wiki/projects/x.md", index) == "wiki"
    assert resolve_href("../../CLAUDE.md", "wiki/projects/x.md", index) is None


def test_backlinks_index():
    index = build_index({"wiki/a.md": b"[[b]] [x](c.md) [[raw/q]]", "wiki/b.md": b"[[a]]", "wiki/c.md": b"# C\n",
                         "CLAUDE.md": b"[[a]]"}, "wiki/")
    assert index.backlinks == {"wiki/b.md": ["wiki/a.md"], "wiki/c.md": ["wiki/a.md"], "wiki/a.md": ["wiki/b.md"]}
    assert index.titles["wiki/c.md"] == "C" and index.titles["wiki/a.md"] == "a"


# ---------------------------------------------------------------- Compass
DIRECTION = """---
title: Direção do período
version: 2026-11-03.2
period_end: {end}
owner: C-level da Acme
maintainer: Chief of Staff
---

# Direção do período

Toda LLM lê esta tabela antes de priorizar.

| Peso | Projeto ou tema | Slug no tracker | Dono | Por que agora |
|---|---|---|---|---|
| 3 | Inventário | `inventario` | @luma | Maior alavanca de **retenção** |
| 3 | Marketplace | `marketplace` | @rui | Receita de curto prazo |
| 2 | Gestor de contratos | `gestor-de-contratos` | @rui | Pipeline do jurídico |
| 1 | Playbook B2B | sem slug | @icaro | Base padronizada |
| 2 | | | | |

## Histórico

- 2026-11-03.2 — dono de Forecast muda. Ver [[projetos/sunset-kafka]].
"""


def test_compass_screen(site):
    base, git = site
    assert httpx.get(f"{base}/compass").headers["location"] == "/login?next=%2Fcompass"
    jar = signed_in(base, "ana")
    put(git, "company", {**COMPANY, "wiki/compass.md": DIRECTION.format(end="2999-12-31")})

    r = httpx.get(f"{base}/compass", cookies=jar)
    assert r.status_code == 200 and 'data-page="compass"' in r.text
    body = main_of(r)
    assert "<h1>Direção do período</h1>" in body and "versão 2026-11-03.2" in body and "vale até 31/12/2999" in body
    assert "dono C-level da Acme" in body and 'href="/b/company/wiki/compass.md">ver o arquivo<' in body
    weights = body.split('<div class="weights">')[1].split('<article class="page compass-doc">')[0]
    w3, w2, w1 = (weights.split(f'<section class="weight w{w}">')[1].split("</section>")[0] for w in (3, 2, 1))
    assert "Inventário" in w3 and "Marketplace" in w3 and '<span class="count">2</span>' in w3
    assert "<code>inventario</code>" in w3 and "<strong>retenção</strong>" in w3 and "@luma" in w3
    assert '<span class="tag none">Fora do tracker</span>' in w3 and 'href="/p/' not in w3  # no such project yet
    assert "Gestor de contratos" in w2 and '<span class="count">1</span>' in w2  # the empty template row is skipped
    assert "Playbook B2B" in w1 and 'href="/p/' not in w1                       # no slug, no link
    doc = body.split('<article class="page compass-doc">')[1]
    assert "Histórico" in doc and "Inventário" not in doc and "colunas acima" in doc and "<h1>" not in doc
    assert "<title>Direção do período · Compass</title>" in r.text
    assert 'href="/b/company/projetos/sunset-kafka.md"' in doc

    # the file in the brain points to the screen; the tracker's screens link to it
    page = httpx.get(f"{base}/b/company/wiki/compass.md", cookies=jar).text
    assert 'href="/compass">Ver as prioridades do período</a>' in page
    assert '<a href="/compass">Compass</a>' in httpx.get(f"{base}/", cookies=jar).text


def test_compass_cards_show_the_tracker_state():
    from iho.brain_web import project_tag
    assert project_tag(("done", None)) == ("Concluído", "done") and project_tag(("active", "done"))[0] == "Concluído"
    assert project_tag(("paused", "on_track"))[0] == "Pausado" and project_tag(("active", "at_risk"))[0] == "Em risco"
    assert project_tag(("active", "blocked"))[0] == "Travado" and project_tag(("active", "on_track"))[0] == "No prazo"
    assert project_tag(("active", None))[0] == "Sem update" and project_tag(None)[0] == "Fora do tracker"


def test_compass_tracker_tags_on_the_screen(site):
    from iho.tracker.db import SessionLocal
    from iho.tracker.models import Person, Project, ProjectUpdate
    base, git = site
    jar = signed_in(base, "ana")
    put(git, "company", {**COMPANY, "wiki/compass.md": DIRECTION.format(end="2999-12-31")})
    db = SessionLocal()
    ana = db.query(Person).filter(Person.email == "ana@example.com").one_or_none() or Person(email="ana@example.com")
    db.add(ana)
    inventario = Project(slug="inventario", name="Inventário", status="done")
    marketplace = Project(slug="marketplace", name="Marketplace", status="active")
    db.add_all([inventario, marketplace])
    db.flush()
    db.add(ProjectUpdate(project_id=marketplace.id, author_id=ana.id, created_by_id=ana.id, farol="at_risk", summary="x"))
    db.commit()
    db.close()

    body = main_of(httpx.get(f"{base}/compass", cookies=jar))
    w3 = body.split('<section class="weight w3">')[1].split("</section>")[0]
    assert '<span class="count">2 · 1 concluído</span>' in w3
    assert w3.index("Marketplace") < w3.index("Inventário")  # finished projects go last
    assert '<article class="proj is-done">' in w3 and '<span class="tag done">Concluído</span>' in w3
    assert '<span class="tag risk">Em risco</span>' in w3
    w2 = body.split('<section class="weight w2">')[1].split("</section>")[0]
    assert '<span class="tag none">Fora do tracker</span>' in w2 and 'href="/p/gestor-de-contratos"' not in w2
    assert 'href="/p/inventario">inventario</a>' in w3


def test_compass_expired_and_without_a_table(site):
    base, git = site
    jar = signed_in(base, "ana")
    r = httpx.get(f"{base}/compass", cookies=jar)
    assert r.status_code == 404 and "O Playbook ainda não foi criado" in r.text
    put(git, "company", {"index.md": "# Acme\n"})
    r = httpx.get(f"{base}/compass", cookies=jar)
    assert r.status_code == 404 and "O Compass ainda não foi publicado" in r.text

    put(git, "company", {"wiki/compass.md": DIRECTION.format(end="2020-01-31")})
    assert "venceu em 31/01/2020" in httpx.get(f"{base}/compass", cookies=jar).text
    put(git, "company", {"wiki/compass.md": "# Compass\n\nSó regras, sem tabela.\n"})
    plain = main_of(httpx.get(f"{base}/compass", cookies=jar))
    assert '<div class="weights">' not in plain and "Só regras, sem tabela." in plain


def test_parse_direction_in_both_languages():
    english = ("# Direction\n\n| Weight | Project or theme | Slug in the tracker | Owner | Why now |\n"
               "|---|---|---|---|---|\n| 3 | Launch | `launch` | @ana | Now |\n| 2 | | | | |\n\n## History\n")
    rows, first, last = parse_direction(english)
    assert rows == [{"weight": "3", "project": "Launch", "slug": "`launch`", "owner": "@ana", "why": "Now"}]
    assert english.split("\n")[first].startswith("| Weight") and english.split("\n")[last] == ""
    other = "| Nível | O agente |\n|---|---|\n| 0 | observa |\n"
    assert parse_direction(other) is None


# ---------------------------------------------------------------- graph
def test_graph_data_local_whole_and_groups():
    files = {"index.md": b"[[projetos/a]] [[wiki/processes/x]]", "projetos/a.md": b"# A\n[[projetos/b]] [[raw/q]]",
             "projetos/b.md": b"# B\n[[pessoas/p]]", "pessoas/p.md": b"# P\n", "wiki/processes/x.md": b"# X\n",
             "sozinha.md": b"# Sozinha\n"}
    index = build_index(files, "")
    local = graph_data("company", index, "projetos/a.md", 1)
    assert [n["id"] for n in local["nodes"]][0] == "projetos/a.md" and local["nodes"][0]["focus"]
    assert {n["id"] for n in local["nodes"]} == {"projetos/a.md", "projetos/b.md", "index.md"}
    assert len(local["edges"]) == 2 and local["orphans"] == 0
    two = graph_data("company", index, "projetos/a.md", 2)
    assert {n["id"] for n in two["nodes"]} == {"projetos/a.md", "projetos/b.md", "index.md", "pessoas/p.md",
                                               "wiki/processes/x.md"}
    whole = graph_data("company", index)
    assert "sozinha.md" not in {n["id"] for n in whole["nodes"]} and whole["orphans"] == 1
    groups = {g["name"]: g for g in whole["groups"]}
    assert set(groups) == {"", "projetos", "pessoas", "wiki/processes"} and groups["projetos"]["count"] == 2
    node = next(n for n in whole["nodes"] if n["id"] == "projetos/a.md")
    assert node["url"] == "/b/company/projetos/a.md" and node["title"] == "A" and node["deg"] == 2
    assert all(0 <= e[0] < e[1] < len(whole["nodes"]) for e in whole["edges"])
    # a folder has the same color in every view
    color = {g["name"]: g["c"] for g in whole["groups"]}
    assert all(color[g["name"]] == g["c"] for g in local["groups"]) and color["projetos"] == 0


def test_graph_screen(site):
    base, git = site
    put(git, "company", {**COMPANY, "projetos/x.md": "# </script><script>alert(1)</script>\n\n[[projetos/sunset-kafka]]\n"})
    put(git, ANA, {"wiki/index.md": "# Brain da Ana\n\n[[daily/2026-11-18]]\n", "wiki/daily/2026-11-18.md": "# Dia\n",
                   "raw/chat/thread-1.md": "fonte-crua\n"})
    jar = signed_in(base, "ana")
    assert httpx.get(f"{base}/b/company/?grafo=1").headers["location"].startswith("/login")

    page = httpx.get(f"{base}/b/company/projetos/sunset-kafka.md", cookies=jar).text
    # the toggle on top of the tree: the open page (or folder) as text or as a graph
    tools = page.split('<nav class="seg tree-tools"')[1].split("</nav>")[0]
    assert 'href="/b/company/projetos/sunset-kafka.md" aria-current="page">Página</a>' in tools
    assert 'href="/b/company/projetos/sunset-kafka.md?grafo=1">Grafo</a>' in tools
    root = httpx.get(f"{base}/b/company/", cookies=jar).text.split('<nav class="seg tree-tools"')[1].split("</nav>")[0]
    assert 'aria-current="page">Pastas</a>' in root and 'href="/b/company/?grafo=1">Grafo</a>' in root
    assert "graph-link" not in page

    local = httpx.get(f"{base}/b/company/projetos/sunset-kafka.md", params={"grafo": "1"}, cookies=jar)
    assert local.status_code == 200 and '<svg id="graph"' in local.text and '<script src="/ui/brain-graph.js' in local.text
    data = json.loads(local.text.split('<script type="application/json" id="graph-data">')[1].split("</script>")[0])
    ids = {n["id"] for n in data["nodes"]}
    assert data["nodes"][0]["id"] == "projetos/sunset-kafka.md" and {"wiki/compass.md", "projetos/x.md"} <= ids
    assert "</script><script>" not in local.text.split('id="graph-data">')[1].split("</script>")[0]  # escaped
    assert 'aria-current="page">1 nível</a>' in local.text
    tools = local.text.split('<nav class="seg tree-tools"')[1].split("</nav>")[0]
    assert 'href="/b/company/projetos/sunset-kafka.md">Página</a>' in tools and 'aria-current="page">Grafo</a>' in tools
    two = httpx.get(f"{base}/b/company/projetos/sunset-kafka.md", params={"grafo": "1", "niveis": "2"}, cookies=jar)
    assert 'aria-current="page">2 níveis</a>' in two.text

    whole = httpx.get(f"{base}/b/company/", params={"grafo": "1"}, cookies=jar).text
    assert "páginas" in whole and "ligações" in whole and 'class="dot c0"' in whole

    mine = httpx.get(f"{base}/b/me/", params={"grafo": "1"}, cookies=jar).text
    data = json.loads(mine.split('id="graph-data">')[1].split("</script>")[0])
    assert {n["id"] for n in data["nodes"]} == {"index.md", "daily/2026-11-18.md"} and "fonte-crua" not in mine
    lonely = httpx.get(f"{base}/b/company/CLAUDE.md", params={"grafo": "1"}, cookies=jar).text
    assert "ainda não tem ligações" in lonely and '<svg id="graph"' not in lonely
    script = httpx.get(f"{base}/ui/brain-graph.js", cookies=jar)
    assert script.status_code == 200 and "Fruchterman" in script.text
    assert httpx.get(f"{base}/b/company/nope.md", params={"grafo": "1"}, cookies=jar).status_code == 404
