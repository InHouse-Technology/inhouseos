"""Contexto de acoes e decisoes no tracker (LAB-270): um Markdown curto no item com o porque, a origem e as
opcoes, para o titulo e a pergunta ficarem curtos. Mesma regra de escrita do titulo e da pergunta, mesma
visibilidade do item, teto de tamanho, migracao de base antiga, listas leves por padrao e a pagina do item
com o Markdown renderizado sem HTML cru."""
import json
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker import db as tracker_db
from iho.tracker.config import settings as tracker_settings
from iho.tracker.routers import actions as actions_router
from iho.tracker.routers import decisions as decisions_router
from iho.tracker.schemas import ITEM_CONTEXT_MAX
from iho.tracker.service import Tracker
from iho.tracker.tools import CATALOG

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")
CIRO = Actor("ciro@example.com", "test")

MARK = "SEGREDO-DO-CONTEXTO"
CONTEXT = f"## Por que\n\nO frete subiu 12% ({MARK}).\n\n- opção A: renegociar\n- opção B: [trocar](https://example.com/b)\n"


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db")
    yield tracker
    tracker.engine.dispose()


def run(tracker, tool, args, actor=ANA):
    return tracker.run(tool, args, actor)


def action(tracker, **extra):
    return run(tracker, "tracker_create_action", {"waiting_on_email": BIA.email, "title": "Renegociar o frete", **extra})


def decision(tracker, actor=ANA, **extra):
    return run(tracker, "tracker_create_decision", {"question": "Trocamos a transportadora?",
                                                    "decider_email": ANA.email, **extra}, actor)


def listed(tracker, tool, item_id, actor=ANA, **args):
    return {i["id"]: i for i in run(tracker, tool, args, actor)["items"]}.get(item_id)


def history(tracker, entity_type, entity_id):
    with tracker.engine.connect() as db:
        return [(kind, json.loads(payload) if payload else None) for kind, payload in db.exec_driver_sql(
            "SELECT kind, payload FROM events WHERE entity_type = ? AND entity_id = ? ORDER BY id",
            (entity_type, entity_id))]


@pytest.mark.parametrize("kind", ["action", "decision"])
def test_create_update_and_clear(tracker, kind):
    create, list_tool, update_tool, key = (
        (action, "tracker_list_actions", "tracker_update_action", "action_id") if kind == "action"
        else (decision, "tracker_list_decisions", "tracker_update_decision", "decision_id"))
    item = create(tracker, context=CONTEXT)
    assert item["context"] == CONTEXT.strip("\n") and "context_html" not in item
    assert listed(tracker, list_tool, item["id"], include_context=True)["context"] == item["context"]

    # null ou ausente nao muda; outro campo tambem nao mexe no contexto
    same = run(tracker, update_tool, {key: item["id"], "context": None, "priority" if kind == "decision" else "sev":
                                      "alta" if kind == "decision" else 1})
    assert same["context"] == item["context"]

    changed = run(tracker, update_tool, {key: item["id"], "context": "Só a opção A sobrou."})
    assert changed["context"] == "Só a opção A sobrou."

    # texto vazio (ou so espacos) apaga
    cleared = run(tracker, update_tool, {key: item["id"], "context": "  \n "})
    assert cleared["context"] is None
    assert listed(tracker, list_tool, item["id"], include_context=True)["context"] is None

    # sem contexto na criacao: nasce sem; string vazia tambem
    assert create(tracker, context="", **({"title": "Outra coisa"} if kind == "action" else {}))["context"] is None

    # o historico registra a edicao como as outras, mas so com o tamanho: o texto nao se espalha
    events = history(tracker, kind, item["id"])
    assert events[0] == ("created", {**events[0][1], "context": len(CONTEXT.strip("\n"))})
    edits = [p["changes"]["context"] for k, p in events if k == "updated" and "context" in p["changes"]]
    assert edits == [{"from": len(CONTEXT.strip("\n")), "to": len("Só a opção A sobrou.")},
                     {"from": len("Só a opção A sobrou."), "to": None}]
    assert MARK not in json.dumps(events, ensure_ascii=False)


def test_size_limit(tracker):
    big = "x" * (ITEM_CONTEXT_MAX + 1)
    for tool, args in (("tracker_create_action", {"waiting_on_email": BIA.email, "title": "Frete"}),
                       ("tracker_create_decision", {"question": "Frete?", "decider_email": ANA.email})):
        with pytest.raises(IhoError) as err:
            run(tracker, tool, {**args, "context": big})
        assert err.value.status == 400 and err.value.code == "invalid_arguments"
        assert "context" in err.value.message and str(ITEM_CONTEXT_MAX) in err.value.message
    a = action(tracker, context="x" * ITEM_CONTEXT_MAX)
    d = decision(tracker, context="x" * ITEM_CONTEXT_MAX)
    with pytest.raises(IhoError) as err:
        run(tracker, "tracker_update_action", {"action_id": a["id"], "context": big})
    assert err.value.status == 400
    with pytest.raises(IhoError) as err:
        run(tracker, "tracker_update_decision", {"decision_id": d["id"], "context": big})
    assert err.value.status == 400
    assert listed(tracker, "tracker_list_actions", a["id"], include_context=True)["context"] == "x" * ITEM_CONTEXT_MAX


