"""tracker_process_report: o que aconteceu com as acoes de cada processo, e as acoes sem processo por area."""
from datetime import date, timedelta

import pytest

from iho.actor import Actor
from iho.tracker.service import Tracker

ANA = Actor("ana@example.com", "test")  # lidera bia
BIA = Actor("bia@example.com", "test")
CIRO = Actor("ciro@example.com", "test")  # ninguem
DORA = Actor("dora@example.com", "test")  # C-level
TODAY = date.today()


@pytest.fixture
def tracker(tmp_path):
    tracker = Tracker(tmp_path / "tracker.db", process_slugs=lambda: frozenset({"compras", "pagamentos", "viagens"}))
    with tracker.engine.begin() as db:
        for email, manager, area, c_level in (("ana@example.com", "dora@example.com", "Finance", 0),
                                              ("bia@example.com", "ana@example.com", "Finance", 0),
                                              ("ciro@example.com", "dora@example.com", "Operações", 0),
                                              ("eva@example.com", "dora@example.com", "Vendas", 0),
                                              ("dora@example.com", None, "Diretoria", 1)):
            db.exec_driver_sql("INSERT INTO org_people (email, area, manager_email, c_level, source, seen_at) "
                               "VALUES (?, ?, ?, ?, 'brain', CURRENT_TIMESTAMP)", (email, area, manager, c_level))
    yield tracker
    tracker.engine.dispose()


def run(tracker, tool, args, actor=ANA):
    return tracker.run(tool, args, actor)


def action(tracker, title, waiting_on="bia@example.com", asked_days_ago=0, **extra):
    a = run(tracker, "tracker_create_action", {"waiting_on_email": waiting_on, "title": title, "allow_duplicate": True, **extra})
    old = (TODAY - timedelta(days=asked_days_ago)).isoformat()
    with tracker.engine.begin() as db:
        db.exec_driver_sql("UPDATE actions SET asked_at = ?, last_bump_at = ?, created_at = ? WHERE id = ?",
                           (old, old, old + " 12:00:00.000000", a["id"]))
    return a


def close(tracker, a, closed_days_ago=0, **extra):
    run(tracker, "tracker_close_action", {"action_id": a["id"], "evidence": "https://x/1", **extra})
    when = (TODAY - timedelta(days=closed_days_ago)).isoformat() + " 15:00:00.000000"
    with tracker.engine.begin() as db:
        db.exec_driver_sql("UPDATE actions SET closed_at = ? WHERE id = ?", (when, a["id"]))


@pytest.fixture
def seeded(tracker):
    rc1 = action(tracker, "RC do notebook", asked_days_ago=10, process="compras#1")
    close(tracker, rc1, 2)  # 8 dias
    rc2 = action(tracker, "RC da cadeira", asked_days_ago=4, process="compras#1")
    close(tracker, rc2, 0)  # 4 dias
    action(tracker, "RC do monitor", asked_days_ago=5, process="compras#1", sev=1)  # aberta e vencida
    po = action(tracker, "PO do fornecedor", asked_days_ago=3, process="compras#2")
    run(tracker, "tracker_bump_action", {"action_id": po["id"]})
    run(tracker, "tracker_bump_action", {"action_id": po["id"]})
    close(tracker, po, 0)
    gone = action(tracker, "Pagar boleto", process="pagamentos")
    close(tracker, gone, status="wontfix", reason="desistencia")
    old = action(tracker, "RC antiga", asked_days_ago=200, process="compras#1")
    close(tracker, old, 150)  # fora da janela
    for i in range(3):
        action(tracker, f"Enviar proposta revisada ao cliente {i}", waiting_on="eva@example.com", asked_days_ago=i)
    action(tracker, "Conferir doca", waiting_on="ciro@example.com", asked_days_ago=1)
    run(tracker, "tracker_record_event", {"entity_type": "person", "entity_id": 1, "kind": "process_deviation",
                                          "payload": {"process_ref": "wiki/processes/compras.md#3"}})
    return tracker


