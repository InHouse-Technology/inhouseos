"""Links da OL no catálogo MCP, no ciclo de edição e no histórico."""
import json

import jsonschema
import pytest

from iho.actor import Actor
from iho.errors import IhoError
from iho.tracker.schemas import MAX_CONTEXT_LINKS
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")
ACTION = {"waiting_on_email": "bia@example.com", "title": "Revisar contrato"}
DRAFT = {"url": "https://example.com/contrato", "label": "Minuta"}
BRAIN = {"url": "wiki/contrato.md"}


@pytest.fixture
def tracker(tmp_path):
    t = Tracker(tmp_path / "tracker.db")
    yield t
    t.engine.dispose()


def test_links_create_add_remove_and_list(tracker):
    created = tracker.run("tracker_create_action", {**ACTION, "context_links": [DRAFT]}, ANA)
    assert created["context_links"] == [DRAFT]

    def update(**args):
        return tracker.run("tracker_update_action", {"action_id": created["id"], **args}, ANA)["context_links"]

    added = update(add_context_links=[BRAIN, {"url": " " + DRAFT["url"]}])
    assert added == [DRAFT, {**BRAIN, "label": None}]
    assert update(sev=1) == added
    assert tracker.run("tracker_list_actions", {}, ANA)["items"][0]["context_links"] == added
    revised = {**DRAFT, "label": "Assinado"}
    assert update(remove_context_links=[BRAIN["url"]], add_context_links=[revised]) == [revised]
    assert tracker.run("tracker_list_actions", {"include_context": True}, ANA)["items"][0]["context_links"] == [revised]
    assert update(remove_context_links=[DRAFT["url"]]) == []
    assert tracker.run("tracker_list_actions", {}, ANA)["items"][0]["context_links"] == []

    with tracker.engine.connect() as db:
        payloads = [json.loads(row[0]) for row in db.exec_driver_sql("SELECT payload FROM events ORDER BY id")]
    assert payloads[0]["context_links"] == 1
    assert payloads[1]["changes"]["context_links"] == {"from": 1, "to": 2}
    assert DRAFT["url"] not in str(payloads)


@pytest.mark.parametrize("link", [{}, {"url": ""}, {"url": "  \n"}, {"url": "x" * 2049},
                                  {"url": "wiki/a", "label": "x" * 101}])
def test_invalid_link_on_create_and_update(tracker, link):
    with pytest.raises(IhoError) as err:
        tracker.run("tracker_create_action", {**ACTION, "context_links": [link]}, ANA)
    assert err.value.code == "invalid_arguments"
    created = tracker.run("tracker_create_action", ACTION, ANA)
    with pytest.raises(IhoError):
        tracker.run("tracker_update_action", {"action_id": created["id"], "add_context_links": [link]}, ANA)


def test_link_limit_applies_to_final_list_and_failed_patch_is_atomic(tracker):
    links = [{"url": f"https://example.com/{i}", "label": str(i)} for i in range(MAX_CONTEXT_LINKS)]
    with pytest.raises(IhoError):
        tracker.run("tracker_create_action", {**ACTION, "context_links": links + [DRAFT]}, ANA)
    created = tracker.run("tracker_create_action", {**ACTION, "context_links": links}, ANA)
    patch = {"action_id": created["id"], "add_context_links": [DRAFT], "title": "Outro título"}
    with pytest.raises(IhoError, match="máximo"):
        tracker.run("tracker_update_action", patch, ANA)
    current = tracker.run("tracker_list_actions", {}, ANA)["items"][0]
    assert current["title"] == ACTION["title"] and current["context_links"] == links
    swapped = tracker.run("tracker_update_action", {**patch, "remove_context_links": [links[0]["url"]]}, ANA)
    assert swapped["context_links"] == links[1:] + [DRAFT]


def test_catalog_resolves_nested_link_schema(tracker):
    schemas = {t["name"]: t["inputSchema"] for t in tracker.catalog()}
    for name, args, field in (("tracker_create_action", ACTION, "context_links"),
                              ("tracker_update_action", {"action_id": 1}, "add_context_links")):
        jsonschema.validate({**args, field: [DRAFT]}, schemas[name])
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({**args, field: [{"label": "Sem URL"}]}, schemas[name])