def test_only_who_edits_title_or_question_edits_context(tracker):
    # acao de Bia para Ana: Ciro nao e parte; Ana (quem deve) edita o titulo e o contexto
    a = run(tracker, "tracker_create_action", {"waiting_on_email": ANA.email, "title": "Mandar a planilha",
                                                "project": None}, BIA)
    # Ciro enxerga a acao pelo projeto, mas nao e quem pediu, deve ou criou: nao edita nenhum dos dois
    run(tracker, "tracker_create_project", {"slug": "frete", "name": "Frete"}, ANA)
    run(tracker, "tracker_add_project_member", {"slug": "frete", "email": CIRO.email}, ANA)
    run(tracker, "tracker_update_action", {"action_id": a["id"], "project": "frete"}, ANA)
    for field in ("title", "context"):
        with pytest.raises(IhoError) as err:
            run(tracker, "tracker_update_action", {"action_id": a["id"], field: "outro texto"}, CIRO)
        assert err.value.status == 403
    assert run(tracker, "tracker_update_action", {"action_id": a["id"], "context": "Pedido na reunião de segunda."},
               ANA)["context"] == "Pedido na reunião de segunda."

    d = decision(tracker, project="frete")  # Ana decide, Ana pediu; Ciro ve pelo projeto
    assert listed(tracker, "tracker_list_decisions", d["id"], CIRO)
    for field in ("question", "context"):
        with pytest.raises(IhoError) as err:
            run(tracker, "tracker_update_decision", {"decision_id": d["id"], field: "outro texto"}, CIRO)
        assert err.value.status == 403
    # quem decide passa a ser Ciro: agora ele edita os dois
    run(tracker, "tracker_update_decision", {"decision_id": d["id"], "decider_email": CIRO.email})
    assert run(tracker, "tracker_update_decision", {"decision_id": d["id"], "context": "Cotação nova chegou."},
               CIRO)["context"] == "Cotação nova chegou."

    # fechada nao se edita, contexto incluido (como o titulo)
    run(tracker, "tracker_close_action", {"action_id": a["id"], "evidence": "https://example.com/feito"}, ANA)
    with pytest.raises(IhoError) as err:
        run(tracker, "tracker_update_action", {"action_id": a["id"], "context": "depois"}, ANA)
    assert err.value.status == 409


def test_visibility_follows_the_item(tracker):
    run(tracker, "tracker_create_project", {"slug": "frete", "name": "Frete"}, ANA)
    run(tracker, "tracker_add_project_member", {"slug": "frete", "email": BIA.email}, ANA)
    private = decision(tracker, project="frete", visibility="private", context=CONTEXT)
    public = decision(tracker, project="frete", question="Qual transportadora?", context="Duas cotações.")

    # Bia e do projeto: ve a decisao de projeto com o contexto, nunca a privada nem o contexto dela
    seen = run(tracker, "tracker_list_decisions", {"include_context": True}, BIA)["items"]
    assert [d["id"] for d in seen] == [public["id"]] and seen[0]["context"] == "Duas cotações."
    assert MARK not in json.dumps(seen, ensure_ascii=False)
    assert not run(tracker, "tracker_list_decisions", {"include_context": True, "status": "all"}, CIRO)["items"]
    with pytest.raises(IhoError) as err:
        run(tracker, "tracker_update_decision", {"decision_id": private["id"], "context": "x"}, BIA)
    assert err.value.status == 404

    # acao: quem nao e parte nem do projeto nao ve, nem com include_context
    a = action(tracker, context=CONTEXT)
    assert listed(tracker, "tracker_list_actions", a["id"], CIRO, include_context=True, status="all") is None
    assert listed(tracker, "tracker_list_actions", a["id"], BIA, include_context=True)["context"] == CONTEXT.strip("\n")


def test_lists_and_read_paths_stay_light(tracker):
    run(tracker, "tracker_create_project", {"slug": "frete", "name": "Frete"}, ANA)
    a = action(tracker, context=CONTEXT, project="frete", due_at="2020-01-01")
    d = decision(tracker, context=CONTEXT, project="frete", decider_email=BIA.email, deadline="2020-01-01")
    plain_a = listed(tracker, "tracker_list_actions", a["id"])
    plain_d = listed(tracker, "tracker_list_decisions", d["id"], BIA)
    assert plain_a and "context" not in plain_a and plain_d and "context" not in plain_d
    assert "context" not in listed(tracker, "tracker_list_actions", a["id"], include_context=False)
    for tool, args, actor in (("tracker_digest", {}, ANA), ("tracker_digest", {}, BIA),
                              ("tracker_review", {}, BIA), ("tracker_project_report", {"include_off": True}, ANA),
                              ("tracker_list_projects", {}, ANA)):
        out = json.dumps(run(tracker, tool, args, actor), ensure_ascii=False)
        assert MARK not in out, tool
    # o quadro e as listas da interface usam as mesmas rotas, que nunca levam o contexto
    db = tracker_db.SessionLocal()
    try:
        from iho.tracker.auth import Identity, get_or_create_person
        ident = Identity(email=ANA.email, person=get_or_create_person(db, ANA.email))
        rows = actions_router.list_actions(db=db, ident=ident, status_="open", overdue=False, as_of=None,
                                           waiting_on=None, requester=None, project=None, formerly=None,
                                           personal_agent=None, goal=None, process=None)
        assert rows and all("context" not in r.model_dump() for r in rows)
    finally:
        db.close()


