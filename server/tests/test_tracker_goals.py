"""Metas impactadas: o projeto tem uma meta primaria e metas secundarias (LAB-236); a OL herda a
primaria do projeto, pode trocar, e a OL fora de projeto tambem recebe meta (LAB-237)."""
import json
import sqlite3

import pytest

from iho.actor import Actor
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db")
    yield tracker
    tracker.engine.dispose()


def run(tracker, tool, args):
    return tracker.run(tool, args, ANA)


def project(tracker, slug="piloto", **extra):
    return run(tracker, "tracker_create_project", {"slug": slug, "name": slug.title(), **extra})


def action(tracker, title, **extra):
    return run(tracker, "tracker_create_action", {"waiting_on_email": "bia@example.com", "title": title, **extra})


def test_project_has_one_primary_and_secondary_goals(tracker):
    p = project(tracker, primary_goal="Receita", goals=["Retenção", "receita", " EBITDA ", "retencao"])
    assert p["primary_goal"] == "Receita"
    assert p["goals"] == ["Retenção", "EBITDA"]  # sem a primaria nem repetidas (caixa e acento nao contam)

    # cliente que ainda manda so a lista: a primeira vira a primaria
    old = project(tracker, "legado", goals=["Custo/Margem", "Receita"])
    assert (old["primary_goal"], old["goals"]) == ("Custo/Margem", ["Receita"])

    changed = run(tracker, "tracker_update_project", {"slug": "piloto", "primary_goal": "EBITDA"})
    assert (changed["primary_goal"], changed["goals"]) == ("EBITDA", ["Retenção"])
    cleared = run(tracker, "tracker_update_project", {"slug": "piloto", "primary_goal": None, "goals": None})
    assert (cleared["primary_goal"], cleared["goals"]) == (None, None)
    with tracker.engine.connect() as db:
        kinds = db.exec_driver_sql("SELECT payload FROM events WHERE kind = 'goal_changed' ORDER BY id").scalars().all()
    assert [json.loads(k) for k in kinds] == [{"from": "Receita", "to": "EBITDA"}, {"from": "EBITDA", "to": None}]


def test_action_inherits_overrides_and_follows_the_project(tracker):
    project(tracker, primary_goal="Receita", goals=["Retenção"])
    inherited = action(tracker, "Fechar proposta", project="piloto")
    assert (inherited["goal"], inherited["goal_inherited"]) == ("Receita", True)

    # igual a primaria nao e troca: continua herdando
    same = action(tracker, "Mandar contrato", project="piloto", goal="receita")
    assert (same["goal"], same["goal_inherited"]) == ("Receita", True)

    own = action(tracker, "Reduzir churn da conta X", project="piloto", goal="Retenção")
    assert (own["goal"], own["goal_inherited"]) == ("Retenção", False)

    loose = action(tracker, "Renegociar frete", goal="Custo/Margem")
    assert (loose["goal"], loose["goal_inherited"]) == ("Custo/Margem", False)
    none = action(tracker, "Organizar a planilha")
    assert (none["goal"], none["goal_inherited"]) == (None, False)

    # a meta do projeto muda: quem herda acompanha, quem trocou fica
    run(tracker, "tracker_update_project", {"slug": "piloto", "primary_goal": "EBITDA"})
    by_id = {a["id"]: a for a in run(tracker, "tracker_list_actions", {})["items"]}
    assert by_id[inherited["id"]]["goal"] == "EBITDA"
    assert by_id[own["id"]]["goal"] == "Retenção"

    # trocar na OL; null volta a herdar
    swapped = run(tracker, "tracker_update_action", {"action_id": inherited["id"], "goal": "Retenção"})
    assert (swapped["goal"], swapped["goal_inherited"]) == ("Retenção", False)
    back = run(tracker, "tracker_update_action", {"action_id": inherited["id"], "goal": None})
    assert (back["goal"], back["goal_inherited"]) == ("EBITDA", True)

    # sem projeto, a OL perde a herdada; a propria fica
    out = run(tracker, "tracker_update_action", {"action_id": inherited["id"], "project": None})
    assert out["goal"] is None
    kept = run(tracker, "tracker_update_action", {"action_id": own["id"], "project": None})
    assert kept["goal"] == "Retenção"

    with tracker.engine.connect() as db:
        changes = [json.loads(p)["changes"] for p in db.exec_driver_sql(
            "SELECT payload FROM events WHERE entity_type = 'action' AND entity_id = ? AND kind = 'updated' ORDER BY id",
            (inherited["id"],)).scalars()]
    assert changes[0]["goal"] == {"from": None, "to": "Retenção"}
    assert changes[1]["goal"] == {"from": "Retenção", "to": None}


def test_list_actions_by_goal(tracker):
    project(tracker, primary_goal="Retenção")
    a = action(tracker, "Ligar para a conta X", project="piloto")
    b = action(tracker, "Renegociar frete", goal="Custo/Margem")
    c = action(tracker, "Organizar a planilha")
    ids = lambda **f: {x["id"] for x in run(tracker, "tracker_list_actions", f)["items"]}
    assert ids(goal="retencao") == {a["id"]}
    assert ids(goal="custo/margem") == {b["id"]}
    assert ids(goal="none") == {c["id"]}
    assert ids() == {a["id"], b["id"], c["id"]}


def test_old_database_promotes_the_first_goal(tmp_path):
    path = tmp_path / "tracker.db"
    t = Tracker(path)
    project(t, goals=["Receita", "EBITDA"])
    project(t, "sem-meta")
    action(t, "Fechar proposta", project="piloto")
    t.engine.dispose()
    with sqlite3.connect(path) as db:  # a base de antes: lista sem hierarquia, OL sem meta
        db.execute("ALTER TABLE projects DROP COLUMN primary_goal")
        db.execute("ALTER TABLE actions DROP COLUMN goal")
        db.execute("UPDATE projects SET goals = ? WHERE slug = 'piloto'", (json.dumps(["Receita", "EBITDA"]),))

    t = Tracker(path)
    try:
        projects = {p["slug"]: p for p in run(t, "tracker_list_projects", {})["items"]}
        assert (projects["piloto"]["primary_goal"], projects["piloto"]["goals"]) == ("Receita", ["EBITDA"])
        assert projects["sem-meta"]["primary_goal"] is None
        [a] = run(t, "tracker_list_actions", {})["items"]
        assert (a["goal"], a["goal_inherited"]) == ("Receita", True)
    finally:
        t.engine.dispose()
