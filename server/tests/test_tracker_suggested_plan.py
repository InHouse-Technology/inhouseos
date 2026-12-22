"""Plano sugerido da OL (LAB-424): validação, troca com histórico, listagem, tela e migração."""
import json
import sqlite3
from pathlib import Path

import jsonschema
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.config import settings as tracker_settings
from iho.tracker.routers import actions
from iho.tracker.service import Tracker
from iho.tracker.schemas import MAX_PLAN_STEPS, PLAN_STEP_MAX

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")
ACTION = {"waiting_on_email": BIA.email, "title": "Mandar a proposta revisada"}
STEPS = [
    {"text": "Buscar a última versão da proposta no Drive", "who": "agente"},
    {"text": "Redigir o e-mail com o frete separado", "who": "agente_com_ok"},
    {"text": "Combinar o desconto com o cliente", "who": "pessoa"},
]
PLAN = {"steps": STEPS, "session_id": "a1b2"}
UI = Path(__file__).resolve().parents[1] / "src" / "iho" / "tracker" / "ui"


@pytest.fixture
def tracker(tmp_path):
    t = Tracker(tmp_path / "tracker.db")
    yield t
    t.engine.dispose()


def create(tracker, actor=ANA, **extra):
    return tracker.run("tracker_create_action", {**ACTION, **extra}, actor)


def update(tracker, action_id, actor=ANA, **extra):
    return tracker.run("tracker_update_action", {"action_id": action_id, **extra}, actor)


def payloads(tracker) -> list[dict]:
    with tracker.engine.connect() as db:
        return [json.loads(row[0]) for row in db.exec_driver_sql("SELECT payload FROM events ORDER BY id")]


@pytest.mark.parametrize("plan", [
    {"steps": []},
    {"steps": [{"text": f"passo {i}", "who": "agente"} for i in range(MAX_PLAN_STEPS + 1)]},
    {"steps": [{"text": "Ligar para o cliente", "who": "time"}]},
    {"steps": [{"text": "Ligar para o cliente"}]},
    {"steps": [{"text": "  ", "who": "pessoa"}]},
    {"steps": [{"text": "x" * (PLAN_STEP_MAX + 1), "who": "pessoa"}]},
    {"steps": STEPS, "session_id": "não-é-id"},
    {"steps": STEPS, "session_id": "A1B2"},
    {},
])
def test_invalid_plan_is_refused_and_nothing_is_written(tracker, plan):
    with pytest.raises(IhoError) as err:
        create(tracker, suggested_plan=plan)
    assert err.value.code == "invalid_arguments"
    assert tracker.run("tracker_list_actions", {}, ANA)["items"] == []
    created = create(tracker, suggested_plan=PLAN)
    with pytest.raises(IhoError) as err:
        update(tracker, created["id"], suggested_plan=plan, title="Outro título")
    assert err.value.code == "invalid_arguments"
    current = tracker.run("tracker_list_actions", {}, ANA)["items"][0]
    assert current["title"] == ACTION["title"] and current["suggested_plan"]["steps"] == STEPS


def test_plan_boundaries_and_one_line_steps(tracker):
    five = [{"text": f"passo {i}", "who": "agente"} for i in range(5)]
    assert create(tracker, suggested_plan={"steps": five})["suggested_plan"]["steps"] == five
    one = create(tracker, title="Outra entrega", suggested_plan={"steps": [{"text": "  Ligar\n para  o cliente ", "who": "pessoa"}]})
    assert one["suggested_plan"]["steps"] == [{"text": "Ligar para o cliente", "who": "pessoa"}]
    assert one["suggested_plan"]["session_id"] is None


def test_create_records_who_when_and_session(tracker):
    created = create(tracker, suggested_plan=PLAN)
    plan = created["suggested_plan"]
    assert plan["steps"] == STEPS and plan["session_id"] == "a1b2"
    assert plan["made_by"] == ANA.email and plan["made_at"]
    assert create(tracker, title="Sem plano")["suggested_plan"] is None
    assert payloads(tracker)[0]["suggested_plan"] == 3


