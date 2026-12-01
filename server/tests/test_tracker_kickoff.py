"""Kickoff e fechamento completos do projeto no tracker (LAB-266): dois textos Markdown no projeto, com a
mesma regra de escrita do resto do kickoff, teto de tamanho, migracao de base antiga e a pagina do projeto
mostrando o Markdown sem HTML cru."""
import sqlite3

import pytest

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker import db as tracker_db
from iho.tracker.auth import Identity, get_or_create_person
from iho.tracker.markdown import render
from iho.tracker.routers import projects as projects_router
from iho.tracker.schemas import PROJECT_MARKDOWN_MAX
from iho.tracker.service import Tracker
from iho.tracker.tools import CATALOG

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")

KICKOFF = "## Problema\n\nO frete come a margem.\n\n## Solução proposta\n\n- renegociar\n- trocar a transportadora\n"
CLOSING = "**Veredito:** parcialmente resolvido.\n\nMateriais: [planilha](https://example.com/p)\n"


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db")
    yield tracker
    tracker.engine.dispose()


def run(tracker, tool, args, actor=ANA):
    return tracker.run(tool, args, actor)


def listed(tracker, slug="frete"):
    return {p["slug"]: p for p in run(tracker, "tracker_list_projects", {})["items"]}[slug]


def test_create_update_and_clear(tracker):
    p = run(tracker, "tracker_create_project", {"slug": "frete", "name": "Frete", "objective": "Margem de volta",
                                                "kickoff": KICKOFF, "closing": "   "})
    assert p["kickoff"] == KICKOFF.strip("\n") and p["closing"] is None
    assert listed(tracker)["kickoff"] == p["kickoff"]

    # null ou ausente nao muda; outro campo do kickoff tambem nao mexe no texto
    same = run(tracker, "tracker_update_project", {"slug": "frete", "kickoff": None, "objective": "Margem 2 pp maior"})
    assert same["kickoff"] == p["kickoff"] and same["objective"] == "Margem 2 pp maior"

    closed = run(tracker, "tracker_update_project", {"slug": "frete", "closing": CLOSING, "status": "done"})
    assert closed["closing"] == CLOSING.strip("\n") and closed["kickoff"] == p["kickoff"]
    assert listed(tracker)["closing"] == closed["closing"]

    # texto vazio apaga so o campo enviado
    cleared = run(tracker, "tracker_update_project", {"slug": "frete", "kickoff": ""})
    assert cleared["kickoff"] is None and cleared["closing"] == closed["closing"]
    assert listed(tracker)["kickoff"] is None


def test_only_owner_leadership_or_admin_write_them(tracker):
    run(tracker, "tracker_create_project", {"slug": "frete", "name": "Frete", "kickoff": KICKOFF})
    for field in ("kickoff", "closing", "objective"):  # a mesma regra dos outros campos do kickoff
        with pytest.raises(IhoError) as err:
            run(tracker, "tracker_update_project", {"slug": "frete", field: "outro texto"}, actor=BIA)
        assert err.value.status == 403
    assert listed(tracker)["kickoff"] == KICKOFF.strip("\n") and listed(tracker)["closing"] is None
    # o dono novo passa a poder
    run(tracker, "tracker_update_project", {"slug": "frete", "owner_email": "bia@example.com"})
    assert run(tracker, "tracker_update_project", {"slug": "frete", "closing": CLOSING}, actor=BIA)["closing"]


def test_size_limit(tracker):
    big = "x" * (PROJECT_MARKDOWN_MAX + 1)
    with pytest.raises(IhoError) as err:
        run(tracker, "tracker_create_project", {"slug": "frete", "name": "Frete", "kickoff": big})
    assert err.value.status == 400 and err.value.code == "invalid_arguments"
    assert "kickoff" in err.value.message and str(PROJECT_MARKDOWN_MAX) in err.value.message
    run(tracker, "tracker_create_project", {"slug": "frete", "name": "Frete", "kickoff": "x" * PROJECT_MARKDOWN_MAX})
    with pytest.raises(IhoError) as err:
        run(tracker, "tracker_update_project", {"slug": "frete", "closing": big})
    assert "closing" in err.value.message
    assert listed(tracker)["closing"] is None


