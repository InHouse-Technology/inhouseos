"""Personal agent requests use the ordinary tracker action lifecycle."""
import json
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.config import settings as tracker_settings
from iho.tracker.routers import actions
from iho.tracker.schemas import DONE_DEFINITION_MAX
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")
BIA = Actor("bia@example.com", "test")
REF = "bia@example.com/revisar-contrato"
DONE = "Contrato revisado e parecer anexado."


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db", personal_agent_exists=lambda ref: True)
    yield tracker
    tracker.engine.dispose()


def create(tracker, **extra):
    return tracker.run("tracker_create_action", {
        "waiting_on_email": BIA.email, "title": "Revisar contrato do fornecedor", **extra,
    }, ANA)


def update(tracker, action_id, **extra):
    return tracker.run("tracker_update_action", {"action_id": action_id, **extra}, ANA)


def test_create_outputs_and_digest(tracker):
    action = create(tracker, personal_agent=REF, done_definition=DONE, due_at="2020-01-01")
    plain = create(tracker, title="Publicar metricas semanais")
    assert action["personal_agent"] == REF
    assert plain["personal_agent"] is None
    listed = tracker.run("tracker_list_actions", {}, ANA)["items"]
    assert {a["id"]: a["personal_agent"] for a in listed} == {action["id"]: REF, plain["id"]: None}
    digest = tracker.run("tracker_digest", {}, BIA)
    assert digest["overdue_waiting_on_me"][0]["personal_agent"] == REF
    assigned = {a["id"]: a for a in digest["assigned_to_me"]}
    assert assigned[action["id"]]["personal_agent"] == REF
    with tracker.engine.connect() as db:
        payload = db.exec_driver_sql("SELECT payload FROM events WHERE entity_id = ? AND kind = 'created'",
                                    (action["id"],)).scalar()
        assert json.loads(payload)["personal_agent"] == REF


@pytest.mark.parametrize("assignment", [{"personal_agent": REF}, {"waiting_on_email": "revisor@agents.iho"}])
def test_delegation_requires_done_definition(tracker, assignment):
    with pytest.raises(IhoError, match="Falta a definição de pronto") as exc:
        create(tracker, **assignment)
    assert (exc.value.status, exc.value.code) == (400, "done_definition_required")
    assert tracker.run("tracker_list_actions", {}, ANA)["items"] == []

    plain = create(tracker, source="meet", type="commitment")
    assert plain["done_definition"] is None and plain["context_links"] == []
    for extra in ({}, {"done_definition": "   "}, {"done_definition": None}):
        with pytest.raises(IhoError, match="pronto"):
            update(tracker, plain["id"], **assignment, **extra, sev=1)
    unchanged = tracker.run("tracker_list_actions", {}, ANA)["items"][0]
    assert unchanged["personal_agent"] is None and unchanged["waiting_on"]["email"] == BIA.email
    assert unchanged["sev"] == 2

    delegated = update(tracker, plain["id"], **assignment, done_definition=f"  {DONE} ")
    assert delegated["done_definition"] == DONE
    for empty in (None, "", "   "):
        with pytest.raises(IhoError, match="pronto"):
            update(tracker, plain["id"], done_definition=empty)
    assert tracker.run("tracker_list_actions", {}, ANA)["items"][0]["done_definition"] == DONE
    cleared = update(tracker, plain["id"], personal_agent=None, waiting_on_email=BIA.email, done_definition=None)
    assert cleared["done_definition"] is None


def test_existing_done_definition_and_assignee_edit(tracker):
    action = create(tracker, done_definition=DONE)
    assert update(tracker, action["id"], personal_agent=REF)["done_definition"] == DONE
    revised = tracker.run("tracker_update_action", {"action_id": action["id"], "done_definition": "x" * DONE_DEFINITION_MAX}, BIA)
    assert revised["done_definition"] == "x" * DONE_DEFINITION_MAX
    with pytest.raises(IhoError):
        update(tracker, action["id"], done_definition="x" * (DONE_DEFINITION_MAX + 1))


def test_owner_mismatch_on_create_and_update(tracker):
    with pytest.raises(IhoError, match="personal_agent.*waiting_on_email") as exc:
        create(tracker, personal_agent="ana@example.com/revisar")
    assert exc.value.status == 400
    action = create(tracker)
    with pytest.raises(IhoError, match="personal_agent.*waiting_on_email") as exc:
        update(tracker, action["id"], personal_agent="ana@example.com/revisar")
    assert exc.value.status == 400
    assert tracker.run("tracker_list_actions", {}, ANA)["items"][0]["personal_agent"] is None