def test_tool_schemas_offer_context():
    tools = {t["name"]: t for t in CATALOG}
    for name in ("tracker_create_action", "tracker_update_action", "tracker_create_decision", "tracker_update_decision"):
        props = tools[name]["inputSchema"]["properties"]
        assert props["context"]["maxLength"] == ITEM_CONTEXT_MAX and "Markdown" in props["context"]["description"]
        assert "context" not in tools[name]["inputSchema"].get("required", [])
        assert "short" in tools[name]["description"] and "sensitive" in tools[name]["description"]
    for name in ("tracker_list_actions", "tracker_list_decisions"):
        assert tools[name]["inputSchema"]["properties"]["include_context"]["type"] == "boolean"


def test_old_database_gets_the_columns_and_keeps_its_rows(tmp_path):
    path = tmp_path / "tracker.db"
    t = Tracker(path)
    a = action(t)
    d = decision(t)
    t.engine.dispose()
    with sqlite3.connect(path) as db:  # a base de antes do LAB-270
        db.execute("ALTER TABLE actions DROP COLUMN context")
        db.execute("ALTER TABLE decisions DROP COLUMN context")
        assert "context" not in {r[1] for r in db.execute("PRAGMA table_info(decisions)")}

    t = Tracker(path)
    try:
        assert listed(t, "tracker_list_actions", a["id"], include_context=True)["title"] == "Renegociar o frete"
        assert listed(t, "tracker_list_decisions", d["id"], include_context=True)["context"] is None
        assert run(t, "tracker_update_action", {"action_id": a["id"], "context": CONTEXT})["context"]
        assert run(t, "tracker_update_decision", {"decision_id": d["id"], "context": CONTEXT})["context"]
        tracker_db.migrate(t.engine)  # rodar de novo nao quebra nem apaga
        assert listed(t, "tracker_list_actions", a["id"], include_context=True)["context"] == CONTEXT.strip("\n")
        assert listed(t, "tracker_list_decisions", d["id"], include_context=True)["context"] == CONTEXT.strip("\n")
    finally:
        t.engine.dispose()


@pytest.fixture
def client(tracker, monkeypatch):
    """As rotas que a pagina do item usa, por HTTP, logado como Ana."""
    monkeypatch.setattr(tracker_settings, "local_auth_mock_email", ANA.email)
    monkeypatch.setattr(tracker_settings, "app_env", "test")
    app = FastAPI()
    app.state.personal_agent_exists = None
    app.include_router(actions_router.router)
    app.include_router(decisions_router.router)
    with TestClient(app) as c:
        yield c


def test_item_page_api_returns_text_and_safe_html(tracker, client):
    evil = CONTEXT + "\n<script>alert(1)</script>\n\n[x](javascript:alert(1))\n"
    a = action(tracker, context=evil)
    d = decision(tracker, context=evil)
    plain = action(tracker, title="Sem contexto")
    for path in (f"/api/actions/{a['id']}", f"/api/decisions/{d['id']}"):
        out = client.get(path).json()
        assert out["context"] == evil.strip("\n")
        html = out["context_html"]
        assert "<h4>Por que</h4>" in html and "<li>opção A: renegociar</li>" in html
        assert '<a href="https://example.com/b" rel="noopener noreferrer" target="_blank">trocar</a>' in html
        assert "<script" not in html and "&lt;script&gt;" in html and 'href="javascript' not in html
    out = client.get(f"/api/actions/{plain['id']}").json()
    assert out["context"] is None and out["context_html"] is None
    # as listas da interface (quadro, projeto) ficam leves
    for path in ("/api/actions", "/api/decisions"):
        items = client.get(path).json()
        assert items and all("context" not in i and "context_html" not in i for i in items)


def test_item_page_hides_context_of_an_invisible_decision(tracker, monkeypatch):
    monkeypatch.setattr(tracker_settings, "local_auth_mock_email", CIRO.email)
    monkeypatch.setattr(tracker_settings, "app_env", "test")
    d = decision(tracker, visibility="private", context=CONTEXT)
    app = FastAPI()
    app.include_router(decisions_router.router)
    with TestClient(app) as c:
        refused = c.get(f"/api/decisions/{d['id']}")
        assert refused.status_code == 404 and MARK not in refused.text
        assert MARK not in c.get(f"/api/decisions/{d['id']}/events").text