def test_update_replaces_plan_and_history_keeps_the_previous(tracker):
    created = create(tracker, suggested_plan=PLAN)
    first = created["suggested_plan"]
    assert update(tracker, created["id"], sev=3)["suggested_plan"] == first  # update without the field keeps it
    assert update(tracker, created["id"], suggested_plan=PLAN)["suggested_plan"] == first  # same plan: no change
    new_steps = [{"text": "Conferir se a Bia já mandou", "who": "agente"},
                 {"text": "Decidir se cobra ou reatribui", "who": "pessoa"}]
    replaced = update(tracker, created["id"], BIA, suggested_plan={"steps": new_steps})["suggested_plan"]
    assert replaced["steps"] == new_steps and replaced["made_by"] == BIA.email and replaced["session_id"] is None
    assert replaced["made_at"] >= first["made_at"]
    assert update(tracker, created["id"], suggested_plan=None)["suggested_plan"] is None
    changes = [p["changes"] for p in payloads(tracker) if "changes" in p]
    assert changes == [
        {"sev": {"from": 2, "to": 3}},
        {"suggested_plan": {"from": STEPS, "to": new_steps}},
        {"suggested_plan": {"from": new_steps, "to": None}},
    ]
    # the same steps from another session are a new plan
    update(tracker, created["id"], suggested_plan={"steps": new_steps})
    moved = update(tracker, created["id"], suggested_plan={"steps": new_steps, "session_id": "ffee"})
    assert moved["suggested_plan"]["session_id"] == "ffee"


def test_plan_in_list_digest_and_queue(tracker):
    created = create(tracker, suggested_plan=PLAN)
    listed = tracker.run("tracker_list_actions", {}, ANA)["items"][0]
    assert listed["suggested_plan"] == created["suggested_plan"]
    with_context = tracker.run("tracker_list_actions", {"include_context": True}, ANA)["items"][0]
    assert with_context["suggested_plan"] == created["suggested_plan"]
    digest = tracker.run("tracker_digest", {}, BIA)
    assigned = {a["id"]: a for a in digest["assigned_to_me"]}
    assert assigned[created["id"]]["suggested_plan"]["steps"] == STEPS


def test_catalog_schema_and_descriptions(tracker):
    tools = {t["name"]: t for t in tracker.catalog()}
    for name, args in (("tracker_create_action", ACTION), ("tracker_update_action", {"action_id": 1})):
        schema = tools[name]["inputSchema"]
        jsonschema.validate({**args, "suggested_plan": PLAN}, schema)
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({**args, "suggested_plan": {"steps": [{"text": "x", "who": "time"}]}}, schema)
        text = tools[name]["description"]
        assert "suggested_plan" in text and "a suggestion, not an instruction" in text
    create_text = tools["tracker_create_action"]["description"]
    assert all(who in create_text for who in ("agente:", "agente_com_ok:", "pessoa:")) and "session_id" in create_text
    assert "null clears it" in tools["tracker_update_action"]["description"]
    for name in ("tracker_list_actions", "tracker_digest"):
        assert "suggested_plan" in tools[name]["description"]


@pytest.fixture
def client(tracker, monkeypatch):
    monkeypatch.setattr(tracker_settings, "local_auth_mock_email", ANA.email)
    monkeypatch.setattr(tracker_settings, "app_env", "test")
    app = FastAPI()
    app.include_router(actions.router)
    with TestClient(app) as c:
        yield c


def test_item_page_gets_the_plan_and_shows_it(client):
    created = client.post("/api/actions", json={**ACTION, "suggested_plan": PLAN})
    assert created.status_code == 201, created.text
    path = f"/api/actions/{created.json()['id']}"
    assert client.patch(path, json={"suggested_plan": {"steps": STEPS[:1]}}).status_code == 200
    item = client.get(path).json()
    assert item["suggested_plan"]["steps"] == STEPS[:1] and item["suggested_plan"]["made_by"] == ANA.email
    history = [e for e in client.get(f"{path}/events").json() if e["kind"] == "updated"]
    assert history[-1]["payload"]["changes"]["suggested_plan"] == {"from": STEPS, "to": STEPS[:1]}
    page = (UI / "item.js").read_text()
    for text in ('field("Plano sugerido"', 'suggested_plan: "plano sugerido"', 'agente_com_ok: "agente com ok"',
                 'pessoa: "só a pessoa"', "É sugestão, não ordem"):
        assert text in page
    assert "ol.plan" in (UI / "ui.css").read_text()


def test_migration_adds_the_column(tmp_path):
    path = tmp_path / "tracker.db"
    t = Tracker(path)
    old = create(t)
    t.engine.dispose()
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE actions DROP COLUMN suggested_plan")
    for first in (True, False):
        t = Tracker(path)
        try:
            row = t.run("tracker_list_actions", {}, ANA)["items"][0]
            assert row["id"] == old["id"]
            if first:
                assert row["suggested_plan"] is None
                update(t, row["id"], suggested_plan=PLAN)
            else:
                assert row["suggested_plan"]["steps"] == STEPS
        finally:
            t.engine.dispose()