def test_unknown_agent_callback(tracker):
    checked = []

    def exists(ref):
        checked.append(ref)
        return ref == REF

    tracker.personal_agent_exists = exists
    with pytest.raises(IhoError) as exc:
        create(tracker, personal_agent="bia@example.com/desconhecido")
    assert (exc.value.status, exc.value.code) == (400, "unknown_personal_agent")
    assert "bia@example.com/desconhecido" in exc.value.message
    action = create(tracker, personal_agent=REF, done_definition=DONE)
    with pytest.raises(IhoError) as exc:
        update(tracker, action["id"], personal_agent="bia@example.com/outro")
    assert exc.value.status == 400 and exc.value.code == "unknown_personal_agent"
    assert checked == ["bia@example.com/desconhecido", REF, "bia@example.com/outro"]
    # o agente saiu do ar depois: um update que nao mexe no campo continua valendo
    tracker.personal_agent_exists = lambda ref: False
    assert update(tracker, action["id"], sev=1)["personal_agent"] == REF
    assert update(tracker, action["id"], personal_agent=None)["personal_agent"] is None


def test_callback_is_accepted_at_construction(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db", personal_agent_exists=lambda ref: False)
    try:
        with pytest.raises(IhoError) as exc:
            create(tracker, personal_agent=REF)
        assert exc.value.code == "unknown_personal_agent"
        assert create(tracker)["personal_agent"] is None
    finally:
        tracker.engine.dispose()


def test_without_company_brain(tracker):
    linked = create(tracker, personal_agent=REF, done_definition=DONE)
    tracker.personal_agent_exists = None
    with pytest.raises(IhoError) as exc:
        create(tracker, personal_agent=REF)
    assert (exc.value.status, exc.value.code) == (400, "personal_agents_unavailable")
    assert "Playbook" in exc.value.message
    plain = create(tracker, title="Publicar metricas semanais")
    with pytest.raises(IhoError) as exc:
        update(tracker, plain["id"], personal_agent=REF)
    assert (exc.value.status, exc.value.code) == (400, "personal_agents_unavailable")
    assert update(tracker, linked["id"], sev=1)["personal_agent"] == REF
    assert update(tracker, linked["id"], waiting_on_email=BIA.email)["personal_agent"] == REF
    assert update(tracker, linked["id"], personal_agent=None)["personal_agent"] is None


@pytest.fixture(params=["authentik", "service", "mock"])
def http_tracker(request, tracker, monkeypatch):
    """Real HTTP authentication, with publication supplied by the app rather than the identity."""
    monkeypatch.setattr(tracker_settings, "service_tokens", "tracker-test-token")
    monkeypatch.setattr(tracker_settings, "local_auth_mock_email", ANA.email)
    monkeypatch.setattr(tracker_settings, "app_env", "test")
    headers = {
        "authentik": {"X-authentik-email": ANA.email},
        "service": {"Authorization": "Bearer tracker-test-token", "X-Acting-User": ANA.email},
        "mock": {},
    }[request.param]
    published = {REF}
    tracker.personal_agent_exists = lambda ref: ref in published
    app = FastAPI()
    app.state.personal_agent_exists = tracker.personal_agent_exists
    app.include_router(actions.router)
    with TestClient(app, headers=headers) as client:
        yield client, published


def test_http_create_checks_publication(http_tracker):
    client, _ = http_tracker
    body = {"waiting_on_email": BIA.email, "title": "Revisar contrato", "personal_agent": REF, "done_definition": DONE}
    refused = client.post("/api/actions", json={**body, "personal_agent": "bia@example.com/ausente"})
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "unknown_personal_agent"
    assert client.get("/api/actions").json() == []
    created = client.post("/api/actions", json=body)
    assert created.status_code == 201, created.text
    assert created.json()["personal_agent"] == REF


def test_http_delegation_and_item_reads(http_tracker):
    client, _ = http_tracker
    body = {"waiting_on_email": BIA.email, "title": "Revisar contrato", "personal_agent": REF}
    refused = client.post("/api/actions", json={**body, "done_definition": "  "})
    assert refused.status_code == 400 and refused.json()["detail"]["code"] == "done_definition_required"
    links = [{"url": "https://example.com/a", "label": "Minuta"}]
    created = client.post("/api/actions", json={**body, "done_definition": DONE, "context_links": links}).json()
    path = f"/api/actions/{created['id']}"
    assert client.patch(path, json={"done_definition": None}).status_code == 400
    for item in (client.get(path).json(), client.get("/api/actions").json()[0]):
        assert item["done_definition"] == DONE and item["context_links"] == links


def test_http_update_checks_only_explicit_ref(http_tracker):
    client, published = http_tracker
    created = client.post("/api/actions", json={
        "waiting_on_email": BIA.email, "title": "Revisar contrato", "personal_agent": REF, "done_definition": DONE,
    })
    assert created.status_code == 201, created.text
    path = f"/api/actions/{created.json()['id']}"
    published.clear()
    for patch in ({"sev": 1}, {"waiting_on_email": BIA.email}):
        updated = client.patch(path, json=patch)
        assert updated.status_code == 200, updated.text
        assert updated.json()["personal_agent"] == REF
    refused = client.patch(path, json={"personal_agent": "bia@example.com/ausente", "sev": 3})
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "unknown_personal_agent"
    unchanged = client.get(path).json()
    assert unchanged["personal_agent"] == REF and unchanged["sev"] == 1
    replacement = "bia@example.com/outro"
    published.add(replacement)
    updated = client.patch(path, json={"personal_agent": replacement})
    assert updated.status_code == 200 and updated.json()["personal_agent"] == replacement
    cleared = client.patch(path, json={"personal_agent": None})
    assert cleared.status_code == 200 and cleared.json()["personal_agent"] is None


def test_http_owner_must_match(http_tracker):
    client, _ = http_tracker
    body = {"waiting_on_email": BIA.email, "title": "Revisar contrato", "personal_agent": REF, "done_definition": DONE}
    refused = client.post("/api/actions", json={**body, "waiting_on_email": ANA.email})
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "personal_agent_owner_mismatch"
    created = client.post("/api/actions", json=body)
    assert created.status_code == 201, created.text
    path = f"/api/actions/{created.json()['id']}"
    for patch in ({"waiting_on_email": ANA.email}, {"personal_agent": "ana@example.com/revisar"}):
        refused = client.patch(path, json=patch)
        assert refused.status_code == 400
        assert refused.json()["detail"]["code"] == "personal_agent_owner_mismatch"
    cleared = client.patch(path, json={"waiting_on_email": ANA.email, "personal_agent": None})
    assert cleared.status_code == 200 and cleared.json()["personal_agent"] is None


def test_http_without_company_brain(http_tracker):
    client, _ = http_tracker
    body = {"waiting_on_email": BIA.email, "title": "Revisar contrato", "personal_agent": REF, "done_definition": DONE}
    created = client.post("/api/actions", json=body)
    assert created.status_code == 201, created.text
    path = f"/api/actions/{created.json()['id']}"
    # An app without the callback fails closed even if its HTTP identity is valid.
    del client.app.state.personal_agent_exists
    refused = client.post("/api/actions", json={**body, "title": "Outro pedido"})
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "personal_agents_unavailable"
    assert "Playbook" in refused.json()["detail"]["message"]
    refused = client.patch(path, json={"personal_agent": "bia@example.com/outro"})
    assert refused.status_code == 400
    assert refused.json()["detail"]["code"] == "personal_agents_unavailable"
    updated = client.patch(path, json={"sev": 1})
    assert updated.status_code == 200 and updated.json()["personal_agent"] == REF
    cleared = client.patch(path, json={"personal_agent": None})
    assert cleared.status_code == 200 and cleared.json()["personal_agent"] is None
    plain = client.post("/api/actions", json={"waiting_on_email": BIA.email, "title": "Publicar metricas"})
    assert plain.status_code == 201 and plain.json()["personal_agent"] is None


def test_list_filters_preserve_visibility(tracker):
    first = create(tracker, personal_agent=REF, done_definition=DONE)
    second = create(tracker, title="Preparar relatorio mensal", personal_agent="bia@example.com/relatorio",
                    done_definition="Relatório publicado.")
    create(tracker, title="Publicar metricas semanais")
    tracker.run("tracker_create_action", {
        "waiting_on_email": "dani@example.com", "personal_agent": "dani@example.com/relatorio",
        "title": "Relatorio confidencial", "done_definition": "Relatório pronto para revisão.",
    }, Actor("carla@example.com", "test"))
    for value, expected in ((True, {first["id"], second["id"]}), (REF, {first["id"]}),
                            ("bia@example.com/ausente", set())):
        listed = tracker.run("tracker_list_actions", {"personal_agent": value}, ANA)
        assert {a["id"] for a in listed["items"]} == expected


def test_update_clear_and_history(tracker):
    action = create(tracker)
    assert update(tracker, action["id"], personal_agent=REF, done_definition=DONE)["personal_agent"] == REF
    assert update(tracker, action["id"], title="Contrato revisado com ajustes")["personal_agent"] == REF
    assert update(tracker, action["id"], personal_agent=None)["personal_agent"] is None
    with tracker.engine.connect() as db:
        changes = [json.loads(row[0])["changes"]["personal_agent"] for row in db.exec_driver_sql(
            "SELECT payload FROM events WHERE kind = 'updated' ORDER BY id")
            if "personal_agent" in json.loads(row[0])["changes"]]
    assert changes == [{"from": None, "to": REF}, {"from": REF, "to": None}]


def test_reassignment_requires_consistent_final_ref(tracker):
    action = create(tracker, personal_agent=REF, done_definition=DONE)
    with pytest.raises(IhoError, match="troque ou limpe personal_agent no mesmo update") as exc:
        update(tracker, action["id"], waiting_on_email=ANA.email)
    assert exc.value.status == 400
    unchanged = tracker.run("tracker_list_actions", {}, ANA)["items"][0]
    assert unchanged["waiting_on"]["email"] == BIA.email and unchanged["personal_agent"] == REF
    moved = update(tracker, action["id"], waiting_on_email=ANA.email, personal_agent="ana@example.com/revisar")
    assert moved["waiting_on"]["email"] == ANA.email and moved["personal_agent"] == "ana@example.com/revisar"
    cleared = update(tracker, action["id"], waiting_on_email=BIA.email, personal_agent=None)
    assert cleared["waiting_on"]["email"] == BIA.email and cleared["personal_agent"] is None


@pytest.mark.parametrize("ref", [
    "", "bia@example.com", "bia@example.com/", "bia@example.com/Upper", "Bia@example.com/revisar",
    "bia@example.com/1revisar", "bia@example.com/-revisar", "bia@example.com/revisar_contrato",
    "bia@example.com/revisar/contrato", "bia@example.com/" + "a" * 65,
    "not-an-email/revisar", " bia@example.com/revisar", "bia@example.com/revisar\n",
    "Bia <bia@example.com>/revisar",
])
def test_malformed_ref(tracker, ref):
    with pytest.raises(IhoError) as exc:
        create(tracker, personal_agent=ref)
    assert exc.value.status == 400 and exc.value.code == "invalid_arguments"
    action = create(tracker)
    with pytest.raises(IhoError) as exc:
        update(tracker, action["id"], personal_agent=ref)
    assert exc.value.status == 400 and exc.value.code == "invalid_arguments"


def test_slug_length_boundary(tracker):
    ref = "bia@example.com/" + "a" * 64
    assert create(tracker, personal_agent=ref, done_definition=DONE)["personal_agent"] == ref


def test_migration_preserves_existing_delegation_and_new_values(tmp_path):
    path = tmp_path / "tracker.db"
    t = Tracker(path, personal_agent_exists=lambda ref: True)
    action = create(t, personal_agent=REF, done_definition=DONE)
    t.engine.dispose()
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE actions DROP COLUMN done_definition")
        db.execute("ALTER TABLE actions DROP COLUMN context_links")

    links = [{"url": "wiki/contrato.md", "label": "Contrato"}]
    for first in (True, False):
        t = Tracker(path)
        try:
            row = t.run("tracker_list_actions", {}, ANA)["items"][0]
            assert row["id"] == action["id"] and row["personal_agent"] == REF
            if first:
                assert row["done_definition"] is None and row["context_links"] == []
                update(t, row["id"], sev=3)
                update(t, row["id"], done_definition=DONE, add_context_links=links)
            else:
                assert row["done_definition"] == DONE and row["context_links"] == links and row["sev"] == 3
        finally:
            t.engine.dispose()


def test_migrates_existing_database_and_restarts(tmp_path):
    path = tmp_path / "tracker.db"
    tracker = Tracker(path)
    original = create(tracker)
    tracker.engine.dispose()
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE actions DROP COLUMN personal_agent")
    for _ in range(2):
        tracker = Tracker(path, personal_agent_exists=lambda ref: True)
        try:
            listed = tracker.run("tracker_list_actions", {}, ANA)["items"]
            assert listed[0]["id"] == original["id"] and listed[0]["personal_agent"] is None
            assert update(tracker, original["id"], personal_agent=REF, done_definition=DONE)["personal_agent"] == REF
            update(tracker, original["id"], personal_agent=None)
        finally:
            tracker.engine.dispose()