def test_tool_schemas_offer_both_fields():
    tools = {t["name"]: t for t in CATALOG}
    for name in ("tracker_create_project", "tracker_update_project"):
        props = tools[name]["inputSchema"]["properties"]
        for field in ("kickoff", "closing"):
            assert props[field]["maxLength"] == PROJECT_MARKDOWN_MAX
            assert "Markdown" in props[field]["description"]
        assert "legado" in props["kickoff_ref"]["description"]


def test_old_database_gets_the_columns_and_keeps_its_rows(tmp_path):
    path = tmp_path / "tracker.db"
    t = Tracker(path)
    run(t, "tracker_create_project", {"slug": "frete", "name": "Frete", "objective": "Margem",
                                      "kickoff_ref": "https://example.com/wiki/projects/frete.md"})
    t.engine.dispose()
    with sqlite3.connect(path) as db:  # a base de antes do LAB-266
        db.execute("ALTER TABLE projects DROP COLUMN kickoff")
        db.execute("ALTER TABLE projects DROP COLUMN closing")
        assert "kickoff" not in {r[1] for r in db.execute("PRAGMA table_info(projects)")}

    t = Tracker(path)
    try:
        p = listed(t)
        assert (p["objective"], p["kickoff_ref"], p["kickoff"], p["closing"]) == (
            "Margem", "https://example.com/wiki/projects/frete.md", None, None)
        assert run(t, "tracker_update_project", {"slug": "frete", "kickoff": KICKOFF})["kickoff"]
        tracker_db.migrate(t.engine)  # rodar de novo nao quebra nem apaga
        assert listed(t)["kickoff"] == KICKOFF.strip("\n")
    finally:
        t.engine.dispose()


def test_project_page_api_returns_text_and_safe_html(tracker):
    run(tracker, "tracker_create_project", {"slug": "frete", "name": "Frete", "kickoff": KICKOFF, "closing": CLOSING})
    db = tracker_db.SessionLocal()
    try:
        ident = Identity(email="ana@example.com", person=get_or_create_person(db, "ana@example.com"))
        out = projects_router.get_project("frete", db=db, _=ident).model_dump()
        listed_ = projects_router.list_projects(db=db, _=ident)[0].model_dump()
    finally:
        db.close()
    assert out["kickoff"] == KICKOFF.strip("\n") and out["closing"] == CLOSING.strip("\n")
    assert "<h4>Problema</h4>" in out["kickoff_html"] and "<li>renegociar</li>" in out["kickoff_html"]
    assert '<a href="https://example.com/p" rel="noopener noreferrer" target="_blank">planilha</a>' in out["closing_html"]
    # a lista leva o texto, nao o HTML
    assert listed_["kickoff"] == out["kickoff"] and "kickoff_html" not in listed_


def test_renderer_escapes_html_and_keeps_only_http_links():
    html = render(
        "<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>\n\n"
        "[a](javascript:alert(1)) [b](data:text/html,x) [c](/ol/12) [d](http://ok.example) "
        "[e](HTTPS://ok.example/x?a=1&b=\"2\") <https://auto.example>\n\n![foto](https://img.example/x.png)\n\n"
        "# Título\n\n`<b>código</b>`")
    assert "<script" not in html and "<img" not in html and "onerror=alert(1)>" not in html
    assert "&lt;script&gt;" in html and "&lt;img src=x onerror=alert(1)&gt;" in html
    # scheme perigoso nao vira link (fica texto); caminho relativo perde o href
    assert 'href="javascript' not in html.lower() and 'href="data' not in html.lower() and 'href="/ol/12"' not in html
    assert "[a](javascript:alert(1))" in html and "<a>c</a>" in html
    assert '<a href="http://ok.example" rel="noopener noreferrer" target="_blank">d</a>' in html
    assert 'href="HTTPS://ok.example/x?a=1&amp;b=%222%22"' in html
    assert '<a href="https://auto.example" rel="noopener noreferrer" target="_blank">' in html
    assert "img.example" not in html and "[imagem: foto]" in html
    assert "<h3>Título</h3>" in html and "<code>&lt;b&gt;código&lt;/b&gt;</code>" in html
    assert render("") is None and render("  \n") is None and render(None) is None