def test_report_per_process_and_step(seeded):
    r = run(seeded, "tracker_process_report", {}, DORA)
    assert r["scope"] == "all" and r["days"] == 90 and r["playbook_checked"] is True
    procs = {p["process"]: p for p in r["processes"]}
    assert set(procs) == {"compras", "pagamentos"}
    c = procs["compras"]
    assert (c["in_playbook"], c["opened"], c["done"], c["open_now"], c["overdue_now"]) == (True, 4, 3, 1, 1)
    assert c["median_days_to_close"] == 4 and c["chases_per_done"] == 0.7 and c["deviations"] == 1
    steps = {s["step"]: s for s in c["steps"]}
    assert set(steps) == {1, 2}
    s1 = steps[1]
    assert (s1["done"], s1["median_days_to_close"], s1["overdue_now"]) == (2, 6, 1)
    # through MCP the people the step waits on are counted, never named or ordered
    assert s1["waiting_on"] == {"people": 1, "with_overdue": 1} and "bia@" not in str(r["processes"])
    assert steps[2]["chases_per_done"] == 2
    assert procs["pagamentos"]["gave_up"] == 1 and procs["pagamentos"]["done"] == 0
    assert r["playbook_without_actions"] == ["viagens"]
    areas = [(u["area"], u["opened"]) for u in r["unlinked"]]
    assert areas == [("Vendas", 3), ("Operações", 1)]
    assert r["unlinked"][0]["examples"][0]["title"] == "Enviar proposta revisada ao cliente 0"


def test_unlinked_examples_include_action_urls(seeded):
    report = run(seeded, "tracker_process_report", {}, DORA)
    examples = [example for area in report["unlinked"] for example in area["examples"]]
    assert examples
    for example in examples:
        assert example["url"].endswith(f"/ol/{example['id']}")


def test_report_respects_visibility_and_filters(seeded):
    nobody = run(seeded, "tracker_process_report", {}, CIRO)
    assert nobody["scope"] == "self" and nobody["processes"] == []  # nem o desvio que outra pessoa registrou
    assert [u["area"] for u in nobody["unlinked"]] == ["Operações"]  # so a dele
    lead = run(seeded, "tracker_process_report", {}, ANA)
    assert lead["scope"] == "team" and {p["process"] for p in lead["processes"]} == {"compras", "pagamentos"}
    one = run(seeded, "tracker_process_report", {"process": "Compras", "examples": 0}, DORA)
    assert [p["process"] for p in one["processes"]] == ["compras"]
    assert one["unlinked"] == [] and one["playbook_without_actions"] == []
    short = run(seeded, "tracker_process_report", {"days": 7}, DORA)
    assert {p["process"]: p["done"] for p in short["processes"]}["compras"] == 3  # 8 dias de ciclo, fechada ha 2


def test_report_without_the_playbook_check(tmp_path):
    t = Tracker(tmp_path / "tracker.db")
    r = run(t, "tracker_process_report", {})
    assert r["playbook_checked"] is False and r["playbook_without_actions"] == [] and r["processes"] == []
    t.engine.dispose()


def test_mcp_process_report_counts_people_without_naming_them():
    from iho.tracker.tools import _unnamed
    report = {"processes": [{"slug": "p", "waiting_on_top": [{"email": "bia@example.com", "name": "Bia", "open": 2,
                                                               "overdue": 1}, {"email": "ciro@example.com", "open": 1,
                                                                               "overdue": 0}],
                             "steps": [{"step": "s", "waiting_on_top": []}]}]}
    out = _unnamed(report)
    assert out["processes"][0]["waiting_on"] == {"people": 2, "with_overdue": 1}
    assert out["processes"][0]["steps"][0]["waiting_on"] == {"people": 0, "with_overdue": 0}
    assert "bia" not in str(out) and "waiting_on_top" not in str(out)
